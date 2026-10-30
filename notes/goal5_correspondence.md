# Goal 5: Reconstruction to Sims head correspondence

**Status:** in progress (first version written, not validated)
**Verdict:** (pending)

## Question
How should points on the reconstructed face be matched to points on the Sims head mesh?

## Evidence
Code: [conversion_fit/align.py](../src/face2sliders/conversion_fit/align.py). No separate landmark map: the photo and the slider basis share MediaPipe's 478 landmark numbers, and `slider_basis` already placed them on the Sims head. Alignment is a single similarity fit (scale, rotation, shift) over the valid landmarks. Not yet run on photos; to be validated by the user.

## What worked

## What didn't

## Open questions
