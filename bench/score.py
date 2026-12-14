"""Score the raw replies of a run. Can be run again later without calling the model.

Usage:
    python -m bench.score results/raw/<run_id>.jsonl [--data data/sample]
"""

import argparse
import statistics
from collections import Counter
from pathlib import Path

from bench.data import load_dataset, load_jsonl
from bench.parse import parse_answer
from bench.scoring import rate, score_conversation, summarise


def score_raw_file(raw_path: Path, data_dir: Path) -> dict:
    """Score every reply in a raw file against the gold answers."""
    conversations, gold = load_dataset(data_dir)
    by_id = {c["conv_id"]: c for c in conversations}
    records = load_jsonl(raw_path)

    counts = Counter()
    parsed = 0
    failed = 0
    for record in records:
        if record["error"]:
            failed += 1
        answer = parse_answer(record["reply"])
        if answer is not None:
            parsed += 1
        conv_id = record["conv_id"]
        # An unreadable reply is scored as an empty answer, so it counts as wrong.
        counts += score_conversation(by_id[conv_id], gold[conv_id], answer or {})

    seconds = [r["seconds"] for r in records if not r["error"]]
    summary = {
        "conversations": len(records),
        "requests_failed": failed,
        "replies_parsed": rate(parsed, len(records)),
        **summarise(counts),
        "median_seconds_per_conversation": statistics.median(seconds) if seconds else None,
        "completion_tokens": sum(r["completion_tokens"] or 0 for r in records),
    }
    return summary


def print_summary(summary: dict) -> None:
    """Print one metric per line. Rates are shown as percentages."""
    for name, value in summary.items():
        if value is None:
            shown = "-"
        elif name.endswith("seconds_per_conversation"):
            shown = f"{value:.1f} s"
        elif isinstance(value, float):
            shown = f"{value:.0%}"
        else:
            shown = str(value)
        print(f"{name:<36} {shown}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("raw", type=Path, help="raw replies file from bench.run")
    parser.add_argument("--data", type=Path, default=Path("data/sample"))
    args = parser.parse_args()

    print_summary(score_raw_file(args.raw, args.data))


if __name__ == "__main__":
    main()
