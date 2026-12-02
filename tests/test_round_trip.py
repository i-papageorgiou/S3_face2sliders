"""The round trip on game shots of known values, and blind round 2's versions."""

from __future__ import annotations

import json

import numpy as np
import pytest
from PIL import Image
from test_calibrate import YF, _face, _shoot, fake_basis

from face2sliders.cli import main
from face2sliders.conversion_fit.pipeline import game_basis_path, raw_game_basis_path
from face2sliders.eval import calibrate, round_trip, validation
from face2sliders.slider_basis import save_basis

# fake_basis rows: EyeDistance +, EyeDistance −, NoseMass, and the two eyelash halves.


def _calibration(tmp_path, cleaned=True):
    """A calibration folder whose game does exactly what the game basis says, both bases built,
    and a config pointing at them."""
    rng = np.random.default_rng(1)
    mesh = fake_basis(rng)
    mesh.valid = np.arange(478) < 468
    folder, shots = calibrate.write_presets(mesh, tmp_path / "test3")
    true = rng.normal(scale=0.002, size=(5, 478, 2))
    _shoot(mesh, folder, shots, true)
    # _shoot makes the half-strength check 80% of the move: plant the full value instead.
    half = next(s for s in shots if s.kind == "half")
    full = json.loads((folder / "landmarks" / "001.face.json").read_text())
    zero = json.loads((folder / "landmarks" / "000.face.json").read_text())
    mixed = (np.array(full["landmarks"]) + np.array(zero["landmarks"])) / 2
    (folder / "landmarks" / f"{half.id}.face.json").write_text(
        json.dumps({**zero, "landmarks": mixed.tolist()})
    )
    game = calibrate.build_game_basis(mesh, folder)[0]
    paths = [raw_game_basis_path, game_basis_path] if cleaned else [raw_game_basis_path]
    config_path = tmp_path / "config.toml"
    config_path.write_text(f'data_dir = "{tmp_path.as_posix()}"\n')
    from face2sliders.config import Config

    config = Config(data_dir=tmp_path)
    for path in paths:
        save_basis(game, path(config, YF))
    return folder, config, config_path


def test_round_trip_recovers_a_planted_slider(tmp_path, capsys):
    folder, config, config_path = _calibration(tmp_path)
    bases = validation.load_bases(config, YF)
    assert set(bases) == {"default", "raw", "cleaned"}
    trips = round_trip.round_trip(folder, bases, config)
    assert {t.setting for t in trips} == set(round_trip.SETTINGS)
    assert round_trip.SETTINGS.keys() == {"old", *validation.ROUND_2} - {"half"}
    # Only the half-strength check and the default face: the full shots built the data.
    assert {(t.kind, t.label) for t in trips} == {
        ("single", "EyeDistance +128"),
        ("default", "default face"),
    }
    old = next(t for t in trips if t.setting == "old" and t.kind == "single")
    assert old.score == pytest.approx(1, abs=0.02) and old.camera is None
    for t in trips:
        if t.setting != "old":
            assert abs(t.camera["closeness"]) < (0.05 if t.kind == "default" else 1)

    assert main(["--config", str(config_path), "calibrate", "round-trip", str(folder.parent)]) == 0
    text = capsys.readouterr().out
    assert "EyeDistance +128" in text and "cleaned_l2_30" in text and "closeness" in text


