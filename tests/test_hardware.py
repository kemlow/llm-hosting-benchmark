"""Tests for the record of the model server's hardware. They need no GPU and no real server."""

import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from bench.client import round_trip_ms, server_info
from bench.hardware import parse_hardware, read_hardware
from bench.run import run
from tests.mock_server import VLLM_GET_REPLIES, mock_server

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"

GPU_SERVER = """system: Linux 7.0.0
processor: Example CPU 16-Core
cpu_count: 32
memory_kib: 134217728
gpu: Example GPU 5090, 32607 MiB, 620.10
"""


@pytest.fixture
def fake_ssh(tmp_path, monkeypatch):
    """Replace the `ssh` program with a script, and return a function that sets what it does."""
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")

    def set_up(output: str = "", exit_code: int = 0) -> Path:
        (folder / "output").write_text(output, encoding="utf-8")
        lines = ["#!/bin/sh", f'echo "$@" > {folder}/arguments', f"cat {folder}/output"]
        script = "\n".join([*lines, f"exit {exit_code}"]) + "\n"
        (folder / "ssh").write_text(script, encoding="utf-8")
        (folder / "ssh").chmod(0o755)
        return folder / "arguments"

    return set_up


def test_hardware_of_a_gpu_server():
    assert parse_hardware(GPU_SERVER) == {
        "system": "Linux 7.0.0",
        "processor": "Example CPU 16-Core",
        "cpu_count": 32,
        "memory_gib": 128.0,
        "gpus": [{"name": "Example GPU 5090", "memory": "32607 MiB", "driver": "620.10"}],
    }


def test_every_gpu_is_listed():
    second = "gpu: Example GPU 4090, 24564 MiB, 620.10\n"
    names = [gpu["name"] for gpu in parse_hardware(GPU_SERVER + second)["gpus"]]
    assert names == ["Example GPU 5090", "Example GPU 4090"]


def test_no_gpu_gives_an_empty_list():
    assert parse_hardware("processor: Example CPU\n")["gpus"] == []


def test_a_gpu_error_stays_visible():
    hardware = parse_hardware("gpu: NVIDIA-SMI has failed\n")
    assert hardware["gpus"] == [{"name": "NVIDIA-SMI has failed"}]


def test_an_unknown_number_stays_empty():
    # For example when a command is missing on the computer, as `nproc` is on macOS.
    hardware = parse_hardware("processor: Example CPU\ncpu_count: \nmemory_kib: \n")
    assert hardware["processor"] == "Example CPU"
    assert hardware["cpu_count"] is None
    assert hardware["memory_gib"] is None


def test_other_text_from_the_server_is_ignored():
    assert parse_hardware("Welcome: have a nice day\n" + GPU_SERVER) == parse_hardware(GPU_SERVER)


def test_this_computer_can_be_read():
    hardware = read_hardware()
    assert hardware["system"]
    assert hardware["cpu_count"] > 0
    if hardware["system"].startswith("Linux"):
        assert hardware["processor"]
        assert hardware["memory_gib"] > 0


def test_a_local_server_needs_no_extra_settings():
    with mock_server(lambda _: "") as base_url:
        info = server_info({"base_url": base_url, "model": "mock-model"})
    assert info["hardware"] == read_hardware()


def test_the_hardware_of_a_hosted_api_is_unknown():
    # Port 1 refuses the connection at once, so nothing is sent.
    config = {"base_url": "http://127.0.0.2:1/v1", "model": "mock-model"}
    assert server_info(config)["hardware"] is None


def test_a_remote_server_is_read_over_ssh_and_its_login_is_not_saved(
    tmp_path, monkeypatch, fake_ssh
):
    arguments = fake_ssh(GPU_SERVER)
    monkeypatch.setenv("SERVER_SSH", "user@secret-host")
    with mock_server(lambda _: "") as base_url:
        config = {"name": "mock", "base_url": base_url, "model": "mock-model"}
        config["ssh_host_env"] = "SERVER_SSH"
        run_id = run(config, DATA_DIR, tmp_path, limit=1)
    meta = (tmp_path / "raw" / f"{run_id}.meta.json").read_text(encoding="utf-8")
    assert "user@secret-host" in arguments.read_text(encoding="utf-8")
    assert json.loads(meta)["server"]["hardware"] == parse_hardware(GPU_SERVER)
    assert "secret-host" not in meta


def test_run_stops_before_the_first_request_if_ssh_fails(tmp_path, monkeypatch, fake_ssh):
    fake_ssh(exit_code=255)
    monkeypatch.setenv("SERVER_SSH", "user@secret-host")
    requests = []
    with mock_server(lambda _: "", requests) as base_url:
        config = {"name": "mock", "base_url": base_url, "model": "mock-model"}
        config["ssh_host_env"] = "SERVER_SSH"
        with pytest.raises(SystemExit, match="SSH"):
            run(config, DATA_DIR, tmp_path)
    assert requests == []


@pytest.mark.parametrize("value", [None, ""])
def test_a_missing_ssh_login_is_explained(monkeypatch, value):
    monkeypatch.delenv("SERVER_SSH", raising=False)
    if value is not None:
        monkeypatch.setenv("SERVER_SSH", value)
    config = {"base_url": "http://127.0.0.1:1/v1", "model": "m", "ssh_host_env": "SERVER_SSH"}
    with pytest.raises(SystemExit, match="SERVER_SSH"):
        server_info(config)


def test_the_engine_version_of_vllm_is_recorded():
    with mock_server(lambda _: "", get_replies=VLLM_GET_REPLIES) as base_url:
        info = server_info({"base_url": base_url, "model": "mock-model"})
    assert info["vllm"] == {"version": "4.5.6"}
    assert info["ollama"] is None


def test_the_engine_version_of_ollama_is_recorded():
    with mock_server(lambda _: "") as base_url:
        info = server_info({"base_url": base_url, "model": "mock-model"})
    assert info["ollama"]["version"] == "1.2.3"
    assert info["vllm"] is None


def test_round_trip_is_the_time_of_a_small_request():
    waits = iter([0.1] + [0.01] * 100)  # one slow request must not change the median
    client = SimpleNamespace(models=SimpleNamespace(list=lambda: time.sleep(next(waits))))
    times = round_trip_ms(client)
    assert 10 <= times["median"] < 50
    assert times["max"] >= 100


def test_round_trip_is_recorded():
    with mock_server(lambda _: "") as base_url:
        info = server_info({"base_url": base_url, "model": "mock-model"})
    assert 0 < info["round_trip_ms"]["median"] <= info["round_trip_ms"]["max"]
