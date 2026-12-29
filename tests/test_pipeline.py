"""End-to-end tests: run the whole pipeline against the mock server."""

import json
import re
import subprocess
from pathlib import Path

import bench.run
from bench.client import server_info
from bench.data import load_dataset
from bench.run import run
from bench.score import score_raw_file
from tests.mock_server import mock_server

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"
CONVERSATIONS, GOLD = load_dataset(DATA_DIR)
TEXTS = {m["id"]: m["text"] for c in CONVERSATIONS for m in c["messages"]}


def perfect_reply(messages: list[dict]) -> str:
    """Read the conversation ID from the prompt and reply with the gold answer."""
    conv_id = re.search(r"\[(s\d+)-m\d+\]", messages[-1]["content"]).group(1)
    gold = GOLD[conv_id]
    claims = {
        claim_id: {
            "verdict": expected["verdict"],
            "quotes": [{"message_id": i, "text": TEXTS[i]} for i in expected["required"]],
        }
        for claim_id, expected in gold["evidence"].items()
    }
    answer = json.dumps({"tones": gold["tones"], "claims": claims}, ensure_ascii=False)
    # Wrap it the way many models do, to test the parser too.
    return f"<think>Let me check each claim.</think>\n```json\n{answer}\n```"


def run_with_mock(make_reply, tmp_path: Path, limit: int | None = None) -> tuple[str, dict]:
    with mock_server(make_reply) as base_url:
        config = {"name": "mock", "base_url": base_url, "model": "mock-model"}
        run_id = run(config, DATA_DIR, tmp_path, limit)
    return run_id, score_raw_file(tmp_path / "raw" / f"{run_id}.jsonl", DATA_DIR)


def test_perfect_replies_get_full_marks(tmp_path):
    _, summary = run_with_mock(perfect_reply, tmp_path)
    assert summary["conversations"] == len(CONVERSATIONS)
    assert summary["requests_failed"] == 0
    assert summary["replies_parsed"] == 1
    assert summary["quote_fidelity"] == 1
    assert summary["evidence_recall"] == 1
    assert summary["invented_support"] == 0
    assert summary["tone_accuracy"] == 1


def test_run_saves_raw_replies_and_a_record_of_the_setup(tmp_path):
    run_id, _ = run_with_mock(perfect_reply, tmp_path, limit=2)
    raw = (tmp_path / "raw" / f"{run_id}.jsonl").read_text(encoding="utf-8").splitlines()
    meta = json.loads((tmp_path / "raw" / f"{run_id}.meta.json").read_text(encoding="utf-8"))
    assert len(raw) == 2
    assert meta["config"]["model"] == "mock-model"
    assert meta["data"]["conversations_used"] == 2
    assert len(meta["data"]["conversations_sha256"]) == 64
    assert "commit" in meta["git"]


def test_saved_scores_match_the_saved_replies():
    """If a scoring rule changes, the scores in results/ must be made again."""
    results = DATA_DIR.parent.parent / "results"
    score_files = sorted((results / "scores").glob("*.json"))
    assert score_files
    for path in score_files:
        saved = json.loads(path.read_text(encoding="utf-8"))
        assert score_raw_file(results / "raw" / f"{path.stem}.jsonl", DATA_DIR) == saved, path.name


def test_unreadable_replies_are_scored_as_wrong(tmp_path):
    _, summary = run_with_mock(lambda messages: "I cannot answer that.", tmp_path)
    assert summary["replies_parsed"] == 0
    assert summary["tone_accuracy"] == 0
    assert summary["evidence_recall"] == 0


def test_server_errors_are_recorded_and_the_run_goes_on(tmp_path):
    _, summary = run_with_mock(lambda messages: None, tmp_path)
    assert summary["conversations"] == len(CONVERSATIONS)
    assert summary["requests_failed"] == len(CONVERSATIONS)
    assert summary["tone_accuracy"] == 0


def test_extra_body_is_sent_to_the_server(tmp_path):
    requests = []
    with mock_server(perfect_reply, requests) as base_url:
        config = {"name": "mock", "base_url": base_url, "model": "mock-model"}
        config["extra_body"] = {"reasoning_effort": "none"}
        run(config, DATA_DIR, tmp_path, limit=1)
    assert requests[0]["reasoning_effort"] == "none"


def test_run_records_the_model_version_on_the_server(tmp_path):
    run_id, _ = run_with_mock(perfect_reply, tmp_path, limit=1)
    meta = json.loads((tmp_path / "raw" / f"{run_id}.meta.json").read_text(encoding="utf-8"))
    assert meta["server"]["model"]["id"] == "mock-model"
    assert meta["server"]["ollama"]["version"] == "1.2.3"
    assert meta["server"]["ollama"]["model"]["digest"] == "abc123"


def test_server_info_is_empty_when_the_server_cannot_be_reached():
    config = {"base_url": "http://127.0.0.1:1/v1", "model": "mock-model"}
    info = server_info(config)
    assert info.pop("hardware")  # this computer, which can still be read
    assert info == {"model": None, "ollama": None, "vllm": None, "round_trip_ms": None}


def test_run_records_why_a_reply_stopped(tmp_path):
    run_id, _ = run_with_mock(perfect_reply, tmp_path, limit=1)
    raw = (tmp_path / "raw" / f"{run_id}.jsonl").read_text(encoding="utf-8")
    assert json.loads(raw)["finish_reason"] == "stop"


def test_machine_info_names_the_processor():
    assert bench.run.machine_info()["processor"]


def test_machine_info_has_the_version_of_the_client_library():
    assert re.match(r"\d+\.\d+", bench.run.machine_info()["openai"])


def test_only_changes_outside_results_count_as_uncommitted(tmp_path, monkeypatch):
    """Two runs one after the other must both count as clean."""
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    (tmp_path / "bench").mkdir()
    monkeypatch.chdir(tmp_path / "bench")  # it must also work from a folder inside the repo
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "earlier.csv").touch()
    assert bench.run.git_state()["uncommitted_changes"] is False
    (tmp_path / "bench" / "new.py").touch()
    assert bench.run.git_state()["uncommitted_changes"] is True


def test_docker_config_matches_the_compose_file():
    """The settings in the config are what the results show, so they must be the real ones."""
    root = DATA_DIR.parent.parent
    compose = (root / "deploy" / "ollama" / "compose.yaml").read_text(encoding="utf-8")
    server = compose.split("  ollama:\n")[1].split("  download-model:\n")[0]
    config = root / "configs" / "laptop-docker-ollama-ministral-3-3b.json"
    settings = json.loads(config.read_text(encoding="utf-8"))["server_settings"]
    assert settings == dict(re.findall(r'^      ([A-Z_]+): "(.*?)"', server, re.MULTILINE))


def test_git_state_is_read_before_any_result_is_written(tmp_path, monkeypatch):
    """The run's own result files must not count as uncommitted changes."""

    def fake_git_state() -> dict:
        return {"commit": "abc", "uncommitted_changes": (tmp_path / "raw").exists()}

    monkeypatch.setattr(bench.run, "git_state", fake_git_state)
    run_id, _ = run_with_mock(perfect_reply, tmp_path, limit=1)
    meta = json.loads((tmp_path / "raw" / f"{run_id}.meta.json").read_text(encoding="utf-8"))
    assert meta["git"]["uncommitted_changes"] is False
