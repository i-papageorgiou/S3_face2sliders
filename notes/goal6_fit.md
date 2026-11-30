# Goal 6: Fitting prototype

**Status:** in progress (test 4 done on one photo, young adult female)
**Verdict:** (pending)

## Question
Does a bounded, sparse linear fit produce sensible slider values?

## Evidence
Code: [conversion_fit/fit.py](../src/face2sliders/conversion_fit/fit.py), run with `uv run face2sliders fit <photo or .face.json> [--strategy raw|offset] [--holdout 0.2]`. Bounded elastic net via `scipy.optimize.lsq_linear` (the l1 term folds into the ridge rows because weights are non-negative), two-way sliders resolved to one side, then a refit. No slider cap since 2026-11-17: every slider that helps is used. Not yet run on photos; to be validated by the user.

### Fit changes after tests 2 and 3 (2026-11-17)

Test 3 measured every slider half in game ([goal7_evaluation.md](goal7_evaluation.md)). The fit gained:

- **Depth weight** (`--depth-weight`, default 0.3): depth from one photo counts for less. It is 0 with a game basis, which has no depth.
- **Region balance** (`--balance`, default on): the outline, eyes, brows, nose and lips weigh the same; the remaining landmarks together weigh half of one region.
- **Game basis fitting** (`--basis data/basis/young_adult_female.game.npz`): the photo is lined up in 2D.
- **Noise cut** (`--min-effect`, default 0.3 mm with a game basis): halves whose measured effect is within one screenshot's noise are left out, and the result lists them under `fit.below_noise`. Halves with no effect in a front view still measured 0.08–0.35 mm, so 0.3 mm is the noise level.

The checks below use photo `data/faces/example1.face.json`. Errors are RMS landmark distance in 2D, as % of the outer eye-corner distance, as in test 2.

**The game basis predicts the in-game face.** Test 2's 14 in-game shots were compared with each basis's prediction for the same presets (the "in-game vs predicted" rows):

| | mesh basis | game basis |
|---|---|---|
| default face (max00) | 5.38% | 1.92% |
| max50, all landmarks | 3.70% | 1.71% |
| max50, eyes | 5.21% | 0.83% |

The game basis also predicted max50's in-game error against the photo as 3.20%; the measured value was 3.37%. The mesh basis predicted 2.29%. Two factors account for part of the remaining 1.7%:
- test 2's camera framing differs from test 3's (1.9% even for the default face),
- test 2's presets were applied one after another, before the reset fix, so values from earlier presets carried over.

**Estimated in-game error of each fit.** The weights of each fit were run through the game basis, as the best available stand-in for the game:

| fit | sliders | all | outline | eyes | brows | nose | lips |
|---|---|---|---|---|---|---|---|
| test 2 setup (mesh, depth 1, no balance) | 49 | 3.20% | 2.82% | 4.89% | 2.62% | 3.56% | 3.32% |
| mesh, depth 0.3, balance | 48 | 3.10% | 2.55% | 4.59% | 3.37% | 3.57% | 2.85% |
| game basis, no balance | 19 | 0.50% | 0.80% | 0.53% | 1.00% | 0.32% | 0.48% |
| game basis, balance (new default with `--basis …game.npz`) | 22 | 0.49% | 0.76% | 0.55% | 0.82% | 0.39% | 0.45% |
| game basis, balance, no noise cut | 26 | 0.47% | 0.73% | 0.58% | 0.73% | 0.36% | 0.48% |

For comparison, test 2's best measured in game was 3.37%. With a game basis, no slider hits the end of its range; in test 2, 3 did.

**Hidden-landmark check** (30% of the landmarks hidden from the fit):
- mesh basis: 2.68 mm fitted, 2.69 mm on the hidden ones,
- game basis: 0.52 mm fitted, 0.62 mm hidden,
- game basis without the noise cut: 0.43 mm fitted, 0.52 mm hidden.

The game-basis fit is not just fitting landmark noise.

### Test 4: the fits in game (2026-11-18)

- **Setup:**
  - Photo `data/faces/example1.face.json`, presets from `face2sliders calibrate fit-test`, shot with `calibrate shoot` and cropped with test 3's box.
  - Files: `data/tests/test4/young_adult_female`, `data/tests/test4/comparison.csv`.
  - Same Sim and camera as test 3. The default shot is 0.19% from test 3's, which is within shot-to-shot noise. Matching the eyebrow style mattered: other brows alone added 1.3–1.7%.
