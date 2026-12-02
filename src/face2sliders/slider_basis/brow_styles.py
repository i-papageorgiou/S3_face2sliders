"""Brow styles measured in game: how each one moves the landmarks the detector finds.

A brow style is a texture, not a slider, so a face preset can't set it, yet it moves the brow
landmarks the detector finds, and the eye landmarks a little: in test 4 another style alone
added 1.3–1.7% to the distance from the photo. ``eval.calibrate.build_brow_styles`` measures
each style from CAS screenshots of the default face (``calibrate brows``), as the move from the
calibration Sim's own brows, in the game basis's frame and scale (2D, metres).

    landmarks with style s = game basis landmarks + offsets[s]
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class BrowStyles:
    age_gender: str
    labels: list[str]  # "brow 1", …: position in the CAS brow list, as shot
    offsets: np.ndarray  # (K, 478, 2): landmark move from the calibration Sim's brows, metres
    valid: np.ndarray  # (478,) landmarks measured in every shot


def brow_styles_path(data_dir: Path, age_gender: str) -> Path:
    return data_dir / "basis" / f"{age_gender}.brows.npz"


def save_brow_styles(styles: BrowStyles, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {"age_gender": styles.age_gender, "labels": styles.labels}
    np.savez_compressed(path, offsets=styles.offsets, valid=styles.valid, meta=json.dumps(meta))
    return path


def load_brow_styles(path: Path) -> BrowStyles:
    with np.load(path) as f:
        meta = json.loads(str(f["meta"]))
        return BrowStyles(meta["age_gender"], meta["labels"], f["offsets"], f["valid"])
