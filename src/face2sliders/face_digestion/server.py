"""Serve CAS Studio and analyze photos over a loopback HTTP connection.

<<<<<<< HEAD
Serves ``html/`` and answers ``POST /api/analyze?age_gender=…&name=…`` (raw image bytes in the
body) with the photo's ``FaceDigest`` as JSON. For a usable photo it adds ``result``: the same
JSON result that ``face2sliders fit <photo> --age-gender …`` writes, or ``result_error`` when
there is no slider basis for that age and gender. Like the command, it fits with the slider
effects measured in game (``calibrate build``) when they exist, else the 3D head model's. With
a result comes ``holdout_mm``, the overfitting check the page shows: the error on the
``CHECK_HOLDOUT`` share of landmarks hidden from a second fit, whose sliders are not used. It
listens on 127.0.0.1 only, so photos never leave the machine.

``POST /api/preset`` (JSON body ``{"name", "region", "blends": [{"amount", "instance"}],
"thumbnail"}``) answers with a ready face preset ``.package`` for the user to copy into
``Mods\\Packages``, built by ``export.package`` like ``face2sliders fit --package``. ``instance``
is a decimal string, since JavaScript numbers can't hold 64-bit IDs. ``amount`` is 0 or more: a
slider's negative side is its own FACE part. ``thumbnail`` is optional:
a base64 256 px square PNG, which the package carries at every size the game reads, so CAS shows
it in place of a rendered face.
=======
``GET /api/health`` reports server availability. ``POST /api/analyze`` accepts up to 20 MiB
of raw image bytes and returns the photo's ``FaceDigest`` as JSON, including any validation
problems. Other GET requests serve files from the configured HTML directory.
>>>>>>> main
"""

from __future__ import annotations

import base64
import json
import math
import re
import threading
from _thread import LockType
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
<<<<<<< HEAD
from urllib.parse import parse_qs, urlsplit
=======
from typing import ClassVar, Final
>>>>>>> main

from face2sliders.config import Config
from face2sliders.conversion_fit import AGE_GENDER, AGE_GENDERS
from face2sliders.face_digestion.landmarks import FaceLandmarker
from face2sliders.face_digestion.main import digest

<<<<<<< HEAD
HTML_DIR = Path(__file__).resolve().parents[3] / "html"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_PRESET_BYTES = 1024 * 1024  # the blends plus a 256 px thumbnail PNG
MAX_BLENDS = 256
PRESET_NAME = re.compile(r"[A-Za-z0-9_ -]{1,80}")  # also the download's file name
CHECK_HOLDOUT = 0.3  # share of landmarks hidden for ``holdout_mm`` (as in notes/goal6_fit.md)


class StudioHandler(SimpleHTTPRequestHandler):
    landmarker: FaceLandmarker
    lock: threading.Lock
    config: Config
    bases: dict  # age_gender → SliderBasis, loaded on first use
=======
HTML_DIR: Final[Path] = Path(__file__).resolve().parents[3] / "html"
MAX_UPLOAD_BYTES: Final[int] = 20 * 1024 * 1024


class StudioHandler(SimpleHTTPRequestHandler):
    """Handle requests using the landmarker and lock shared by one server."""

    landmarker: ClassVar[FaceLandmarker]
    lock: ClassVar[LockType]
>>>>>>> main

    def do_GET(self) -> None:
        """Return the server's health status or serve a static file."""
        if self.path == "/api/health":
            self._json(200, {"ok": True})
            return
        super().do_GET()

    def do_POST(self) -> None:
<<<<<<< HEAD
        url = urlsplit(self.path)
        if url.path == "/api/preset":
            return self._preset()
        if url.path != "/api/analyze":
            return self._json(404, {"error": "Not found"})
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        age_gender = query.get("age_gender", AGE_GENDER)
        if age_gender not in AGE_GENDERS:
            return self._json(400, {"error": f"Unknown age and gender: {age_gender}"})
=======
        """Validate an upload and return the photo analysis result as JSON."""
        if self.path != "/api/analyze":
            self._json(404, {"error": "Not found"})
            return
>>>>>>> main
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_UPLOAD_BYTES:
            self._json(413, {"error": "The photo must be under 20 MB."})
            return
        data = self.rfile.read(length)
        # The landmarker is not thread-safe; requests take turns.
        with self.lock:
            face = digest(data, self.landmarker).to_dict()
        if face["ok"]:
            face.update(self._fit(face, query.get("name") or "photo", age_gender))
        self._json(200, face)

    def _fit(self, face: dict, photo: str, age_gender: str) -> dict:
        from face2sliders.conversion_fit.pipeline import fit_basis_path, fit_face
        from face2sliders.slider_basis import load_basis

        if age_gender not in self.bases:
            path = fit_basis_path(self.config, age_gender)  # measured in game, if built
            if not path.is_file():
                label = age_gender.replace("_", " ")
                return {
                    "result": None,
                    "result_error": f"No slider data for {label} Sims yet. Build it with "
                    f"“uv run face2sliders convert --age-gender {age_gender}”.",
                }
            self.bases[age_gender] = load_basis(path)
        basis = self.bases[age_gender]
        result, _ = fit_face(face, photo, basis, self.config)
        check, _ = fit_face(face, photo, basis, self.config, holdout=CHECK_HOLDOUT)
        return {
            "result": result,
            "holdout_mm": check["fit"]["rms_holdout_mm"],
            "result_error": None,
        }

    def _preset(self) -> None:
        from face2sliders.export.fpe_xml import reset_amount
        from face2sliders.export.package import (
            FACE_TYPE,
            REGION_TYPES,
            preset_package_bytes,
            thumbnail_pngs,
        )
        from face2sliders.slider_basis.dbpf import ResourceKey

        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_PRESET_BYTES:
            return self._json(413, {"error": "The preset is too large."})
        try:
            body = json.loads(self.rfile.read(length))
            name, region, raw = body["name"], body["region"], body["blends"]
            if not isinstance(name, str) or not PRESET_NAME.fullmatch(name):
                raise ValueError("bad name")
            preset_type = REGION_TYPES[region]
            if not isinstance(raw, list) or not 0 < len(raw) <= MAX_BLENDS:
                raise ValueError("bad blends")
            blends = []
            for b in raw:
                amount, instance = float(b["amount"]), int(str(b["instance"]))
                if not math.isfinite(amount) or amount < 0 or not 0 <= instance < 2**64:
                    raise ValueError("bad blend")
                # The page lists unused parts at 0, which the game would skip.
                blends.append((reset_amount(amount), ResourceKey(FACE_TYPE, 0, instance)))
            thumbnails = None
            if body.get("thumbnail") is not None:
                png = base64.b64decode(body["thumbnail"], validate=True)
                thumbnails = thumbnail_pngs(png)
        except (ValueError, KeyError, TypeError):  # bad base64 is a ValueError too
            return self._json(400, {"error": "That preset can’t be saved."})
        payload = preset_package_bytes(name, preset_type, blends, thumbnails)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{name}.package"')
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, status: int, body: dict[str, object]) -> None:
        """Send a UTF-8 JSON object with the given HTTP status code."""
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
<<<<<<< HEAD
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
=======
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
>>>>>>> main
