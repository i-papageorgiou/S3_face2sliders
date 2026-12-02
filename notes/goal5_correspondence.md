# Goal 5: Reconstruction to Sims head correspondence

**Status:** in progress (similarity alignment used in game tests; camera terms added, not yet judged in game)
**Verdict:** (pending)

## Question
How should points on the reconstructed face be matched to points on the Sims head mesh?

## Evidence
Code: [conversion_fit/align.py](../src/face2sliders/conversion_fit/align.py). No separate landmark map: the photo and the slider basis share MediaPipe's 478 landmark numbers, and `slider_basis` already placed them on the Sims head. Alignment is a single similarity fit (scale, rotation, shift) over the valid landmarks; in 2D for a game basis. Tests 4 and 5 and blind round 1 used it in game ([goal6_fit.md](goal6_fit.md)).

### Camera terms (2026-11-30, `fit --camera`, off by default)

A similarity fit removes sideways tilt and size, but not a head turned up, down, left or right, or the distortion of a close camera. Those were read as face shape: on six photos, a 3° turn changed the sliders by 54 MasterController steps on average, and moved 7.5 sliders by more than 64.

`camera_directions` gives how the target would move for each of:

| term | unit | held at 0 with penalty (mm² per unit²) |
|---|---|---|
| chin raised | degrees | 0.1 |
| nose turned right | degrees | 0.1 |
| closeness | 1 = the effect of a camera 1 m away | 1 |
| 2D shift x, y, scale, spin | mm, mm, %, degrees | free (1e-6) |

- All are relative to the camera of the slider data: the CAS screenshots.
- Depth comes from MediaPipe's average face (15.3 cm wide), not from the photo, whose depth is only relative. Planning experiments found the two give the same sliders.
- Turns and perspective are linearised. The terms are solved in closed form beside the sliders ([fit.py](../src/face2sliders/conversion_fit/fit.py)), and reported under `fit.camera`.
- They need a game basis.

Checks on the final settings, with the data as measured:

| check | result |
|---|---|
| 3° turn, mean slider change (sliders moved over 64) | 54 (7.5) without; 5.3 (0) with, at penalty l2 = 1; 2.5 (0) at l2 = 15 |
| calibration Sim and camera, mean size found | up ≤ 0.15°, right ≤ 0.07°, closeness 0.02 (l2 15–30) |
| closeness found, l2 = 15 | male selfie 1.58, three female selfies 1.0–1.4, passport scan 0.68, studio portrait 0.14 |

The 3° turn was applied to each photo's points using the same average-face depth the correction uses, so this check favours the correction.

## What worked

- Camera terms: a small head turn stops reading as face shape, and photos taken close come out closer than the portrait and the scan.
- The two parts do different things. The free 2D line-up alone recovers whole-face sliders (FaceHeight, JawHeight) in the round trip, but leaves a 3° turn read as face shape (49 steps) and the male selfie and Marisa extreme (6 and 4 sliders at the maximum, against 2 and 2 with all terms, l2 = 15). Blind round 2 includes both ([goal7_evaluation.md](goal7_evaluation.md)).

## What didn't

## Open questions

- The camera terms overlap some real sliders (planning experiments: 0.7–0.8 alike, distance with HeadWidth, up/down angle with mouth, cheek and jaw sliders), so they can absorb real shape.
- On restyled Sims they find up to about 3° of turn that probably comes from the styling.
- They miss most of the up/down difference between a photo and the default Sim's view (Marisa: −0.6° to +0.3° found, 3–9° estimated; [goal6_fit.md](goal6_fit.md), head angle). How to measure that difference reliably is open.
- `fit --tilt N` (off by default) instead tips a photo's head a given N degrees nose-down before the line-up (`align.tilt_points`, same average-face depth). Blind round 3 tests by eye whether and how far it helps. It is never applied to game screenshots.
- A pair of photos of the same person (arm's length, and about 1.5 m with 2–3× zoom) would test the closeness term directly.
- Dense correspondence (non-rigid ICP) has not been tried.
