import mediapipe as mp
from __init__ import get_face_landmarks

# Load the input image from an image file.
mp_image = mp.Image.create_from_file('data/faces/round-face-shape-example.jpeg')

face_landmarker_result = landmarker.detect(mp_image)
print(face_landmarker_result)