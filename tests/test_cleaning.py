"""Cleaner slider data: averaged detections, mirrored and smoothed movements, and `build`."""

from __future__ import annotations

import io
import zlib
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image
from test_calibrate import _shoot, fake_basis

from face2sliders.config import Config
from face2sliders.conversion_fit.pipeline import (
    cleaned_basis_path,
    fit_basis_path,
    game_basis_path,
    raw_game_basis_path,
)
from face2sliders.eval import calibrate
from face2sliders.slider_basis import SliderBasis, canonical_face, save_basis

SIZE = (400, 460)
DOTS = np.array([[100.0, 130.0], [300.0, 150.0], [190.0, 340.0]])  # pixels
NOISE = 2.0  # pixels, of one fake detection


@pytest.fixture(scope="module")
def canonical():
    return canonical_face(Config().landmarker_model)


def dots_picture() -> Image.Image:
    """A red, a green and a blue dot, from which the fake detector places its landmarks."""
    rgb = np.zeros((SIZE[1], SIZE[0], 3), np.uint8)
    for channel, (x, y) in enumerate(DOTS):
        colour = [0, 0, 0]
        colour[channel] = 255
        cv2.circle(rgb, (int(x), int(y)), 9, colour, -1, cv2.LINE_AA)
    return Image.fromarray(rgb)


def true_points() -> np.ndarray:
    """(478, 2) pixels: fixed mixes of the three dots."""
    mix = np.random.default_rng(0).dirichlet([1, 1, 1], 478)
    return mix @ DOTS


def noisy_digest(png: bytes) -> dict:
    """Finds the dots, carries the true landmarks along with them, and adds an error that, like a
    detector's, depends on the exact pixels."""
    with Image.open(io.BytesIO(png)) as im:
        rgb = np.asarray(im.convert("RGB")).astype(float)
    yy, xx = np.mgrid[: rgb.shape[0], : rgb.shape[1]]
    found = np.array(
        [[(xx * c).sum() / c.sum(), (yy * c).sum() / c.sum()] for c in rgb.transpose(2, 0, 1)]
    )
    to_copy = np.linalg.solve(np.c_[DOTS, np.ones(3)], found)  # affine: picture → this copy
    points = np.c_[true_points(), np.ones(478)] @ to_copy
    points += np.random.default_rng(zlib.crc32(png)).normal(scale=NOISE, size=points.shape)
    landmarks = np.c_[points / SIZE, np.zeros(478)]
    return {"ok": True, "image_size": list(SIZE), "landmarks": landmarks.tolist()}


def test_averaged_detections_are_less_noisy():
    picture = dots_picture()
    buf = io.BytesIO()
    picture.save(buf, "PNG")
    truth = true_points() * [1, -1]  # y up, as photo_points
    single = np.asarray(noisy_digest(buf.getvalue())["landmarks"])[:, :2] * SIZE * [1, -1]
    averaged = calibrate.averaged_points(picture, noisy_digest)

    def error(points):
        return np.sqrt(((points - truth) ** 2).sum(1).mean())

    assert error(averaged) < error(single) / 2.5  # about 1/4 with 16 independent copies
    assert np.abs((averaged - truth).mean(0)).max() < 0.5  # carried back without a bias
    assert calibrate.averaged_points(picture, lambda png: {"landmarks": []}) is None


def test_nudges_are_the_same_every_time_and_small():
    maps = calibrate.nudges(SIZE)
    assert len(maps) == calibrate.NUDGES
    np.testing.assert_array_equal(maps[0], [[1, 0, 0], [0, 1, 0]])
    for a, b in zip(maps, calibrate.nudges(SIZE), strict=True):
        np.testing.assert_array_equal(a, b)
    corners = np.array([[0, 0, 1], [SIZE[0], 0, 1], [0, SIZE[1], 1], [*SIZE, 1]])
    for m in maps:
        assert np.abs(corners @ m.T - corners[:, :2]).max() < 0.1 * max(SIZE)


def _symmetric_basis(canonical: np.ndarray, deltas: np.ndarray) -> SliderBasis:
    base = fake_basis(np.random.default_rng(0))
    base.base = np.zeros((478, 3))
    base.base[:468] = canonical / 100
    base.deltas = deltas
    base.valid = np.arange(478) < 468
    return base


def test_mirroring_leaves_symmetric_data_unchanged(canonical):
    vertices, triangles = canonical
    pairs = calibrate.mirror_pairs(vertices)
    assert (pairs == np.arange(468)).sum() == 28  # the centre line
    rng = np.random.default_rng(1)
    deltas = np.zeros((5, 478, 3))
    half = rng.normal(scale=0.002, size=(5, 468, 3))
    deltas[:, :468] = (half + half[:, pairs] * [-1, 1, 1]) / 2
    basis = _symmetric_basis(vertices, deltas)
    same = calibrate.clean_basis(basis, vertices, triangles, basis.base, smoothing=0)
    np.testing.assert_allclose(same.deltas, deltas, atol=1e-15)

    lopsided = _symmetric_basis(vertices, deltas.copy())
    lopsided.deltas[:, :468] += rng.normal(scale=0.001, size=(5, 468, 3))
    before = lopsided.deltas.copy()
    cleaned = calibrate.clean_basis(lopsided, vertices, triangles, basis.base, smoothing=0)
    movements = cleaned.deltas[:, :468]
    np.testing.assert_allclose(movements, movements[:, pairs] * [-1, 1, 1], atol=1e-15)
    np.testing.assert_array_equal(lopsided.deltas, before)  # the input is left alone
    assert np.array_equal(basis.base, same.base)


