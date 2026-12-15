"""Measure how each slider moves landmarks in game for test 3.

Test 2 found that the mesh model's slider effects match the game for the
face outline but not for the eyes, nose and brows, as the landmark
detector sees them. This module replaces the model with measurements, in
three steps:

1. ``presets``: one preset per slider half at full strength, plus a
   default preset (every face part at 0) and a few half-strength checks
   of how straight-line the sliders are. Each preset carries a numbered
   thumbnail, and ``manifest.json`` lists them.
2. ``crop``: the operator's CAS screenshots, one per preset, named by the
   preset's number (``001.png`` or ``001_EyeDistance_+256.png``), are
   cut to the head and their face landmarks saved. The box is placed
   around the face in the default shot and kept for every shot, so any
   screen size works, full screen included.
3. ``build``: the landmarks become a slider basis in the model's frame
   and scale (a game basis): base = the default shot, each half's effect
   = (its shot − the default shot) / weight. Depth is 0, since a
   screenshot has none. The comparison against the mesh model is printed
   and saved as CSV. ``build`` writes that basis as measured and, beside
   it, a cleaned one (``nudged_points``, ``clean_basis``).

Female and male Sims are calibrated separately, each in its own folder
with its own presets, screenshots and game basis. Their heads and
sliders differ too much to share one: in the mesh model the young adult
default faces differ by 2.3% of the eye-corner distance, about half of
the 109 shared slider halves move the face in a noticeably different
direction (15 of them, mostly eye shape, in a mostly different one), and
the male head has no eyelash slider. Preset names carry the age and
gender (``f2s_cal_YF_001_…``, ``f2s_cal_YM_001_…``) so both sets have
distinct IDs, and each thumbnail says which Sim it is for. Once both are
built, ``build`` reports how the measured female and male effects
differ.

Usage::

    # young adult female and male
    uv run face2sliders calibrate presets -o data/tests/test3
    # Copy data/tests/test3/young_adult_female/presets/*.package into
    # Mods\\Packages and open CAS with a young adult female Sim.
    # Apply each preset in any order. With the mouse still on the
    # preset, press right Option so the helper reads its marker.
    uv run face2sliders calibrate shoot \\
        data/tests/test3/young_adult_female
    uv run face2sliders calibrate crop \\
        data/tests/test3/young_adult_female
    # the same for young_adult_male, with its own presets in Mods and a
    # male Sim
    uv run face2sliders calibrate build data/tests/test3
"""

from __future__ import annotations

import io
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from face2sliders.conversion_fit import CALIBRATED  # noqa: F401  (re-exported)
from face2sliders.conversion_fit.align import photo_points
from face2sliders.conversion_fit.mapping import (
    FIXED_SLIDERS,
    STEPS,
    fixed_weights,
    from_mastercontroller,
)
from face2sliders.eval.compare import shape_error, similarity_2d
from face2sliders.export.fpe_xml import face_parts, preset_blends
from face2sliders.export.package import (
    HEAD,
    THUMB_SIZE,
    preset_package_bytes,
    thumbnail_pngs,
)
from face2sliders.slider_basis.brow_styles import BrowStyles
from face2sliders.slider_basis.landmark_basis import N_CANONICAL, SliderBasis
from face2sliders.slider_basis.regions import REGIONS

MANIFEST = "manifest.json"
PRESETS_DIR = "presets"
CROPPED_DIR = "cropped"
LANDMARKS_DIR = "landmarks"
REPORT = "report.csv"

FULL = STEPS  # MasterController value of the full-strength presets
# Most-used sliders in the test 2 fits, also shot at half strength to
# check the effect is proportional to the value.
LINEARITY = (
    "EyeDistance",
    "JawHeight",
    "NoseWidth",
    "EyeScale",
    "FaceHeight",
    "MouthHeight",
)
# Space around the face in the crop, as a share of the face's width or
# height: test 2's framing (its fixed box on the default young adult
# female). The face is found in the default shot.
FRAMING = {"left": 0.37, "right": 0.37, "top": 0.53, "bottom": 0.21}
CROP_FILE = "crop_box.json"

PANEL_COLORS = {
    "default": "#5f6368",
    "full": "#1a73e8",
    "half": "#e37400",
    "fit": "#188038",
}

# Short tag per age and gender, in preset names: the name sets the
# preset's ID, so the female and male sets must not share names.
AGE_GENDER_TAGS = {
    "young_adult_female": "YF",
    "young_adult_male": "YM",
    "adult_female": "AF",
    "adult_male": "AM",
}
# Thumbnail markers: square black-and-white codes (OpenCV ArUco) that
# the screenshot helper reads to tell which preset is applied. Each age
# and gender has its own block of numbers, so a preset of the wrong Sim
# is caught: number = block × MARKER_BLOCK + shot number.
# DICT_4X4_1000's first 250 markers are DICT_4X4_250's, which the
# calibration and test 4–5 presets were made with, so those still read
# the same.
MARKER_DICT = cv2.aruco.DICT_4X4_1000
MARKER_BLOCK = 125
MARKER_BLOCKS = {"young_adult_female": 0, "young_adult_male": 1}
# Validation presets (several versions of many faces) use the numbers
# above the calibration blocks: 375 per age and gender, female 250–624,
# male 625–999.
VALIDATION_START = 2 * MARKER_BLOCK
VALIDATION_BLOCK = 375
# The last numbers of each block are kept for the presets of a fit test
# (test 4), so they can sit in the game next to the calibration presets.
# The fit test reuses the calibration's default.
FIT_MARKERS = 8
# A fit test's default shot this far (% of the eye-corner distance, 2D,
# after lining up) from its calibration's counts as a moved camera. Test
# 3 shots with the same camera: 0.13% for a slider invisible from the
# front, 0.90% for FaceHeight at +256; test 2's camera was 1.9% off.
CAMERA_MOVED = 0.5

