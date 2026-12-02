"""In-game calibration: presets, screenshot matching and cropping, and the game basis."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from face2sliders.eval import calibrate
from face2sliders.export.fpe_xml import EXTRA_PARTS, RESET_AMOUNT
from face2sliders.export.package import THUMB_GROUPS, THUMB_TYPES, preset_key
from face2sliders.slider_basis import ResourceKey, SliderBasis
from face2sliders.slider_basis.dbpf import read_package_index, read_resource

FACE_TYPE = 0x0358B08A
W, H = 1755, 1097
YF, YM = "young_adult_female", "young_adult_male"


def fake_basis(rng: np.random.Generator) -> SliderBasis:
    """A two-way slider that gets a half-strength check, a one-way slider, and the eyelashes."""
    return SliderBasis(
        age_gender=YF,
        base=rng.normal(scale=0.05, size=(478, 3)),
        deltas=rng.normal(scale=0.002, size=(5, 478, 3)),
        valid=np.ones(478, bool),
        names=["EyesApart", "EyesTogether", "NoseMass", "LashThick", "LashThin"],
        sliders=["EyeDistance", "EyeDistance", "NoseMass", "EyeLashThickness", "EyeLashThickness"],
        directions=[1, -1, 1, 1, -1],
        kinds=["bones", "bones", "morph", "morph", "morph"],
        regions=[0, 0, 0, 0, 0],
        keys=[ResourceKey(FACE_TYPE, 0, i + 1) for i in range(5)],
    )


def fake_male(rng: np.random.Generator) -> SliderBasis:
    """The same sliders without the eyelashes, as on the young adult male head."""
    f = fake_basis(rng)
    return SliderBasis(
        age_gender=YM,
        base=f.base * 1.05,
        deltas=f.deltas[:3],
        valid=f.valid,
        names=f.names[:3],
        sliders=f.sliders[:3],
        directions=f.directions[:3],
        kinds=f.kinds[:3],
        regions=f.regions[:3],
        keys=f.keys[:3],
    )


def _blends(path: Path, name: str) -> dict[int, float]:
    index = read_package_index(path)
    data = read_resource(path, index[preset_key(name)])
    pos = 8 + 2 * struct.unpack_from("<i", data, 4)[0]
    count = struct.unpack_from("<iiI", data, pos)[2]
    rows = [struct.unpack_from("<fQII", data, pos + 12 + 20 * i) for i in range(count)]
    return {instance: amount for amount, instance, _, _ in rows}


def test_presets_one_per_half_plus_default_and_checks(tmp_path):
    basis = fake_basis(np.random.default_rng(0))
    folder, shots = calibrate.write_presets(basis, tmp_path)
    assert folder == tmp_path / YF
    # Default, three halves (eyelashes left out), one half-strength check of EyeDistance +.
    assert [(s.id, s.kind, s.slider, s.masterController) for s in shots] == [
        ("000", "default", None, 0),
        ("001", "full", "EyeDistance", 256),
        ("002", "full", "EyeDistance", -256),
        ("003", "full", "NoseMass", 256),
        ("004", "half", "EyeDistance", 128),
    ]
    assert shots[1].name == "f2s_cal_YF_001_EyeDistance_pos"
    manifest = calibrate.load_manifest(folder)
    assert manifest["age_gender"] == YF
    assert [s["name"] for s in manifest["shots"]] == [s.name for s in shots]
    assert manifest["shots"][2]["face_instance"] == "0x0000000000000002"

    lash = 102 / 256  # EyeLashThickness −102, on its thin half (instance 5)
    package = folder / "presets" / f"{shots[2].name}.package"
    blends = _blends(package, shots[2].name)
    # Every other face part, the basis's and EXTRA_PARTS, is listed at the reset amount: in
    # effect 0, since the game skips entries at exactly 0.
    assert len(blends) == 5 + len(EXTRA_PARTS)
    r = RESET_AMOUNT
    assert {k: blends[k] for k in range(1, 6)} == pytest.approx(
        {2: 1.0, 5: lash, 1: r, 3: r, 4: r}, rel=1e-6
    )
    assert all(blends[k] == pytest.approx(r, rel=1e-6) for k in blends if k > 5)
    default = folder / "presets" / f"{shots[0].name}.package"
    blends = _blends(default, shots[0].name)
    assert {k: v for k, v in blends.items() if v > 2 * r} == pytest.approx({5: lash})
    # Every thumbnail size for every human age and gender.
    assert len(read_package_index(package)) == 1 + len(THUMB_GROUPS) * len(THUMB_TYPES)


def test_female_and_male_presets_stay_apart(tmp_path):
    rng = np.random.default_rng(0)
    female, f_shots = calibrate.write_presets(fake_basis(rng), tmp_path)
    male, m_shots = calibrate.write_presets(fake_male(rng), tmp_path)
    assert (female, male) == (tmp_path / YF, tmp_path / YM)
    assert calibrate.calibration_dirs(tmp_path) == [female, male]
    assert calibrate.calibration_dirs(male) == [male]
    # Same shots, distinct names (and so distinct preset IDs in game).
    assert [s.id for s in m_shots] == [s.id for s in f_shots]
    assert m_shots[1].name == "f2s_cal_YM_001_EyeDistance_pos"
    assert not {s.name for s in m_shots} & {s.name for s in f_shots}
    # The male head has no eyelash slider, so its presets hold nothing but the one half.
    blends = _blends(male / "presets" / f"{m_shots[3].name}.package", m_shots[3].name)
    assert {k: v for k, v in blends.items() if v > 2 * RESET_AMOUNT} == {3: 1.0}
    # The thumbnails say which Sim they are for.
    assert calibrate.label_png(m_shots[1], YM) != calibrate.label_png(f_shots[1], YF)


def test_match_screenshots(tmp_path):
    for name in ("000.png", "001 EyeDistance.PNG", "0012.png", "notes.txt", "003.jpg"):
        (tmp_path / name).write_bytes(b"")
    found, missing = calibrate.match_screenshots(tmp_path, ["000", "001", "002", "003"])
    assert {k: v.name for k, v in found.items()} == {
        "000": "000.png",
        "001": "001 EyeDistance.PNG",
        "003": "003.jpg",
    }
    assert missing == ["002"]
    (tmp_path / "000 again.png").write_bytes(b"")
    with pytest.raises(ValueError, match="Two screenshots"):
        calibrate.match_screenshots(tmp_path, ["000"])


def _face(width: int, height: int, box: tuple[float, float, float, float]) -> dict:
    """A digest of a ``width`` × ``height`` image whose face fills ``box`` (pixels)."""
    left, top, right, bottom = box
    xy = np.random.default_rng(0).uniform([left, top], [right, bottom], (478, 2))
    xy[0], xy[1] = (left, top), (right, bottom)
    landmarks = np.c_[xy / [width, height], np.zeros(478)]
    return {"ok": True, "image_size": [width, height], "landmarks": landmarks.tolist()}


def test_crop_and_digest(tmp_path):
    basis = fake_basis(np.random.default_rng(0))
    folder, _ = calibrate.write_presets(basis, tmp_path)
    shots = tmp_path / "shots"
    shots.mkdir()
    screen = (3024, 1964)  # a full-screen capture
    for sid in ("000", "001", "002"):
        Image.new("RGB", screen, "gray").save(shots / f"{sid}.png")
    Image.new("RGB", (1755, 1097), "gray").save(shots / "003.png")  # left full screen
    sizes = []

    def digest(png: bytes) -> dict:
        import io

        with Image.open(io.BytesIO(png)) as im:
            sizes.append(im.size)
        if im.size == screen:  # the default shot, whole: a 1000 × 1000 px face
            return _face(*screen, (1000, 400, 2000, 1400))
        call = len(sizes) - 1  # crops: 000, 001 (no face), 002 (chin at the edge), 003
        if call == 2:
            return {"ok": False, "image_size": list(im.size), "landmarks": []}
        face = _face(*im.size, (100, 100, 200, 200))
        if call == 3:
            face["landmarks"][152] = [0.5, 0.995, 0.0]
        return face

    report = calibrate.crop_and_digest(shots, folder, digest)
    # Test 2's framing around the 1000 px face found in the default shot.
    assert report.box == (630, 0, 2370, 1610)  # the top (400 − 530) clipped to the screen
    assert sizes[1:] == [(1740, 1610)] * 4
    assert report.missing == ["004"]
    assert report.unusable == ["001"]
    assert report.at_edge == ["002"]
    assert report.other_size == ["003"]
    assert (folder / "landmarks" / "000.face.json").is_file()
    assert (folder / "cropped" / "001.png").is_file()
    saved = json.loads((folder / "crop_box.json").read_text())
    assert saved == {"box": list(report.box), "screen": list(screen)}

    # A second run reuses the saved box, without finding the face again.
    sizes.clear()
    assert calibrate.crop_and_digest(shots, folder, digest).box == report.box
    assert screen not in sizes


def test_crop_needs_the_default_shot(tmp_path):
    folder, _ = calibrate.write_presets(fake_basis(np.random.default_rng(0)), tmp_path)
    shots = tmp_path / "shots"
    shots.mkdir()
    Image.new("RGB", (100, 100)).save(shots / "001.png")
    with pytest.raises(FileNotFoundError, match="default face shot 000"):
        calibrate.crop_and_digest(shots, folder, lambda png: {})


def _digest(points_px: np.ndarray) -> dict:
    """A face digest whose ``photo_points`` (y up) are ``points_px``."""
    z = np.zeros((len(points_px), 1))
    landmarks = np.c_[points_px[:, 0] / W, -points_px[:, 1] / H, z]
    return {"ok": True, "image_size": [W, H], "landmarks": landmarks.tolist()}


def _shoot(basis: SliderBasis, folder: Path, shots, true: np.ndarray, skip=()) -> np.ndarray:
    """Synthetic landmarks for each shot: the model's default face moved by ``true`` effects,
    seen through a scaled, turned and shifted camera. Returns the model's default face (2D)."""
    angle, scale, shift = 0.1, 4000.0, np.array([800.0, -400.0])
    rot = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    model0 = (basis.base + np.tensordot(calibrate.fixed_weights(basis), basis.deltas, 1))[:, :2]
    (folder / "landmarks").mkdir()
    for shot in shots:
        if shot.id in skip:
            continue
        points = model0.copy()
        if shot.half is not None:
            # The half-strength check is not proportional: 80% of the expected move.
            factor = 0.8 if shot.kind == "half" else 1.0
            points = points + factor * shot.weight * true[shot.half]
        path = folder / "landmarks" / f"{shot.id}.face.json"
        path.write_text(json.dumps(_digest(scale * points @ rot.T + shift)))
    return model0


