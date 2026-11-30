import io
import json
import threading
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from face2sliders.cli import main
from face2sliders.config import load_config
from face2sliders.face_digestion import main as digestion
from face2sliders.slider_basis import ResourceKey, SliderBasis, save_basis

FACE_TYPE = 0x0358B08A


def fake_basis(rng: np.random.Generator) -> SliderBasis:
    """Three FACE halves: one two-way slider and one one-way slider."""
    return SliderBasis(
        age_gender="young_adult_female",
        base=rng.normal(scale=0.05, size=(478, 3)),
        deltas=rng.normal(scale=0.002, size=(3, 478, 3)),
        valid=np.ones(478, bool),
        names=["HeadWide", "HeadThin", "NoseMass"],
        sliders=["HeadWidth", "HeadWidth", "NoseMass"],
        directions=[1, -1, 1],
        kinds=["morph"] * 3,
        regions=[0, 0, 0],
        keys=[ResourceKey(FACE_TYPE, 0, i + 1) for i in range(3)],
    )


def fake_detection(rng: np.random.Generator) -> SimpleNamespace:
    """478 landmarks spread over the middle of the photo, facing the camera."""
    xyz = np.c_[rng.uniform(0.3, 0.7, (478, 2)), rng.normal(scale=0.02, size=478)]
    points = [SimpleNamespace(x=x, y=y, z=z) for x, y, z in xyz]
    return SimpleNamespace(
        face_landmarks=[points], facial_transformation_matrixes=[np.eye(4)], face_blendshapes=[[]]
    )


def test_server_fit_matches_cli(monkeypatch, tmp_path: Path) -> None:
    from face2sliders.face_digestion.server import make_server

    rng = np.random.default_rng(0)
    save_basis(fake_basis(rng), tmp_path / "basis" / "young_adult_female.npz")
    config_path = tmp_path / "config.toml"
    config_path.write_text(f'data_dir = "{tmp_path.as_posix()}"\n')
    detection = fake_detection(rng)
    monkeypatch.setattr(digestion, "detect", lambda _, rgb: detection)

    photo = io.BytesIO()
    Image.new("RGB", (400, 400), "white").save(photo, format="PNG")
    server = make_server(None, port=0, html_dir=tmp_path, config=load_config(config_path))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/api/analyze"
    try:
        req = urllib.request.Request(f"{base}?name=me.face.json", data=photo.getvalue())
        with urllib.request.urlopen(req) as res:
            body = json.load(res)
        req = urllib.request.Request(f"{base}?age_gender=adult_male", data=photo.getvalue())
        with urllib.request.urlopen(req) as res:
            missing = json.load(res)
    finally:
        server.shutdown()
        server.server_close()

    assert body["ok"] and body["result_error"] is None
    # The same digest through `face2sliders fit` gives the same result, value for value.
    face = tmp_path / "me.face.json"
    face.write_text(json.dumps(body))
    out = tmp_path / "out.json"
    assert main(["--config", str(config_path), "fit", str(face), "-o", str(out)]) == 0
    assert body["result"] == json.loads(out.read_text())
    assert body["result"]["sliders"]
    assert body["result"]["fit"]["strength"] == 0.5  # young adult female's default, in both
    assert body["result"]["fit"]["tilt_deg"] == 0
    # The page's overfitting check is the error `fit --holdout 0.3` reports.
    assert (
        main(["--config", str(config_path), "fit", str(face), "--holdout", "0.3", "-o", str(out)])
        == 0
    )
    assert body["holdout_mm"] == json.loads(out.read_text())["fit"]["rms_holdout_mm"] > 0

    assert missing["result"] is None
    assert "convert --age-gender adult_male" in missing["result_error"]


def test_fit_prefers_the_game_basis(tmp_path: Path) -> None:
    from face2sliders.config import Config
    from face2sliders.conversion_fit.pipeline import basis_path, fit_basis_path, game_basis_path

    config = Config(data_dir=tmp_path)
    ag = "young_adult_male"
    assert fit_basis_path(config, ag) == basis_path(config, ag)  # nothing built: the mesh one
    save_basis(fake_basis(np.random.default_rng(0)), basis_path(config, ag))
    assert fit_basis_path(config, ag) == basis_path(config, ag)
    save_basis(fake_basis(np.random.default_rng(1)), game_basis_path(config, ag))
    assert fit_basis_path(config, ag) == game_basis_path(config, ag)


