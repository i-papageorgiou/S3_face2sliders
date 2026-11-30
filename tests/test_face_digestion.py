import io
import json
import threading
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image
from scipy.spatial.transform import Rotation

from face2sliders.config import load_config
from face2sliders.face_digestion import main as digestion
from face2sliders.face_digestion.main import (
    ImageError,
    check_face_landmarks,
    digest,
    load_image,
    validate_image,
)


def fake_result(
    faces: int = 1,
    width: float = 0.4,
    centre: tuple[float, float] = (0.5, 0.5),
    yaw: float = 0.0,
    blendshapes: dict[str, float] | None = None,
) -> SimpleNamespace:
    """A stand-in for a FaceLandmarkerResult: a square grid of points per face."""
    cx, cy = centre
    grid = np.linspace(-width / 2, width / 2, 5)
    points = [SimpleNamespace(x=cx + dx, y=cy + dy, z=0.0) for dx in grid for dy in grid]
    matrix = np.eye(4)
    matrix[:3, :3] = Rotation.from_euler("y", yaw, degrees=True).as_matrix()
    scores = [SimpleNamespace(category_name=k, score=v) for k, v in (blendshapes or {}).items()]
    return SimpleNamespace(
        face_landmarks=[points] * faces,
        facial_transformation_matrixes=[matrix] * faces,
        face_blendshapes=[scores] * faces,
    )


def codes(problems) -> list[str]:
    return [p.code for p in problems]


def png_bytes(width: int, height: int, **save_kwargs) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buf, format="PNG", **save_kwargs)
    return buf.getvalue()


def test_good_face_passes() -> None:
    assert check_face_landmarks(fake_result()) == []


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (fake_result(faces=0), ["no_face"]),
        (fake_result(faces=2), ["many_faces"]),
        (fake_result(width=0.1), ["face_small"]),
        (fake_result(centre=(0.85, 0.5)), ["off_centre"]),
        (fake_result(yaw=30), ["head_turned"]),
        (fake_result(blendshapes={"mouthSmileLeft": 0.8}), ["expression"]),
        (fake_result(blendshapes={"jawOpen": 0.1, "eyeBlinkRight": 0.2}), []),
    ],
)
def test_face_checks(result, expected) -> None:
    assert codes(check_face_landmarks(result)) == expected


def test_load_image_rejects_non_images() -> None:
    with pytest.raises(ImageError):
        load_image(b"not a picture")


def test_load_image_applies_exif_rotation() -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # orientation: rotate 90° clockwise
    rgb = load_image(png_bytes(400, 300, exif=exif))
    assert rgb.shape == (400, 300, 3)


def test_small_image_rejected() -> None:
    assert codes(validate_image(np.zeros((200, 800, 3), np.uint8))) == ["too_small"]


def test_digest_returns_landmarks(monkeypatch) -> None:
    monkeypatch.setattr(digestion, "detect", lambda _, rgb: fake_result())
    result = digest(png_bytes(400, 400), landmarker=None)
    assert result.ok
    assert len(result.landmarks) == 25
    assert result.pose["yaw"] == pytest.approx(0)


def test_server_round_trip(monkeypatch, tmp_path: Path) -> None:
    from face2sliders.face_digestion.server import make_server

    monkeypatch.setattr(digestion, "detect", lambda _, rgb: fake_result(faces=2))
    (tmp_path / "page.html").write_text("hello")
    server = make_server(landmarker=None, port=0, html_dir=tmp_path)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with urllib.request.urlopen(f"{base}/page.html") as res:
            assert res.read() == b"hello"
        req = urllib.request.Request(f"{base}/api/analyze", data=png_bytes(400, 400))
        with urllib.request.urlopen(req) as res:
            body = json.load(res)
        assert body["ok"] is False
        assert body["problems"][0]["code"] == "many_faces"
    finally:
        server.shutdown()
        server.server_close()


def test_server_saves_preset_thumbnail(tmp_path: Path) -> None:
    import base64

    from face2sliders.export.package import THUMB_TYPES, preset_key
    from face2sliders.face_digestion.server import make_server
    from face2sliders.slider_basis.dbpf import read_package_index

    server = make_server(landmarker=None, port=0, html_dir=tmp_path)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/api/preset"

    def post(thumbnail: str):
        body = {
            "name": "f2s_me",
            "region": "Head",
            "blends": [{"amount": 0.5, "instance": "7"}],
            "thumbnail": thumbnail,
        }
        return urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode()))

    try:
        with post(base64.b64encode(png_bytes(256, 256)).decode()) as res:
            (tmp_path / "out.package").write_bytes(res.read())
        for bad in ("not base64!", base64.b64encode(png_bytes(64, 64)).decode()):
            with pytest.raises(urllib.error.HTTPError) as err:
                post(bad)
            assert err.value.code == 400
    finally:
        server.shutdown()
        server.server_close()

    index = read_package_index(tmp_path / "out.package")
    assert len(index) == 1 + 3 * 12
    thumbs = [k for k in index if k.type in THUMB_TYPES.values()]
    assert {k.instance for k in thumbs} == {preset_key("f2s_me").instance}


def test_server_saves_preset_package(tmp_path: Path) -> None:
    from face2sliders.export.package import CBLN_TYPE, NOSE, cbln_bytes, preset_key
    from face2sliders.face_digestion.server import make_server
    from face2sliders.slider_basis.dbpf import ResourceKey, read_package_index, read_resource

    server = make_server(landmarker=None, port=0, html_dir=tmp_path)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/api/preset"

    def post(body: dict):
        req = urllib.request.Request(url, data=json.dumps(body).encode())
        return urllib.request.urlopen(req)

    blends = [
        {"amount": 0.5, "instance": "18224125503436700341"},
        {"amount": 0.25, "instance": "7"},
    ]
    try:
        with post({"name": "f2s_me_nose", "region": "Nose", "blends": blends}) as res:
            assert (
                res.headers["Content-Disposition"] == 'attachment; filename="f2s_me_nose.package"'
            )
            (tmp_path / "out.package").write_bytes(res.read())
        for bad in (
            {"name": "../x", "region": "Nose", "blends": blends},
            {"name": "ok", "region": "Ears", "blends": blends},
            {"name": "ok", "region": "Nose", "blends": []},
            {"name": "ok", "region": "Nose", "blends": [{"amount": 1, "instance": "-1"}]},
            {"name": "ok", "region": "Nose", "blends": [{"amount": -0.25, "instance": "7"}]},
        ):
            with pytest.raises(urllib.error.HTTPError) as err:
                post(bad)
            assert err.value.code == 400
    finally:
        server.shutdown()
        server.server_close()

    index = read_package_index(tmp_path / "out.package")
    key = preset_key("f2s_me_nose")
    assert list(index) == [key] and key.type == CBLN_TYPE
    face = 0x0358B08A
    expected = cbln_bytes(
        "f2s_me_nose",
        NOSE,
        [(0.5, ResourceKey(face, 0, 18224125503436700341)), (0.25, ResourceKey(face, 0, 7))],
    )
    assert read_resource(tmp_path / "out.package", index[key]) == expected


def test_real_model_finds_no_face_in_blank_image() -> None:
    model = load_config(env={}).landmarker_model
    if not model.is_file():
        pytest.skip("face landmarker model not downloaded")
    from face2sliders.face_digestion.landmarks import load_landmarker

    with load_landmarker(model) as landmarker:
        result = digest(png_bytes(400, 400), landmarker)
    assert codes(result.problems) == ["no_face"]
