"""Goal 4: wrappers around photo-to-3D face reconstruction methods."""

import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

model_path = 'docs/face_landmarker.task'

BaseOptions = mp.tasks.BaseOptions
FaceLandmarker = mp.tasks.vision.FaceLandmarker
FaceLandmarkerOptions = mp.tasks.vision.FaceLandmarkerOptions
VisionRunningMode = mp.tasks.vision.RunningMode

options = FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=model_path),
    running_mode=VisionRunningMode.IMAGE,
    output_face_blendshapes = True,
    output_facial_transformation_matrixes = True,
    num_faces = 1
)

with FaceLandmarker.create_from_options(options) as landmarker:
    def get_face_landmarks(image):
        """Returns the face landmarks for a given image."""
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image)
        detection_result = landmarker.detect(mp_image)
        return detection_result