def test_game_basis_recovers_the_measured_effects(tmp_path):
    rng = np.random.default_rng(1)
    basis = fake_basis(rng)
    folder, shots = calibrate.write_presets(basis, tmp_path)
    true = rng.normal(scale=0.002, size=(5, 478, 2))  # what the game "really" does
    model0 = _shoot(basis, folder, shots, true, skip={"003"})  # NoseMass: no usable shot

    game, checks, missing = calibrate.build_game_basis(basis, folder)
    valid = game.valid
    assert not valid[468:].any()  # irises left out
    np.testing.assert_allclose(game.base[valid, :2], model0[valid], atol=1e-9)
    assert not game.base[:, 2].any() and not game.deltas[..., 2].any()
    for half in (0, 1):
        np.testing.assert_allclose(game.deltas[half][valid, :2], true[half][valid], atol=1e-9)
    assert not game.deltas[2].any()  # not measured
    assert not game.deltas[3:].any()  # eyelashes: fixed, never measured
    assert missing == ["NoseMass +"]

    by_half = {(c.slider, c.direction): c for c in checks}
    assert set(by_half) == {("EyeDistance", 1), ("EyeDistance", -1)}
    assert by_half["EyeDistance", 1].linearity == pytest.approx(0.8)
    assert by_half["EyeDistance", -1].linearity is None
    report = calibrate.write_report(checks, folder / "report.csv")
    assert report.read_text().splitlines()[0].startswith("slider,direction")


