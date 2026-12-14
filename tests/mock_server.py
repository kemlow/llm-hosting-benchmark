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


@contextmanager
def mock_server(make_reply: ReplyFunction) -> Iterator[str]:
    """Start the server on a free port, yield its base URL, and stop it afterwards."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            request = json.loads(self.rfile.read(length))
            reply = make_reply(request["messages"])
            if reply is None:
                self.send_error(500, "mock server error")
                return
            body = json.dumps(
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
            ).encode()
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
