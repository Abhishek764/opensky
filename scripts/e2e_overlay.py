"""End-to-end check of the real app without an API key or touching your apps.

Starts a tiny OpenAI-compatible server that replies with scripted tool calls
(point, annotate, caption), points OpenSky at it, runs one task through the
real HTTP client, agent thread, Qt signals and overlay, then saves a
screenshot of the result.

    python scripts/e2e_overlay.py [output.png]
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ["OPENSKY_SHOW_IN_CAPTURE"] = "1"
os.environ["OPENSKY_HOME"] = tempfile.mkdtemp(prefix="opensky-e2e-")

SCRIPT = [
    {
        "content": "Here's where things are.",
        "tool_calls": [
            {"id": "t1", "type": "function", "function": {"name": "point", "arguments": json.dumps({"x": 640, "y": 330, "label": "Click here"})}},
            {"id": "t2", "type": "function", "function": {"name": "annotate", "arguments": json.dumps({"shape": "circle", "x": 300, "y": 400, "w": 160, "h": 160, "text": "Settings"})}},
            {"id": "t3", "type": "function", "function": {"name": "annotate", "arguments": json.dumps({"shape": "arrow", "x": 900, "y": 520, "x2": 1040, "y2": 420, "text": "Then here"})}},
            {"id": "t4", "type": "function", "function": {"name": "style_captions", "arguments": json.dumps({"background": "#2346c9"})}},
            {"id": "t5", "type": "function", "function": {"name": "say", "arguments": json.dumps({"text": "OpenSky end-to-end check: pointer, circle, arrow and caption"})}},
        ],
    },
    {"content": "Done: I marked the three spots on your screen.", "tool_calls": None},
]
requests_seen: list[dict] = []


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests_seen.append(body)
        step = SCRIPT[min(len(requests_seen) - 1, len(SCRIPT) - 1)]
        msg = {"role": "assistant", "content": step["content"]}
        if step["tool_calls"]:
            msg["tool_calls"] = step["tool_calls"]
        payload = {
            "id": f"e2e-{len(requests_seen)}",
            "object": "chat.completion",
            "created": 0,
            "model": "e2e",
            "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls" if step["tool_calls"] else "stop"}],
        }
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def main() -> int:
    out = sys.argv[1] if len(sys.argv) > 1 else "e2e_overlay.png"
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from opensky.config import Config
    from opensky.ui.app import OpenSkyApp

    cfg = Config(provider="openai", base_url=f"http://127.0.0.1:{server.server_port}/v1", model="e2e", api_key="e2e")
    cfg.grab_selection = False
    cfg.mouse_interrupt = False
    QApplication.instance() or QApplication(sys.argv)
    app = OpenSkyApp(cfg)
    result = {}

    def start():
        app.bar.summon(None)
        app._start("show me where settings are")

    def shoot():
        from opensky.screen import capture

        capture(1920, grid=False).image.save(out)
        result["answer"] = app.bar.answer.text()
        app.quit()

    app.bridge.finished.connect(lambda answer: QTimer.singleShot(800, shoot))
    QTimer.singleShot(500, start)
    QTimer.singleShot(20000, app.quit)  # safety net
    app.monitor.start()
    app.overlay.show()
    app.qt.exec()

    ok = len(requests_seen) == 2 and result.get("answer", "").startswith("Done")
    tools_sent = {t["function"]["name"] for t in requests_seen[0].get("tools", [])} if requests_seen else set()
    images = sum(1 for p in requests_seen[0]["messages"][1]["content"] if p.get("type") == "image_url") if requests_seen else 0
    print(f"model requests: {len(requests_seen)}  tools offered: {len(tools_sent)}  screenshot in first request: {images == 1}")
    print(f"answer: {result.get('answer')!r}")
    print(f"screenshot: {out}")
    print("PASS" if ok and images == 1 else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
