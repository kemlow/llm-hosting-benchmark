"""Load the dataset described in data/README.md."""

import hashlib
import json
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_dataset(data_dir: Path) -> tuple[list[dict], dict[str, dict]]:
    """Return the conversations, and the gold answers by conversation ID."""
    conversations = load_jsonl(data_dir / "conversations.jsonl")
    gold = {g["conv_id"]: g for g in load_jsonl(data_dir / "gold.jsonl")}
    return conversations, gold


def file_sha256(path: Path) -> str:
    """A fingerprint of a file, so a run records exactly which data it used."""
    return hashlib.sha256(path.read_bytes()).hexdigest()
