"""Blind validation: presets under hidden letters, markers, rating sheets and scoring."""

from __future__ import annotations

import csv
import io
import json

import numpy as np
import pytest
from PIL import Image
from test_calibrate import YF, YM, _face, fake_male

from face2sliders.eval import calibrate, shoot, validation


def _result(basis, values: dict[str, int]) -> dict:
    sliders = []
    for name, mc in values.items():
        i = next(
            i
            for i, (s, d) in enumerate(zip(basis.sliders, basis.directions, strict=True))
            if s == name and d == (1 if mc > 0 else -1)
        )
        key = basis.keys[i]
        sliders.append(
            {
                "name": name,
                "masterController": mc,
                "weight": abs(mc) / 256,
                "fixed": False,
                "face_key": {
                    "type": f"0x{key.type:08X}",
                    "group": f"0x{key.group:08X}",
                    "instance": f"0x{key.instance:016X}",
                },
            }
        )
    return {"sliders": sliders, "fit": {}}


@pytest.fixture
def written(tmp_path):
    basis = fake_male(np.random.default_rng(0))
    calibration = tmp_path / "test3" / YM
    calibration.mkdir(parents=True)
    faces, photos, fits = {}, {}, {}
    for name in ("ann", "bob"):
        faces[name] = _face(400, 300, (100, 50, 300, 250))
        photos[name] = tmp_path / f"{name}.jpg"
        Image.new("RGB", (400, 300), "gray").save(photos[name])
        fits[name] = {
            v: _result(basis, {"EyeDistance": 200 - 40 * k})
            for k, v in enumerate(validation.VARIANTS)
        }
    out = tmp_path / "validation1" / YM
    shots = validation.write_validation(fits, faces, photos, basis, out, "validation1", calibration)
    return basis, out, shots


def test_versions_hide_behind_letters(written):
    basis, out, shots = written
    assert [s["id"] for s in shots] == [f"{k:03d}" for k in range(9)]
    assert shots[0]["kind"] == "default" and shots[0]["marker"] == calibrate.marker_id(YM, "000")
    manifest_text = (out / "manifest.json").read_text()
    for version in validation.VARIANTS:
        assert version not in manifest_text  # neither labels nor names give it away
    key = json.loads((out / "key.json").read_text())
    assert set(key) == {s["id"] for s in shots[1:]}
    for face in ("ann", "bob"):
        versions = {v["version"] for v in key.values() if v["face"] == face}
        assert versions == set(validation.VARIANTS)
    order = [[key[f"{k:03d}"]["version"] for k in range(1 + 4 * f, 5 + 4 * f)] for f in (0, 1)]
    assert order[0] != order[1]  # shuffled per face
    markers = [s["marker"] for s in shots[1:]]
    assert len(set(markers)) == 8 and all(625 <= m < 1000 for m in markers)
    assert len(list((out / "presets").glob("f2s_validation1_YM_*.package"))) == 8
    predicted = json.loads((out / "predicted.json").read_text())
    assert set(predicted) >= set(key) | {"ann default", "bob default"}


def test_validation_markers_are_read_and_checked(written):
    basis, out, shots = written
    assert calibrate.marker_shot(calibrate.validation_marker(YF, 3)) == (YF, "v3")
    assert calibrate.marker_shot(calibrate.validation_marker(YM, 0)) == (YM, "v0")
    session = shoot.Session(out, out.parent / "ss")
    thumb = calibrate._label(shots[5]["marker"], "005", "YM bob A", "#188038")
    other = calibrate._label(shots[1]["marker"], "001", "YM ann A", "#188038")
    canvas = Image.new("RGB", (600, 300), (110, 120, 130))
    canvas.paste(Image.open(io.BytesIO(thumb)).convert("RGB").resize((140, 140)), (20, 20))
    canvas.paste(Image.open(io.BytesIO(other)).convert("RGB").resize((120, 120)), (300, 30))
    assert session.identify(np.asarray(canvas))["id"] == "005"
    with pytest.raises(shoot.ShootError, match="young_adult_female"):
        female = calibrate._label(calibrate.validation_marker(YF, 0), "001", "YF", "#188038")
        canvas.paste(Image.open(io.BytesIO(female)).convert("RGB").resize((160, 160)), (20, 20))
        session.identify(np.asarray(canvas))


