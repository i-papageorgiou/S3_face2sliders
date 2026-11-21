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
  - Files: `data/tests/test4/young_adult_female`, `data/tests/test4_ss/young_adult_female`, `data/tests/test4_ss/comparison.csv`.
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

## What worked

- Fitting against the slider effects measured in game: in game (test 4) the face goes from 2.34% to 0.65–0.69% from the photo; the estimate was 0.47–0.49%.
- Depth weight and region balance improve the mesh fit a little (3.20% → 3.10%), mostly on the outline and lips. They can't fix the mesh model's wrong slider effects.

## What didn't

- The mesh basis's slider effects: the fit tunes sliders the detector barely sees in game (test 2, test 3). In test 4 its fit left the face further from the photo than the default face.

## Open questions

- ~~Drop the halves within the noise, or keep them?~~ Test 4: a tie within noise (0.69% vs 0.65%); the cut stays the default for its 4 fewer sliders.
- ~~Do slider effects add up?~~ Test 4: nearly. Combined, they land 0.6% from the prediction, against 0.19% noise.
- One photo so far. Other faces, photo quality and angles (`data/faces/example_*`) and male Sims (needs the male calibration) are untested.
- The remaining 0.6% gap: is it the camera's perspective, slider combinations, or the detector? A second calibration pass at a different camera distance could tell.
