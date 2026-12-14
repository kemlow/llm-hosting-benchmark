"""Talk to any server with an OpenAI-compatible chat API (Ollama, vLLM, hosted APIs)."""

import os
import time
from dataclasses import dataclass

from openai import OpenAI


@dataclass
class Reply:
    text: str
    seconds: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    error: str | None = None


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


def ask(client: OpenAI, config: dict, messages: list[dict]) -> Reply:
    """Send one request. Errors are returned in the Reply instead of stopping the run."""
    options = {
        "model": config["model"],
        "messages": messages,
        "temperature": config.get("temperature", 0),
        "max_tokens": config.get("max_tokens", 4096),
    }
    if config.get("json_mode"):
        options["response_format"] = {"type": "json_object"}

    start = time.perf_counter()
    try:
        response = client.chat.completions.create(**options)
    except Exception as error:  # Any failure is recorded, and the run goes on.
        return Reply(text="", seconds=time.perf_counter() - start, error=repr(error))
    seconds = time.perf_counter() - start

    usage = response.usage
    return Reply(
        text=response.choices[0].message.content or "",
        seconds=seconds,
        prompt_tokens=usage.prompt_tokens if usage else None,
        completion_tokens=usage.completion_tokens if usage else None,
    )
