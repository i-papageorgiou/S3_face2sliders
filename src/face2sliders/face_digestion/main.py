"""Photo intake pipeline: decode an uploaded portrait, check it, and find its face landmarks.

The portrait should be a centred, front-facing photo of one person with a neutral expression.
Every check returns plain-language problems that the CAS Studio page shows as they are.
"""

from __future__ import annotations

import io
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from scipy.spatial.transform import Rotation

from face2sliders.face_digestion.landmarks import FaceLandmarker, FaceLandmarkerResult, detect

MIN_SIDE_PX = 256
MIN_FACE_WIDTH = 0.20  # face width as a share of image width
MAX_CENTRE_OFFSET = 0.20  # face centre distance from image centre, as a share of each side
MAX_HEAD_ANGLE_DEG = 15.0
# Blendshape score limits for a neutral expression; each entry is (names, limit, message).
EXPRESSION_LIMITS = [
    (("jawOpen",), 0.30, "Close your mouth for the photo."),
    (("mouthSmileLeft", "mouthSmileRight"), 0.40, "Use a neutral expression, without smiling."),
    (("eyeBlinkLeft", "eyeBlinkRight"), 0.50, "Keep both eyes open."),
]


class ImageError(ValueError):
    """The upload could not be read as a picture."""


@dataclass(frozen=True)
class Problem:
    code: str
    message: str


@dataclass
class FaceDigest:
    ok: bool
    problems: list[Problem]
    image_size: tuple[int, int]  # (width, height) after rotation is fixed
    landmarks: list[list[float]] = field(default_factory=list)  # 478 × [x, y, z], normalised
    pose: dict[str, float] = field(default_factory=dict)  # yaw / pitch / roll, degrees
    blendshapes: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# Input
def load_image(data: bytes | Path) -> np.ndarray:
    """Decodes an image file (JPEG, PNG, …) to an RGB array, applying the phone-camera rotation."""
    try:
        source = data if isinstance(data, Path) else io.BytesIO(data)
        with Image.open(source) as img:
            img = ImageOps.exif_transpose(img)
            return np.asarray(img.convert("RGB"))
    except (UnidentifiedImageError, OSError) as e:
        raise ImageError("That file isn’t a picture. Try a JPG or PNG.") from e


# Photo validation
def validate_image(rgb: np.ndarray) -> list[Problem]:
    """Checks the image itself, before looking for a face."""
    height, width = rgb.shape[:2]
    if min(width, height) < MIN_SIDE_PX:
        return [
            Problem(
                "too_small",
                f"The photo is too small. Use one at least {MIN_SIDE_PX} pixels on each side.",
            )
        ]
    return []


def head_pose(matrix: np.ndarray) -> dict[str, float]:
    """Yaw, pitch and roll in degrees from the landmarker's face transformation matrix."""
    rot = np.asarray(matrix)[:3, :3]
    rot = rot / np.linalg.norm(rot, axis=0)  # remove scale
    pitch, yaw, roll = Rotation.from_matrix(rot).as_euler("xyz", degrees=True)
    return {"yaw": float(yaw), "pitch": float(pitch), "roll": float(roll)}


# Check output of the face landmark detection model
def check_face_landmarks(result: FaceLandmarkerResult) -> list[Problem]:
    """Checks that the photo shows exactly one large, centred, front-facing, neutral face."""
    faces = result.face_landmarks
    if not faces:
        return [Problem("no_face", "No face found. Use a clear, well-lit photo of your face.")]
    if len(faces) > 1:
        return [Problem("many_faces", "More than one face found. Use a photo of just you.")]

    problems = []
    xs = np.array([p.x for p in faces[0]])
    ys = np.array([p.y for p in faces[0]])
    if xs.max() - xs.min() < MIN_FACE_WIDTH:
        problems.append(
            Problem("face_small", "Your face is too small. Move closer or crop the photo.")
        )
    cx, cy = (xs.max() + xs.min()) / 2, (ys.max() + ys.min()) / 2
    if abs(cx - 0.5) > MAX_CENTRE_OFFSET or abs(cy - 0.5) > MAX_CENTRE_OFFSET:
        problems.append(Problem("off_centre", "Centre your face in the photo."))

    if result.facial_transformation_matrixes:
        pose = head_pose(result.facial_transformation_matrixes[0])
        if max(abs(a) for a in pose.values()) > MAX_HEAD_ANGLE_DEG:
            problems.append(
                Problem("head_turned", "Face the camera straight on, with your head level.")
            )

    if result.face_blendshapes:
        scores = {c.category_name: c.score for c in result.face_blendshapes[0]}
        for names, limit, message in EXPRESSION_LIMITS:
            if max(scores.get(n, 0.0) for n in names) > limit:
                problems.append(Problem("expression", message))
    return problems


def digest(data: bytes | Path, landmarker: FaceLandmarker) -> FaceDigest:
    """Runs the whole intake: decode, check the image, find the face, check the face."""
    try:
        rgb = load_image(data)
    except ImageError as e:
        return FaceDigest(ok=False, problems=[Problem("not_image", str(e))], image_size=(0, 0))

    height, width = rgb.shape[:2]
    problems = validate_image(rgb)
    if problems:
        return FaceDigest(ok=False, problems=problems, image_size=(width, height))

    result = detect(landmarker, rgb)
    problems = check_face_landmarks(result)
    out = FaceDigest(ok=not problems, problems=problems, image_size=(width, height))
    if len(result.face_landmarks) == 1:
        out.landmarks = [[p.x, p.y, p.z] for p in result.face_landmarks[0]]
        if result.facial_transformation_matrixes:
            out.pose = head_pose(result.facial_transformation_matrixes[0])
        if result.face_blendshapes:
            out.blendshapes = {c.category_name: c.score for c in result.face_blendshapes[0]}
    return out


# Save the detected face landmarks and any other relevant information for further processing
def save_digest(result: FaceDigest, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result.to_dict(), indent=2))
    return path
