"""Talk to any server with an OpenAI-compatible chat API (Ollama, vLLM, hosted APIs)."""

import json
import os
import subprocess
import time
import urllib.request
from dataclasses import dataclass
from statistics import median
from urllib.parse import urlsplit

from openai import OpenAI

from bench.hardware import read_hardware

ROUND_TRIPS = 20  # small requests used to measure the network


@dataclass
class Reply:
    text: str
    seconds: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    finish_reason: str | None = None
    error: str | None = None
    first_token_seconds: float | None = None  # only known when the reply is streamed
    cached_tokens: int | None = None  # prompt tokens the server had already read, if it says so


def make_client(config: dict) -> OpenAI:
    """Create a client from a run config (see configs/README.md)."""
    key_name = config.get("api_key_env")
    # Local servers such as Ollama ignore the key, but the library needs one.
    api_key = os.environ[key_name] if key_name else "not-needed"
    return OpenAI(
        base_url=config["base_url"],
        api_key=api_key,
        timeout=config.get("timeout_seconds", 600),
        max_retries=0,  # A failed request is recorded, not hidden by retries.
    )


def request_options(config: dict, messages: list[dict]) -> dict:
    """The settings to send with one request."""
    options = {
        "model": config["model"],
        "messages": messages,
        "temperature": config.get("temperature", 0),
        "max_tokens": config.get("max_tokens", 4096),
    }
    if config.get("json_mode"):
        options["response_format"] = {"type": "json_object"}
    if config.get("extra_body"):
        # Settings that only some servers know, such as turning off a model's thinking mode.
        options["extra_body"] = config["extra_body"]
    return options


def ask(client: OpenAI, config: dict, messages: list[dict]) -> Reply:
    """Send one request. Errors are returned in the Reply instead of stopping the run."""
    start = time.perf_counter()
    try:
        response = client.chat.completions.create(**request_options(config, messages))
    except Exception as error:  # Any failure is recorded, and the run goes on.
        return Reply(text="", seconds=time.perf_counter() - start, error=repr(error))
    seconds = time.perf_counter() - start

    usage = response.usage
    return Reply(
        text=response.choices[0].message.content or "",
        seconds=seconds,
        prompt_tokens=usage.prompt_tokens if usage else None,
        completion_tokens=usage.completion_tokens if usage else None,
        finish_reason=response.choices[0].finish_reason,
    )


def ask_stream(client: OpenAI, config: dict, messages: list[dict]) -> Reply:
    """Like `ask`, but read the reply piece by piece to see when the first piece arrives."""
    reply = Reply(text="", seconds=0)
    start = time.perf_counter()
    try:
        stream = client.chat.completions.create(
            **request_options(config, messages),
            stream=True,
            stream_options={"include_usage": True},  # the last piece then has the token counts
        )
        for piece in stream:
            if piece.choices:
                text = piece.choices[0].delta.content or ""
                if text and reply.first_token_seconds is None:
                    reply.first_token_seconds = time.perf_counter() - start
                reply.text += text
                reply.finish_reason = piece.choices[0].finish_reason or reply.finish_reason
            if piece.usage:
                reply.prompt_tokens = piece.usage.prompt_tokens
                reply.completion_tokens = piece.usage.completion_tokens
                details = piece.usage.prompt_tokens_details
                reply.cached_tokens = details.cached_tokens if details else None
    except Exception as error:  # Any failure is recorded, and the run goes on.
        reply.error = repr(error)
    reply.seconds = time.perf_counter() - start
    return reply


def server_info(config: dict) -> dict:
    """Describe the server, so a result can be traced to its model, engine and hardware.

    Call it before the run. It stops the run only if the config names a server to reach over SSH
    and that fails. Anything else that cannot be read is None.
    """
    info = {
        "model": None,  # the server's own entry for the model
        "ollama": None,  # the version, and the exact model file (its digest)
        "vllm": None,  # the version
        "hardware": server_hardware(config),
        "round_trip_ms": None,
    }
    try:
        client = make_client(config)
        for model in client.models.list():
            if model.id == config["model"]:
                info["model"] = model.model_dump()
        info["round_trip_ms"] = round_trip_ms(client)
    except Exception:  # The run itself will show if the server is really broken.
        return info

    if not config.get("api_key_env"):  # Hosted APIs do not say which engine they use.
        root = config["base_url"].removesuffix("/v1")
        info["ollama"] = ollama_info(root, config["model"])
        info["vllm"] = vllm_info(root)
    return info


def server_hardware(config: dict) -> dict | None:
    """The hardware that runs the model, or None if we cannot know it, as with a hosted API."""
    ssh_name = config.get("ssh_host_env")
    if ssh_name:
        ssh_host = os.environ.get(ssh_name)
        if not ssh_host:
            raise SystemExit(f"Set {ssh_name} in .env to the SSH login of the model server.")
        try:
            return read_hardware(ssh_host)
        except (OSError, subprocess.SubprocessError) as error:
            details = getattr(error, "stderr", None) or error
            raise SystemExit(f"Cannot read the server's hardware over SSH: {details}") from error

    if urlsplit(config["base_url"]).hostname not in ("127.0.0.1", "localhost"):
        return None
    try:
        return read_hardware()
    except (OSError, subprocess.SubprocessError):  # for example on Windows, which has no `sh`
        return None


def round_trip_ms(client: OpenAI) -> dict:
    """Time a very small request: the part of every wait that is the network, not the model."""
    times = []
    for _ in range(ROUND_TRIPS):
        start = time.perf_counter()
        client.models.list()
        times.append((time.perf_counter() - start) * 1000)
    return {"median": round(median(times), 1), "max": round(max(times), 1)}


def ollama_info(root: str, model: str) -> dict | None:
    try:
        version = get_json(f"{root}/api/version")["version"]
        models = get_json(f"{root}/api/tags")["models"]
    except (OSError, ValueError, KeyError):
        return None
    return {"version": version, "model": next((m for m in models if m["name"] == model), None)}


def vllm_info(root: str) -> dict | None:
    try:
        return {"version": get_json(f"{root}/version")["version"]}
    except (OSError, ValueError, KeyError):
        return None


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as response:
        return json.load(response)
