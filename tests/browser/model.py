"""A stand-in for a model that another program on this computer serves, such as LM Studio. Redoubt
talks to it as it would to that one. It says what a test tells it to, in order."""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

NAME = "stand-in"
SILENCE = "I have nothing more to say."


class Model:
    def __init__(self) -> None:
        self.script: list[dict[str, Any]] = []
        self.asked: list[dict[str, Any]] = []  # each request, as it came
        self._go = threading.Event()
        self._go.set()

    def says(self, *texts: str) -> None:
        self.script += [{"role": "assistant", "content": text} for text in texts]

    def calls(self, tool: str, **arguments: Any) -> None:
        function = {"name": tool, "arguments": json.dumps(arguments)}
        call = {"id": "c1", "type": "function", "function": function}
        self.script.append({"role": "assistant", "content": None, "tool_calls": [call]})

    @contextmanager
    def thinking(self) -> Iterator[None]:
        """It gives no answer inside of this, so that the page can be seen while it waits."""
        self._go.clear()
        try:
            yield
        finally:
            self._go.set()

    def answer(self, body: dict[str, Any]) -> dict[str, Any]:
        self.asked.append(body)
        self._go.wait(30)
        said = self.script.pop(0) if self.script else {"role": "assistant", "content": SILENCE}
        reason = "tool_calls" if "tool_calls" in said else "stop"
        usage = {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15}
        choice = {"index": 0, "message": said, "finish_reason": reason}
        return {"id": "x", "model": NAME, "choices": [choice], "usage": usage}


@contextmanager
def serving(model: Model) -> Iterator[int]:
    """The port that it answers on."""

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: object) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            found = self.path == "/v1/models"
            self._send(200 if found else 404, {"data": [{"id": NAME}]} if found else {})

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/v1/chat/completions":
                self._send(200, model.answer(body))
            else:
                self._send(404, {})  # /api/show, which only Ollama has

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