def test_game_basis_rejects_another_age_gender(tmp_path):
    basis = fake_basis(np.random.default_rng(0))
    folder, _ = calibrate.write_presets(basis, tmp_path)
    with pytest.raises(ValueError, match="Manifest is for young_adult_female"):
        calibrate.build_game_basis(fake_male(np.random.default_rng(0)), folder)


def test_female_and_male_game_bases_are_compared(tmp_path):
    rng = np.random.default_rng(2)
    female, male = fake_basis(rng), fake_male(rng)
    true = rng.normal(scale=0.002, size=(5, 478, 2))
    true_male = true.copy()
    true_male[1] = -2 * true[1]  # EyeDistance −: the opposite way, twice as far, on the male
    games = {}
    for basis, effects in ((female, true), (male, true_male)):
        folder, shots = calibrate.write_presets(basis, tmp_path)
        _shoot(basis, folder, shots, effects)
        games[basis.age_gender] = calibrate.build_game_basis(basis, folder)[0]

    diff = calibrate.compare_bases(games[YF], games[YM])
    halves = {(h.slider, h.direction): h for h in diff.halves}
    assert set(halves) == {("EyeDistance", 1), ("EyeDistance", -1), ("NoseMass", 1)}
    assert halves["EyeDistance", -1].agreement == pytest.approx(-1)
    assert halves["EyeDistance", -1].size_ratio == pytest.approx(2)
    assert halves["NoseMass", 1].agreement == pytest.approx(1)
    assert diff.halves[0].slider == "EyeDistance"  # least alike first
    assert diff.default_faces > 0  # only the female default face carries the eyelash setting
    text = calibrate.format_difference(diff)
    assert text.startswith("young_adult_female vs young_adult_male")