def test_bounded_solver_matches_lsq_linear() -> None:
    from scipy.optimize import lsq_linear

    from face2sliders.conversion_fit.fit import _bounded

    rng = np.random.default_rng(3)
    for _ in range(20):
        a = rng.normal(size=(60, 8))
        b = rng.normal(scale=3, size=60)  # large enough that some weights hit the upper bound
        h, q = a.T @ a + 0.1 * np.eye(8), a.T @ b - 0.05
        ours = _bounded(h, q, 1.0)
        aug = np.vstack([a, np.sqrt(0.1) * np.eye(8)])
        ref = lsq_linear(aug, np.r_[b, np.full(8, -0.05 / (2 * np.sqrt(0.1)))], bounds=(0, 1)).x
        assert ours @ h @ ours - 2 * q @ ours <= ref @ h @ ref - 2 * q @ ref + 1e-8
        assert np.all((ours >= 0) & (ours <= 1))


def test_fit_uses_every_slider_that_helps() -> None:
    """No cap: the fit finds the exact pair (A, B), though C alone is the best single slider."""
    from face2sliders.conversion_fit.fit import fit

    unit = np.zeros((4, 478, 3))
    for i in range(4):
        unit[i, i] = 0.001  # 1 mm along its own coordinate
    a, b, e = unit[0], unit[1], unit[2]
    deltas = np.stack([a, b, a + b + 0.3 * e])  # C = A + B plus a part nothing else cancels
    basis = SliderBasis(
        age_gender="young_adult_female",
        base=np.zeros((478, 3)),
        deltas=deltas,
        valid=np.ones(478, bool),
        names=["A", "B", "C"],
        sliders=["A", "B", "C"],
        directions=[1, 1, 1],
        kinds=["morph"] * 3,
        regions=[0, 0, 0],
        keys=[ResourceKey(FACE_TYPE, 0, i + 1) for i in range(3)],
    )
    target = a + 0.8 * b  # {A, B} fits exactly; C alone beats A or B alone
    result = fit(basis, target, l1=1e-6, l2=1e-6)
    np.testing.assert_allclose(result.weights, [1.0, 0.8, 0.0], atol=1e-3)
    assert result.rms_fit < 1e-3


def test_eyelashes_are_fixed_not_fitted() -> None:
    from face2sliders.config import Config
    from face2sliders.conversion_fit.mapping import fixed_weights
    from face2sliders.conversion_fit.pipeline import fit_face

    rng = np.random.default_rng(1)
    basis = SliderBasis(
        age_gender="young_adult_female",
        base=rng.normal(scale=0.05, size=(478, 3)),
        deltas=rng.normal(scale=0.002, size=(3, 478, 3)),
        valid=np.ones(478, bool),
        names=["EyesLashesThick", "EyesLashesThin", "NoseMass"],
        sliders=["EyeLashThickness", "EyeLashThickness", "NoseMass"],
        directions=[1, -1, 1],
        kinds=["morph"] * 3,
        regions=[0, 0, 0],
        keys=[ResourceKey(FACE_TYPE, 0, i + 1) for i in range(3)],
    )
    # A face whose eye shape thick lashes would explain: the fit must not use them for it.
    target = basis.base + 0.9 * basis.deltas[0] + 0.5 * basis.deltas[2]
    face = {"image_size": [1, 1], "landmarks": (target * [1, -1, -1]).tolist()}
    out, _ = fit_face(face, "me.jpg", basis, Config())
    lashes = [s for s in out["sliders"] if s["name"] == "EyeLashThickness"]
    assert len(lashes) == 1
    assert lashes[0]["masterController"] == -102 and lashes[0]["fixed"] is True
    assert lashes[0]["face_key"]["instance"] == f"0x{2:016X}"  # the thin half
    assert out["sliders"][-1] is lashes[0]  # fixed sliders come last
    assert all(not s["fixed"] for s in out["sliders"][:-1])

    no_lashes = SliderBasis(**{**basis.__dict__, "sliders": ["A", "A", "NoseMass"]})
    assert not fixed_weights(no_lashes).any()  # e.g. male Sims have no eyelash slider


