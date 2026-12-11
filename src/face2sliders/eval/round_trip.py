"""Fit game screenshots of known slider values and compare the results.

If the pipeline can't recover a Sim's own sliders, it won't recover a
person's face either. The shots already taken in the calibration-style
folders serve:

- single sliders: a calibration's half-strength checks (kind "half").
  The full-strength shots are left out, since the slider data was built
  from them. Reported as the share of the value recovered: 1 is all of
  it, 0 none, negative the wrong way.
- presets with many sliders: the shots of a fit or validation test (kind
  "fit"), whose values are in ``results/<id>.json``. Reported as the
  agreement (cosine) between the recovered values and the preset's: 1 is
  the same mix. Many mixes give nearly the same face, so this stays well
  below 1 even when the faces match.

With the camera terms, the head turn and camera distance found are
reported too, for every shot: about 0 for the calibration's own Sim and
camera.

Fits are made at full strength, so that values compare, and never with
the photo tilt: these are the game's own views. Usage::

    uv run face2sliders calibrate round-trip data/tests/test3
    uv run face2sliders calibrate round-trip \\
        data/tests/test4/young_adult_female
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from face2sliders.config import Config
from face2sliders.conversion_fit import NOISE_MM
from face2sliders.conversion_fit.mapping import STEPS
from face2sliders.eval.calibrate import LANDMARKS_DIR, load_manifest
from face2sliders.eval.validation import ROUND_2, fit_version
from face2sliders.slider_basis.landmark_basis import SliderBasis

# The settings compared: no camera terms ("old") and blind round 2's
# with them, at full strength.
OLD = {
    "data": "raw",
    "min_effect": NOISE_MM,
    "camera": False,
    "strength": 1.0,
    "l1": 1.0,
    "l2": 1.0,
    "tilt_deg": 0.0,
}
SETTINGS = {
    "old": OLD,
    **{name: o for name, o in ROUND_2.items() if o["camera"]},
}
CAMERA_SHOWN = ("up_deg", "right_deg", "closeness")


@dataclass
class Trip:
    """One screenshot fitted with one setting."""

    shot: str
    label: str  # the slider and value, or the preset's label
    kind: str  # "single", "preset" or "default"
    setting: str
    score: float | None  # share recovered ("single") or agreement ("preset")
    # the camera terms found, when the setting solves for them
    camera: dict | None


def _truth(test_dir: Path, shot: dict) -> dict[str, float] | None:
    """Slider → signed weight the shot was taken with; None for a shot
    not used here.
    """
    if shot["kind"] == "half":
        return {shot["slider"]: shot["masterController"] / STEPS}
    if shot["kind"] == "fit":
        result = json.loads(
            (test_dir / "results" / f"{shot['id']}.json").read_text(),
        )
        return _signed(result)
    return {} if shot["kind"] == "default" else None


def _signed(result: dict) -> dict[str, float]:
    return {
        s["name"]: float(np.sign(s["masterController"])) * s["weight"]
        for s in result["sliders"]
        if not s.get("fixed")
    }


def round_trip(
    test_dir: Path,
    bases: dict[str, SliderBasis],
    config: Config,
    settings: dict[str, dict] = SETTINGS,
) -> list[Trip]:
    """Every usable shot in ``test_dir``, fitted with each setting.
    ``bases`` as ``validation.load_bases`` gives them; settings needing
    a basis it lacks are skipped.
    """
    trips = []
    for shot in load_manifest(test_dir)["shots"]:
        saved = test_dir / LANDMARKS_DIR / f"{shot['id']}.face.json"
        truth = _truth(test_dir, shot)
        if truth is None or not saved.is_file():
            continue
        face = json.loads(saved.read_text())
        for name, options in settings.items():
            if options.get("data", "default") not in bases:
                continue
            # A game screenshot already has the game's view: never
            # tilted.
            result = fit_version(
                face,
                shot["id"],
                bases,
                config,
                {**options, "tilt_deg": 0.0},
            )
            found = _signed(result)
            if shot["kind"] == "half":
                (slider, value), kind = next(iter(truth.items())), "single"
                label = f"{slider} {shot['masterController']:+d}"
                score = found.get(slider, 0.0) / value
            elif shot["kind"] == "fit":
                kind, label = "preset", shot["label"]
                names = sorted(set(truth) | set(found))
                a = np.array([truth.get(n, 0.0) for n in names])
                b = np.array([found.get(n, 0.0) for n in names])
                norm = np.linalg.norm(a) * np.linalg.norm(b)
                score = float(a @ b / norm) if norm else 0.0
            else:
                kind, label, score = "default", "default face", None
            camera = result["fit"].get("camera")
            trips.append(Trip(shot["id"], label, kind, name, score, camera))
    return trips


def format_trips(trips: list[Trip]) -> str:
    """Format recovered slider values and camera estimates."""
    settings = list(dict.fromkeys(t.setting for t in trips))
    wide = max([12, *(len(s) + 2 for s in settings)])
    head = f"{'shot':5s}{'':28s}" + "".join(f"{s:>{wide}s}" for s in settings)
    lines = []
    for kind, title in (
        (
            "single",
            "Single sliders: share of the value recovered (1 = all of it)",
        ),
        (
            "preset",
            "Presets: agreement of the recovered values with the preset's (1 "
            "= same mix)",
        ),
    ):
        rows = [t for t in trips if t.kind == kind]
        if not rows:
            continue
        lines += [title, head]
        for shot, label in dict.fromkeys((t.shot, t.label) for t in rows):
            scores = {t.setting: t.score for t in rows if t.shot == shot}
            lines.append(
                f"{shot:5s}{label:28s}"
                + "".join(f"{scores[s]:{wide}.2f}" for s in settings),
            )
        means = [
            np.mean([t.score for t in rows if t.setting == s])
            for s in settings
        ]
        lines += [
            f"{'':5s}{'mean':28s}" + "".join(f"{m:{wide}.2f}" for m in means),
            "",
        ]
    seen = [t for t in trips if t.camera]
    if seen:
        lines.append(
            "Camera terms found, mean size over all shots (about 0 for the "
            "calibration's Sim "
            "and camera)"
        )
        lines.append(f"{'':33s}" + "".join(f"{s:>{wide}s}" for s in settings))
        for term in CAMERA_SHOWN:
            cells = []
            for s in settings:
                values = [abs(t.camera[term]) for t in seen if t.setting == s]
                cells.append(
                    f"{np.mean(values):{wide}.2f}"
                    if values
                    else f"{'-':>{wide}s}",
                )
            lines.append(f"{'':5s}{term:28s}" + "".join(cells))
    return "\n".join(lines).rstrip()
