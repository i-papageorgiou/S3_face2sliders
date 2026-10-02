from pathlib import Path

import pytest

from face2sliders.config import Config, load_config


def test_defaults_when_no_file(tmp_path: Path) -> None:
    config = load_config(tmp_path / "missing.toml", env={})
    assert config == Config()
    assert config.max_sliders == 25


def test_toml_overrides_defaults(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        'game_install_dir = "/mnt/sims3"\nmastercontroller_multiplier = 2.0\nmax_sliders = 10\n'
    )
    config = load_config(path, env={})
    assert config.game_install_dir == Path("/mnt/sims3")
    assert config.mastercontroller_multiplier == 2.0
    assert config.max_sliders == 10


def test_env_overrides_toml(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('mods_dir = "/from/toml"\n')
    config = load_config(path, env={"F2S_MODS_DIR": "/from/env", "F2S_GAME_DIR": "/game"})
    assert config.mods_dir == Path("/from/env")
    assert config.game_install_dir == Path("/game")


def test_unknown_key_rejected(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("typo_key = 1\n")
    with pytest.raises(ValueError, match="typo_key"):
        load_config(path, env={})