def _unit_basis(deltas: np.ndarray, base: np.ndarray | None = None) -> SliderBasis:
    names = [f"S{i}" for i in range(len(deltas))]
    return SliderBasis(
        age_gender="young_adult_female",
        base=np.zeros((478, 3)) if base is None else base,
        deltas=deltas,
        valid=np.ones(478, bool),
        names=names,
        sliders=names,
        directions=[1] * len(deltas),
        kinds=["morph"] * len(deltas),
        regions=[0] * len(deltas),
        keys=[ResourceKey(FACE_TYPE, 0, i + 1) for i in range(len(deltas))],
    )


def test_strength_scales_the_fitted_values() -> None:
    from face2sliders.config import Config
    from face2sliders.conversion_fit import STRENGTH
    from face2sliders.conversion_fit.pipeline import fit_face

    rng = np.random.default_rng(6)
    base = np.zeros((478, 3))
    base[:, :2] = rng.normal(scale=0.05, size=(478, 2))
    deltas = np.zeros((1, 478, 3))
    deltas[0, :, :2] = rng.normal(scale=0.002, size=(478, 2))
    male = _unit_basis(deltas, base)
    male.age_gender = "young_adult_male"
    target = base + 0.8 * deltas[0]
    face = {"image_size": [1, 1], "landmarks": (target * [1, -1, -1]).tolist()}

    full, r_full = fit_face(face, "me.jpg", male, Config(), strength=1.0)
    half, r_half = fit_face(face, "me.jpg", male, Config())  # the male default
    assert STRENGTH["young_adult_male"] == 0.5 and half["fit"]["strength"] == 0.5
    assert r_full.weights[0] == pytest.approx(0.8, abs=0.02)
    assert r_half.weights[0] == pytest.approx(r_full.weights[0] / 2)
    # The reported error is that of the face made: half way, so larger.
    assert r_half.rms_fit > r_full.rms_fit
    assert (
        abs(half["sliders"][0]["masterController"] * 2 - full["sliders"][0]["masterController"])
        <= 1
    )
    female = _unit_basis(deltas, base)
    assert female.age_gender == "young_adult_female" and STRENGTH[female.age_gender] == 0.5
    assert fit_face(face, "me.jpg", female, Config())[0]["fit"]["strength"] == 0.5
    female.age_gender = "adult_female"  # no default of its own
    assert fit_face(face, "me.jpg", female, Config())[0]["fit"]["strength"] == 1.0


def test_depth_weight_0_ignores_depth() -> None:
    """A slider that would only fix the depth is not used when depth doesn't count."""
    from face2sliders.conversion_fit.fit import fit

    flat_move = np.zeros((478, 3))
    flat_move[:, 0] = 0.001
    depth_move = np.zeros((478, 3))
    depth_move[:, 2] = 0.001
    basis = _unit_basis(np.stack([flat_move, depth_move]))
    target = 0.5 * flat_move + 0.9 * depth_move
    np.testing.assert_allclose(fit(basis, target, l1=1e-6, l2=1e-6).weights, [0.5, 0.9], atol=1e-3)
    np.testing.assert_allclose(
        fit(basis, target, l1=1e-3, l2=1e-6, depth_weight=0).weights, [0.5, 0.0], atol=1e-3
    )


def test_region_weights_balance_the_regions() -> None:
    from face2sliders.conversion_fit.fit import REST_WEIGHT, region_weights
    from face2sliders.slider_basis.regions import REGIONS

    valid = np.ones(478, bool)
    valid[468:] = False  # irises
    w = region_weights(valid)
    assert w[valid].mean() == pytest.approx(1)
    assert not w[~valid].any()
    taken = np.zeros(478, bool)
    totals = []
    for ids in REGIONS.values():
        rows = np.zeros(478, bool)
        rows[ids] = True
        rows &= ~taken
        taken |= rows
        totals.append(w[rows].sum())
    np.testing.assert_allclose(totals, totals[0])
    assert w[valid & ~taken].sum() == pytest.approx(REST_WEIGHT * totals[0])


def test_halves_within_the_noise_are_left_out() -> None:
    from face2sliders.conversion_fit.fit import fit, half_effects

    rng = np.random.default_rng(3)
    strong = rng.normal(scale=0.001, size=(478, 3))  # about 1.7 mm RMS
    weak = rng.normal(scale=0.0001, size=(478, 3))  # about 0.17 mm RMS
    basis = _unit_basis(np.stack([strong, weak]))
    assert half_effects(basis)[1] < 0.3 < half_effects(basis)[0]
    target = 0.6 * strong + 1.0 * weak
    assert fit(basis, target, l1=1e-6, l2=1e-6).weights[1] > 0.9
    result = fit(basis, target, l1=1e-6, l2=1e-6, min_effect=0.3)
    assert result.weights[1] == 0 and result.below_noise == [1]
    assert result.weights[0] == pytest.approx(0.6, abs=0.02)


