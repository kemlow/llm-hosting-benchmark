"""Measure how fast a model server answers when several users send requests at the same time.

Usage:
    python -m bench.speed --config configs/<name>.json [--users 1 2 4] [--inputs short long]
                          [--rounds 3]

Each user sends a request, waits for the full reply, then sends the next one. `--rounds` is the
number of requests per user. The method is explained in docs/adr/0002-speed-test.md.
Every request is saved as soon as it is finished, so a run that is interrupted is not lost.

Writes, for a run ID like 20261217-100000-<config name>:
    results/speed/<run_id>.csv           one row per request
    results/speed/<run_id>.summary.csv   one row per input length and number of users
    results/speed/<run_id>.meta.json     how the run was made
"""

import argparse
import csv
import hashlib
import json
import math
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import cycle, islice
from pathlib import Path
from statistics import median

from dotenv import load_dotenv

from bench.client import ask_stream, make_client, server_info
from bench.data import load_dataset
from bench.prompt import build_messages
from bench.run import git_state, setup_record

LONG_MESSAGES = 100  # about 4,800 tokens, so prompt and reply fit in a context of 8,192

# Every reply stops here, so all requests ask for the same amount of work. This is close to the
# length of a real answer, which has a tone label for every message (about 15 tokens each).
REPLY_TOKENS = {"short": 400, "long": 1500}


def long_conversation(conversations: list[dict]) -> dict:
    """Repeat the sample messages until the history is long. Only the length matters here."""
    messages = islice(cycle([m for c in conversations for m in c["messages"]]), LONG_MESSAGES)
    return {
        "messages": [{**m, "id": f"s000-m{i:03d}"} for i, m in enumerate(messages, start=1)],
        "claims": conversations[0]["claims"],
    }


def make_unique(prompt: list[dict], label: str) -> list[dict]:
    """Start the prompt with a code that no other request has.

    Servers keep prompts they have already read. A repeated prompt would look faster than it is.
    """
    code = hashlib.sha256(label.encode()).hexdigest()[:12]
    return [{**prompt[0], "content": f"Request {code}\n\n{prompt[0]['content']}"}, *prompt[1:]]


def run_level(
    client,
    config: dict,
    prompt: list[dict],
    users: int,
    rounds: int,
    label: str,
    save_row: Callable[[dict], None],
) -> list[dict]:
    """Send `rounds` requests for each of `users` users at the same time. Returns the rows.

    `save_row` gets each row as soon as its request is finished.
    """
    level_start = time.perf_counter()

    def one_user(user: int) -> list[dict]:
        rows = []
        for round_number in range(1, rounds + 1):
            messages = make_unique(prompt, f"{label}/{user}/{round_number}")
            sent_at = time.perf_counter() - level_start
            reply = ask_stream(client, config, messages)
            row = {
                "users": users,
                "user": user,
                "round": round_number,
                "sent_at": sent_at,
                "first_token_seconds": reply.first_token_seconds,
                "seconds": reply.seconds,
                "prompt_tokens": reply.prompt_tokens,
                "cached_tokens": reply.cached_tokens,
                "completion_tokens": reply.completion_tokens,
                "finish_reason": reply.finish_reason,
                "error": reply.error,
            }
            save_row(row)
            rows.append(row)
        return rows

    with ThreadPoolExecutor(max_workers=users) as pool:
        return [row for rows in pool.map(one_user, range(1, users + 1)) for row in rows]


def percentile(values: list[float], percent: float) -> float | None:
    """The smallest value that at least `percent` % of the values do not exceed."""
    if not values:
        return None
    return sorted(values)[max(math.ceil(percent / 100 * len(values)), 1) - 1]


def summarise_level(rows: list[dict]) -> dict:
    """Turn the requests of one level into one row of results. Failed requests are only counted."""
    good = [r for r in rows if not r["error"]]
    waits = [r["first_token_seconds"] for r in good if r["first_token_seconds"] is not None]
    totals = [r["seconds"] for r in good]
    tokens = sum(r["completion_tokens"] or 0 for r in good)
    # Writing speed seen by one user. The first token is left out: it comes after the wait.
    writing = [
        (r["completion_tokens"] - 1) / (r["seconds"] - r["first_token_seconds"])
        for r in good
        if (r["completion_tokens"] or 0) > 1
        and r["first_token_seconds"] is not None
        and r["seconds"] > r["first_token_seconds"]
    ]
    duration = max(r["sent_at"] + r["seconds"] for r in rows) - min(r["sent_at"] for r in rows)
    return {
        "requests": len(rows),
        "failed": len(rows) - len(good),
        "reply_tokens_p50": percentile([r["completion_tokens"] or 0 for r in good], 50),
        "first_token_p50": percentile(waits, 50),
        "first_token_p95": percentile(waits, 95),
        "seconds_p50": percentile(totals, 50),
        "seconds_p95": percentile(totals, 95),
        "tokens_per_second_one_user": median(writing) if writing else None,
        "tokens_per_second_all_users": tokens / duration,
    }


