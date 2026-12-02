"""Face regions as MediaPipe landmark numbers: used to balance the fit and to report errors."""

from __future__ import annotations

from mediapipe.tasks.python.vision import FaceLandmarksConnections as C


def _indices(connections) -> list[int]:
    return sorted({i for c in connections for i in (c.start, c.end)})


REGIONS = {
    "face outline": _indices(C.FACE_LANDMARKS_FACE_OVAL),
    "eyes": _indices(C.FACE_LANDMARKS_LEFT_EYE + C.FACE_LANDMARKS_RIGHT_EYE),
    "eyebrows": _indices(C.FACE_LANDMARKS_LEFT_EYEBROW + C.FACE_LANDMARKS_RIGHT_EYEBROW),
    "nose": _indices(C.FACE_LANDMARKS_NOSE),
    "lips": _indices(C.FACE_LANDMARKS_LIPS),
}
