import io
import json
import threading
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import numpy as np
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

    assert missing["result"] is None
    assert "convert --age-gender adult_male" in missing["result_error"]