def test_ratings_are_unblinded_and_totalled(written):
    basis, out, shots = written
    key = json.loads((out / "key.json").read_text())
    letter_of = {(v["face"], v["version"]): v["letter"] for v in key.values()}
    with (out / "ratings.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["face", "A", "B", "C", "D", "notes"])
        for face, ranking in (
            ("ann", ["half", "cap128", "three_quarter", "full"]),
            ("bob", ["cap128", "half", "three_quarter", "full"]),
        ):
            ranks = {letter_of[(face, v)]: r + 1 for r, v in enumerate(ranking)}
            w.writerow([face] + [ranks[x] for x in "ABCD"] + [""])
    scores = {s.version: s for s in validation.score(out)}
    assert scores["half"].mean_rank == pytest.approx(1.5) and scores["half"].firsts == 1
    assert scores["cap128"].mean_rank == pytest.approx(1.5)
    assert scores["full"].mean_rank == 4 and scores["full"].firsts == 0
    assert validation.score(out)[-1].version == "full"
    assert "Best by eye" in validation.format_score(validation.score(out), YM)


def test_a_face_without_ranks_is_left_out_of_the_gap(written):
    basis, out, shots = written
    (out / "landmarks").mkdir()
    for s in shots[1:]:  # ann's shots match the photo, bob's don't
        box = (100, 50, 300, 250) if s["face"] == "ann" else (100, 50, 200, 250)
        (out / "landmarks" / f"{s['id']}.face.json").write_text(json.dumps(_face(400, 300, box)))
    (out / "ratings.csv").write_text("face,A,B,C,D,notes\nann,1,2,3,4,\nbob,,,,,excluded\n")
    scores = validation.score(out)
    assert [s.faces for s in scores] == [1] * 4
    assert all(s.mean_gap == pytest.approx(0, abs=1e-6) for s in scores)


def test_rating_sheets_show_the_photo_then_the_letters(written, tmp_path):
    basis, out, shots = written
    (out / "landmarks").mkdir()
    (out / "cropped").mkdir()
    (out / "landmarks" / "000.face.json").write_text(
        json.dumps(_face(400, 300, (110, 60, 290, 240)))
    )
    for s in shots[1:5]:  # only ann's shots are in
        Image.new("RGB", (200, 230), "white").save(out / "cropped" / f"{s['id']}.png")
        (out / "landmarks" / f"{s['id']}.face.json").write_text(
            json.dumps(_face(200, 230, (60, 60, 140, 170)))
        )
    sheets, ratings = validation.rating_sheets(out)
    assert [p.name for p in sheets] == ["ann.png"]
    with Image.open(sheets[0]) as im:
        assert im.width == 5 * 200 + 4 * 8  # photo + A–D
        assert im.height == 2 * (230 + 44)  # shots, then the overlays
        x, row = 200 + 8, 230 + 44  # shot A, second row
        assert im.getpixel((x + 100, 115)) == (255, 255, 255)
        mixed = im.getpixel((x + 100, row + 115))  # white shot under 65% grey photo
        assert all(165 < c < 180 for c in mixed)
        assert im.getpixel((100, row + 115)) == (250, 250, 250)  # nothing under the photo
    rows = list(csv.reader(ratings.open()))
    assert rows[0] == ["face", "A", "B", "C", "D", "notes"] and rows[1][0] == "ann"


def test_a_new_default_shot_keeps_each_faces_own(written, tmp_path):
    basis, out, shots = written
    session = shoot.Session(out, out)
    for name in ("000_ann.png", "000_default.png"):
        Image.new("RGB", (60, 40)).save(out / name)
    capture = tmp_path / "capture.png"
    Image.new("RGB", (60, 40), "white").save(capture)
    path, retaken = session.keep(capture, (60, 40), session.shots["000"])
    assert path.name == "000_default.png" and retaken
    assert (out / "000_ann.png").is_file()


def test_a_seed_reorders_the_letters(written, tmp_path):
    basis, out, shots = written
    faces = {n: _face(400, 300, (100, 50, 300, 250)) for n in ("ann", "bob")}
    fits = {
        n: {v: _result(basis, {"EyeDistance": 100}) for v in validation.VARIANTS} for n in faces
    }

    def key(folder, seed):
        target = tmp_path / folder / YM
        validation.write_validation(fits, faces, {}, basis, target, folder, tmp_path, seed=seed)
        return json.loads((target / "key.json").read_text())

    assert key("a", 7) == key("b", 7)
    assert any(key("c", s) != key("a", 7) for s in (8, 9, 10))


def test_a_folder_with_ranks_is_not_rewritten(written):
    basis, out, shots = written
    (out / "ratings.csv").write_text("face,A,B,C,D,notes\nann,1,2,3,4,\n")
    before = (out / "key.json").read_text()
    with pytest.raises(ValueError, match="ratings.csv"):
        validation.write_validation({}, {}, {}, basis, out, "validation1", out, seed=5)
    assert (out / "key.json").read_text() == before
    assert len(list((out / "presets").glob("f2s_validation1_YM_*.package"))) == 8