def test_undrawn_band_is_found():
    image = np.full((50, 100, 3), 90, np.uint8)
    assert calibrate.undrawn_from(image) is None
    image[:, 70:] = 0
    assert calibrate.undrawn_from(image) == 70
    image[:, 98:] = 0
    image[:, 70:98] = 90
    assert calibrate.undrawn_from(image) is None  # 2 columns: too thin to count


def test_partly_drawn_shots_are_left_out(tmp_path):
    folder, _ = calibrate.write_presets(fake_basis(np.random.default_rng(0)), tmp_path)
    shots = tmp_path / "shots"
    shots.mkdir()
    for sid in ("000", "001", "002"):
        Image.new("RGB", (400, 300), "gray").save(shots / f"{sid}.png")
    # A shot taken before, now replaced by one where black covers the face.
    (folder / "landmarks").mkdir()
    (folder / "landmarks" / "001.face.json").write_text("{}")
    im = np.full((300, 400, 3), 128, np.uint8)
    im[:, 250:] = 0
    Image.fromarray(im).save(shots / "001.png")
    im[:, 250:] = 128
    im[:, 380:] = 0  # black right of the box only
    Image.fromarray(im).save(shots / "002.png")

    def digest(png: bytes) -> dict:
        return _face(100, 200, (10, 10, 90, 190))

    report = calibrate.crop_and_digest(shots, folder, digest, box=(100, 50, 300, 250))
    assert report.half_drawn == ["001"]
    assert not (folder / "landmarks" / "001.face.json").exists()
    assert (folder / "landmarks" / "002.face.json").is_file()


def test_brow_styles_measure_the_move_from_the_own_brows(tmp_path):
    from face2sliders.slider_basis.regions import REGIONS

    rng = np.random.default_rng(4)
    basis = fake_male(rng)
    model0 = basis.base[:, :2].copy()
    angle, scale, shift = 0.1, 4000.0, np.array([800.0, -400.0])
    rot = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])

    def save(folder: Path, sid: str, points: np.ndarray) -> None:
        (folder / "landmarks").mkdir(parents=True, exist_ok=True)
        path = folder / "landmarks" / f"{sid}.face.json"
        path.write_text(json.dumps(_digest(scale * points @ rot.T + shift)))

    calibration = tmp_path / "test3" / YM
    save(calibration, "000", model0)
    folder = tmp_path / "brows" / YM
    calibrate.write_brow_test(YM, folder, calibration)
    brows = list(REGIONS["eyebrows"])
    lift = np.zeros_like(model0)
    lift[brows, 1] = 0.001  # this style draws the brows 1 mm higher
    manifest = calibrate.load_manifest(folder)
    manifest["shots"] = [calibrate.brow_shot(YM, n) for n in range(3)]
    (folder / "manifest.json").write_text(json.dumps(manifest))
    save(folder, "000", model0)
    save(folder, "001", model0 + lift)
    save(folder, "002", model0)  # the same as the own brows

    styles, checks = calibrate.build_brow_styles(basis, folder)
    assert styles.labels == ["brow 1", "brow 2"] and styles.age_gender == YM
    valid = styles.valid
    np.testing.assert_allclose(styles.offsets[0][valid], lift[valid], atol=1e-9)
    np.testing.assert_allclose(styles.offsets[1][valid], 0, atol=1e-9)
    assert checks[0].brows_mm == pytest.approx(1.0) and checks[0].eyes_mm == pytest.approx(0)
    assert checks[0].brows_pct > 0 and checks[1].all_pct == pytest.approx(0, abs=1e-6)

    from face2sliders.slider_basis.brow_styles import load_brow_styles, save_brow_styles

    back = load_brow_styles(save_brow_styles(styles, tmp_path / "b.npz"))
    assert back.labels == styles.labels
    np.testing.assert_array_equal(back.offsets, styles.offsets)
