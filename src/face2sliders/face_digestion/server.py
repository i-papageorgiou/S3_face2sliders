"""Serve CAS Studio and analyze photos over a loopback HTTP connection.

``GET /api/health`` reports server availability. ``POST /api/analyze`` accepts up to 20 MiB
of raw image bytes and returns the photo's ``FaceDigest`` as JSON, including any validation
problems. Other GET requests serve files from the configured HTML directory.
"""

from __future__ import annotations

import json
import threading
from _thread import LockType
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar, Final

from face2sliders.face_digestion.landmarks import FaceLandmarker
from face2sliders.face_digestion.main import digest

HTML_DIR: Final[Path] = Path(__file__).resolve().parents[3] / "html"
MAX_UPLOAD_BYTES: Final[int] = 20 * 1024 * 1024


class StudioHandler(SimpleHTTPRequestHandler):
    """Handle requests using the landmarker and lock shared by one server."""

    landmarker: ClassVar[FaceLandmarker]
    lock: ClassVar[LockType]

    def do_GET(self) -> None:
        """Return the server's health status or serve a static file."""
        if self.path == "/api/health":
            self._json(200, {"ok": True})
            return
        super().do_GET()

    def do_POST(self) -> None:
        """Validate an upload and return the photo analysis result as JSON."""
        if self.path != "/api/analyze":
            self._json(404, {"error": "Not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_UPLOAD_BYTES:
            self._json(413, {"error": "The photo must be under 20 MB."})
            return
        data = self.rfile.read(length)
        # The landmarker is not thread-safe; requests take turns.
        with self.lock:
            result = digest(data, self.landmarker)
        self._json(200, result.to_dict())

    def _json(self, status: int, body: dict[str, object]) -> None:
        """Send a UTF-8 JSON object with the given HTTP status code."""
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def make_server(
    landmarker: FaceLandmarker, port: int, html_dir: Path = HTML_DIR
) -> ThreadingHTTPServer:
    """Bind CAS Studio to 127.0.0.1 and serve static files from ``html_dir``.

    Use port 0 to let the OS choose an available port. The server serializes access
    to the caller's landmarker. The caller runs and closes the server and manages
    the landmarker lifetime.
    """

    class BoundStudioHandler(StudioHandler):
        pass

    BoundStudioHandler.landmarker = landmarker
    BoundStudioHandler.lock = threading.Lock()
    handler = partial(BoundStudioHandler, directory=str(html_dir))
    return ThreadingHTTPServer(("127.0.0.1", port), handler)
