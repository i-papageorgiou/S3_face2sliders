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

### Round trip (2026-11-30)

The handoff's round-trip test, run for the first time on shots already taken: `face2sliders calibrate round-trip <test folder>` ([eval/round_trip.py](../src/face2sliders/eval/round_trip.py)). All fits at full strength, without photo tilt. "Old" is data as measured, no camera terms, l2 = 1; the others use camera terms.

**Single sliders**: the half-strength checks of test 3 (calibration Sim and camera, not used to build the slider data), share of the value recovered (1 = all of it):

| shot | old | measured, l2 15 | measured, l2 30 | cleaned, l2 15 | cleaned, l2 30 |
|---|---|---|---|---|---|
| female, mean of 6 | 0.56 | 0.72 | 0.63 | 0.61 | 0.53 |
| male, mean of 6 | 0.61 | 0.59 | 0.52 | 0.50 | 0.44 |
| female, worst → best | 0.05–1.04 | 0.55–0.89 | 0.46–0.85 | 0.40–0.77 | 0.35–0.76 |
| male, worst → best | 0.00–1.12 | 0.14–0.89 | 0.13–0.85 | 0.00–0.89 | 0.00–0.83 |

- Camera terms with the measured data and l2 = 1 recover 0.95 (female) and 0.72 (male). A stronger penalty buys milder faces at the cost of shrinking real slider moves.
- The male data recovers worse at every level, MouthHeight most (+128 comes back as +17 to +26 with camera terms).
- With the cleaned data at the 0.3 mm noise cut, male EyeScale falls under the cut and is never recovered (changed below).

**Presets of many sliders**: test 4's three female presets, agreement (cosine) between the recovered values and the preset's: old 0.38–0.61, camera settings 0.29–0.70, means 0.41–0.47 for all. Many value mixes give nearly the same face, so exact values can't be checked. This bears on go/no-go criterion 2, which the handoff judges by eye.

**Camera terms found** on the calibration Sim and camera: at most 0.21° up/down, 0.19° left/right and 0.06 closeness (mean size), so they stay near 0 where they should. On test 4's preset shots: up to 0.34° and 0.13.

### Round trip after the review follow-up (2026-11-30)

Changed since the tables above: the cleaned data takes the default face as measured and a 0.2 mm noise cut, and a "line-up only" setting is added (camera terms' 2D line-up free, head turn and closeness held at 0; measured data). The data as measured and the old setting are unchanged.

**Single sliders**, share recovered:

| shot | old | line-up only, l2 15 | measured, l2 15 | measured, l2 30 | cleaned, l2 15 | cleaned, l2 30 |
|---|---|---|---|---|---|---|
| female, mean of 6 | 0.56 | 0.74 | 0.72 | 0.63 | 0.67 | 0.58 |
| male, mean of 6 | 0.61 | 0.63 | 0.59 | 0.52 | 0.56 | 0.49 |
| female, worst → best | 0.05–1.04 | 0.55–0.92 | 0.55–0.89 | 0.46–0.85 | 0.43–0.84 | 0.36–0.79 |
| male, worst → best | 0.00–1.12 | 0.21–0.88 | 0.14–0.89 | 0.13–0.85 | 0.21–0.90 | 0.18–0.83 |
| female FaceHeight / JawHeight | 0.14 / 0.05 | 0.88 / 0.56 | 0.84 / 0.55 | 0.69 / 0.50 | 0.70 / 0.65 | 0.57 / 0.59 |
| male FaceHeight / JawHeight | 0.00 / 0.47 | 0.56 / 0.88 | 0.50 / 0.89 | 0.45 / 0.85 | 0.49 / 0.90 | 0.43 / 0.83 |

- FaceHeight and JawHeight change the face's size and outline, which the old setting's fixed line-up (a similarity onto the default head, solved before any slider) scales and shifts away. The line-up alone recovers them as well as the full camera terms, so that is where most of the camera versions' gain here comes from.

**Presets of many sliders** (test 4), mean agreement: old 0.47, line-up only 0.40, measured 0.41 and 0.42, cleaned 0.45 and 0.44 (single presets 0.27–0.66).

**Camera terms found** on the calibration Sim and camera (up/down, left/right, closeness; l2 15–30): measured, female 0.07–0.08°, 0.06–0.07°, 0.02; male 0.13–0.15°, 0.03–0.04°, 0.02. Cleaned, female 0.16–0.20°, 0.17°, 0.02–0.03; male 0.20°, 0.05°, 0.02.

### Photo angle (handoff open question)

About 3° matters. Without camera terms, a simulated 3° turn up, down, left or right changed the fitted sliders of six photos by 54 MasterController steps on average and moved 7.5 sliders by more than 64. With them, 1.2–2.5 steps at round 2's camera settings (49 with the 2D line-up alone) ([goal5_correspondence.md](goal5_correspondence.md)). Resolution and expression are still open.

## What worked

- Screenshots from the game measure each slider's effect directly, as the landmark detector sees it, and the sliders behave linearly.

## What didn't

- For about 60% of the slider halves, the mesh model's prediction is a poor guide to what the detector sees in game.
- The round trip recovers only part of a known slider (mean 0.49–0.74 at round 2's settings), and presets of many sliders only roughly.

## Open questions

- Should the fit drop halves whose in-game effect is under the noise floor (about 0.3 mm)? Step 2 drops them by default (`--min-effect`); the evidence and the in-game decision are in [goal6_fit.md](goal6_fit.md).