- **Result:** in-game face vs photo (2D, % of eye-corner distance):

| shot | sliders | all | outline | eyes | brows | nose | lips |
|---|---|---|---|---|---|---|---|
| default face | 0 | 2.34% | 3.08% | 2.97% | 1.09% | 2.55% | 2.38% |
| 3D model fit (mesh, depth 0.3, balance) | 48 | 3.08% | 3.38% | 5.00% | 2.22% | 2.89% | 2.85% |
| in-game data fit, noise cut | 22 | 0.69% | 1.33% | 0.65% | 0.96% | 0.49% | 0.47% |
| in-game data fit, no noise cut | 26 | 0.65% | 1.15% | 0.60% | 0.80% | 0.49% | 0.64% |

- **The in-game data fits work.** They take the face from 2.34% to 0.65–0.69% from the photo, a 72% cut, with every region under 1.4%. Test 2's best cut only 14% (3.91% → 3.37%), and with a different camera.
- **The 3D-model fit makes the face worse** than doing nothing (2.34% → 3.08%), mostly in the eyes (2.97% → 5.00%). The model predicted 2.58% for it; in game it landed 3.54% from that prediction.
- **Predictions hold.** In-game vs predicted is 0.59–0.60% for the in-game data fits, against about 0.19% shot-to-shot noise. So slider effects add up nearly, but not exactly, when 22–26 are combined; the face outline differs most (0.86–0.98%). With the 3D model's 48 sliders, the in-game data's prediction is 1.34% off: more sliders and larger moves combine less cleanly.
- **Noise cut: a tie.** No cut is 0.04% closer to the photo, well within the 0.19% noise. The cut reaches the same face with 4 fewer sliders, so it stays the default.

### Test 5: young adult male, a friend's selfie (2026-11-30)

- **Setup:**
  - Photo `data/faces/andrew.jpg`. It is a close-range phone selfie, taken slightly from below.
  - The fit uses the male in-game data with test 4's 002 settings. It sets 22 sliders, 10 of them at ±256.
  - A second preset has every value halved, to test whether sliders interact at full strength.
  - Files: `data/tests/test5/young_adult_male`, `data/tests/test5/comparison.csv`.
  - Same camera as the male calibration. The Sim is not the calibration Sim: it has other hair and thicker, darker brows. Its default shot is 0.55% from the calibration's, mostly in the brows (1.53%).
- **Earlier attempts:**
  - The first preset came from CAS Studio, which then used the 3D model. It left the face where it was: 3.66% from the photo, against 3.65% for the default face. The in-game data's prediction for that preset was within 2% of what the game showed.
  - After that, CAS Studio and `fit` were changed to use the in-game data whenever it exists.
- **Result:** in game vs photo:

| shot | all | outline | eyes | brows | nose | lips | predicted | in game vs predicted |
|---|---|---|---|---|---|---|---|---|
| default face | 3.55% | 6.20% | 2.32% | 4.20% | 5.12% | 2.61% | 3.65% | 0.55% |
| in-game data fit | 1.67% | 3.36% | 1.19% | 2.33% | 1.01% | 0.62% | 1.40% | 1.32% |
| same at half strength | 2.15% | 4.30% | 1.37% | 2.04% | 2.70% | 1.19% | 2.18% | 0.77% |

- **The fit works on the male Sim.** It takes the face 53% closer to the photo (3.55% → 1.67%), against a predicted 62%. Test 4's female photo saw 72%.
- **Sliders don't interact much at full strength.**
  - The change from the default face goes the predicted way, at the predicted size: direction 0.92 and size 1.04× at full strength, 0.94 and 1.05× at half.
  - The part that misses is 41% of the change at full strength and 36% at half. Interaction would grow with strength and roughly halve at half strength; this barely changes.
  - So the gap is in the individual slider measurements (noise, and the other brows), not in sliders combining.
- **Verdict by eye: the half-strength preset (002) looks most like him; the full fit (001) is a failure.** The landmark measure says the opposite, so it misses part of the likeness, most likely because the full fit chases the selfie's distortion. Young adult male fits are now made at half strength by default (`conversion_fit.STRENGTH`, `fit --strength`). CAS Studio, `fit` and `calibrate fit-test` all use it. Female fits stay at full strength, since test 4's full fit matched by eye too. The 10-face validation should test both strengths on each gender.
- **What limits this photo is its distortion.** Even the prediction leaves the outline 2.8% off, with 10 sliders at the end of their range. A close-range selfie widens the nose and chin and narrows the sides.

