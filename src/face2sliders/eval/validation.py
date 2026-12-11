"""Compare fit strengths by eye without revealing their order.

See notes/goal6_fit.md for the validation findings. Test 5 found the
landmark score and the eye disagreeing: on the young
adult male, the half strength fit looked more like the person though the
full fit scored closer. So each face is put in game in several versions
(``VARIANTS``), shot, and ranked by eye without knowing which version is
which:

1. ``write_validation``: per face, one preset per version, in a per-face
   random order under neutral letters (``andrew_A`` … ``andrew_D``), so
   neither the game, the helper's voice nor the file names give the
   version away. ``key.json`` holds the answer. Shot 000 is the
   calibration's default face, as in a fit test, so ``calibrate shoot``
   checks the camera and ``calibrate crop`` works unchanged. ``SETS``
   holds each round's versions (``--set``). Every validation test
   numbers its thumbnail codes from the same start, so take any earlier
   one's presets of the same age and gender out of ``Mods\\Packages``
   first.
2. ``rating_sheets``: one picture per face, the photo then the shots A,
   B, C, D (A–F in round 2), with a second row laying the photo
   see-through over each shot, and a ``ratings.csv`` to fill in with
   ranks (1 = most like the person).
3. ``score``: unblinds the ranks with the key and totals them per
   version, next to the landmark gap to the photo.

Each face can have its own default shot, ``000_<face>.png``: the
calibration's default face on that face's styled Sim (its hair, brows
and skin). ``crop`` then files it as that face's default and the sheet
shows it after the photo, which is lined up on it.

Usage::

    uv run face2sliders calibrate validation data/faces/andrew.jpg \\
        data/faces/test5_2.jpg \\
        --age-gender young_adult_male -o data/tests/validation1
    uv run face2sliders calibrate shoot \\
        data/tests/validation1/young_adult_male
    uv run face2sliders calibrate crop \\
        data/tests/validation1/young_adult_male
    uv run face2sliders calibrate validation-sheets \\
        data/tests/validation1/young_adult_male
    # rank the shots in ratings.csv, then
    uv run face2sliders calibrate validation-score \\
        data/tests/validation1/young_adult_male

Later rounds are the same with ``--set 2`` or ``--set 3`` and their own
folder (``data/tests/validationF2``, ``validationF3``).

To keep a round blind, don't print ``key.json`` (in a check script
either) before it is ranked; if it has been seen, rebuild with another
``--seed`` before shooting.
"""

from __future__ import annotations

import csv
import io
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from face2sliders.config import Config
from face2sliders.conversion_fit import NOISE_MM, NOISE_MM_CLEANED
from face2sliders.conversion_fit.align import photo_points
from face2sliders.conversion_fit.pipeline import (
    cleaned_basis_path,
    fit_basis_path,
    fit_face,
    game_basis_path,
    raw_game_basis_path,
)
from face2sliders.eval.calibrate import (
    CROP_FILE,
    CROPPED_DIR,
    LANDMARKS_DIR,
    MANIFEST,
    PANEL_COLORS,
    PRESETS_DIR,
    CropReport,
    _label,
    crop_and_digest,
    load_manifest,
    marker_id,
    tag,
    validation_marker,
)
from face2sliders.eval.compare import shape_error
from face2sliders.export.fpe_xml import face_parts, preset_blends
from face2sliders.export.package import (
    HEAD,
    preset_package_bytes,
    thumbnail_pngs,
)
from face2sliders.slider_basis.landmark_basis import (
    N_CANONICAL,
    SliderBasis,
    load_basis,
)

