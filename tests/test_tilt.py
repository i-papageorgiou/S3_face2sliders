"""The photo tilt: tipping a photo's head nose-down before it is lined up (blind round 3)."""

from __future__ import annotations

import json

import numpy as np
import pytest
from PIL import Image
from test_calibrate import YF, _face
from test_camera import CONFIG, head, photo, sim_basis, values  # noqa: F401 (head: fixture)
from test_round_trip import _calibration

from face2sliders.cli import main
from face2sliders.conversion_fit.align import photo_points, tilt_points
from face2sliders.conversion_fit.pipeline import fit_face
from face2sliders.eval import round_trip, validation
from face2sliders.slider_basis import canonical_face, save_basis

NOSE, EAR = 1, 234


@pytest.fixture(scope="module")
def canonical() -> np.ndarray:
    return canonical_face(CONFIG.landmarker_model)[0]


def test_positive_tilt_moves_the_nose_down(head, canonical):  # noqa: F811
    points = photo_points(photo(head, sim_basis(head)))
    np.testing.assert_array_equal(tilt_points(points, canonical, 0.0), points)
    down = tilt_points(points, canonical, 5.0) - points
    # The nose tip sticks out further than the side of the face, so it drops further (y is up):
    # by the sine of the angle times how far it sticks out, at ``photo``'s 20 pixels per cm.
    drop = 20 * (head[NOSE, 2] - head[EAR, 2]) * np.sin(np.radians(5))
    assert drop > 0
    assert down[NOSE, 1] - down[EAR, 1] == pytest.approx(-drop, rel=0.15)
    np.testing.assert_array_equal(down[468:], 0)  # the irises have no depth to turn with
    np.testing.assert_array_equal(down[:, 2], 0)


def test_tilt_follows_a_face_that_leans_sideways(head, canonical):  # noqa: F811
    """Tipping then leaning the picture is the same as leaning it then tipping."""
    points = photo_points(photo(head, sim_basis(head), up=4))
    a = np.radians(12)
    lean = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])

    def leaned(p):
        out = p.copy()
        out[:, :2] = p[:, :2] @ lean.T + [40.0, -25.0]
        return out

    np.testing.assert_allclose(
        tilt_points(leaned(points), canonical, 6.0),
        leaned(tilt_points(points, canonical, 6.0)),
        atol=1e-6,
    )


def test_tilt_undoes_a_raised_chin(head):  # noqa: F811
    basis = sim_basis(head)
    straight, _ = values(photo(head, basis), basis)
    raised = photo(head, basis, up=5)
    plain, settings = values(raised, basis)
    tilted, tilted_settings = values(raised, basis, tilt_deg=5.0)
    assert settings["tilt_deg"] == 0 and tilted_settings["tilt_deg"] == 5
    assert np.abs(plain - straight).max() > 3 * np.abs(tilted - straight).max()


def test_tilt_needs_a_game_basis(head, tmp_path, capsys):  # noqa: F811
    mesh = sim_basis(head)
    mesh.base[:468, 2] = head[:, 2] / 100
    face = tmp_path / "me.face.json"
    face.write_text(json.dumps(photo(head, mesh)))
    with pytest.raises(ValueError, match="game basis"):
        fit_face(photo(head, mesh), "me.jpg", mesh, CONFIG, tilt_deg=3.0)
    save_basis(mesh, tmp_path / "mesh.npz")
    assert main(["fit", str(face), "--basis", str(tmp_path / "mesh.npz"), "--tilt", "3"]) == 1
    assert "--tilt needs a game basis" in capsys.readouterr().err

    save_basis(sim_basis(head), tmp_path / "game.npz")
    out = tmp_path / "out.json"
    options = ["--basis", str(tmp_path / "game.npz"), "-o", str(out)]
    assert main(["fit", str(face), *options, "--tilt", "3"]) == 0
    assert json.loads(out.read_text())["fit"]["tilt_deg"] == 3
    assert main(["fit", str(face), *options]) == 0
    assert json.loads(out.read_text())["fit"]["tilt_deg"] == 0


def test_round_trip_never_tilts_a_game_shot(tmp_path, monkeypatch):
    folder, config, _ = _calibration(tmp_path)
    bases = validation.load_bases(config, YF)
    seen = []

    def spy(face, name, bases, config, options):
        seen.append(options["tilt_deg"])
        return validation.fit_version(face, name, bases, config, options)

    monkeypatch.setattr(round_trip, "fit_version", spy)
    asked = {"tilted": {**validation.ROUND_3["tilt_9"], "data": "raw"}}
    assert round_trip.round_trip(folder, bases, config, asked)
    assert round_trip.round_trip(folder, bases, config)
    assert seen and set(seen) == {0.0}
    assert asked["tilted"]["tilt_deg"] == 9  # the caller's settings are left alone


def test_round_3_differs_only_in_tilt():
    versions = list(validation.ROUND_3.values())
    assert [v["tilt_deg"] for v in versions] == [0, 3, 6, 9]
    rest = [{k: v for k, v in version.items() if k != "tilt_deg"} for version in versions]
    assert all(r == rest[0] for r in rest)
    assert rest[0]["strength"] == 0.5 and rest[0]["data"] == "raw"
    assert rest[0]["camera"] is False and rest[0]["l2"] == 1
    # Every setting of fit_face is given, so new defaults don't change the round.
    import inspect

    options = set(inspect.signature(fit_face).parameters) - {"face", "photo", "basis", "config"}
    assert set(versions[0]) == options | {"data"}


def test_round_3_builds_four_presets_per_face(tmp_path, monkeypatch, capsys):
    _, _, config_path = _calibration(tmp_path)
    for name in ("ann", "bob", "cat"):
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
    faces = [str(tmp_path / f"{n}.face.json") for n in ("ann", "bob", "cat")]
    out = tmp_path / "validationF3"
    command = ["--config", str(config_path), "calibrate", "validation", *faces, "--set", "3"]
    assert main([*command, "--seed", "11", "-o", str(out)]) == 0
    printed = capsys.readouterr()
    assert "3 faces × 4 versions = 12 presets" in printed.err
    assert "tilt" not in printed.out + printed.err  # nothing printed gives a version away
    assert "tilt" not in (out / YF / "manifest.json").read_text()
    key = json.loads((out / YF / "key.json").read_text())
    for name in ("ann", "bob", "cat"):
        mine = {sid: v for sid, v in key.items() if v["face"] == name}
        assert sorted(v["letter"] for v in mine.values()) == list("ABCD")
        for sid, v in mine.items():
            fit = json.loads((out / YF / "results" / f"{sid}.json").read_text())["fit"]
            assert f"tilt_{fit['tilt_deg']:.0f}" == v["version"]
            assert fit["strength"] == 0.5 and "camera" not in fit
