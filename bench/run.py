"""Run a model on the dataset, save every raw reply with a record of the setup, then score it.

Usage:
    python -m bench.run --config configs/<name>.json [--data data/sample] [--limit 2]

Writes, for a run ID like 20261210-153000-<config name>:
    results/raw/<run_id>.jsonl       one raw reply per conversation
    results/raw/<run_id>.meta.json   how the run was made (code, machines, settings, data)
    results/scores/<run_id>.json     the scores
"""

import argparse
import json
import os
import platform
import re
import subprocess
import sys
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

from dotenv import load_dotenv

from bench.client import ask, make_client, server_info
from bench.data import file_sha256, load_dataset
from bench.prompt import build_messages
from bench.score import print_summary, score_raw_file


def git_state() -> dict:
    """The exact code version, and whether there were uncommitted changes."""

    def git(*args: str) -> str:
        try:
            return subprocess.run(
                ["git", *args], capture_output=True, text=True, check=True
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return ""

    # Earlier results do not change how a run works, so new files in results/ do not count.
    changes = git("status", "-s", "--", ":/", ":(top,exclude)results")
    return {"commit": git("rev-parse", "HEAD"), "uncommitted_changes": bool(changes)}


def cpu_name() -> str:
    """The processor's name. Python often leaves it empty on Linux, so ask the system first."""
    try:
        cpu_info = Path("/proc/cpuinfo").read_text(encoding="utf-8")
    except OSError:  # not Linux
        return platform.processor()
    match = re.search(r"^model name\s*:\s*(.+)$", cpu_info, re.MULTILINE)
    return match.group(1) if match else platform.processor()


def machine_info() -> dict:
    """The computer that sends the requests. The model may run on another one: see `server`."""
    return {
        "platform": platform.platform(),
        "processor": cpu_name(),
        "cpu_count": os.cpu_count(),
        "python": platform.python_version(),
        "openai": version("openai"),  # the library that sends the requests
    }


def setup_record(
    module: str,
    run_id: str,
    started: datetime,
    git: dict,
    server: dict,
    config: dict,
    data_dir: Path,
) -> dict:
    """How a run was made, so that it can be repeated. Call it when the run has finished."""
    return {
        "run_id": run_id,
        # sys.argv[0] is the full path of the script, which would show the local user name.
        "command": ["python", "-m", module, *sys.argv[1:]],
        "started": started.isoformat(timespec="seconds"),
        "finished": datetime.now().isoformat(timespec="seconds"),
        "git": git,
        "machine": machine_info(),
        "server": server,
        "config": config,
        "data": {
            "dir": data_dir.as_posix(),
            "conversations_sha256": file_sha256(data_dir / "conversations.jsonl"),
        },
    }


def run(config: dict, data_dir: Path, out_dir: Path, limit: int | None = None) -> str:
    """Generate replies for the dataset and save them. Returns the run ID."""
    started = datetime.now()
    git = git_state()  # read first, or this run's own files would count as uncommitted changes
    server = server_info(config)
    run_id = f"{started:%Y%m%d-%H%M%S}-{config['name']}"
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    conversations, _ = load_dataset(data_dir)  # gold answers are not used here
    if limit:
        conversations = conversations[:limit]

    client = make_client(config)
    raw_path = raw_dir / f"{run_id}.jsonl"
    with raw_path.open("w", encoding="utf-8", newline="\n") as f:
        for i, conv in enumerate(conversations, start=1):
            reply = ask(client, config, build_messages(conv))
            status = f"error: {reply.error}" if reply.error else f"{reply.seconds:.1f} s"
            print(f"[{i}/{len(conversations)}] {conv['conv_id']}  {status}", flush=True)
            record = {
                "conv_id": conv["conv_id"],
                "reply": reply.text,
                "seconds": reply.seconds,
                "prompt_tokens": reply.prompt_tokens,
                "completion_tokens": reply.completion_tokens,
                "finish_reason": reply.finish_reason,
                "error": reply.error,
            }
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    meta = setup_record("bench.run", run_id, started, git, server, config, data_dir)
    meta["data"]["conversations_used"] = len(conversations)
    meta_path = raw_dir / f"{run_id}.meta.json"
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return run_id


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a model on the dataset and score it.")
    parser.add_argument("--config", type=Path, required=True, help="a file in configs/")
    parser.add_argument("--data", type=Path, default=Path("data/sample"))
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--limit", type=int, help="only use the first N conversations")
    args = parser.parse_args()

    load_dotenv()  # API keys come from .env, never from the config file
    config = json.loads(args.config.read_text(encoding="utf-8"))
    run_id = run(config, args.data, args.out, args.limit)

    summary = score_raw_file(args.out / "raw" / f"{run_id}.jsonl", args.data)
    scores_dir = args.out / "scores"
    scores_dir.mkdir(parents=True, exist_ok=True)
    scores_path = scores_dir / f"{run_id}.json"
    scores_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(f"\nRun {run_id}")
    print_summary(summary)


if __name__ == "__main__":
    main()
