"""Tests for the speed test: the calculations, and a full run against the mock server."""

import csv
import json
import threading
from pathlib import Path

import pytest

import bench.speed
from bench.client import ask_stream, make_client
from bench.data import load_dataset
from bench.speed import (
    LONG_MESSAGES,
    REPLY_TOKENS,
    long_conversation,
    percentile,
    run_speed_test,
    summarise_level,
)
from tests.mock_server import WORD_PAUSE, mock_server

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"
MESSAGES = [{"role": "user", "content": "Hello"}]


def request_row(sent_at, first, seconds, tokens, error=None) -> dict:
    return {
        "sent_at": sent_at,
        "first_token_seconds": first,
        "seconds": seconds,
        "completion_tokens": tokens,
        "error": error,
    }


def test_percentile():
    values = [5.0, 1.0, 4.0, 2.0, 3.0]
    assert percentile(values, 50) == 3.0
    assert percentile(values, 95) == 5.0
    assert percentile([float(n) for n in range(1, 101)], 95) == 95.0
    assert percentile([7.0], 50) == 7.0
    assert percentile([], 50) is None


def test_summary_of_two_users_at_the_same_time():
    # Both send at 0 s. Each writes 20 tokens after the first one, in 10 s and in 5 s.
    rows = [request_row(0, 2, 12, 21), request_row(0, 5, 10, 21)]
    level = summarise_level(rows)
    assert level["first_token_p50"] == 2
    assert level["seconds_p95"] == 12
    assert level["tokens_per_second_one_user"] == 3  # the middle of 2 and 4
    assert level["tokens_per_second_all_users"] == 42 / 12  # all tokens, by the clock


def test_failed_requests_are_counted_but_not_timed():
    rows = [request_row(0, 1, 2, 11), request_row(0, None, 0.1, None, error="server error")]
    level = summarise_level(rows)
    assert (level["requests"], level["failed"]) == (2, 1)
    assert level["seconds_p50"] == 2


def test_level_where_everything_failed():
    level = summarise_level([request_row(0, None, 1, None, error="server error")])
    assert level["failed"] == 1
    assert level["first_token_p50"] is None
    assert level["tokens_per_second_one_user"] is None


def test_long_conversation_has_new_ids():
    conversations, _ = load_dataset(DATA_DIR)
    ids = [m["id"] for m in long_conversation(conversations)["messages"]]
    assert len(ids) == len(set(ids)) == LONG_MESSAGES


def test_streamed_reply_has_first_token_time_and_token_counts():
    with mock_server(lambda _: "one two three four five") as base_url:
        config = {"base_url": base_url, "model": "mock-model"}
        reply = ask_stream(make_client(config), config, MESSAGES)
    assert reply.error is None
    assert reply.text.split() == ["one", "two", "three", "four", "five"]
    assert (reply.prompt_tokens, reply.completion_tokens, reply.cached_tokens) == (100, 5, 3)
    assert reply.finish_reason == "stop"
    # Four pauses come between the first word and the last one.
    assert reply.seconds - reply.first_token_seconds >= 3 * WORD_PAUSE


def test_streamed_reply_records_a_server_error():
    with mock_server(lambda _: None) as base_url:
        config = {"base_url": base_url, "model": "mock-model"}
        reply = ask_stream(make_client(config), config, MESSAGES)
    assert "500" in reply.error
    assert reply.first_token_seconds is None


def test_full_run(tmp_path):
    requests = []
    with mock_server(lambda _: "some words", requests) as base_url:
        config = {"name": "mock", "base_url": base_url, "model": "mock-model", "max_tokens": 4096}
        run_id, _ = run_speed_test(config, DATA_DIR, tmp_path, ["short", "long"], [1, 2], rounds=2)

    speed_dir = tmp_path / "speed"
    with (speed_dir / f"{run_id}.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with (speed_dir / f"{run_id}.summary.csv").open(encoding="utf-8") as f:
        summary = list(csv.DictReader(f))
    meta = json.loads((speed_dir / f"{run_id}.meta.json").read_text(encoding="utf-8"))

    assert len(rows) == 12  # 2 inputs x (1 user + 2 users) x 2 rounds
    assert [(s["input"], s["users"], s["requests"]) for s in summary] == [
        ("short", "1", "2"),
        ("short", "2", "4"),
        ("long", "1", "2"),
        ("long", "2", "4"),
    ]
    assert meta["command"][:3] == ["python", "-m", "bench.speed"]
    assert meta["speed_test"] == {
        "inputs": ["short", "long"],
        "users": [1, 2],
        "rounds": 2,
        "reply_tokens": REPLY_TOKENS,
    }
    assert meta["finished"]
    assert summary[0]["reply_tokens_p50"] == "2"
    assert meta["server"]["hardware"]["system"]

    assert len(requests) == 13  # the rows and one warm-up request, which is not in the results
    first_lines = {r["messages"][0]["content"].splitlines()[0] for r in requests}
    assert len(first_lines) == 13  # no prompt starts like another one
    limits = [r["max_tokens"] for r in requests[1:]]  # without the warm-up
    assert limits == [REPLY_TOKENS["short"]] * 6 + [REPLY_TOKENS["long"]] * 6


def test_an_interrupted_run_keeps_the_finished_requests(tmp_path, monkeypatch):
    replies = 0

    def stop_at_the_third_request(client, config, messages):
        nonlocal replies
        replies += 1
        if replies == 4:  # the first one is the warm-up
            raise KeyboardInterrupt
        return ask_stream(client, config, messages)

    monkeypatch.setattr(bench.speed, "ask_stream", stop_at_the_third_request)
    with mock_server(lambda _: "some words") as base_url:
        config = {"name": "mock", "base_url": base_url, "model": "mock-model"}
        with pytest.raises(KeyboardInterrupt):
            run_speed_test(config, DATA_DIR, tmp_path, ["short"], [1], rounds=5)
    speed_dir = tmp_path / "speed"
    (rows_file,) = [p for p in speed_dir.glob("*.csv") if "summary" not in p.name]
    (meta_file,) = speed_dir.glob("*.meta.json")
    with rows_file.open(encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 2
    assert json.loads(meta_file.read_text(encoding="utf-8"))["finished"] is None


def test_users_send_at_the_same_time(tmp_path):
    # The server answers only when 3 requests are waiting together. Otherwise it gives an error.
    barrier = threading.Barrier(3, timeout=5)
    warm_up_done = threading.Event()

    def reply_when_three_wait(_) -> str | None:
        if not warm_up_done.is_set():
            warm_up_done.set()
            return "ready"
        try:
            barrier.wait()
        except threading.BrokenBarrierError:
            return None
        return "some words"

    with mock_server(reply_when_three_wait) as base_url:
        config = {"name": "mock", "base_url": base_url, "model": "mock-model"}
        _, summary = run_speed_test(config, DATA_DIR, tmp_path, ["short"], [3], rounds=2)
    assert summary[0]["failed"] == 0


def test_run_stops_if_the_server_does_not_answer(tmp_path):
    with mock_server(lambda _: None) as base_url:
        config = {"name": "mock", "base_url": base_url, "model": "mock-model"}
        with pytest.raises(SystemExit):
            run_speed_test(config, DATA_DIR, tmp_path, ["short"], [1], rounds=1)
