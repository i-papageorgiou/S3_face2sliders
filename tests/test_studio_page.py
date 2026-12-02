"""CAS Studio's own slider list (html/sims3.js)."""

from pathlib import Path

SLIDERS_JS = Path(__file__).resolve().parents[1] / "html" / "sims3.js"


def test_only_sliders_with_two_face_parts_are_two_way():
    rows = [
        line
        for line in SLIDERS_JS.read_text().splitlines()
        if "{ id:" in line and 'source: "EA"' in line
    ]
    assert rows
    for row in rows:
        assert ("bidir: true" in row) == ("down: {" in row), row
