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


def test_real_model_finds_no_face_in_blank_image() -> None:
    model = load_config(env={}).landmarker_model
    if not model.is_file():
        pytest.skip("face landmarker model not downloaded")
    from face2sliders.face_digestion.landmarks import load_landmarker

    with load_landmarker(model) as landmarker:
        result = digest(png_bytes(400, 400), landmarker)
    assert codes(result.problems) == ["no_face"]
