"""A fake OpenAI-compatible server for tests. It answers instantly with a reply we choose.

This lets the whole pipeline (prompt, HTTP request, parsing, scoring) be tested in CI,
where there is no GPU and no API key.
"""

import json
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Gets the chat messages of a request and returns the reply text, or None for an HTTP 500 error.
ReplyFunction = Callable[[list[dict]], str | None]

WORD_PAUSE = 0.01  # seconds between two words of a streamed reply

MODELS = {
    "object": "list",
    "data": [
        {"id": "mock-model", "object": "model", "created": 0, "owned_by": "mock"},
        {"id": "other-model", "object": "model", "created": 0, "owned_by": "mock"},
    ],
}

# How each kind of server describes itself.
OLLAMA_GET_REPLIES = {
    "/v1/models": MODELS,
    "/api/version": {"version": "1.2.3"},
    "/api/tags": {
        "models": [
            {"name": "mock-model", "digest": "abc123", "details": {"quantization_level": "Q4_K_M"}},
            {"name": "other-model", "digest": "def456", "details": {}},
        ]
    },
}
VLLM_GET_REPLIES = {"/v1/models": MODELS, "/version": {"version": "4.5.6"}}


@contextmanager
def mock_server(
    make_reply: ReplyFunction,
    requests: list[dict] | None = None,
    get_replies: dict[str, dict] = OLLAMA_GET_REPLIES,
) -> Iterator[str]:
    """Start the server on a free port, yield its base URL, and stop it afterwards.

    If a `requests` list is given, every chat request is added to it, so a test can check it.
    """

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            """Describe the server and its model."""
            if self.path not in get_replies:
                self.send_error(404)
                return
            self.send_json(get_replies[self.path])

        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            request = json.loads(self.rfile.read(length))
            if requests is not None:
                requests.append(request)
            reply = make_reply(request["messages"])
            if reply is None:
                self.send_error(500, "mock server error")
                return
            if request.get("stream"):
                self.send_stream(reply, request["model"])
                return
            self.send_json(
                {
                    "id": "mock-1",
                    "object": "chat.completion",
                    "created": 0,
                    "model": request["model"],
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": reply},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
                }
            )

        def send_stream(self, reply: str, model: str) -> None:
            """Send the reply word by word, with a short pause, then the token counts."""
            words = reply.split()
            base = {"id": "mock-1", "object": "chat.completion.chunk", "created": 0, "model": model}
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for i, word in enumerate(words):
                last = i == len(words) - 1
                choice = {
                    "index": 0,
                    "delta": {"content": word + " "},
                    "finish_reason": "stop" if last else None,
                }
                self.send_event({**base, "choices": [choice]})
                time.sleep(WORD_PAUSE)
            usage = {
                "prompt_tokens": 100,
                "completion_tokens": len(words),
                "total_tokens": 100 + len(words),
                "prompt_tokens_details": {"cached_tokens": 3},
            }
            self.send_event({**base, "choices": [], "usage": usage})
            self.wfile.write(b"data: [DONE]\n\n")

        def send_event(self, content: dict) -> None:
            self.wfile.write(f"data: {json.dumps(content)}\n\n".encode())

        def send_json(self, content: dict) -> None:
            body = json.dumps(content).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args) -> None:
            pass  # keep test output quiet

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
