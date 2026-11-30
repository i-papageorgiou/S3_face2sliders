# Goal 7: Evaluation methodology

**Status:** in progress (test 3 calibration done for young adult female and male)
**Verdict:** (pending)

## Question
How will "this looks like the person" be measured?

## Evidence

### Test 3: in-game slider calibration, young adult female (2026-11-17)

- **Shots:** 116 CAS screenshots on the Mac, full screen at 1920 × 1200. They cover the default face, every slider half at ±256 and 6 half-strength checks. They are in `data/tests/test3/young_adult_female`.
- **Tools:**
  - `face2sliders calibrate presets | shoot | crop | build` ([eval/calibrate.py](../src/face2sliders/eval/calibrate.py), [eval/shoot.py](../src/face2sliders/eval/shoot.py)).
  - Output: `data/basis/young_adult_female.game.npz` and `data/tests/test3/young_adult_female/report.csv`.
- **Capture problem:** 26 of 116 first captures were taken before the game finished drawing the frame. They are pure black from some column out to the right edge. In 24 of them the black covered the face, so those were retaken. The crop step now rejects such shots, and the helper captures again until the frame is complete.
- **Comparison with the mesh model:**
  - 109 slider halves were measured.
  - Agreement is the cosine between the landmark movement seen in game and the movement the model predicts: 1 means the same direction.
  - 18 halves agree at 0.8 or above, 28 between 0.5 and 0.8, and 63 below 0.5.
- **Halves that agree:** the large structural bone sliders: FaceHeight, JawHeight, EyeDistance, MouthWidth, MouthHeight, HeadWidth, EyeHeight, BrowHeight, NoseHeight and ChinHeight (0.78–0.95).
- **Halves that disagree:**
  - nose details: BridgeWidth, NoseTipScale, NoseDefinition, NostrilDefinition and BridgeRotate,
  - the cheeks: CheekFullness −, CheekBoneShape and CheekBoneHeight,
  - ChinDepth and ChinScale.
  - These also move much less in game than the model predicts, which matches test 2.
- **Noise floor:** 12 halves move nothing in the model's front view (depth only: MouthDepth, JawDepth, EyeDepth, NoseTipDepth and others). In game they still show 0.08–0.35 mm. That is the measurement noise of one shot. 38 halves move less than 0.3 mm in game, so they are at or near that noise.
- **Linearity:** all 6 half-strength checks give 0.94–1.06 of the proportional move. The sliders act linearly, so a linear fit model is sound.

### Test 3: young adult male (2026-11-30)

- **Shots:**
  - 116 CAS screenshots with the same camera as the female set. The face sits within 1 px of the female shots.
  - They are in `data/tests/test3/young_adult_male`.
  - All 116 were usable, with no partly drawn frames. Crop box: (1155, 143, 1652, 716).
- **Output:** `data/basis/young_adult_male.game.npz` and `data/tests/test3/young_adult_male/report.csv`.
- **Comparison with the mesh model:**
  - Almost the same as for the female set: of 109 halves, 20 agree at 0.8 or above, 25 between 0.5 and 0.8, and 64 below 0.5.
  - The same kinds of slider agree and disagree.
- **Noise floor:** the 6 halves that move nothing in the model's front view show 0.08–0.26 mm in game. 43 halves move less than 0.3 mm (female: 38).
- **Linearity:** the half-strength checks give 0.81–1.23 of the proportional move (female: 0.94–1.06).
  - FaceHeight, JawHeight and MouthHeight give 0.90–0.98.
  - EyeDistance + and NoseWidth + give 0.81–0.82.
  - EyeScale + gives 1.23, but it moves only 0.31 mm, close to the noise.
- **Female against male, in game:**
  - The default faces differ by 2.0% (mesh model: 2.3%).
  - Over all 109 halves, the median direction agreement is only 0.69. This is mostly noise: many halves barely move.
  - On the 39 halves that move more than 0.5 mm on both Sims, the median agreement is 0.91. Only 7 are below 0.8: JawShape −, BrowCurve +, NostrilHeight +, EyeLidHeight −, EyeScale −, BrowHeight − and CheekFullness +.
  - Sizes differ more than directions.
    - JawHeight is asymmetric on the female (− 8.0 mm, + 1.8 mm) but even on the male (− 3.8 mm, + 4.0 mm). The female shots (047, 048) are sound: at −256 her chin really drops far further than it rises at +256.
    - JawWidth +, NostrilHeight + and NoseScale + move about half as much on the male.
  - So separate female and male game bases are needed.

## What worked

- Screenshots from the game measure each slider's effect directly, as the landmark detector sees it, and the sliders behave linearly.

## What didn't

- For about 60% of the slider halves, the mesh model's prediction is a poor guide to what the detector sees in game.

## Open questions

- Should the fit drop halves whose in-game effect is under the noise floor (about 0.3 mm)? Step 2 drops them by default (`--min-effect`); the evidence and the in-game decision are in [goal6_fit.md](goal6_fit.md).