def test_cleaning_takes_the_default_face_it_is_given(canonical):
    """Not the one of the basis being cleaned, whose default is an average of many detections."""
    vertices, triangles = canonical
    averaged = _symmetric_basis(vertices, np.zeros((5, 478, 3)))
    measured = averaged.base + 0.001
    out = calibrate.clean_basis(averaged, vertices, triangles, measured)
    np.testing.assert_array_equal(out.base, measured)
    assert out.base is not measured


def test_smoothing_keeps_a_uniform_movement_and_evens_out_noise(canonical):
    vertices, triangles = canonical
    deltas = np.zeros((5, 478, 3))
    deltas[0, :468, 1] = 0.001  # the whole face up
    deltas[1, :468, 1] = np.random.default_rng(2).normal(scale=0.001, size=468)
    basis = _symmetric_basis(vertices, deltas)
    out = calibrate.clean_basis(basis, vertices, triangles, basis.base).deltas
    np.testing.assert_allclose(out[0], deltas[0], atol=1e-15)
    assert out[1].std() < 0.75 * deltas[1].std()
    assert not out[:, 468:].any()  # irises stay unmeasured


def test_build_writes_the_measured_and_the_cleaned_data(tmp_path, monkeypatch):
    from face2sliders import cli
    from face2sliders.face_digestion import landmarks as landmarker_module
    from face2sliders.face_digestion import main as digestion
    from face2sliders.slider_basis import load_basis

    rng = np.random.default_rng(1)
    mesh = fake_basis(rng)
    mesh.valid = np.arange(478) < 468
    save_basis(mesh, tmp_path / "basis" / "young_adult_female.npz")
    folder, shots = calibrate.write_presets(mesh, tmp_path / "test3")
    true = rng.normal(scale=0.002, size=(5, 478, 2))
    _shoot(mesh, folder, shots, true)
    (folder / "cropped").mkdir()
    saved = {}
    for shot in shots:  # each "cropped picture" detects as its saved landmarks
        path = folder / "landmarks" / f"{shot.id}.face.json"
        picture = Image.new("RGB", (60, 60), (int(shot.id) * 20, 0, 0))
        picture.save(folder / "cropped" / f"{shot.id}.png")
        saved[int(shot.id) * 20] = path.read_text()

    class Result:
        def __init__(self, png: bytes):
            with Image.open(io.BytesIO(png)) as im:
                self.red = im.getpixel((30, 30))[0]

        def to_dict(self):
            """The saved landmarks, each point a little off in its own fixed way: detecting again
            doesn't give back a single detection's face."""
            import json

            face = json.loads(saved[self.red])
            off = np.random.default_rng(5).normal(scale=1e-3, size=(478, 3))
            face["landmarks"] = (np.array(face["landmarks"]) + off).tolist()
            return face

    class Landmarker:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(landmarker_module, "load_landmarker", lambda path: Landmarker())
    monkeypatch.setattr(digestion, "digest", lambda png, landmarker: Result(png))
    config_path = tmp_path / "config.toml"
    config_path.write_text(f'data_dir = "{tmp_path.as_posix()}"\n')
    config = Config(data_dir=tmp_path)
    ag = "young_adult_female"

    # An earlier version's build: no raw file, so nothing counts as cleaned.
    save_basis(mesh, game_basis_path(config, ag))
    assert cleaned_basis_path(config, ag) is None
    assert fit_basis_path(config, ag) == game_basis_path(config, ag)

    assert cli.main(["--config", str(config_path), "calibrate", "build", str(folder)]) == 0
    assert cleaned_basis_path(config, ag) == game_basis_path(config, ag)
    assert fit_basis_path(config, ag) == raw_game_basis_path(config, ag)  # fits stay as before
    raw = load_basis(raw_game_basis_path(config, ag))
    cleaned = load_basis(cleaned_basis_path(config, ag))
    expected = calibrate.build_game_basis(mesh, folder)[0]
    np.testing.assert_array_equal(raw.deltas, expected.deltas)
    assert not np.allclose(cleaned.deltas, raw.deltas)
    # The default face is the measured one, not the average of the nudged detections.
    np.testing.assert_array_equal(cleaned.base, raw.base)
    averaged = calibrate.build_game_basis(
        mesh, folder, calibrate.nudged_points(folder, lambda png: Result(png).to_dict())
    )[0]
    assert not np.allclose(averaged.base, raw.base)  # so the line above tests something
    assert Path(folder / "report.csv").is_file()
