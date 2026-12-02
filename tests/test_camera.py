"""The camera terms: a head turn or a closer camera is not read as face shape."""

from __future__ import annotations

import json

import numpy as np
import pytest

from face2sliders.cli import main
from face2sliders.config import Config
from face2sliders.conversion_fit import CAMERA_PENALTY
from face2sliders.conversion_fit.align import CAMERA_REFERENCE_CM, CAMERA_TERMS, camera_directions
from face2sliders.conversion_fit.fit import fit
from face2sliders.conversion_fit.pipeline import fit_face
from face2sliders.slider_basis import ResourceKey, SliderBasis, canonical_face, save_basis

CONFIG = Config()


@pytest.fixture(scope="module")
def head() -> np.ndarray:
    """MediaPipe's average face, (468, 3) centimetres, centred."""
    canonical, _ = canonical_face(CONFIG.landmarker_model)
    return canonical - canonical.mean(0)


def sim_basis(head: np.ndarray) -> SliderBasis:
    """A game basis whose default face is the average face seen from far away, with two sliders
    that overlap what a head turn does: one moves the middle of the face up, one sideways."""
    base = np.zeros((478, 3))
    base[:468, :2] = head[:, :2] / 100
    deltas = np.zeros((2, 478, 3))
    bump = np.exp(-(head[:, 0] ** 2 + (head[:, 1] + 2) ** 2) / 18)
    deltas[0, :468, 1] = 0.006 * bump
    deltas[1, :468, 0] = 0.006 * bump
    valid = np.arange(478) < 468
    return SliderBasis(
        age_gender="young_adult_female",
        base=base,
        deltas=deltas,
        valid=valid,
        names=["MiddleUp", "MiddleRight"],
        sliders=["MiddleUp", "MiddleRight"],
        directions=[1, 1],
        kinds=["morph"] * 2,
        regions=[0, 0],
        keys=[ResourceKey(0x0358B08A, 0, i + 1) for i in range(2)],
    )


def photo(head: np.ndarray, basis: SliderBasis, up=0.0, right=0.0, distance_cm=None) -> dict:
    """The digest of a photo of the Sim face wearing slider values 0.5 and 0.3, its head turned
    by ``up`` and ``right`` degrees, seen from ``distance_cm`` (None: from far away)."""
    shape = head.copy()
    shape[:, :2] += 100 * np.tensordot([0.5, 0.3], basis.deltas[:, :468, :2], 1)
    x, y, z = shape.T
    a, b = np.radians(up), np.radians(right)
    y, z = y * np.cos(a) + z * np.sin(a), -y * np.sin(a) + z * np.cos(a)  # chin up
    x, z = x * np.cos(b) + z * np.sin(b), -x * np.sin(b) + z * np.cos(b)  # nose to the right
    grow = 1 if distance_cm is None else distance_cm / (distance_cm - z)
    points = np.zeros((478, 3))
    points[:468, 0], points[:468, 1] = x * grow * 20 + 500, y * grow * 20 - 600
    return {"ok": True, "image_size": [1, 1], "landmarks": (points * [1, -1, -1]).tolist()}


def values(face: dict, basis: SliderBasis, **options):
    options = {"l1": 1e-3, "l2": 1e-3, "strength": 1.0, **options}  # recover the full values
    out, result = fit_face(face, "me.jpg", basis, CONFIG, **options)
    return result.weights, out["fit"]


@pytest.mark.parametrize("turn", [{"up": 3}, {"up": -3}, {"right": 3}, {"right": -3}])
def test_a_turned_head_gives_the_same_sliders(head, turn):
    basis = sim_basis(head)
    straight, _ = values(photo(head, basis), basis, camera=True)
    np.testing.assert_allclose(straight, [0.5, 0.3], atol=0.02)
    turned, summary = values(photo(head, basis, **turn), basis, camera=True)
    np.testing.assert_allclose(turned, straight, atol=0.04)
    # Without the camera terms the turn is read as face shape.
    plain, no_camera = values(photo(head, basis, **turn), basis, camera=False)
    assert np.abs(plain - straight).max() > 3 * np.abs(turned - straight).max()
    assert "camera" not in no_camera
    ((direction, degrees),) = turn.items()
    assert summary["camera"][f"{direction}_deg"] == pytest.approx(degrees, abs=0.5)
    other = "right_deg" if direction == "up" else "up_deg"
    assert summary["camera"][other] == pytest.approx(0, abs=0.5)
    assert summary["rms_fit_mm"] < no_camera["rms_fit_mm"]


