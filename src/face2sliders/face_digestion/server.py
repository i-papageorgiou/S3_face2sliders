"""Local web server for the CAS Studio page.

Serves ``html/`` and answers ``POST /api/analyze?age_gender=…&name=…`` (raw image bytes in the
body) with the photo's ``FaceDigest`` as JSON. For a usable photo it adds ``result``: the same
JSON result that ``face2sliders fit <photo> --age-gender …`` writes, or ``result_error`` when
there is no slider basis for that age and gender. It listens on 127.0.0.1 only, so photos never
leave the machine.
"""

from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from face2sliders.config import Config
from face2sliders.conversion_fit import AGE_GENDER, AGE_GENDERS
from face2sliders.face_digestion.landmarks import FaceLandmarker
from face2sliders.face_digestion.main import digest

HTML_DIR = Path(__file__).resolve().parents[3] / "html"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class StudioHandler(SimpleHTTPRequestHandler):
    landmarker: FaceLandmarker
    lock: threading.Lock
    config: Config
    bases: dict  # age_gender → SliderBasis, loaded on first use

    def do_GET(self) -> None:
        if self.path == "/api/health":
            return self._json(200, {"ok": True})
        super().do_GET()

    def do_POST(self) -> None:
        url = urlsplit(self.path)
        if url.path != "/api/analyze":
            return self._json(404, {"error": "Not found"})
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        age_gender = query.get("age_gender", AGE_GENDER)
        if age_gender not in AGE_GENDERS:
            return self._json(400, {"error": f"Unknown age and gender: {age_gender}"})
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_UPLOAD_BYTES:
            return self._json(413, {"error": "The photo must be under 20 MB."})
        data = self.rfile.read(length)
        # The landmarker is not thread-safe; requests take turns.
        with self.lock:
            face = digest(data, self.landmarker).to_dict()
        if face["ok"]:
            face.update(self._fit(face, query.get("name") or "photo", age_gender))
        self._json(200, face)

    def _fit(self, face: dict, photo: str, age_gender: str) -> dict:
        from face2sliders.conversion_fit.pipeline import basis_path, fit_face
        from face2sliders.slider_basis import load_basis

        if age_gender not in self.bases:
            path = basis_path(self.config, age_gender)
            if not path.is_file():
                label = age_gender.replace("_", " ")
                return {
                    "result": None,
                    "result_error": f"No slider data for {label} Sims yet. Build it with "
                    f"“uv run face2sliders convert --age-gender {age_gender}”.",
                }
            self.bases[age_gender] = load_basis(path)
        result, _ = fit_face(face, photo, self.bases[age_gender], self.config)
        return {"result": result, "result_error": None}

    def _json(self, status: int, body: dict) -> None:
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def make_server(
    landmarker: FaceLandmarker,
    port: int,
    html_dir: Path = HTML_DIR,
    config: Config | None = None,
) -> ThreadingHTTPServer:
    handler = type(
        "BoundStudioHandler",
        (StudioHandler,),
        {
            "landmarker": landmarker,
            "lock": threading.Lock(),
            "config": config or Config(),
            "bases": {},
        },
    )
    return ThreadingHTTPServer(("127.0.0.1", port), partial(handler, directory=str(html_dir)))