# Version → options for ``pipeline.fit_face``. "cap128": the full fit
# with no slider past ±128.
VARIANTS = {
    "full": {"strength": 1.0},
    "three_quarter": {"strength": 0.75},
    "half": {"strength": 0.5},
    "cap128": {"strength": 1.0, "cap": 0.5},
}
# Round 2 (notes/goal6_fit.md): round 1's winner against full-strength
# fits with the camera terms, at two penalties each on the slider data
# as measured ("raw") and cleaned ("data", see ``fit_version``). The
# automatic checks disagree on the two, so the eye decides. "lineup" has
# the camera terms' free 2D line-up only, with head turn and closeness
# held at 0, to tell which part of them a win comes from. Every setting
# is given, so that the versions stay the same if the defaults change.
_RAW = {"data": "raw", "min_effect": NOISE_MM, "tilt_deg": 0.0}
_CLEANED = {"data": "cleaned", "min_effect": NOISE_MM_CLEANED, "tilt_deg": 0.0}
_CAMERA = {"camera": True, "strength": 1.0, "l1": 1.0}
# a ``camera_penalty``
LINEUP_ONLY = {"up_deg": 1e9, "right_deg": 1e9, "closeness": 1e9}
ROUND_2 = {
    "half": {**_RAW, "camera": False, "strength": 0.5, "l1": 1.0, "l2": 1.0},
    "lineup_l2_15": {
        **_CAMERA,
        **_RAW,
        "camera_penalty": LINEUP_ONLY,
        "l2": 15.0,
    },
    "raw_l2_15": {**_CAMERA, **_RAW, "l2": 15.0},
    "raw_l2_30": {**_CAMERA, **_RAW, "l2": 30.0},
    "cleaned_l2_15": {**_CAMERA, **_CLEANED, "l2": 15.0},
    "cleaned_l2_30": {**_CAMERA, **_CLEANED, "l2": 30.0},
}
# Round 3 (notes/goal6_fit.md): round 2's winner with the photo's head
# tipped nose-down by different amounts, to see whether, and how far,
# the eye wants the photo brought towards the game camera's view.
# Nothing else differs, and every setting is given.
ROUND_3 = {
    f"tilt_{degrees}": {
        **_RAW,
        "tilt_deg": float(degrees),
        "strategy": "raw",
        "camera": False,
        "camera_penalty": None,
        "strength": 0.5,
        "cap": None,
        "l1": 1.0,
        "l2": 1.0,
        "holdout": 0.0,
        "depth_weight": 0.0,
        "balance": True,
    }
    for degrees in (0, 3, 6, 9)
}
SETS = {1: VARIANTS, 2: ROUND_2, 3: ROUND_3}  # `calibrate validation --set`
LETTERS = "ABCDEFGH"
KEY = "key.json"
PREDICTED = "predicted.json"
PREDICTED_NOTE = (
    "Reference only, not for comparing versions: every gap is predicted with "
    "one slider basis "
    "(the cleaned one when it exists) and against the photo as taken, without "
    "the version's "
    "camera terms or photo tilt. Scoring doesn't read this file."
)
SHEETS_DIR = "sheets"
# The photo's share in a rating sheet's overlay row. Over half, since
# the Sim's stronger colours hide the photo in an even mix.
OVERLAY = 0.65
RATINGS = "ratings.csv"
PHOTO_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".heic")


def find_photo(face_json: Path) -> Path | None:
    """The image a ``.face.json`` was digested from: same name beside
    it, any image type.
    """
    stem = face_json.name.removesuffix(".face.json")
    for suffix in PHOTO_SUFFIXES:
        for name in (stem + suffix, stem + suffix.upper()):
            if (face_json.parent / name).is_file():
                return face_json.parent / name
    return None


def load_bases(config: Config, age_gender: str) -> dict[str, SliderBasis]:
    """The bases a version can be fitted with, those that exist:
    "default" (what `fit` uses), "raw" (the game basis as measured)
    and "cleaned" (made by ``calibrate build``).
    """
    raw = raw_game_basis_path(config, age_gender)
    if not raw.is_file():
        # an earlier build's: as measured
        raw = game_basis_path(config, age_gender)
    paths = {
        "default": fit_basis_path(config, age_gender),
        "raw": raw,
        "cleaned": cleaned_basis_path(config, age_gender),
    }
    return {
        name: load_basis(path)
        for name, path in paths.items()
        if path and path.is_file()
    }