def test_round_trip_scores_presets_by_agreement(tmp_path):
    folder, config, _ = _calibration(tmp_path, cleaned=False)
    bases = validation.load_bases(config, YF)
    assert "cleaned" not in bases
    # A fit test whose one preset set EyeDistance + only, seen in game exactly.
    test = tmp_path / "test4" / YF
    (test / "landmarks").mkdir(parents=True)
    (test / "results").mkdir()
    shot = (folder / "landmarks" / "001.face.json").read_text()
    (test / "landmarks" / "001.face.json").write_text(shot)
    preset = {"sliders": [{"name": "EyeDistance", "masterController": 256, "weight": 1.0}]}
    (test / "results" / "001.json").write_text(json.dumps(preset))
    shots = [{"id": "001", "kind": "fit", "label": "game"}]
    (test / "manifest.json").write_text(json.dumps({"age_gender": YF, "shots": shots}))
    trips = round_trip.round_trip(test, bases, config)
    assert {t.setting for t in trips} == {"old", "lineup_l2_15", "raw_l2_15", "raw_l2_30"}
    old = next(t for t in trips if t.setting == "old")
    assert old.kind == "preset" and old.score == pytest.approx(1, abs=0.01)
    assert "agreement" in round_trip.format_trips(trips)


def test_round_2_builds_six_presets_per_face(tmp_path, monkeypatch, capsys):
    folder, config, config_path = _calibration(tmp_path)
    for name in ("ann", "bob"):
        face = _face(400, 300, (100, 50, 300, 250))
        (tmp_path / f"{name}.face.json").write_text(json.dumps(face))
        Image.new("RGB", (400, 300), "gray").save(tmp_path / f"{name}.jpg")
    from face2sliders.face_digestion import landmarks as landmarker_module

    class Landmarker:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(landmarker_module, "load_landmarker", lambda path: Landmarker())
    faces = [str(tmp_path / f"{n}.face.json") for n in ("ann", "bob")]
    out = tmp_path / "validationF2"
    command = ["--config", str(config_path), "calibrate", "validation", *faces, "--set", "2"]
    assert main([*command, "-o", str(out)]) == 0
    printed = capsys.readouterr().err
    assert "2 faces × 6 versions = 12 presets" in printed
    assert "same thumbnail codes" in printed
    key = json.loads((out / YF / "key.json").read_text())
    for name in ("ann", "bob"):
        mine = [v for v in key.values() if v["face"] == name]
        assert {v["version"] for v in mine} == set(validation.ROUND_2)
        assert sorted(v["letter"] for v in mine) == list("ABCDEF")
    manifest = (out / YF / "manifest.json").read_text()
    assert not any(version in manifest for version in validation.ROUND_2 if "_" in version)
    assert len(list((out / YF / "presets").glob("f2s_validationF2_YF_*.package"))) == 12
    settings = {}
    for sid, v in key.items():
        result = json.loads((out / YF / "results" / f"{sid}.json").read_text())["fit"]
        settings[v["version"]] = (result["strength"], result["min_effect_mm"])
        assert ("camera" in result) == (v["version"] != "half")
        if v["version"] == "lineup_l2_15":  # turn and distance held at 0, the line-up free
            assert all(abs(result["camera"][t]) < 0.01 for t in round_trip.CAMERA_SHOWN)
    assert settings.pop("half") == (0.5, 0.3)
    assert settings.pop("cleaned_l2_15") == settings.pop("cleaned_l2_30") == (1.0, 0.2)
    assert set(settings.values()) == {(1.0, 0.3)}

    ratings = out / YF / "ratings.csv"
    letter_of = {(v["face"], v["version"]): v["letter"] for v in key.values()}
    rows = ["face,A,B,C,D,E,F,notes"]
    for name in ("ann", "bob"):
        ranks = {letter_of[(name, v)]: i + 1 for i, v in enumerate(reversed(validation.ROUND_2))}
        rows.append(",".join([name, *(str(ranks[x]) for x in "ABCDEF"), ""]))
    ratings.write_text("\n".join(rows) + "\n")
    text = validation.format_score(validation.score(out / YF), YF)
    assert "Best by eye: cleaned_l2_30" in text and "'data': 'cleaned'" in text

    # Without cleaned data there is nothing to build round 2 from.
    game_basis_path(config, YF).unlink()
    assert main([*command, "-o", str(tmp_path / "again")]) == 1
    assert "No cleaned in-game data" in capsys.readouterr().err