def test_a_closer_camera_is_recovered_as_closeness(head):
    basis = sim_basis(head)
    weights, summary = values(photo(head, basis, distance_cm=60), basis, camera=True)
    expected = CAMERA_REFERENCE_CM / 60
    assert summary["camera"]["closeness"] == pytest.approx(expected, rel=0.15)
    np.testing.assert_allclose(weights, [0.5, 0.3], atol=0.05)
    far = values(photo(head, basis), basis, camera=True)[1]
    assert far["camera"]["closeness"] == pytest.approx(0, abs=0.05)


def test_camera_directions_move_only_what_a_photo_shows(head):
    basis = sim_basis(head)
    canonical, _ = canonical_face(CONFIG.landmarker_model)
    moves = camera_directions(basis.base, basis, canonical)
    assert moves.shape == (len(CAMERA_TERMS), 478, 3) and set(CAMERA_PENALTY) == set(CAMERA_TERMS)
    assert not moves[..., 2].any() and not moves[:, ~basis.valid].any()
    up = moves[CAMERA_TERMS.index("up_deg"), :468]
    nose, ear = 1, 234  # the nose tip sticks out further than the side of the face
    assert not up[:, 0].any() and up[nose, 1] > 0 > up[ear, 1]


def test_nuisance_is_folded_out_exactly():
    """The closed form agrees with solving for the weights and the nuisance amounts together."""
    rng = np.random.default_rng(2)
    basis = sim_basis(rng.normal(scale=5, size=(468, 3)))
    basis.deltas = rng.normal(scale=0.002, size=(2, 478, 3))
    nuisance = rng.normal(scale=0.001, size=(1, 478, 3))
    target = basis.base + 0.4 * basis.deltas[0] + 0.6 * basis.deltas[1] + 2.0 * nuisance[0]
    penalty = np.array([3.0])
    result = fit(basis, target, l1=0, l2=1e-9, nuisance=nuisance, nuisance_penalty=penalty)
    moves = np.concatenate([basis.deltas, nuisance])[:, basis.valid] * 1000
    a = moves.reshape(3, -1).T
    b = ((target - basis.base)[basis.valid] * 1000).ravel()
    joint = np.linalg.solve(a.T @ a + np.diag([0, 0, penalty[0]]), a.T @ b)
    np.testing.assert_allclose(np.r_[result.weights, result.nuisance], joint, rtol=1e-6)
    with pytest.raises(ValueError, match="penalty above 0"):
        fit(basis, target, nuisance=nuisance)


def test_camera_penalty_can_hold_terms_at_0(head):
    basis = sim_basis(head)
    face = photo(head, basis, up=3)
    held = {"up_deg": 1e9, "right_deg": 1e9, "closeness": 1e9}
    pinned, summary = values(face, basis, camera=True, camera_penalty=held)
    assert all(abs(summary["camera"][term]) < 0.01 for term in held)
    assert abs(summary["camera"]["shift_y_mm"]) > 0.01  # the 2D line-up stays free
    corrected, _ = values(face, basis, camera=True)
    assert np.abs(pinned - corrected).max() > 0.02  # without the turn term, it reads as shape
    assert CAMERA_PENALTY["up_deg"] < 1  # the shared defaults are untouched
    with pytest.raises(ValueError, match="needs camera=True"):
        values(face, basis, camera_penalty=held)
    with pytest.raises(ValueError, match="Unknown camera terms"):
        values(face, basis, camera=True, camera_penalty={"up": 1.0})


def test_camera_terms_need_a_game_basis(head, tmp_path, capsys):
    mesh = sim_basis(head)
    mesh.base[:468, 2] = head[:, 2] / 100
    with pytest.raises(ValueError, match="game basis"):
        fit_face(photo(head, mesh), "me.jpg", mesh, CONFIG, camera=True)
    face = tmp_path / "me.face.json"
    face.write_text(json.dumps(photo(head, mesh)))
    save_basis(mesh, tmp_path / "mesh.npz")
    assert main(["fit", str(face), "--basis", str(tmp_path / "mesh.npz"), "--camera"]) == 1
    assert "--camera needs a game basis" in capsys.readouterr().err

    save_basis(sim_basis(head), tmp_path / "game.npz")
    face.write_text(json.dumps(photo(head, mesh, up=3)))
    out = tmp_path / "out.json"
    options = ["--basis", str(tmp_path / "game.npz"), "--camera", "-o", str(out)]
    assert main(["fit", str(face), *options]) == 0
    assert set(json.loads(out.read_text())["fit"]["camera"]) == set(CAMERA_TERMS)
    assert "chin raised relative to the game's view +" in capsys.readouterr().err