def fit_version(
    face: dict,
    name: str,
    bases: dict[str, SliderBasis],
    config: Config,
    options: dict,
) -> dict:
    """The ``result_dict`` for one version: ``options`` for
    ``pipeline.fit_face``, plus "data", which of ``load_bases`` to
    fit with ("default" when not given).
    """
    options = dict(options)
    basis = bases[options.pop("data", "default")]
    return fit_face(face, name, basis, config, **options)[0]


def predicted_points(basis: SliderBasis, result: dict) -> np.ndarray:
    """(478, 2) landmarks the basis predicts for a ``result_dict``'s
    sliders.
    """
    index = {
        (n, d): i
        for i, (n, d) in enumerate(
            zip(basis.sliders, basis.directions, strict=True),
        )
    }
    weights = np.zeros(len(basis.sliders))
    for s in result["sliders"]:
        if not s.get("fixed"):
            weights[
                index[(s["name"], 1 if s["masterController"] > 0 else -1)]
            ] = s["weight"]
    return basis.base[:, :2] + np.tensordot(weights, basis.deltas[..., :2], 1)


def _canonical(basis: SliderBasis) -> np.ndarray:
    mask = basis.valid.copy()
    mask[N_CANONICAL:] = False
    return mask


def write_validation(
    fits: dict[str, dict[str, dict]],
    faces: dict[str, dict],
    photos: dict[str, Path],
    basis: SliderBasis,
    out_dir: Path,
    test: str,
    calibration: Path,
    seed: int = 0,
) -> list[dict]:
    """A validation test's folder, laid out like a fit test's so
    ``shoot`` and ``crop`` work.

    ``fits`` maps face name → version → ``result_dict``; ``faces`` the
    face digests and ``photos`` their images (for the rating sheets).
    The versions of each face get letters in a random order (``seed``),
    the same for every run with the same faces and seed. A folder that
    has a ``ratings.csv`` is refused: new letters would not match its
    ranks. Returns the shots.
    """
    if (out_dir / RATINGS).is_file():
        raise ValueError(
            f"{out_dir / RATINGS} exists, and new letters would not match it. "
            f"Use another "
            "folder, or delete the file first."
        )
    age_gender = basis.age_gender
    rng = np.random.default_rng(seed)
    reset = face_parts(basis)
    for d in (PRESETS_DIR, "results"):
        (out_dir / d).mkdir(parents=True, exist_ok=True)
    for old in (out_dir / PRESETS_DIR).glob(f"f2s_{test}_*.package"):
        old.unlink()  # from an earlier run with other faces
    default = {
        "id": "000",
        "name": f"f2s_cal_{tag(age_gender)}_000_default",
        "kind": "default",
        "label": "default",
        "slider": None,
        "masterController": 0,
        "marker": marker_id(age_gender, "000"),
    }
    shots, key = [default], {}
    mask = _canonical(basis)
    # Shot id (or "<face> default") → predicted gap to the photo, beside
    # a note on its limits.
    predicted: dict[str, dict | str] = {"note": PREDICTED_NOTE}
    for face_name, versions in fits.items():
        photo = photo_points(faces[face_name])[:, :2]
        predicted.setdefault(
            f"{face_name} default",
            shape_error(basis.base[:, :2], photo, mask),
        )
        order = [list(versions)[i] for i in rng.permutation(len(versions))]
        for letter, version in zip(LETTERS, order, strict=False):
            k = len(shots) - 1
            sid = f"{k + 1:03d}"
            label = f"{face_name}_{letter}"
            name = f"f2s_{test}_{tag(age_gender)}_{sid}_{label}"
            marker = validation_marker(age_gender, k)
            result = versions[version]
            blends = [(a, rk) for _, a, rk in preset_blends(result, reset)]
            detail = f"{tag(age_gender)} {face_name} {letter}"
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
                    "face": face_name,
                    "letter": letter,
                    "slider": None,
                    "masterController": 0,
                    "marker": marker,
                    "sliders": sum(
                        1 for s in result["sliders"] if not s.get("fixed")
                    ),
                },
            )
            key[sid] = {
                "face": face_name,
                "letter": letter,
                "version": version,
            }
            predicted[sid] = shape_error(
                predicted_points(basis, result),
                photo,
                mask,
            )

    manifest = {
        "age_gender": age_gender,
        "test": test,
        "calibration": os.path.relpath(calibration, out_dir),
        "faces": {
            name: os.path.relpath(photos[name], out_dir)
            for name in fits
            if name in photos
        },
        "shots": shots,
    }
    (out_dir / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    (out_dir / KEY).write_text(json.dumps(key, indent=2) + "\n")
    (out_dir / PREDICTED).write_text(json.dumps(predicted, indent=2) + "\n")
    for face_name, face in faces.items():
        (out_dir / "faces").mkdir(exist_ok=True)
        (out_dir / "faces" / f"{face_name}.face.json").write_text(
            json.dumps(face),
        )
    if (calibration / CROP_FILE).is_file():
        # crop like the calibration
        shutil.copy(calibration / CROP_FILE, out_dir / CROP_FILE)
    default_preset = calibration / PRESETS_DIR / f"{default['name']}.package"
    if default_preset.is_file():
        shutil.copy(default_preset, out_dir / PRESETS_DIR)
    return shots


def face_default_shots(test_dir: Path, screenshots: Path) -> dict[str, Path]:
    """Face name → its own default shot (``000_<face>.png``) in
    ``screenshots``.
    """
    names = load_manifest(test_dir).get("faces", {})
    found = {}
    for name in names:
        for path in screenshots.glob(f"000_{name}.*"):
            found[name] = path
    return found


def crop_validation(
    screenshots: Path, test_dir: Path, digest
) -> tuple[CropReport, dict[str, Path]]:
    """``calibrate.crop_and_digest`` for a validation test with per-face
    default shots.

    The shots are linked into a scratch folder with one face's default
    as shot 000, so the usual crop runs unchanged; each face's default
    is then cropped with the same box into ``cropped/000_<face>.png``
    and ``landmarks/000_<face>.face.json``.
    """
    import tempfile

    defaults = face_default_shots(test_dir, screenshots)
    if not defaults:
        return crop_and_digest(screenshots, test_dir, digest), {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for path in screenshots.iterdir():
            if path.name[:3].isdigit() and not path.name.startswith("000"):
                (tmp / path.name).symlink_to(path.resolve())
        first = next(iter(defaults.values()))
        (tmp / f"000_default{first.suffix}").symlink_to(first.resolve())
        report = crop_and_digest(tmp, test_dir, digest)
    box = json.loads((test_dir / CROP_FILE).read_text())["box"]
    saved = {}
    for name, path in defaults.items():
        with Image.open(path) as im:
            png = im.convert("RGB").crop(tuple(box))
        cropped = test_dir / CROPPED_DIR / f"000_{name}.png"
        png.save(cropped)
        buf = io.BytesIO()
        png.save(buf, "PNG")
        face = digest(buf.getvalue())
        if len(face.get("landmarks") or []) != 478:
            report.unusable.append(f"000_{name}")
            continue
        (test_dir / LANDMARKS_DIR / f"000_{name}.face.json").write_text(
            json.dumps(face, indent=2),
        )
        saved[name] = cropped
    return report, saved


# Rating sheets
def _eyes(points: np.ndarray) -> np.ndarray:
    """Each eye's position: the midpoint of its corners (pixels), steady
    when the eyes glance.
    """
    return np.array([points[[33, 133]].mean(0), points[[263, 362]].mean(0)])


def eye_lock(
    photo: Image.Image,
    photo_face: dict,
    target_face: dict,
    size: tuple[int, int],
):
    """The photo turned, scaled and moved so its eyes sit exactly on the
    target's.
    """

    def pixels(face: dict) -> np.ndarray:
        w, h = face["image_size"]
        return np.asarray(face["landmarks"])[:, :2] * [w, h]

    (a1, a2), (b1, b2) = _eyes(pixels(photo_face)), _eyes(pixels(target_face))
    r = complex(*(b2 - b1)) / complex(*(a2 - a1))
    t = complex(*b1) - r * complex(*a1)
    m = np.array([[r.real, -r.imag, t.real], [r.imag, r.real, t.imag]])
    out = cv2.warpAffine(
        np.asarray(photo.convert("RGB")),
        m,
        size,
        flags=cv2.INTER_AREA,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return Image.fromarray(out)


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    name = "Arial Bold.ttf" if bold else "Arial.ttf"
    try:
        return ImageFont.truetype(
            f"/System/Library/Fonts/Supplemental/{name}",
            size,
        )
    except OSError:
        return ImageFont.load_default(size=size)


def rating_sheets(test_dir: Path) -> tuple[list[Path], Path]:
    """One PNG per face in ``sheets/``: the photo (eyes lined up on the
    default shot), then the face's shots in letter order. Below each
    shot, the photo laid see-through over it, its eyes lined up on
    that shot's own. Writes ``ratings.csv`` unless it exists. Returns
    both.
    """
    manifest = load_manifest(test_dir)
    shots = manifest["shots"]
    default = next(s for s in shots if s["kind"] == "default")
    default_face = json.loads(
        (test_dir / LANDMARKS_DIR / f"{default['id']}.face.json").read_text(),
    )
    out = test_dir / SHEETS_DIR
    out.mkdir(exist_ok=True)
    sheets, faces = [], []
    for face_name, photo_rel in manifest["faces"].items():
        mine = sorted(
            (s for s in shots if s.get("face") == face_name),
            key=lambda s: s["letter"],
        )
        crops = [
            (s["letter"], s["id"], test_dir / CROPPED_DIR / f"{s['id']}.png")
            for s in mine
        ]
        crops = [c for c in crops if c[2].is_file()]
        if not crops:
            continue
        faces.append(face_name)
        with Image.open(crops[0][2]) as im:
            size = im.size
        photo_face = json.loads(
            (test_dir / "faces" / f"{face_name}.face.json").read_text(),
        )
        own = test_dir / LANDMARKS_DIR / f"000_{face_name}.face.json"
        target = json.loads(own.read_text()) if own.is_file() else default_face
        with Image.open(test_dir / photo_rel) as im:
            original = ImageOps.exif_transpose(im).convert("RGB")
        # (title, picture, the landmarks the overlay lines the photo up
        # on)
        panels = [
            ("Photo", eye_lock(original, photo_face, target, size), None),
        ]
        own_crop = test_dir / CROPPED_DIR / f"000_{face_name}.png"
        if own_crop.is_file():
            panels.append(
                ("Default", Image.open(own_crop).convert("RGB"), own),
            )
        panels += [
            (
                letter,
                Image.open(p).convert("RGB"),
                test_dir / LANDMARKS_DIR / f"{sid}.face.json",
            )
            for letter, sid, p in crops
        ]
        bar, gap = 44, 8
        w, h = size
        row = h + bar
        sheet = Image.new(
            "RGB",
            (len(panels) * (w + gap) - gap, 2 * row),
            (250, 250, 250),
        )
        draw = ImageDraw.Draw(sheet)
        for i, (title, im, landmarks) in enumerate(panels):
            x = i * (w + gap)
            sheet.paste(im, (x, 0))
            draw.text(
                (x + 10, h + 8),
                title,
                (17, 17, 17),
                _font(24, bold=True),
            )
            if landmarks is None or not landmarks.is_file():
                continue
            shot_face = json.loads(landmarks.read_text())
            over = eye_lock(original, photo_face, shot_face, size)
            sheet.paste(Image.blend(im, over, OVERLAY), (x, row))
            draw.text(
                (x + 10, row + h + 8),
                f"{title} + photo",
                (17, 17, 17),
                _font(24, bold=True),
            )
        path = out / f"{face_name}.png"
        sheet.save(path)
        sheets.append(path)
    ratings = test_dir / RATINGS
    if not ratings.is_file():
        letters = LETTERS[
            : max(len([s for s in shots if s.get("face") == f]) for f in faces)
        ]
        with ratings.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["face", *letters, "notes"])
            for face_name in faces:
                writer.writerow([face_name] + [""] * len(letters) + [""])
    return sheets, ratings


# Scoring
@dataclass
class VersionScore:
    """Summarize the ratings and landmark gap for one fit version."""

    version: str
    faces: int  # faces ranked
    mean_rank: float  # 1 = always judged most like the person
    firsts: int
    # in game vs photo, % of the eye-corner distance, over ranked faces
    mean_gap: float | None


def score(test_dir: Path) -> list[VersionScore]:
    """Unblinds ``ratings.csv`` with ``key.json``; best mean rank first.
    A face with no ranks is left out altogether, its landmark gap too.
    """
    key = json.loads((test_dir / KEY).read_text())
    by_letter = {
        (v["face"], v["letter"]): (sid, v["version"]) for sid, v in key.items()
    }
    ranks: dict[str, list[int]] = {}
    ranked: set[str] = set()  # faces with at least one rank
    with (test_dir / RATINGS).open(newline="") as f:
        for row in csv.DictReader(f):
            for letter, value in row.items():
                if letter in ("face", "notes") or not (value or "").strip():
                    continue
                found = by_letter.get((row["face"], letter))
                if found is not None:
                    ranks.setdefault(found[1], []).append(int(value))
                    ranked.add(row["face"])
    gaps: dict[str, list[float]] = {}
    mask = np.zeros(478, bool)
    mask[:N_CANONICAL] = True
    for sid, v in key.items():
        shot = test_dir / LANDMARKS_DIR / f"{sid}.face.json"
        face = test_dir / "faces" / f"{v['face']}.face.json"
        if v["face"] in ranked and shot.is_file() and face.is_file():
            a = photo_points(json.loads(shot.read_text()))[:, :2]
            b = photo_points(json.loads(face.read_text()))[:, :2]
            gaps.setdefault(v["version"], []).append(
                shape_error(a, b, mask)["all"],
            )
    scores = [
        VersionScore(
            version=version,
            faces=len(r),
            mean_rank=float(np.mean(r)),
            firsts=sum(1 for x in r if x == 1),
            mean_gap=float(np.mean(gaps[version]))
            if version in gaps
            else None,
        )
        for version, r in ranks.items()
    ]
    return sorted(scores, key=lambda s: s.mean_rank)


def format_score(scores: list[VersionScore], age_gender: str) -> str:
    """Format the validation scores for the selected age and gender."""
    rows = [
        f"{age_gender}: by-eye ranks (1 = most like the person), best first",
        "",
    ]
    rows.append(
        f"{'version':15s}{'faces':>6s}{'mean rank':>11s}{'firsts':>8s}"
        f"{'gap to photo':>14s}",
    )
    for s in scores:
        gap = "" if s.mean_gap is None else f"{s.mean_gap:.2f}%"
        rows.append(
            f"{s.version:15s}{s.faces:6d}{s.mean_rank:11.2f}{s.firsts:8d}"
            f"{gap:>14s}",
        )
    if scores:
        best = scores[0].version
        ranked = {s.version for s in scores}
        versions = next((v for v in SETS.values() if ranked <= set(v)), {})
        rows.append(f"\nBest by eye: {best} ({versions.get(best, {})})")
    return "\n".join(rows)