### Test 5.2: young adult male, passport-style headshot (2026-11-30)

- **Setup:**
  - Photo `data/faces/test5_2.jpg`: front-on (turn and tilt under 2°), even light, plain background.
  - The fit uses the new male default: in-game data at half strength, as 5.002. It sets 19 sliders, all within ±128.
  - Files: `data/tests/test5_2/young_adult_male`, `data/tests/test5_2/comparison.csv`.
  - The Sim again differs from the calibration Sim: wavy black hair over the temples, and thick brows. Its default shot is 0.77% from the calibration's, mostly the outline (1.82%) and brows (1.26%).
- **Result:**

| shot | in game vs photo | predicted | in game vs predicted |
|---|---|---|---|
| default face | 2.20% | 2.40% | 0.77% |
| in-game data fit, half strength | 1.44% | 1.46% | 0.90% |

- **The prediction held exactly** (1.44% in game against 1.46% predicted). The fit took the face 35% closer to the photo.
- **Brow style matters again.** 001 was retaken with more arched, angled brows, closer to the photo's. The face shape is unchanged (0.32% from the first 001), but the brows went from 2.03% to 1.61% from the photo and the eyes from 1.36% to 1.10%. The first 001, with 000's brows, was 0.80% from the prediction, the same as 000 (0.77%): that gap is the Sim's styling, not the fit.
- **The preset came through at about the size intended:** 1.10× its predicted change (0.55× the full fit's), with direction agreement 0.81.

### Blind validation: young adult female (2026-11-30)

- **Setup:**
  - Three selfies (`data/tests/validationF/reference`), each fitted four ways: full, ¾ and ½ strength, and full capped at ±128. The versions were hidden behind letters A–D and ranked by eye. Files: `data/tests/validationF/young_adult_female`.
  - Each face had its own styled Sim and default shot.
  - Emma is excluded: the Sim's hair was too wrong to rate the face. That leaves two faces.
- **Result:**

| version | Maggie rank | Marisa rank | mean rank | in game vs photo |
|---|---|---|---|---|
| half strength | 1 | 2 | 1.5 | 2.28% |
| ¾ strength | 3 | 1 | 2.0 | 2.15% |
| capped at ±128 | 2 | 3 | 2.5 | 2.31% |
| full strength | 4 | 4 | 4.0 | 2.25% |

- **Full strength came last on both faces.** The test 5 male photo pointed the same way. Half and ¾ strength split the first places.
- **The landmark gap can't rank the versions here.** The styled default shots are already 2.0% (Maggie) and 2.3% (Marisa) from the calibration default, mostly in the face outline (4.6% and 5.3%). The versions differ by far less. The eyes sit within 1.1 px of the calibration shot's, so the likely cause is hair over the face edge, not the camera.
- **The presets still moved the face as predicted:** 0.94–1.07 of the predicted size, direction agreement 0.70–0.91.
- **Limits:** two faces, one ranking each, all close-range selfies.

## What worked

- Fitting against the slider effects measured in game: in game (test 4) the face goes from 2.34% to 0.65–0.69% from the photo; the estimate was 0.47–0.49%.
- Depth weight and region balance improve the mesh fit a little (3.20% → 3.10%), mostly on the outline and lips. They can't fix the mesh model's wrong slider effects.

## What didn't

- The mesh basis's slider effects: the fit tunes sliders the detector barely sees in game (test 2, test 3). In test 4 its fit left the face further from the photo than the default face.

## Open questions

- ~~Drop the halves within the noise, or keep them?~~ Test 4: a tie within noise (0.69% vs 0.65%); the cut stays the default for its 4 fewer sliders.
- ~~Do slider effects add up?~~ Test 4: nearly. Combined, they land 0.6% from the prediction, against 0.19% noise.
- Two photos so far, one per gender (test 4 female, test 5 male). Photo distance and angle matter: test 5's close-range selfie pushed 10 sliders to the end of their range. The blind validation has two rated female faces so far; the male set is not yet rated.
- The remaining 0.6% gap: is it the camera's perspective, slider combinations, or the detector? A second calibration pass at a different camera distance could tell.
- Should young adult female fits default to half strength, like male ones? The blind validation favours less than full strength.