def add_to_csv(path: Path, row: dict) -> None:
    """Add one row to the file. The first row also writes the column names."""
    is_new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row), lineterminator="\n")
        if is_new:
            writer.writeheader()
        writer.writerow({k: round(v, 3) if isinstance(v, float) else v for k, v in row.items()})


def run_speed_test(
    config: dict, data_dir: Path, out_dir: Path, inputs: list[str], users: list[int], rounds: int
) -> tuple[str, list[dict]]:
    """Run every combination of input length and number of users. Returns the run ID and summary."""
    started = datetime.now()
    git = git_state()  # read first, or this run's own files would count as uncommitted changes
    server = server_info(config)
    run_id = f"{started:%Y%m%d-%H%M%S}-{config['name']}"
    conversations, _ = load_dataset(data_dir)
    prompts = {
        "short": build_messages(conversations[0]),
        "long": build_messages(long_conversation(conversations)),
    }
    client = make_client(config)

    # The first request also loads the model, so it is sent before the test and not counted.
    warm_up_config = {**config, "max_tokens": 16}
    warm_up_prompt = make_unique(prompts["short"], f"{run_id}/warm-up")
    warm_up = ask_stream(client, warm_up_config, warm_up_prompt)
    if warm_up.error:
        raise SystemExit(f"The server did not answer: {warm_up.error}")

    speed_dir = out_dir / "speed"
    speed_dir.mkdir(parents=True, exist_ok=True)
    meta_path = speed_dir / f"{run_id}.meta.json"
    meta = setup_record("bench.speed", run_id, started, git, server, config, data_dir)
    reply_tokens = {kind: REPLY_TOKENS[kind] for kind in inputs}
    meta["speed_test"] = {
        "inputs": inputs,
        "users": users,
        "rounds": rounds,
        "reply_tokens": reply_tokens,  # used instead of the config's max_tokens
    }
    # Written now and again at the end. "finished": null shows that a run was interrupted.
    meta_path.write_text(json.dumps({**meta, "finished": None}, indent=2) + "\n", encoding="utf-8")

    lock = threading.Lock()  # two users can finish at the same moment
    summary = []
    for kind in inputs:

        def save_row(row: dict, kind: str = kind) -> None:
            with lock:
                add_to_csv(speed_dir / f"{run_id}.csv", {"input": kind, **row})

        level_config = {**config, "max_tokens": reply_tokens[kind]}
        for n in users:
            label = f"{run_id}/{kind}/{n}"
            rows = run_level(client, level_config, prompts[kind], n, rounds, label, save_row)
            summary.append({"input": kind, "users": n, **summarise_level(rows)})
            add_to_csv(speed_dir / f"{run_id}.summary.csv", summary[-1])
            print_level(summary[-1])

    meta["finished"] = datetime.now().isoformat(timespec="seconds")
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return run_id, summary


def print_level(level: dict) -> None:
    def show(name: str) -> str:
        return "-" if level[name] is None else f"{level[name]:.1f}"

    print(
        f"{level['input']:<5} {level['users']:>2} users"
        f"  first token {show('first_token_p50')} s (p95 {show('first_token_p95')})"
        f"  full reply {show('seconds_p50')} s (p95 {show('seconds_p95')})"
        f"  tokens/s: one user {show('tokens_per_second_one_user')},"
        f" all users {show('tokens_per_second_all_users')}"
        f"  failed {level['failed']}/{level['requests']}",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the speed of a model server.")
    parser.add_argument("--config", type=Path, required=True, help="a file in configs/")
    parser.add_argument("--data", type=Path, default=Path("data/sample"))
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--inputs", nargs="+", choices=["short", "long"], default=["short", "long"])
    parser.add_argument("--users", nargs="+", type=int, default=[1, 2, 4])
    parser.add_argument("--rounds", type=int, default=3, help="requests per user")
    args = parser.parse_args()

    load_dotenv()  # API keys come from .env, never from the config file
    config = json.loads(args.config.read_text(encoding="utf-8"))
    run_id, _ = run_speed_test(config, args.data, args.out, args.inputs, args.users, args.rounds)
    print(f"\nSaved {args.out / 'speed' / run_id}.csv")


if __name__ == "__main__":
    main()
