"""Local web server for the CAS Studio page.

Serves ``html/`` and answers ``POST /api/analyze`` (raw image bytes in the body) with the
photo's ``FaceDigest`` as JSON. It listens on 127.0.0.1 only, so photos never leave the machine.
"""

from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from face2sliders.face_digestion.landmarks import FaceLandmarker
from face2sliders.face_digestion.main import digest

HTML_DIR = Path(__file__).resolve().parents[3] / "html"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class StudioHandler(SimpleHTTPRequestHandler):
    landmarker: FaceLandmarker
    lock: threading.Lock

    def do_GET(self) -> None:
        if self.path == "/api/health":
            return self._json(200, {"ok": True})
        super().do_GET()

    def do_POST(self) -> None:
        if self.path != "/api/analyze":
            return self._json(404, {"error": "Not found"})
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_UPLOAD_BYTES:
            return self._json(413, {"error": "The photo must be under 20 MB."})
        data = self.rfile.read(length)
        # The landmarker is not thread-safe; requests take turns.
        with self.lock:
            result = digest(data, self.landmarker)
        self._json(200, result.to_dict())

    def _json(self, status: int, body: dict) -> None:
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def make_server(
    landmarker: FaceLandmarker, port: int, html_dir: Path = HTML_DIR
) -> ThreadingHTTPServer:
    handler = type(
        "BoundStudioHandler",
        (StudioHandler,),
        {"landmarker": landmarker, "lock": threading.Lock()},
    )
    return ThreadingHTTPServer(("127.0.0.1", port), partial(handler, directory=str(html_dir)))
