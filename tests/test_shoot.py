"""Screenshot helper: finding the applied preset, filing shots, window choice (no game, no keys)."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image
from test_calibrate import YF, YM, fake_basis, fake_male

from face2sliders.eval import calibrate, shoot
from face2sliders.export.package import thumbnail_pngs

SCREEN = (1755, 1097)


@pytest.fixture
def test_dir(tmp_path) -> Path:
    folder, _ = calibrate.write_presets(fake_basis(np.random.default_rng(0)), tmp_path / "test3")
    return folder


def thumbnail(shot: calibrate.Shot, age_gender: str) -> Image.Image:
    """The 128 px thumbnail the game reads, as an RGB image."""
    png = thumbnail_pngs(calibrate.label_png(shot, age_gender))[128]
    return Image.open(io.BytesIO(png)).convert("RGB")


def cas_capture(thumbs: list[Image.Image], hovered: int | None, size: int = 75) -> np.ndarray:
    """A grey window with a 3-column preset grid; ``hovered`` is drawn 10% larger with a white
    frame, as CAS draws the preset under the mouse."""
    canvas = Image.new("RGB", SCREEN, (110, 120, 130))
    for k, im in enumerate(thumbs):
        x, y = 150 + (k % 3) * (size + 12), 130 + (k // 3) * (size + 12)
        if k == hovered:
            big = round(size * 1.1)
            framed = Image.new("RGB", (big + 6, big + 6), "white")
            framed.paste(im.resize((big, big), Image.Resampling.BILINEAR), (3, 3))
            canvas.paste(framed, (x - 6, y - 6))
        else:
            canvas.paste(im.resize((size, size), Image.Resampling.BILINEAR), (x, y))
    return np.asarray(canvas)


def grid(age_gender: str, basis) -> tuple[list[calibrate.Shot], list[Image.Image]]:
    shots = calibrate.plan(basis)
    return shots, [thumbnail(s, age_gender) for s in shots]


@pytest.mark.parametrize("size", [45, 75, 100])
def test_the_enlarged_preset_is_found(size):
    shots, thumbs = grid(YF, fake_basis(np.random.default_rng(0)))
    for hovered in range(len(shots)):
        found = shoot.find_markers(cas_capture(thumbs, hovered, size))
        assert len(found) == len(shots)
        assert calibrate.marker_shot(shoot.chosen(found).number) == (YF, shots[hovered].id)


def test_no_preset_clearly_larger_is_refused():
    _, thumbs = grid(YF, fake_basis(np.random.default_rng(0)))
    with pytest.raises(shoot.ShootError, match="No preset is drawn larger"):
        shoot.chosen(shoot.find_markers(cas_capture(thumbs, None)))
    with pytest.raises(shoot.ShootError, match="Only one"):
        shoot.chosen(shoot.find_markers(cas_capture(thumbs[:1], 0)))
    with pytest.raises(shoot.ShootError, match="No preset thumbnail"):
        shoot.chosen(shoot.find_markers(np.zeros((200, 200, 3), np.uint8)))


def test_markers_tell_female_from_male():
    assert calibrate.marker_id(YF, "004") == 4
    assert calibrate.marker_id(YM, "004") == calibrate.MARKER_BLOCK + 4
    assert calibrate.marker_shot(calibrate.MARKER_BLOCK + 4) == (YM, "004")
    assert calibrate.marker_shot(249) == (YM, "124")
    assert calibrate.marker_shot(10_000) is None
    shot = calibrate.plan(fake_basis(np.random.default_rng(0)))[1]
    assert calibrate.label_png(shot, YM) != calibrate.label_png(shot, YF)


def fake_capture(image: np.ndarray):
    def capture(path: Path) -> tuple[int, int]:
        Image.fromarray(image).save(path)
        return image.shape[1], image.shape[0]

    return capture


def test_shots_are_filed_by_the_recognised_preset(test_dir, tmp_path):
    out = tmp_path / "ss"
    session = shoot.Session(test_dir, out)
    shots, thumbs = grid(YF, fake_basis(np.random.default_rng(0)))
    assert session.remaining() == [s.id for s in shots]

    # Out of order: 003 first, then 001, then 003 again (a retake).
    shot, retaken = shoot.take(session, fake_capture(cas_capture(thumbs, 3)))
    assert (shot["id"], retaken) == ("003", False)
    shot, retaken = shoot.take(session, fake_capture(cas_capture(thumbs, 1)))
    assert (shot["id"], retaken) == ("001", False)
    shot, retaken = shoot.take(session, fake_capture(cas_capture(thumbs, 3)))
    assert (shot["id"], retaken) == ("003", True)
    assert sorted(p.name for p in out.iterdir()) == [
        "001_EyeDistance_+256.png",
        "003_NoseMass_+256.png",
    ]
    assert session.remaining() == ["000", "002", "004"]
    assert shoot.spoken(shot, True, 3) == "3 again, 3 to go"

    # Nothing is filed when the preset can't be told.
    with pytest.raises(shoot.ShootError):
        shoot.take(session, fake_capture(cas_capture(thumbs, None)))
    assert len(list(out.iterdir())) == 2

    # A later run keeps the shots already taken.
    assert shoot.Session(test_dir, out).remaining() == ["000", "002", "004"]


def test_wrong_sim_and_wrong_size_are_refused(test_dir, tmp_path):
    session = shoot.Session(test_dir, tmp_path / "ss")
    _, male = grid(YM, fake_male(np.random.default_rng(0)))
    with pytest.raises(shoot.ShootError, match="young_adult_male preset"):
        shoot.take(session, fake_capture(cas_capture(male, 1)))

    _, thumbs = grid(YF, fake_basis(np.random.default_rng(0)))
    shoot.take(session, fake_capture(cas_capture(thumbs, 0)))
    smaller = np.ascontiguousarray(cas_capture(thumbs, 1)[:900, :1400])
    with pytest.raises(shoot.ShootError, match="1400 × 900 px"):
        shoot.take(session, fake_capture(smaller))
    assert session.remaining()[0] == "001"  # not filed


def test_all_done_is_spoken():
    assert shoot.spoken({"id": "115"}, False, 0) == "115, all done"
    assert shoot.spoken({"id": "007"}, False, 12) == "7, 12 to go"


def test_other_pictures_in_the_test_folder_are_ignored(test_dir):
    Image.new("RGB", (10, 10)).save(test_dir / "comparison.png")
    session = shoot.Session(test_dir, test_dir)
    assert session.size is None  # not taken for the size every shot must have
    _, thumbs = grid(YF, fake_basis(np.random.default_rng(0)))
    shot, _ = shoot.take(session, fake_capture(cas_capture(thumbs, 1)))
    assert (test_dir / shoot.file_name(shot)).is_file()
    assert (test_dir / "comparison.png").is_file()


def test_file_names_start_with_the_number_the_crop_step_reads(test_dir, tmp_path):
    shots = calibrate.load_manifest(test_dir)["shots"]
    names = [shoot.file_name(s) for s in shots]
    assert names[:3] == ["000_default.png", "001_EyeDistance_+256.png", "002_EyeDistance_-256.png"]
    for name in names:
        (tmp_path / name).write_bytes(b"")
    found, missing = calibrate.match_screenshots(tmp_path, [s["id"] for s in shots])
    assert not missing and {p.name for p in found.values()} == set(names)


def test_find_window_takes_the_games_largest(monkeypatch):
    windows = [
        {"id": 1, "owner": "Firefox", "bounds": {"Width": 1512, "Height": 949}},
        {"id": 7, "owner": "The Sims 3", "bounds": {"Width": 300, "Height": 200}},
        {"id": 9, "owner": "The Sims 3", "bounds": {"Width": 1755, "Height": 1097}},
    ]
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=json.dumps(windows))
    )
    assert shoot.find_window(shoot.list_windows()).id == 9
    with pytest.raises(shoot.ShootError, match="Start the game"):
        shoot.find_window(shoot.list_windows(), owner="Nothing")


def test_failed_capture_points_to_screen_recording(monkeypatch, tmp_path):
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1, stderr="no permission")
    )
    with pytest.raises(shoot.ShootError, match="Screen Recording"):
        shoot.capture_window(9, tmp_path / "x.png")


def test_permission_messages_name_the_host_app(monkeypatch):
    monkeypatch.setenv("TERM_PROGRAM", "vscode")
    assert shoot.host_app() == "Visual Studio Code"
    monkeypatch.setenv("TERM_PROGRAM", "Apple_Terminal")
    assert shoot.host_app() == "Terminal"
    monkeypatch.delenv("TERM_PROGRAM")
    assert shoot.host_app() == "the app this command runs in"


def test_partly_drawn_captures_are_taken_again(test_dir, tmp_path):
    session = shoot.Session(test_dir, tmp_path / "ss")
    _, thumbs = grid(YF, fake_basis(np.random.default_rng(0)))
    whole = cas_capture(thumbs, 2)
    half = whole.copy()
    half[:, 900:] = 0  # the game hadn't drawn past x = 900 yet
    frames = [half, half, whole]

    def capture(path: Path) -> tuple[int, int]:
        return fake_capture(frames.pop(0))(path)

    shot, _ = shoot.take(session, capture, wait=0)
    assert shot["id"] == "002" and not frames

    with pytest.raises(shoot.ShootError, match="finished drawing"):
        shoot.take(session, fake_capture(half), tries=3, wait=0)
    assert session.remaining() == ["000", "001", "003", "004"]


def test_partly_drawn_saved_shots_are_still_to_take(test_dir, tmp_path):
    out = tmp_path / "ss"
    out.mkdir()
    shots = calibrate.load_manifest(test_dir)["shots"]
    image = np.full((300, 400, 3), 128, np.uint8)
    for s in shots:
        Image.fromarray(image).save(out / shoot.file_name(s))
    image[:, 250:] = 0  # black over the face
    Image.fromarray(image).save(out / shoot.file_name(shots[1]))
    image[:, 250:] = 128
    image[:, 380:] = 0  # black right of the face only
    Image.fromarray(image).save(out / shoot.file_name(shots[2]))
    (test_dir / calibrate.CROP_FILE).write_text(json.dumps({"box": [100, 50, 300, 250]}))

    session = shoot.Session(test_dir, out)
    assert session.remaining() == ["001"]
    path = tmp_path / "capture.png"
    Image.new("RGB", (400, 300), "gray").save(path)
    assert session.keep(path, (400, 300), shots[1])[1] is True
    assert session.remaining() == []


def test_retakes_come_in_the_order_first_taken(test_dir, tmp_path):
    import os

    out = tmp_path / "ss"
    out.mkdir()
    shots = calibrate.load_manifest(test_dir)["shots"]
    image = np.full((300, 400, 3), 128, np.uint8)
    image[:, 200:] = 0  # every shot partly drawn
    for k, sid in enumerate(["003", "000", "004", "001"]):  # the grid order in game
        path = out / shoot.file_name(next(s for s in shots if s["id"] == sid))
        Image.fromarray(image).save(path)
        os.utime(path, (1000 + k, 1000 + k))
    assert shoot.Session(test_dir, out).remaining() == ["003", "000", "004", "001", "002"]
    assert shoot.spoken({"id": "074"}, True, 23, "031") == "74 again, 23 to go, next 31"


def test_fit_test_presets_are_recognised(tmp_path):
    basis = fake_basis(np.random.default_rng(0))
    shot = calibrate.plan(basis)[1]
    result = calibrate.preset_result(basis, shot)
    result["fit"] = {"basis": "game", "below_noise": []}
    folder = tmp_path / "test4" / YF
    shots = calibrate.write_fit_test({"game": result, "mesh": result}, basis, folder, "test4")
    assert [s["marker"] for s in shots] == [0, 117, 118]
    assert len(list((folder / "presets").glob("f2s_test4_YF_00?_*.package"))) == 2
    assert not (folder / "presets" / f"{shots[0]['name']}.package").exists()  # calibration's

    def thumb(marker: int, number: str) -> Image.Image:
        png = thumbnail_pngs(calibrate._label(marker, number, "YF test4", "#188038"))[128]
        return Image.open(io.BytesIO(png)).convert("RGB")

    # The test's presets sit in the game next to every calibration preset.
    _, cal_thumbs = grid(YF, basis)
    thumbs = cal_thumbs + [thumb(117, "001"), thumb(118, "002")]
    out = tmp_path / "ss"
    session = shoot.Session(folder, out)
    assert shoot.take(session, fake_capture(cas_capture(thumbs, len(thumbs) - 1)))[0]["id"] == "002"
    assert shoot.take(session, fake_capture(cas_capture(thumbs, 0)))[0]["id"] == "000"
    with pytest.raises(shoot.ShootError, match="no preset with marker 1"):
        shoot.take(session, fake_capture(cas_capture(thumbs, 1)))
    assert sorted(p.name for p in out.iterdir()) == ["000_default.png", "002_mesh.png"]
    with pytest.raises(ValueError, match="at most 8"):
        calibrate.fit_marker(YF, 8)


def test_camera_check_of_a_fit_tests_default_shot(tmp_path):
    from test_calibrate import _face

    basis = fake_basis(np.random.default_rng(0))
    calibration = tmp_path / "test3" / YF
    (calibration / "landmarks").mkdir(parents=True)
    reference = _face(400, 300, (100, 50, 300, 250))
    (calibration / "landmarks" / "000.face.json").write_text(json.dumps(reference))
    folder = tmp_path / "test4" / YF
    calibrate.write_fit_test({}, basis, folder, "test4", calibration)
    shot = tmp_path / "000.png"
    Image.new("RGB", (400, 300), "gray").save(shot)
    assert calibrate.camera_difference(shot, folder, lambda png: reference) is None  # no box
    (folder / calibrate.CROP_FILE).write_text(json.dumps({"box": [0, 0, 400, 300]}))
    assert calibrate.camera_difference(shot, folder, lambda png: reference) == pytest.approx(0)
    moved = json.loads(json.dumps(reference))
    for point in moved["landmarks"][:200]:
        point[1] += 0.02
    assert calibrate.camera_difference(shot, folder, lambda png: moved) > calibrate.CAMERA_MOVED
    assert shoot.camera_message(0.2)[1] == "camera matches"
    assert shoot.camera_message(2.0)[1] == "camera moved"


def test_brow_shots_are_filed_in_order(tmp_path):
    calibration = tmp_path / "test3" / YM
    calibration.mkdir(parents=True)
    folder = tmp_path / "brows" / YM
    calibrate.write_brow_test(YM, folder, calibration)
    out = tmp_path / "shots" / YM
    session = shoot.SequenceSession(folder, out)
    grey = np.full((300, 400, 3), 120, np.uint8)
    taken = [shoot.take(session, fake_capture(grey), wait=0)[0] for _ in range(3)]
    assert [(s["id"], s["kind"], s["label"]) for s in taken] == [
        ("000", "default", "own brows"),
        ("001", "brow", "brow 1"),
        ("002", "brow", "brow 2"),
    ]
    assert sorted(p.name for p in out.iterdir()) == [
        "000_default.png",
        "001_brow.png",
        "002_brow.png",
    ]
    # Right Command: the next press replaces the last shot instead of adding one.
    session.again()
    shot, retaken = shoot.take(session, fake_capture(grey), wait=0)
    assert shot["id"] == "002" and retaken
    assert [s["id"] for s in calibrate.load_manifest(folder)["shots"]] == ["000", "001", "002"]
    # A new run carries on after the last shot.
    assert shoot.SequenceSession(folder, out).next_shot()["id"] == "003"
