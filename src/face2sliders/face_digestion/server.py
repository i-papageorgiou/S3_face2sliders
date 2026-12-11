"""Serve CAS Studio and analyze photos over a loopback HTTP connection.

``GET /api/health`` reports server availability. Other GET requests
serve files from the configured HTML directory (``html/`` by default).

``POST /api/analyze?age_gender=…&name=…`` accepts up to 20 MiB of raw
image bytes and returns a ``FaceDigest`` with any validation problems
as JSON. For usable photos it adds the same ``result`` as
``face2sliders fit <photo> --age-gender …`` or a ``result_error`` if
the slider basis is missing. The fit uses slider effects measured by
``calibrate build`` when available, or the 3D head model otherwise.
The page displays ``holdout_mm`` to check for overfitting. This is the
error on the ``CHECK_HOLDOUT`` share of landmarks left out of a second
fit. The response uses the sliders from the primary fit. The server
listens on 127.0.0.1 and processes photos on the local machine.

``POST /api/preset`` expects ``name``, ``region``, ``blends`` and an
optional ``thumbnail`` as JSON. It returns a face preset package ready
to copy into ``Mods\\Packages``, built by the same exporter as
``face2sliders fit --package``. Each blend has a non-negative ``amount``
and an ``instance`` encoded as a decimal string to preserve its full
64-bit ID in JavaScript. The negative half of a slider has its own
FACE part. Supply an optional base64-encoded 256 px square PNG to
replace the rendered face in CAS, using the thumbnail sizes the
game reads.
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
from typing import ClassVar, Final
from urllib.parse import parse_qs, urlsplit

from face2sliders.config import Config
from face2sliders.conversion_fit import AGE_GENDER, AGE_GENDERS
from face2sliders.face_digestion.landmarks import FaceLandmarker
from face2sliders.face_digestion.main import digest

HTML_DIR: Final[Path] = Path(__file__).resolve().parents[3] / "html"
MAX_UPLOAD_BYTES: Final[int] = 20 * 1024 * 1024
MAX_PRESET_BYTES: Final[int] = 1024 * 1024  # blends and a 256 px PNG
MAX_BLENDS: Final[int] = 256
# The preset name also serves as the download name.
PRESET_NAME: Final = re.compile(r"[A-Za-z0-9_ -]{1,80}")
# Fraction of landmarks excluded from the holdout fit (goal 6 notes).
CHECK_HOLDOUT: Final[float] = 0.3


class StudioHandler(SimpleHTTPRequestHandler):
    """Handle requests using the shared landmarker and settings."""

    landmarker: ClassVar[FaceLandmarker]
    lock: ClassVar[LockType]
    config: ClassVar[Config]
    bases: ClassVar[dict]  # age_gender → SliderBasis, loaded on first use

    def do_GET(self) -> None:
        """Return the server's health status or serve a static file."""
        if self.path == "/api/health":
            self._json(200, {"ok": True})
            return
        super().do_GET()

    def do_POST(self) -> None:
        """Answer a photo analysis or a face preset request."""
        url = urlsplit(self.path)
        if url.path == "/api/preset":
            self._preset()
            return
        if url.path != "/api/analyze":
            self._json(404, {"error": "Not found"})
            return
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        age_gender = query.get("age_gender", AGE_GENDER)
        if age_gender not in AGE_GENDERS:
            self._json(400, {"error": f"Unknown age and gender: {age_gender}"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_UPLOAD_BYTES:
            self._json(413, {"error": "The photo must be under 20 MB."})
            return
        data = self.rfile.read(length)
        # The landmarker is not thread-safe; requests take turns.
        with self.lock:
            face = digest(data, self.landmarker).to_dict()
        if face["ok"]:
            face.update(
                self._fit(face, query.get("name") or "photo", age_gender),
            )
        self._json(200, face)

    def _fit(self, face: dict, photo: str, age_gender: str) -> dict:
        from face2sliders.conversion_fit.pipeline import (
            fit_basis_path,
            fit_face,
        )
        from face2sliders.slider_basis import load_basis

        if age_gender not in self.bases:
            # Prefer a basis measured in game when available.
            path = fit_basis_path(self.config, age_gender)
            if not path.is_file():
                label = age_gender.replace("_", " ")
                return {
                    "result": None,
                    "result_error": (
                        f"No slider data for {label} Sims yet. "
                        "Build it with “uv run face2sliders convert "
                        f"--age-gender {age_gender}”."
                    ),
                }
            self.bases[age_gender] = load_basis(path)
        basis = self.bases[age_gender]
        result, _ = fit_face(face, photo, basis, self.config)
        check, _ = fit_face(
            face,
            photo,
            basis,
            self.config,
            holdout=CHECK_HOLDOUT,
        )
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
            self._json(413, {"error": "The preset is too large."})
            return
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
                valid_amount = math.isfinite(amount) and amount >= 0
                if not valid_amount or not 0 <= instance < 2**64:
                    raise ValueError("bad blend")
                # Use the reset amount for unused parts.
                blends.append(
                    (
                        reset_amount(amount),
                        ResourceKey(FACE_TYPE, 0, instance),
                    ),
                )
            thumbnails = None
            if body.get("thumbnail") is not None:
                png = base64.b64decode(body["thumbnail"], validate=True)
                thumbnails = thumbnail_pngs(png)
        except (ValueError, KeyError, TypeError):  # covers bad base64
            self._json(400, {"error": "That preset can’t be saved."})
            return
        payload = preset_package_bytes(name, preset_type, blends, thumbnails)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header(
            "Content-Disposition",
            f'attachment; filename="{name}.package"',
        )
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
    """Serve CAS Studio on 127.0.0.1 with files from ``html_dir``.

    Port 0 lets the OS pick an available port. The server serializes
    access to the landmarker. The caller runs and closes the server
    and manages the landmarker lifetime.
    """

    class BoundStudioHandler(StudioHandler):
        pass

    BoundStudioHandler.landmarker = landmarker
    BoundStudioHandler.lock = threading.Lock()
    BoundStudioHandler.config = config or Config()
    BoundStudioHandler.bases = {}
    handler = partial(BoundStudioHandler, directory=str(html_dir))
    return ThreadingHTTPServer(("127.0.0.1", port), handler)