def test_align_raw_2d_recovers_a_2d_similarity() -> None:
    from face2sliders.conversion_fit.align import align_raw_2d

    rng = np.random.default_rng(4)
    base = np.zeros((478, 3))
    base[:, :2] = rng.normal(scale=0.05, size=(478, 2))
    basis = _unit_basis(np.zeros((1, 478, 3)), base)
    assert basis.flat
    angle = 0.3
    rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    points = np.c_[(base[:, :2] @ rotation.T) * 2400 + [500, -300], rng.normal(size=478)]
    target = align_raw_2d(points, basis)
    np.testing.assert_allclose(target, base, atol=1e-9)


def test_game_basis_is_fitted_in_2d() -> None:
    from face2sliders.config import Config
    from face2sliders.conversion_fit import NOISE_MM
    from face2sliders.conversion_fit.pipeline import fit_face

    rng = np.random.default_rng(5)
    base = np.zeros((478, 3))
    base[:, :2] = rng.normal(scale=0.05, size=(478, 2))
    deltas = np.zeros((2, 478, 3))
    deltas[0, :, :2] = rng.normal(scale=0.002, size=(478, 2))
    deltas[1, :, :2] = rng.normal(scale=0.00005, size=(478, 2))  # within the noise
    basis = _unit_basis(deltas, base)
    target = base + 0.5 * deltas[0]
    # The photo has depth; a game basis ignores it.
    face = {
        "image_size": [1, 1],
        "landmarks": (np.c_[target[:, :2], rng.normal(size=478)] * [1, -1, -1]).tolist(),
    }
    out, result = fit_face(face, "me.jpg", basis, Config(), strength=1.0)
    assert result.weights[0] == pytest.approx(0.5, abs=0.02)
    assert out["fit"]["basis"] == "game" and out["fit"]["depth_weight"] == 0
    assert out["fit"]["min_effect_mm"] == NOISE_MM and out["fit"]["below_noise"] == ["S1 +"]
    with pytest.raises(ValueError, match="mesh basis"):
        fit_face(face, "me.jpg", basis, Config(), strategy="offset")


def test_cap_bounds_every_slider() -> None:
    from face2sliders.conversion_fit.fit import fit

    rng = np.random.default_rng(7)
    deltas = rng.normal(scale=0.002, size=(3, 478, 3))
    basis = _unit_basis(deltas)
    far = basis.base + 0.9 * deltas[0] + 0.3 * deltas[1]
    full = fit(basis, far, l1=0, l2=1e-6)
    capped = fit(basis, far, l1=0, l2=1e-6, cap=0.5)
    assert full.weights[0] == pytest.approx(0.9, abs=0.02)
    assert capped.weights.max() <= 0.5 + 1e-9 and capped.weights[0] == pytest.approx(0.5, abs=1e-6)
    assert capped.rms_fit > full.rms_fit
    near = basis.base + 0.3 * deltas[0]  # already within the cap: unchanged
    np.testing.assert_allclose(
        fit(basis, near, l1=0, l2=1e-6, cap=0.5).weights, fit(basis, near, l1=0, l2=1e-6).weights
    )


@pytest.mark.parametrize("strength", [0.5, 1.5])
def test_cap_applies_after_strength(strength: float) -> None:
    from face2sliders.conversion_fit.fit import fit

    deltas = np.random.default_rng(8).normal(scale=0.002, size=(1, 478, 3))
    basis = _unit_basis(deltas)
    options = {"l1": 0, "l2": 1e-6, "strength": strength, "cap": 0.5}
    far = fit(basis, 1.8 * deltas[0], multiplier=2, **options)
    assert far.weights[0] == pytest.approx(0.5)  # the cap, not cap × strength
    near = fit(basis, 0.2 * deltas[0], multiplier=2, **options)  # within the cap: only scaled
    assert near.weights[0] == pytest.approx(0.2 * strength, abs=1e-3)