# Test 4 fits the same photo several ways and puts each version in the
# game next to the default face. Each label maps to a basis ("mesh" or
# "game") and options for ``pipeline.fit_face``. Each fit uses the
# default strength for its age and gender (``conversion_fit.STRENGTH``).
# The default is 0.5 for young adult female and male Sims.
FIT_TEST = {
    "mesh": ("mesh", {}),  # 3D model, depth 0.3, region balance
    "game": ("game", {}),  # measured in game, noise cut (the default)
    # measured in game, no noise cut
    "game_all": ("game", {"min_effect": 0.0}),
}

# a landmark this close to the crop's edge (share of its size) may be
# cut off
EDGE = 0.01
# A capture taken before the game finished drawing has a pure black band
# out to the right edge (test 3: 26 of 116 shots, the band starting
# anywhere from x = 335 to 1793 of 1920).
MIN_UNDRAWN = 4  # columns; a thinner band is not counted


@dataclass
class Shot:
    """One calibration preset and the screenshot that goes with it."""

    id: str  # "000", "001", …: the screenshot's file name starts with this
    name: str  # the preset's name in game; also sets its ID
    kind: str  # "default", "full" or "half"
    half: int | None  # row in the basis, None for the default
    slider: str | None
    direction: int
    # This field name is also the key stored in existing manifests.
    masterController: int  # noqa: N815

    @property
    def weight(self) -> float:
        """Return the absolute MasterController slider weight."""
        return abs(self.masterController) / STEPS


def tag(age_gender: str) -> str:
    """Return the short preset tag for the age and gender."""
    return AGE_GENDER_TAGS.get(age_gender, age_gender)


