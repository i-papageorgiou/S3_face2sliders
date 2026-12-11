"""Compare landmarks from a portrait, predicted Sim and game screenshot.

Every shape is lined up on the other with a 2D similarity (scale,
rotation, shift), then the RMS landmark distance is reported overall and
per face region, as a percentage of the outer eye-corner distance
(landmarks 33 and 263) of the shape it is compared against. Depth is
left out because single-image depth is unreliable. Iris points (468–477)
are skipped because they have no match on the head mesh.

Rows:

- model's predicted Sim vs photo: how close the fit expects the presets
  to get,
- in-game Sim vs model's predicted Sim: how well the game matches the
  model,
- in-game Sim vs default Sim head: how far the presets moved the in-game
  face.

Usage::

    uv run face2sliders digest photo.jpeg -o photo.face.json
    uv run face2sliders digest screenshot.png -o screenshot.face.json
    uv run python -m face2sliders.eval.compare photo.face.json \\
        screenshot.face.json \\
        preset-*.xml [--age-gender young_adult_female]
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from face2sliders.config import load_config
from face2sliders.conversion_fit.align import photo_points
from face2sliders.conversion_fit.pipeline import basis_path
from face2sliders.slider_basis.landmark_basis import (
    N_CANONICAL,
    SliderBasis,
    load_basis,
    similarity,
)
from face2sliders.slider_basis.regions import REGIONS

LEFT_EYE_OUTER, RIGHT_EYE_OUTER = 33, 263
COLUMNS = ["all", *REGIONS]


def similarity_2d(src: np.ndarray, dst: np.ndarray):
    """Least-squares 2D scale, rotation and shift taking src onto dst
    (Umeyama), as a function.
    """
    scale, rotation, shift = similarity(src, dst)
    return lambda p: scale * p @ rotation.T + shift


def shape_error(
    src: np.ndarray,
    dst: np.ndarray,
    mask: np.ndarray,
) -> dict[str, float]:
    """RMS distance (% of dst's outer eye-corner distance) after
    aligning src onto dst.
    """
    aligned = similarity_2d(src[mask], dst[mask])(src)
    eye = np.linalg.norm(dst[LEFT_EYE_OUTER] - dst[RIGHT_EYE_OUTER])
    dist = np.linalg.norm(aligned - dst, axis=1) / eye * 100
    out = {"all": float(np.sqrt((dist[mask] ** 2).mean()))}
    for region, ids in REGIONS.items():
        m = np.zeros(len(dst), bool)
        m[ids] = True
        m &= mask
        out[region] = float(np.sqrt((dist[m] ** 2).mean()))
    return out


def preset_amounts(xml_files: list[Path]) -> dict[int, float]:
    """FACE instance → amount from Face Preset Editor XML files,
    whatever the order of the elements in a blend. Where files share
    a slider, the later one counts.
    """
    amounts: dict[int, float] = {}
    for path in xml_files:
        for blend in ET.parse(path).getroot().iter("FaceBlend"):
            amounts[int(blend.findtext("Instance"))] = float(
                blend.findtext("Amount"),
            )
    return amounts


def compare(
    photo: dict, game: dict, amounts: dict[int, float], basis: SliderBasis
) -> dict[str, dict[str, float]]:
    """The three comparison rows for two face digests and the presets'
    slider amounts.
    """
    mask = basis.valid.copy()
    mask[N_CANONICAL:] = False
    photo_xy = photo_points(photo)[:, :2]
    game_xy = photo_points(game)[:, :2]
    weights = np.array([amounts.get(k.instance, 0.0) for k in basis.keys])
    default = basis.base[:, :2]
    predicted = (basis.base + np.tensordot(weights, basis.deltas, 1))[:, :2]
    return {
        "model's predicted Sim vs photo": shape_error(
            predicted,
            photo_xy,
            mask,
        ),
        "in-game Sim vs model's predicted Sim": shape_error(
            game_xy,
            predicted,
            mask,
        ),
        "in-game Sim vs default Sim head": shape_error(game_xy, default, mask),
    }


def format_table(rows: dict[str, dict[str, float]]) -> str:
    """Format landmark errors by comparison and facial region."""
    lines = [f"{'':40s}" + "".join(f"{c:>14s}" for c in COLUMNS)]
    for name, err in rows.items():
        lines.append(
            f"{name:40s}" + "".join(f"{err[c]:13.1f}%" for c in COLUMNS),
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    """Run the landmark comparison command."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "photo",
        type=Path,
        help=".face.json of the real photo",
    )
    parser.add_argument(
        "game",
        type=Path,
        help=".face.json of the in-game screenshot",
    )
    parser.add_argument(
        "presets",
        type=Path,
        nargs="+",
        help="Face Preset Editor XML files",
    )
    parser.add_argument("--age-gender", default="young_adult_female")
    parser.add_argument(
        "--basis",
        type=Path,
        default=None,
        help="slider basis for the predicted Sim (default: the mesh basis of "
        "--age-gender); "
        "with a game basis (`calibrate build`), predicted and in-game should "
        "agree closely",
    )
    args = parser.parse_args(argv)

    basis = load_basis(
        args.basis or basis_path(load_config(), args.age_gender),
    )
    amounts = preset_amounts(args.presets)
    matched = sum(1 for k in basis.keys if k.instance in amounts)
    rows = compare(
        json.loads(args.photo.read_text()),
        json.loads(args.game.read_text()),
        amounts,
        basis,
    )
    print(f"preset sliders matched to the model: {matched} of {len(amounts)}")
    print(format_table(rows))


if __name__ == "__main__":
    main()
