"""Store landmark offsets measured for CAS brow styles.

Brow styles are textures selected separately from face presets.
Changing the style can shift the landmarks the detector finds around
the brows and, to a lesser extent, the eyes. In test 4, changing the
brow style alone increased the distance from the photo by 1.3–1.7%.

``eval.calibrate.build_brow_styles`` measures each style from CAS
screenshots of the default face taken for ``calibrate brows``.
Offsets are relative to the calibration Sim's own brows, measured
in metres in the game basis's 2D coordinate frame.

    landmarks with style s = game basis landmarks + offsets[s]
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class BrowStyles:
    """Hold measured brow-style offsets for one age and gender."""

    age_gender: str
    labels: list[str]  # "brow 1", etc., in CAS brow list order
    # Landmark offsets from the calibration Sim's own brows, in metres.
    offsets: np.ndarray  # (K, 478, 2)
    valid: np.ndarray  # (478,) landmarks measured in every shot


def brow_styles_path(data_dir: Path, age_gender: str) -> Path:
    """Return the brow-style data path for an age and gender."""
    return data_dir / "basis" / f"{age_gender}.brows.npz"


def save_brow_styles(styles: BrowStyles, path: Path) -> Path:
    """Save offsets, validity, and metadata to an NPZ file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {"age_gender": styles.age_gender, "labels": styles.labels}
    np.savez_compressed(
        path,
        offsets=styles.offsets,
        valid=styles.valid,
        meta=json.dumps(meta),
    )
    return path


def load_brow_styles(path: Path) -> BrowStyles:
    """Read brow-style offsets and metadata from an NPZ file."""
    with np.load(path) as f:
        meta = json.loads(str(f["meta"]))
        return BrowStyles(
            meta["age_gender"],
            meta["labels"],
            f["offsets"],
            f["valid"],
        )
