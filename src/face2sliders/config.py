"""Project configuration.

Later sources take precedence over earlier ones.

1. Built-in defaults (Windows install locations).
2. ``config.local.toml`` in the working directory, or a path passed to
   ``load_config``.
3. Environment variables ``F2S_GAME_DIR`` and ``F2S_MODS_DIR``.

The game runs on Windows and development may happen elsewhere. Use this
module to resolve paths to game and mod files.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, fields, replace
from pathlib import Path

DEFAULT_CONFIG_PATH = Path("config.local.toml")

ENV_OVERRIDES = {
    "F2S_GAME_DIR": "game_install_dir",
    "F2S_MODS_DIR": "mods_dir",
}


@dataclass(frozen=True)
class Config:
    """Store local paths and slider settings."""

    game_install_dir: Path = Path(
        "C:/Program Files (x86)/Electronic Arts/The Sims 3",
    )
    mods_dir: Path = Path.home().joinpath(
        "Documents/Electronic Arts/The Sims 3/Mods/Packages",
    )
    data_dir: Path = Path("data")
    landmarker_model: Path = Path("docs/face_landmarker.task")
    mastercontroller_multiplier: float = 1.0


_PATH_FIELDS = {f.name for f in fields(Config) if f.type == "Path"}
_KNOWN_FIELDS = {f.name for f in fields(Config)}


def _coerce(values: dict[str, object]) -> dict[str, object]:
    unknown = set(values) - _KNOWN_FIELDS
    if unknown:
        raise ValueError(f"Unknown config keys: {sorted(unknown)}")
    return {k: Path(v) if k in _PATH_FIELDS else v for k, v in values.items()}


def load_config(
    path: Path | None = None,
    env: dict[str, str] | None = None,
) -> Config:
    """Resolve settings from defaults, a file, and the environment."""
    path = DEFAULT_CONFIG_PATH if path is None else path
    env = os.environ if env is None else env

    config = Config()
    if path.is_file():
        with path.open("rb") as f:
            config = replace(config, **_coerce(tomllib.load(f)))

    env_fields = ENV_OVERRIDES.items()
    overrides = {field: env[var] for var, field in env_fields if env.get(var)}
    if overrides:
        config = replace(config, **_coerce(overrides))
    return config
