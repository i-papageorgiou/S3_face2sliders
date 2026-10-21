"""Goal 4: wrappers around photo-to-3D face reconstruction methods."""

import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

print("Mediapipe version:", mp.__version__)
model_path = 'docs/face_landmarker.task'

print("Model path:", model_path)
BaseOptions = mp.tasks.BaseOptions
FaceLandmarker = mp.tasks.vision.FaceLandmarker
FaceLandmarkerOptions = mp.tasks.vision.FaceLandmarkerOptions
VisionRunningMode = mp.tasks.vision.RunningMode

print("BaseOptions:", BaseOptions)
print("FaceLandmarker:", FaceLandmarker)
print("FaceLandmarkerOptions:", FaceLandmarkerOptions)
print("VisionRunningMode:", VisionRunningMode)

options = FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=model_path),
    running_mode=VisionRunningMode.IMAGE,
    output_face_blendshapes = True,
    output_facial_transformation_matrixes = True,
    num_faces = 1
)

