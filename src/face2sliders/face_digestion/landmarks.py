import mediapipe as mp
from __init__ import FaceLandmarker, options

# Load the input image from an image file.

with FaceLandmarker.create_from_options(options) as landmarker:
    def get_face_landmarks(image):
        """Returns the face landmarks for a given image."""
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image)
        detection_result = landmarker.detect(mp_image)
        return detection_result