"""A fake OpenAI-compatible server for tests. It answers instantly with a reply we choose.

This lets the whole pipeline (prompt, HTTP request, parsing, scoring) be tested in CI,
where there is no GPU and no API key.
"""

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Gets the chat messages of a request and returns the reply text, or None for an HTTP 500 error.
ReplyFunction = Callable[[list[dict]], str | None]

GET_REPLIES = {
    "/v1/models": {
        "object": "list",
        "data": [
            {"id": "mock-model", "object": "model", "created": 0, "owned_by": "mock"},
            {"id": "other-model", "object": "model", "created": 0, "owned_by": "mock"},
        ],
    },
    "/api/version": {"version": "1.2.3"},
    "/api/tags": {
        "models": [
            {"name": "mock-model", "digest": "abc123", "details": {"quantization_level": "Q4_K_M"}},
            {"name": "other-model", "digest": "def456", "details": {}},
        ]
    },
}


@contextmanager
def mock_server(make_reply: ReplyFunction, requests: list[dict] | None = None) -> Iterator[str]:
    """Start the server on a free port, yield its base URL, and stop it afterwards.

    If a `requests` list is given, every chat request is added to it, so a test can check it.
    """

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            """Describe the server and its model, the way Ollama does."""
            if self.path not in GET_REPLIES:
                self.send_error(404)
                return
            self.send_json(GET_REPLIES[self.path])

        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            request = json.loads(self.rfile.read(length))
            if requests is not None:
                requests.append(request)
            reply = make_reply(request["messages"])
            if reply is None:
                self.send_error(500, "mock server error")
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