def plan(
    basis: SliderBasis,
    value: int = FULL,
    linearity=LINEARITY,
) -> list[Shot]:
    """The default shot, one full-strength shot per slider half, then
    the half-strength checks.

    Fixed sliders (eyelashes) are left out: the fit never sets them, and
    every preset already holds them at their fixed value. Names start
    ``f2s_cal_<age and gender tag>_<number>``.
    """
    prefix = f"f2s_cal_{tag(basis.age_gender)}"
    shots = [Shot("000", f"{prefix}_000_default", "default", None, None, 0, 0)]

    def add(kind: str, half: int, mc: int) -> None:
        sid = f"{len(shots):03d}"
        sign = "pos" if mc > 0 else "neg"
        name = f"{prefix}_{sid}_{basis.sliders[half]}_{sign}"
        shots.append(
            Shot(
                sid,
                name,
                kind,
                half,
                basis.sliders[half],
                basis.directions[half],
                mc,
            )
        )

    for i, slider in enumerate(basis.sliders):
        if slider not in FIXED_SLIDERS:
            add("full", i, basis.directions[i] * value)
    for slider in linearity:
        halves = [i for i, s in enumerate(basis.sliders) if s == slider]
        if halves:
            # the + half when there is one
            i = max(halves, key=lambda i: basis.directions[i])
            add("half", i, basis.directions[i] * (value // 2))
    if len(shots) > MARKER_BLOCK - FIT_MARKERS:
        raise ValueError(
            f"{len(shots)} shots; the thumbnail markers allow "
            f"{MARKER_BLOCK - FIT_MARKERS}",
        )
    return shots


def preset_result(basis: SliderBasis, shot: Shot) -> dict:
    """A minimal ``result_dict``-shaped dict: the shot's half plus the
    fixed sliders.
    """
    weights = fixed_weights(basis)
    if shot.half is not None:
        weights[shot.half] = shot.weight
    sliders = []
    for i in np.flatnonzero(weights):
        key = basis.keys[i]
        sliders.append(
            {
                "name": basis.sliders[i],
                "weight": float(weights[i]),
                "face_key": {
                    "type": f"0x{key.type:08X}",
                    "group": f"0x{key.group:08X}",
                    "instance": f"0x{key.instance:016X}",
                },
            }
        )
    return {"sliders": sliders}


def marker_id(age_gender: str, shot_id: str) -> int:
    """The marker number on a shot's thumbnail: the shot number plus its
    age and gender's block.
    """
    if age_gender not in MARKER_BLOCKS:
        raise ValueError(f"No marker block for {age_gender}")
    return MARKER_BLOCKS[age_gender] * MARKER_BLOCK + int(shot_id)


def fit_marker(age_gender: str, k: int) -> int:
    """The marker number of a fit test's ``k``-th preset (0-based), from
    the top of the block.
    """
    if not 0 <= k < FIT_MARKERS:
        raise ValueError(f"A fit test holds at most {FIT_MARKERS} presets")
    return marker_id(age_gender, "000") + MARKER_BLOCK - FIT_MARKERS + k


def validation_marker(age_gender: str, k: int) -> int:
    """The marker number of a validation test's ``k``-th preset
    (0-based).
    """
    if age_gender not in MARKER_BLOCKS:
        raise ValueError(f"No marker block for {age_gender}")
    if not 0 <= k < VALIDATION_BLOCK:
        raise ValueError(
            f"A validation test holds at most {VALIDATION_BLOCK} presets",
        )
    return VALIDATION_START + MARKER_BLOCKS[age_gender] * VALIDATION_BLOCK + k


def marker_shot(marker: int) -> tuple[str, str] | None:
    """(age and gender, shot id) for a marker number, or None for a
    number no block uses. A validation preset's "shot id" is
    ``v<k>``, its place in the validation block.
    """
    for age_gender, block in MARKER_BLOCKS.items():
        if block * MARKER_BLOCK <= marker < (block + 1) * MARKER_BLOCK:
            return age_gender, f"{marker - block * MARKER_BLOCK:03d}"
        start = VALIDATION_START + block * VALIDATION_BLOCK
        if start <= marker < start + VALIDATION_BLOCK:
            return age_gender, f"v{marker - start}"
    return None


def marker_image(marker: int, side: int) -> Image.Image:
    """The black-and-white marker, ``side`` px square, without its white
    margin.
    """
    dictionary = cv2.aruco.getPredefinedDictionary(MARKER_DICT)
    return Image.fromarray(
        cv2.aruco.generateImageMarker(dictionary, marker, side, borderBits=1),
    )


def label_png(shot: Shot, age_gender: str) -> bytes:
    """A 256 px thumbnail: a marker the screenshot helper reads, on a
    white square, then the shot's number and, small, its age and
    gender, slider and value for the operator.
    """
    detail = f"{tag(age_gender)} {shot.slider or 'default'} " + (
        f"{shot.masterController:+d}" if shot.half is not None else "all 0"
    )
    return _label(
        marker_id(age_gender, shot.id),
        shot.id,
        detail,
        PANEL_COLORS[shot.kind],
    )


def _label(marker: int, number: str, detail: str, color: str) -> bytes:
    size = THUMB_SIZE
    im = Image.new("RGBA", (size, size), color)
    draw = ImageDraw.Draw(im)
    # outer gap; white margin round the marker (≥ 1 cell); marker
    pad, quiet, side = 6, 20, 138
    white = side + 2 * quiet
    left = (size - white) // 2
    draw.rectangle(
        (left, pad, left + white - 1, pad + white - 1),
        fill="white",
    )
    im.paste(marker_image(marker, side), (left + quiet, pad + quiet))

    y = pad + white + 4
    for text, font_size in (
        (number, 40),
        (detail, 17 if len(detail) <= 24 else 14),
    ):
        font = ImageFont.load_default(size=font_size)
        box = draw.textbbox((0, 0), text, font=font)
        draw.text(
            ((size - (box[2] - box[0])) / 2 - box[0], y - box[1]),
            text,
            "white",
            font,
        )
        y += (box[3] - box[1]) + 6
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def write_presets(
    basis: SliderBasis,
    root: Path,
    value: int = FULL,
) -> tuple[Path, list[Shot]]:
    """Writes ``<root>/<age_gender>/presets/<name>.package`` per shot
    and the folder's ``manifest.json``; returns the folder and the
    shots.
    """
    out_dir = root / basis.age_gender
    shots = plan(basis, value)
    reset = face_parts(basis)
    (out_dir / PRESETS_DIR).mkdir(parents=True, exist_ok=True)
    for shot in shots:
        blends = [
            (a, k)
            for _, a, k in preset_blends(preset_result(basis, shot), reset)
        ]
        thumbs = thumbnail_pngs(label_png(shot, basis.age_gender))
        data = preset_package_bytes(shot.name, HEAD, blends, thumbs)
        (out_dir / PRESETS_DIR / f"{shot.name}.package").write_bytes(data)

    def instance(shot: Shot) -> str | None:
        return (
            None
            if shot.half is None
            else f"0x{basis.keys[shot.half].instance:016X}"
        )

    manifest = {
        "age_gender": basis.age_gender,
        "value": value,
        "fixed": FIXED_SLIDERS,
        "shots": [
            {
                "id": s.id,
                "name": s.name,
                "kind": s.kind,
                "slider": s.slider,
                "direction": s.direction,
                "masterController": s.masterController,
                "face_instance": instance(s),
            }
            for s in shots
        ],
    }
    (out_dir / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    return out_dir, shots


def write_fit_test(
    fits: dict[str, dict],
    basis: SliderBasis,
    out_dir: Path,
    test: str,
    calibration: Path | None = None,
) -> list[dict]:
    """A fit test's folder, laid out like a calibration's so ``shoot``
    and ``crop`` work on it.

    ``fits`` maps a label to a ``result_dict``. Shot 000 is the default
    face: the calibration's own default preset, already in the game, so
    it is not written again; its screenshot shows whether the camera
    still matches the calibration's. Each fit gets shot 001, 002, … with
    a preset (``f2s_<test>_<tag>_<number>_<label>``) that resets every
    other face part, a marked thumbnail, and its result in
    ``results/<number>.json``. ``calibration`` (its folder) is recorded
    so the default shot can be checked against the calibration's.
    Returns the manifest's shots.
    """
    age_gender = basis.age_gender
    reset = face_parts(basis)
    shots = [
        {
            "id": "000",
            "name": f"f2s_cal_{tag(age_gender)}_000_default",
            "kind": "default",
            "label": "default",
            "slider": None,
            "masterController": 0,
            "marker": marker_id(age_gender, "000"),
        }
    ]
    for d in (PRESETS_DIR, "results"):
        (out_dir / d).mkdir(parents=True, exist_ok=True)
    for k, (label, result) in enumerate(fits.items()):
        sid = f"{k + 1:03d}"
        name = f"f2s_{test}_{tag(age_gender)}_{sid}_{label}"
        marker = fit_marker(age_gender, k)
        blends = [(a, key) for _, a, key in preset_blends(result, reset)]
        detail = f"{tag(age_gender)} {test} {label}"
        thumbs = thumbnail_pngs(
            _label(marker, sid, detail, PANEL_COLORS["fit"]),
        )
        data = preset_package_bytes(name, HEAD, blends, thumbs)
        (out_dir / PRESETS_DIR / f"{name}.package").write_bytes(data)
        (out_dir / "results" / f"{sid}.json").write_text(
            json.dumps(result, indent=2) + "\n",
        )
        shots.append(
            {
                "id": sid,
                "name": name,
                "kind": "fit",
                "label": label,
                "slider": None,
                "masterController": 0,
                "marker": marker,
                "sliders": sum(
                    1 for s in result["sliders"] if not s.get("fixed")
                ),
                "fit": result["fit"],
            },
        )
    manifest = {"age_gender": age_gender, "test": test, "shots": shots}
    if calibration is not None:
        manifest["calibration"] = os.path.relpath(calibration, out_dir)
    (out_dir / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    return shots


# Brow styles
BROW_TEST = "brows"  # a manifest's "test" for a brow style run


def write_brow_test(age_gender: str, out_dir: Path, calibration: Path) -> Path:
    """A brow style run's folder, laid out like a fit test's so
    ``shoot`` and ``crop`` work.

    Every shot shows the calibration's default face (its preset 000,
    already in the game), so the helper can't tell shots apart by
    marker: it files them in order (``shoot.SequenceSession``) and adds
    each to the manifest. Shot 000 is the calibration Sim's own brows,
    checked against the calibration's default shot; 001, 002, … are the
    brow styles in the order CAS lists them.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "age_gender": age_gender,
        "test": BROW_TEST,
        "calibration": os.path.relpath(calibration, out_dir),
        "shots": [],
    }
    (out_dir / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    return out_dir / MANIFEST


def brow_shot(age_gender: str, n: int) -> dict:
    """Manifest entry of a brow run's ``n``-th shot: 0 the Sim's own
    brows, then the styles.
    """
    sid = f"{n:03d}"
    return {
        "id": sid,
        "name": f"f2s_cal_{tag(age_gender)}_000_default",
        "kind": "default" if n == 0 else "brow",
        "label": "own brows" if n == 0 else f"brow {n}",
        "slider": None,
        "masterController": 0,
        "marker": marker_id(age_gender, "000"),
    }


@dataclass
class BrowCheck:
    """One brow style against the calibration Sim's own brows."""

    label: str
    brows_mm: float  # RMS move of the brow landmarks, mm (2D)
    eyes_mm: float  # the same for the eye landmarks
    # brow region's distance from the own brows, % of the eye-corner
    # distance
    brows_pct: float
    all_pct: float  # the whole face's


def build_brow_styles(
    basis: SliderBasis,
    test_dir: Path,
) -> tuple[BrowStyles, list[BrowCheck]]:
    """Each brow style's landmark move from the own brows (shot 000), in
    the frame of the game basis built from the calibration in the
    manifest: the same transform, from the calibration's default shot
    onto the mesh model's default head. Shots without landmarks are
    skipped.
    """
    manifest = load_manifest(test_dir)
    if manifest["age_gender"] != basis.age_gender:
        raise ValueError(
            f"Manifest is for {manifest['age_gender']}, basis for "
            f"{basis.age_gender}",
        )
    calibration = test_dir / manifest["calibration"]

    def landmarks(folder: Path, sid: str) -> np.ndarray | None:
        path = folder / LANDMARKS_DIR / f"{sid}.face.json"
        return (
            photo_points(json.loads(path.read_text()))[:, :2]
            if path.is_file()
            else None
        )

    g0 = landmarks(calibration, "000")
    own = landmarks(test_dir, "000")
    if g0 is None or own is None:
        raise FileNotFoundError(
            "Landmarks of both default shots (calibration and own brows) "
            "needed",
        )
    mask = basis.valid.copy()
    mask[N_CANONICAL:] = False
    model0 = (
        basis.base + np.tensordot(fixed_weights(basis), basis.deltas, 1)
    )[:, :2]
    to_model = similarity_2d(g0[mask], model0[mask])
    own_m = to_model(own)

    brows = np.zeros(len(mask), bool)
    brows[list(REGIONS["eyebrows"])] = True
    eyes = np.zeros(len(mask), bool)
    eyes[list(REGIONS["eyes"])] = True
    labels, offsets, checks = [], [], []
    for shot in manifest["shots"]:
        if (
            shot["kind"] != "brow"
            or (points := landmarks(test_dir, shot["id"])) is None
        ):
            continue
        move = to_model(points) - own_m
        labels.append(shot["label"])
        offsets.append(move)
        error = shape_error(points, own, mask)
        checks.append(
            BrowCheck(
                label=shot["label"],
                brows_mm=_rms(move[brows & mask]) * 1000,
                eyes_mm=_rms(move[eyes & mask]) * 1000,
                brows_pct=error["eyebrows"],
                all_pct=error["all"],
            )
        )
    offsets_arr = np.array(offsets) if offsets else np.zeros((0, len(mask), 2))
    return BrowStyles(basis.age_gender, labels, offsets_arr, mask), checks


def format_brow_checks(
    checks: list[BrowCheck],
    own_vs_calibration: float | None,
) -> str:
    """Format the brow measurements and default-shot comparison."""
    rows = []
    if own_vs_calibration is not None:
        comparison = (
            "same Sim and camera"
            if own_vs_calibration <= CAMERA_MOVED
            else "differs"
        )
        rows.append(
            f"Own brows (000) vs the calibration's default shot: "
            f"{own_vs_calibration:.2f}% ({comparison})\n"
        )
    rows.append(
        f"{'style':10s}{'brows mm':>10s}{'eyes mm':>9s}{'brows %':>9s}"
        f"{'all %':>7s}",
    )
    for c in checks:
        rows.append(
            f"{c.label:10s}{c.brows_mm:10.2f}{c.eyes_mm:9.2f}"
            f"{c.brows_pct:9.2f}{c.all_pct:7.2f}",
        )
    return "\n".join(rows)


def camera_difference(
    screenshot: Path, test_dir: Path, digest: Callable[[bytes], dict]
) -> float | None:
    """How far a fit test's default shot is from its calibration's
    default shot: RMS landmark distance in 2D after lining up, % of
    the outer eye-corner distance. A moved or tilted camera shows
    here; the Sim's idle movement adds a little. None without a
    calibration to compare.
    """
    manifest = load_manifest(test_dir)
    if "calibration" not in manifest:
        return None
    reference = test_dir / manifest["calibration"]
    ref_face = reference / LANDMARKS_DIR / "000.face.json"
    if not ref_face.is_file() or not (test_dir / CROP_FILE).is_file():
        return None
    box = json.loads((test_dir / CROP_FILE).read_text())["box"]
    with Image.open(screenshot) as im:
        face = digest(_png(im.convert("RGB").crop(box)))
    if len(face.get("landmarks") or []) != 478:
        raise ValueError("No face found in the default shot")
    mask = np.zeros(478, bool)
    mask[:N_CANONICAL] = True
    ref = photo_points(json.loads(ref_face.read_text()))[:, :2]
    return shape_error(photo_points(face)[:, :2], ref, mask)["all"]


def load_manifest(test_dir: Path) -> dict:
    """Load the screenshot manifest from a test directory."""
    return json.loads((test_dir / MANIFEST).read_text())


def calibration_dirs(path: Path) -> list[Path]:
    """``path`` if it holds a manifest, else its age-and-gender folders
    that do.
    """
    if (path / MANIFEST).is_file():
        return [path]
    return sorted(p for p in path.iterdir() if (p / MANIFEST).is_file())


# Screenshots → landmarks
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def match_screenshots(
    folder: Path,
    ids: list[str],
) -> tuple[dict[str, Path], list[str]]:
    """Screenshot per shot id, by the number its file name starts with,
    and the ids lacking one.

    Raises ``ValueError`` when two files claim the same id.
    """
    found: dict[str, Path] = {}
    wanted = set(ids)
    for path in sorted(folder.iterdir()):
        m = re.match(r"(\d{3})(?!\d)", path.name)
        if (
            path.suffix.lower() not in IMAGE_SUFFIXES
            or not m
            or m.group(1) not in wanted
        ):
            continue
        if m.group(1) in found:
            raise ValueError(
                f"Two screenshots for shot {m.group(1)}: {found[m.group(1)]}, "
                f"{path}",
            )
        found[m.group(1)] = path
    return found, [i for i in ids if i not in found]


@dataclass
class CropReport:
    """Summarize the crop used and any screenshot issues."""

    # left, top, right, bottom in screenshot pixels
    box: tuple[int, int, int, int]
    missing: list[str]  # shot ids with no screenshot
    unusable: list[str]  # no face found
    at_edge: list[str]  # the face touches the crop's edge
    other_size: list[str]  # screenshot size differs from the default shot's
    # the game hadn't finished drawing the face when it was captured
    half_drawn: list[str]


def undrawn_from(image: np.ndarray) -> int | None:
    """The column where a pure black band out to the right edge starts,
    or None without one.

    The game draws the frame from left to right, so a capture taken
    mid-frame is black from some column on. ``image`` is an (h, w) or
    (h, w, 3) array.
    """
    dark = (
        image.reshape(image.shape[0], image.shape[1], -1).max(axis=(0, 2)) == 0
    )
    lit = np.flatnonzero(~dark)
    start = int(lit[-1]) + 1 if lit.size else 0
    return start if image.shape[1] - start >= MIN_UNDRAWN else None


def face_box(face: dict, size: tuple[int, int]) -> tuple[int, int, int, int]:
    """Crop box around a full-screenshot digest's face, framed like test
    2, inside ``size``.
    """
    w, h = face["image_size"]
    xy = np.asarray(face["landmarks"])[:N_CANONICAL, :2] * [w, h]
    (left, top), (right, bottom) = xy.min(0), xy.max(0)
    fw, fh = right - left, bottom - top
    box = (
        left - FRAMING["left"] * fw,
        top - FRAMING["top"] * fh,
        right + FRAMING["right"] * fw,
        bottom + FRAMING["bottom"] * fh,
    )
    return (
        max(0, round(box[0])),
        max(0, round(box[1])),
        min(size[0], round(box[2])),
        min(size[1], round(box[3])),
    )


def _png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def crop_and_digest(
    screenshots: Path,
    test_dir: Path,
    digest: Callable[[bytes], dict],
    box: tuple[int, int, int, int] | None = None,
) -> CropReport:
    """Crops each matched screenshot to the head, saves it and its
    landmarks.

    The box comes from ``box``, else the one saved by an earlier run
    (``crop_box.json``), else the default face shot: its face is found
    in the whole screenshot and framed like test 2. The camera does not
    move between shots, so one box serves them all, whatever the screen
    or window size. It is saved so later runs use the same one.

    ``digest`` turns PNG bytes into a face digest dict
    (``FaceDigest.to_dict``). A digest with landmarks is kept even when
    it lists problems, since a Sim's face can trip the photo checks.
    """
    manifest = load_manifest(test_dir)
    found, missing = match_screenshots(
        screenshots,
        [s["id"] for s in manifest["shots"]],
    )
    default_id = next(
        s["id"] for s in manifest["shots"] if s["kind"] == "default"
    )
    if default_id not in found:
        raise FileNotFoundError(
            f"The default face shot {default_id} is needed: no screenshot",
        )
    with Image.open(found[default_id]) as im:
        size = im.size
        if undrawn_from(np.asarray(im.convert("L"))) is not None:
            raise ValueError(
                "The default face shot is only partly drawn: retake it",
            )
        if box is None and (test_dir / CROP_FILE).is_file():
            box = tuple(json.loads((test_dir / CROP_FILE).read_text())["box"])
        if box is None:
            face = digest(_png(im.convert("RGB")))
            if len(face.get("landmarks") or []) != 478:
                raise ValueError(
                    f"No face found in the default face shot "
                    f"{found[default_id]}",
                )
            box = face_box(face, size)
    box = tuple(int(v) for v in box)
    (test_dir / CROP_FILE).write_text(
        json.dumps({"box": list(box), "screen": list(size)}) + "\n",
    )

    report = CropReport(box, missing, [], [], [], [])
    for sid, path in found.items():
        saved = test_dir / LANDMARKS_DIR / f"{sid}.face.json"
        # from an earlier run, maybe of a since-retaken shot
        saved.unlink(missing_ok=True)
        with Image.open(path) as im:
            if im.size != size:
                report.other_size.append(sid)
            rgb = im.convert("RGB")
            undrawn = undrawn_from(np.asarray(rgb))
            png = _png(rgb.crop(box))
        (test_dir / CROPPED_DIR).mkdir(parents=True, exist_ok=True)
        (test_dir / CROPPED_DIR / f"{sid}.png").write_bytes(png)
        if undrawn is not None and undrawn < box[2]:
            report.half_drawn.append(sid)
            continue
        face = digest(png)
        if len(face.get("landmarks") or []) != 478:
            report.unusable.append(sid)
            continue
        xy = np.asarray(face["landmarks"])[:, :2]
        if (xy < EDGE).any() or (xy > 1 - EDGE).any():
            report.at_edge.append(sid)
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(face, indent=2))
    return report


# Cleaner slider data. One detection of a screenshot wobbles by about
# 0.3 mm, as much as many sliders move the face. Each shot is detected
# again on slightly turned, scaled and shifted copies and the points
# averaged; each slider's movement is then averaged with its mirror
# image and smoothed over neighbouring landmarks. Only the movements are
# cleaned: the default face stays the single detection.
NUDGES = 16  # copies per screenshot, the first unchanged
NUDGE_TURN = 3.0  # degrees, at most, either way
NUDGE_SCALE = 0.04  # share larger or smaller, at most
NUDGE_SHIFT = 0.02  # share of the picture's size, at most, in x and in y
# share of each movement taken from the average of its neighbours
SMOOTHING = 0.5


def nudges(
    size: tuple[int, int],
    count: int = NUDGES,
    seed: int = 0,
) -> list[np.ndarray]:
    """(2, 3) affine maps from a picture's pixels to each copy's. The
    same set for every picture of a size, so that whatever bias they
    have cancels between a slider's shot and the default.
    """
    rng = np.random.default_rng(seed)
    width, height = size
    maps = [np.array([[1.0, 0, 0], [0, 1.0, 0]])]
    for _ in range(count - 1):
        turn = np.radians(rng.uniform(-NUDGE_TURN, NUDGE_TURN))
        scale = 1 + rng.uniform(-NUDGE_SCALE, NUDGE_SCALE)
        shift = rng.uniform(-NUDGE_SHIFT, NUDGE_SHIFT, 2) * size
        linear = scale * np.array(
            [[np.cos(turn), -np.sin(turn)], [np.sin(turn), np.cos(turn)]],
        )
        centre = np.array([width / 2, height / 2])
        maps.append(np.c_[linear, centre - linear @ centre + shift])
    return maps


def averaged_points(
    image: Image.Image,
    digest: Callable[[bytes], dict],
) -> np.ndarray | None:
    """(478, 2) landmarks of a picture, averaged over its nudged copies,
    as ``photo_points`` gives them (pixels, y up). None when a face
    is found in fewer than half the copies. ``digest`` turns PNG
    bytes into a face digest dict.
    """
    rgb = np.asarray(image.convert("RGB"))
    height, width = rgb.shape[:2]
    maps = nudges((width, height))
    found = []
    for m in maps:
        copy = cv2.warpAffine(
            rgb,
            m,
            (width, height),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )
        face = digest(_png(Image.fromarray(copy)))
        if len(face.get("landmarks") or []) != 478:
            continue
        pixels = np.asarray(face["landmarks"])[:, :2] * face["image_size"]
        # into the picture's own pixels
        back = (pixels - m[:, 2]) @ np.linalg.inv(m[:, :2]).T
        found.append(back * [1, -1])
    return np.mean(found, 0) if 2 * len(found) >= len(maps) else None


def nudged_points(
    test_dir: Path, digest: Callable[[bytes], dict]
) -> Callable[[str], np.ndarray | None]:
    """``build_game_basis``'s landmark source for cleaner data: each
    cropped shot's averaged points. Shots ``crop`` saved no landmarks
    for stay unused.
    """

    def points(sid: str) -> np.ndarray | None:
        cropped = test_dir / CROPPED_DIR / f"{sid}.png"
        if (
            not (test_dir / LANDMARKS_DIR / f"{sid}.face.json").is_file()
            or not cropped.is_file()
        ):
            return None
        with Image.open(cropped) as im:
            return averaged_points(im, digest)

    return points


def mirror_pairs(canonical: np.ndarray) -> np.ndarray:
    """(468,) each canonical landmark's mirror image (itself on the
    centre line).
    """
    distance = np.linalg.norm(
        canonical[None] - (canonical * [-1, 1, 1])[:, None],
        axis=2,
    )
    pairs = distance.argmin(1)
    if not np.array_equal(pairs[pairs], np.arange(len(pairs))):
        raise ValueError(
            "The canonical face's landmarks don't pair up left and right",
        )
    return pairs


def clean_basis(
    basis: SliderBasis,
    canonical: np.ndarray,
    triangles: np.ndarray,
    base: np.ndarray,
    smoothing: float = SMOOTHING,
) -> SliderBasis:
    """``basis`` with every slider's movement made left/right symmetric
    (averaged with its mirror image, as EA's sliders move both sides
    alike) and lightly smoothed over the canonical mesh's
    neighbouring landmarks, on the default face ``base``.
    ``canonical`` and ``triangles`` come from ``canonical_face``.

    ``base`` is the default face as measured, from one detection: photos
    are detected once too, and an averaged default differs from a single
    one (by 0.17 mm RMS on the young adult female), which every fit
    would read as face shape.
    """
    pairs = mirror_pairs(canonical)
    valid = basis.valid[:N_CANONICAL]
    both = valid & valid[pairs]
    deltas = basis.deltas.copy()
    face = deltas[:, :N_CANONICAL]
    face[:, both] = (face[:, both] + face[:, pairs[both]] * [-1, 1, 1]) / 2

    neighbours = np.zeros((N_CANONICAL, N_CANONICAL))
    for a, b in ((0, 1), (1, 2), (2, 0)):
        neighbours[triangles[:, a], triangles[:, b]] = 1
        neighbours[triangles[:, b], triangles[:, a]] = 1
    neighbours[:, ~valid] = 0
    neighbours[~valid] = 0
    count = neighbours.sum(1)
    has = count > 0
    mean = np.einsum("ij,sjd->sid", neighbours[has] / count[has, None], face)
    face[:, has] = (1 - smoothing) * face[:, has] + smoothing * mean
    return replace(basis, base=base.copy(), deltas=deltas)


# Landmarks → game basis
@dataclass
class SliderCheck:
    """One slider half: what the game showed against what the mesh model
    predicted.
    """

    slider: str
    direction: int
    kind: str  # "morph" or "bones"
    game_mm: float  # RMS landmark movement in game at weight 1, mm (2D)
    model_mm: float  # the same for the mesh model
    agreement: float  # cosine between the two movements, −1 … 1
    # half-strength move ÷ half the full move (1 = proportional)
    linearity: float | None


def _rms(d: np.ndarray) -> float:
    return float(np.sqrt((d**2).sum(1).mean()))


def build_game_basis(
    basis: SliderBasis,
    test_dir: Path,
    points: Callable[[str], np.ndarray | None] | None = None,
) -> tuple[SliderBasis, list[SliderCheck], list[str]]:
    """The game basis, the per-half comparison, and the names of halves
    without a shot.

    The default shot is put in the mesh model's frame by one 2D
    similarity onto the model's default head (eyelashes at their fixed
    value). The camera did not move between shots, so the same transform
    carries every shot, and each half's effect is its shot minus the
    default shot. Halves without a usable shot get no effect, so the fit
    leaves them at 0. ``points`` gives a shot's (478, 2) landmarks
    (``nudged_points``); by default, those ``crop`` saved.
    """
    manifest = load_manifest(test_dir)
    if manifest["age_gender"] != basis.age_gender:
        raise ValueError(
            f"Manifest is for {manifest['age_gender']}, basis for "
            f"{basis.age_gender}",
        )
    shots = manifest["shots"]
    by_instance = {k.instance: i for i, k in enumerate(basis.keys)}

    def saved(sid: str) -> np.ndarray | None:
        path = test_dir / LANDMARKS_DIR / f"{sid}.face.json"
        return (
            photo_points(json.loads(path.read_text()))[:, :2]
            if path.is_file()
            else None
        )

    landmarks = points or saved
    default = next(s for s in shots if s["kind"] == "default")
    g0 = landmarks(default["id"])
    if g0 is None:
        raise FileNotFoundError(
            f"No landmarks for the default shot {default['id']}",
        )
    mask = basis.valid.copy()
    mask[N_CANONICAL:] = False  # irises: not on the head mesh
    model0 = (
        basis.base + np.tensordot(fixed_weights(basis), basis.deltas, 1)
    )[:, :2]
    to_model = similarity_2d(g0[mask], model0[mask])
    frame0 = to_model(g0)

    deltas = np.zeros_like(basis.deltas)
    # half → 2D move at weight 1 (478, 2), metres
    measured: dict[int, np.ndarray] = {}
    half_moves: dict[int, np.ndarray] = {}
    for shot in shots:
        if shot["kind"] == "default":
            continue
        half = by_instance.get(int(shot["face_instance"], 16))
        points = landmarks(shot["id"])
        if half is None or points is None:
            continue
        weight, _ = from_mastercontroller(shot["masterController"])
        move = (to_model(points) - frame0) / weight
        if shot["kind"] == "full":
            measured[half] = move
            deltas[half, :, :2] = move
        else:
            half_moves[half] = move

    base = np.zeros_like(basis.base)
    base[:, :2] = frame0
    valid = mask.copy()
    game = SliderBasis(
        age_gender=basis.age_gender,
        base=base,
        deltas=deltas,
        valid=valid,
        names=basis.names,
        sliders=basis.sliders,
        directions=basis.directions,
        kinds=basis.kinds,
        regions=basis.regions,
        keys=basis.keys,
    )

    checks = []
    for half, move in measured.items():
        g = move[mask]
        m = basis.deltas[half][mask][:, :2]
        denom = np.linalg.norm(g) * np.linalg.norm(m)
        linearity = None
        full = float(g.ravel() @ g.ravel())
        if half in half_moves and full:
            # Both moves are per unit of weight, so a proportional
            # slider gives 1.
            linearity = float(
                half_moves[half][mask].ravel() @ g.ravel() / full,
            )
        checks.append(
            SliderCheck(
                slider=basis.sliders[half],
                direction=basis.directions[half],
                kind=basis.kinds[half],
                game_mm=_rms(g) * 1000,
                model_mm=_rms(m) * 1000,
                agreement=float(g.ravel() @ m.ravel() / denom)
                if denom
                else 0.0,
                linearity=linearity,
            ),
        )
    missing = [
        f"{basis.sliders[i]} {'+' if basis.directions[i] > 0 else '−'}"
        for i in range(len(basis.sliders))
        if i not in measured and basis.sliders[i] not in FIXED_SLIDERS
    ]
    return game, checks, missing


def write_report(checks: list[SliderCheck], path: Path) -> Path:
    """Write the slider comparisons to a CSV file."""
    lines = [
        "slider,direction,kind,game_mm,model_mm,ratio,agreement,linearity",
    ]
    for c in sorted(checks, key=lambda c: c.agreement):
        ratio = c.game_mm / c.model_mm if c.model_mm else float("nan")
        lin = "" if c.linearity is None else f"{c.linearity:.2f}"
        lines.append(
            f"{c.slider},{c.direction:+d},{c.kind},{c.game_mm:.3f}"
            f",{c.model_mm:.3f},"
            f"{ratio:.2f},{c.agreement:.2f},{lin}"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    return path


def format_checks(checks: list[SliderCheck]) -> str:
    """Worst agreement first: the sliders the mesh model gets most
    wrong.
    """
    rows = [
        f"{'slider':28s}{'kind':>7s}{'game mm':>9s}{'model mm':>10s}"
        f"{'agree':>7s}{'lin':>6s}",
    ]
    for c in sorted(checks, key=lambda c: c.agreement):
        lin = "" if c.linearity is None else f"{c.linearity:.2f}"
        rows.append(
            f"{c.slider + (' +' if c.direction > 0 else ' −'):28s}{c.kind:>7s}"
            f"{c.game_mm:9.2f}{c.model_mm:10.2f}{c.agreement:7.2f}{lin:>6s}"
        )
    return "\n".join(rows)


# Female against male
@dataclass
class HalfDifference:
    """One slider half on two Sims (say young adult female and male)."""

    slider: str
    direction: int
    agreement: float  # cosine between the two 2D movements, −1 … 1
    size_ratio: float  # second Sim's RMS movement ÷ the first's


@dataclass
class BasisDifference:
    """Compare the default faces and slider effects of two bases."""

    first: str
    second: str
    # % of the eye-corner distance between the two default faces, 2D
    default_faces: float
    halves: list[HalfDifference]  # halves both bases move, least alike first


def compare_bases(a: SliderBasis, b: SliderBasis) -> BasisDifference:
    """How two bases differ (mesh or game ones): default faces, and each
    half they share by FACE key that moves landmarks in both.
    """
    mask = a.valid & b.valid
    mask[N_CANONICAL:] = False
    in_b = {k: i for i, k in enumerate(b.keys)}
    halves = []
    for i, key in enumerate(a.keys):
        if key not in in_b:
            continue
        da = a.deltas[i][mask][:, :2]
        db = b.deltas[in_b[key]][mask][:, :2]
        na, nb = np.linalg.norm(da), np.linalg.norm(db)
        if na and nb:
            halves.append(
                HalfDifference(
                    a.sliders[i],
                    a.directions[i],
                    float(da.ravel() @ db.ravel() / na / nb),
                    nb / na,
                )
            )
    halves.sort(key=lambda h: h.agreement)
    default = shape_error(b.base[:, :2], a.base[:, :2], mask)["all"]
    return BasisDifference(a.age_gender, b.age_gender, default, halves)


def format_difference(diff: BasisDifference, worst: int = 8) -> str:
    """Format the basis comparison and its least similar halves."""
    if not diff.halves:
        return (
            f"{diff.first} vs {diff.second}: no slider half measured on both"
        )
    agree = np.array([h.agreement for h in diff.halves])
    ratio = np.array([h.size_ratio for h in diff.halves])
    lines = [
        f"{diff.first} vs {diff.second}: default faces differ by "
        f"{diff.default_faces:.1f}%",
        f"  {len(agree)} shared halves; direction agreement median "
        f"{np.median(agree):.2f}, "
        f"below 0.9: {(agree < 0.9).sum()}, below 0.5: {(agree < 0.5).sum()}",
        f"  size {diff.second} ÷ {diff.first}: median {np.median(ratio):.2f}, "
        f"middle 80% {np.percentile(ratio, 10):.2f}"
        f"–{np.percentile(ratio, 90):.2f}",
        "  least alike: "
        + ", ".join(
            f"{h.slider} {'+' if h.direction > 0 else '−'} ({h.agreement:.2f})"
            for h in diff.halves[:worst]
        ),
    ]
    return "\n".join(lines)
