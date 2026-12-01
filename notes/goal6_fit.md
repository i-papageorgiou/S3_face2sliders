# Goal 6: Fitting prototype

**Status:** in progress (test 4 done on one photo, young adult female)
**Verdict:** (pending)

## Question
Does a bounded, sparse linear fit produce sensible slider values?

## Evidence
Code: [conversion_fit/fit.py](../src/face2sliders/conversion_fit/fit.py), run with `uv run face2sliders fit <photo or .face.json> [--strategy raw|offset] [--holdout 0.2] [--camera]`. Bounded elastic net, solved from the normal equations: a Cholesky factor turns each problem into non-negative least squares (`scipy.optimize.nnls`), and weights past the upper bound are pinned there and the rest solved again (the l1 term folds into the linear part because weights are non-negative). Two-way sliders are resolved to one side, then refitted. No slider cap since 2026-11-17: every slider that helps is used.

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
- **Verdict by eye: the half-strength preset (002) looks most like him; the full fit (001) is a failure.** The landmark measure says the opposite, so it misses part of the likeness, most likely because the full fit chases the selfie's distortion. Young adult male fits are now made at half strength by default (`conversion_fit.STRENGTH`, `fit --strength`). CAS Studio, `fit` and `calibrate fit-test` all use it. Female fits stayed at full strength then, since test 4's full fit matched by eye too (changed after blind round 2, below). The 10-face validation should test both strengths on each gender.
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

### Making selfie fits less extreme (2026-11-30)

Full-strength fits of the three female selfies push 3–4 sliders to the maximum and ranked last by eye, while the fit of the studio portrait (test 4.002) is mild. Defaults were left unchanged until blind round 2 was ranked (result below).

**Causes** (planning experiments on existing photos and game shots, not re-run unless a later table repeats them):

1. A head turned a few degrees is read as face shape ([goal5_correspondence.md](goal5_correspondence.md)).
2. So is a close camera: the selfies were taken at 38–45 cm, and their nose width is 0.30–0.33 of the face width against 0.27 for the studio portrait and the default Sim.
3. Weak restraint and overlapping sliders: a typical slider's data term is about 290 against a penalty of 1; 45 pairs of different sliders are over 80% alike from the front, 17 over 90%. 8 of 11 maxed sliders can be held to half range for at most 1.3% more error.
4. Noisy slider data: the detector wobbles 0.27–0.34 mm on one screenshot while many effects are 0.3–0.7 mm, and left/right mismatch is about 25%. Error in game rises with total slider amount (correlation +0.59 female, +0.80 male).

No automatic score tracked the eye: raw scores spread within noise, and styling-corrected ones tended to favour full strength. Only slider size did (bigger values, worse rank). Re-lining up after the fit, a higher effect cut-off and re-lining up calibration shots were tried and ruled out. Identity scoring (ArcFace) is a follow-up; its license must be checked first.

**Added, each selectable:**

- Camera terms (`fit --camera`).
- Cleaned slider data (`data/basis/<age-gender>.game.npz`, chosen with `--basis`): each calibration screenshot is detected 16 times on slightly turned, scaled and shifted copies and averaged; each slider's movement is then averaged with its mirror image and half-smoothed over neighbouring landmarks, on the default face as measured (one detection). It is meant for a 0.2 mm noise cut (`--min-effect 0.2`). `calibrate build` also writes the data as measured (`.game.raw.npz`), which `fit` and CAS Studio still use. Their results were identical before and after the rebuild.
- A stronger penalty (`--l2`), with no code change.

**Cleaned data against the data as measured**, after the review follow-up below:

| check | female: measured → cleaned | male: measured → cleaned |
|---|---|---|
| 26 earlier game shots, error of the predicted movement, RMS mm | 1.04 → 0.80 | 0.98 → 0.91 |
| halves used (cut 0.3 mm measured, 0.2 mm cleaned) | 71 → 73 | 66 → 72 |
| single sliders recovered, camera terms, l2 = 15 | 0.72 → 0.67 | 0.59 → 0.56 |

The error of the 26 shots lines each shot up on its own face's default shot plus the predicted movement (a throwaway script, outside the repo). The smoothing share, 0.5, was picked from 0, 0.25, 0.5 and 0.75 on these same 26 shots; the nudge sizes (±3°, ±4% scale, ±2% shift) were set before scoring and not varied. The planning experiment used smoothing 0.3 and nudges of ±4°, ±7% and ±12 px (per the review), so what was built differs.

**Settings on six photos** (female selfies Emma, Maggie, Marisa; male selfie; passport scan; studio portrait). Sliders at the maximum, at full strength:

| setting | Emma | Maggie | Marisa | male selfie | passport | studio |
|---|---|---|---|---|---|---|
| today (l2 = 1) | 4 | 3 | 4 | 10 | 5 | 0 |
| 2D line-up only, measured, l2 = 15 | 1 | 2 | 4 | 6 | 1 | 0 |
| camera, measured, l2 = 15 | 2 | 1 | 2 | 2 | 0 | 0 |
| camera, measured, l2 = 30 | 1 | 0 | 0 | 1 | 0 | 0 |
| camera, cleaned, l2 = 15 | 4 | 1 | 3 | 4 | 0 | 0 |
| camera, cleaned, l2 = 30 | 1 | 1 | 1 | 2 | 0 | 0 |

Cleaned rows use the 0.2 mm cut. With the 2D line-up alone the male selfie and Marisa stay extreme, so on those the head-turn and closeness terms are what tame the fit (not on Emma). Before the follow-up, at l2 = 1, the cleaned data with camera terms maxed 8–10 sliders on the selfies: it needs the stronger penalty.

**Round trip** ([goal7_evaluation.md](goal7_evaluation.md)): the cleaned data still recovers known sliders a little worse than the data as measured at the same penalty (0.67 against 0.72 female, 0.56 against 0.59 male at l2 = 15), which the plan required it not to. The free 2D line-up brings most of the gain over today's fit.

**Review follow-up** (2026-11-30, before round 2 was shot):

- *Default face.* The cleaned data now takes the default face as measured; the averaged one differed by 0.17 mm RMS (female) and 0.08 mm (male). On the 26 shots the movement error is unchanged (it doesn't depend on the default face) and the whole-face error went 1.515 → 1.509 mm female, 0.955 → 0.937 mm male. Closeness found on calibration shots fell from 0.05–0.06 to 0.02–0.03. Head turn found there did **not** fall to the measured data's level (female up/down 0.16° against 0.07°, male 0.20° against 0.13°): most of the extra comes in with averaging the detections, not with the default face.
- *Noise cut 0.2 mm for the cleaned data.* Noise floor, measured on the halves that move nothing in the 3D model's front view (12 female, 13 male): median 0.18 → 0.10 mm (female) and 0.16 → 0.10 mm (male), largest 0.35 → 0.21 and 0.37 → 0.30 mm. At 0.2 mm one of them passes per Sim, as at 0.3 mm on the data as measured. Halves used rose from 56 to 73 (female) and 72 (male); male EyeScale + is recovered again (0.00 → 0.51 at l2 = 15) and the male mean rose 0.48 → 0.56. Female ChinScale + (0.198 mm) is still just under the cut; allowing it (0.19) did not make Maggie's or Marisa's fits use it, but moved other sliders by 6–15 steps on average, up to 233: single values are sensitive to the cut.

**Blind round 2** (decided 2026-11-30, because the automatic checks disagree): six versions per face. Round 1's winner (half strength, no camera terms); camera terms at full strength with l2 = 15 and 30, each on the measured and the cleaned data; and the 2D line-up alone (head turn and closeness held at 0) on the measured data at l2 = 15. Presets for Maggie and Marisa are in `data/tests/validationF2/young_adult_female` (result below). Emma joins only with closer-matching hair. The score's "gap to photo" column compares each shot with the photo as taken, camera distortion included, so it is no fair measure for the camera versions: judge by the ranks.

**Limits:** the settings are tuned on six photos and 26 game shots; camera terms can absorb some HeadWidth, jaw and mouth shape; the cleaned data is checked only on shots of presets that the old data also produced.

**Related work** (from the planning research, not re-checked): FaceKit (arXiv 2610.09288) removes head angle with a fixed average-face depth; MediaPipe documents its depth as relative; selfie-correction research (DisCO, depth-based rectification) estimates distance and focal length, and notes they are hard to separate from face shape; NetEase's Face-to-Parameter (ICCV 2019, AAAI 2020) fits game sliders by appearance through a learned renderer, not by landmarks.

### Blind round 2 result: young adult female (2026-11-30)

- **Blinding:** a check during an earlier review printed the letter key, and it was not reshuffled; the rater confirms not seeing that output before rating, so the round counts as blind.
- **Shots:** 12 presets and a styled default per face. Every shot moved the face as its preset predicts (direction agreement 0.82–0.99, size 0.82–1.09; for 11 of 12 no other preset of that face fits better, shot 003 second).
- **Ranks by eye** (1 = most like the person). On Marisa, one version was ranked first and the other five equally bad, with scrunched-up noses; each of those got 4, the mean of places 2–6.

| version | Maggie | Marisa | mean rank |
|---|---|---|---|
| half strength, no camera terms | 1 | 1 | 1.0 |
| camera, measured, l2 = 15 | 2 | 4 | 3.0 |
| 2D line-up only, measured, l2 = 15 | 3 | 4 | 3.5 |
| camera, cleaned, l2 = 30 | 4 | 4 | 4.0 |
| camera, measured, l2 = 30 | 5 | 4 | 4.5 |
| camera, cleaned, l2 = 15 | 6 | 4 | 5.0 |

- **Half strength won on both faces**, as in round 1 (mean rank 1.5 there). Nothing separates the five full-strength versions: only Maggie ranks them.
- **Not tested:** camera terms and cleaned data were only tried at full strength, so the round says nothing about them at half strength.
- **Noses:** every full-strength version sets NoseWidth to 202–256 for both faces, against 128 at half. NoseHeight (up) is 232–256 on Marisa against 128, and 74–199 on Maggie against 46.
- **Average human face** (MediaPipe's canonical face, x and y only): young adult female NoseHeight +57 to +132 but NoseWidth only −17 to +54, with 3 sliders at the maximum in today's full fit; young adult male 9 at the maximum, NostrilHeight +256 in every full-strength setting tried. This face is not a valid average for the detector (review below): it is narrower in the nose than every real detection, so it can't say how much of the nose width is the human–Sim gap.
- **Limits:** two faces (the same as round 1), one rater, selfies only; half strength was the only version not at full strength, so it may be recognisable as the mildest. Test 4's full-strength fit of a studio portrait matched by eye.
- **Decision (2026-11-30):** young adult female fits are now made at half strength by default, like male ones (`conversion_fit.STRENGTH`; `fit` and CAS Studio use it). Provisional: revisit once head angle is handled.

#### Head angle (review of round 2, 2026-11-30)

The photo's up/down head angle differs from the CAS camera's view of the default Sim, and the fit reads part of that as nose shape.

- **Direction.** Read as a 3D head, the default shot has the nose tipped *down* from level: a photo has to be turned nose-down to match. All three methods below agree, and the detector's sign was checked on a photo with the nostrils showing (it reads as nose-up). The planning notes called this "chin up" (since corrected there); the fit's own camera term (`up_deg`, chin raised) has the right sign. The eye-to-nose distance alone can't show the direction: for the default shot it is below or above the average face's depending on which eye width it is divided by.
- **Size.** The estimates disagree. Degrees nose-down:

| method | female default | male default |
|---|---|---|
| detector's head pose | 3.6 | 1.9 |
| the game's 3D head fitted to the shot (range over landmark subsets and distances) | 2.3 (1.5–3.9) | 2.6 (2.2–3.6) |
| MediaPipe's average face fitted to the shot | 7.3 (6.3–9.5) | 4.7 (4.0–6.4) |

- **Turn each photo needs** to match the default shot, by detector pose / average-face fit: Maggie 0.4 / 3.0, Marisa 3.2 / 9.2, Emma 0.5 / 2.9, male selfie 5.4 / 8.2, passport scan 3.8 / 2.9, studio portrait 1.4 / 4.1. The detector pose is closer to the 3D-head fit on the default shots.
- **Effect on NoseHeight** at half strength, photo turned by those amounts: Marisa 128 → 102 (pose) or 52 (average face); Maggie 46 → 43 or 24. So the angle may explain much of the scrunched noses or only a little.
- **Other sliders move too.** Average face turned 6°: female NoseHeight +115 → 0, but NostrilHeight +42 → +170, NoseWidth 0 → −37 and 3 → 5 sliders at the maximum (male NostrilHeight stays +256). Male selfie turned 8°: NostrilHeight +66 → −256.
- **Turning by a per-photo estimate is not safe as it stands.** On calibration Sim and camera shots, where nothing should turn, the estimates differ from the default by 1.0° on average (up to 2.7°, female, detector pose; 0.4° male): slider shape reads as angle. Turning those shots lowered the share of single sliders recovered from 0.56 to 0.52 (pose) or 0.54 (average face) female, and 0.61 to 0.51 or 0.52 male; preset agreement 0.47 → 0.43 or 0.39.
- **Camera terms miss it:** for Marisa they find −0.6° to +0.3°, where +3° to +9° was expected; for Maggie −3.1° to −2.4°, where +0.4° to +3° was expected.
- **Nose width.** Width over face width: average face 0.233, default Sim female 0.268, studio portrait 0.269, passport scan 0.304, selfies 0.30–0.33. Camera closeness is a likely cause of the wide selfies, but these are different people, and the camera terms did not remove it.

### Blind round 3: photo tilt (2026-11-30)

**Question:** does a photo look better in game when its head is first tipped nose-down towards the game's view, and by how much?

- **Versions** (`calibrate validation --set 3`, `fit --tilt`): half strength, data as measured, no camera terms, l2 = 1; the photo tipped 0, 3, 6 and 9°. Nothing else differs.
- **Young adult female:** Maggie, Marisa and a third face, the studio portrait (`example1`, `data/tests/test1/example1.jpeg`: frontal, plain light, camera distance unknown). It is not new to the project (used in test 4), but was never ranked blind.
- **Young adult male** (tests the male default): the male selfie and the passport scan. Round 1's male set was shot but never ranked (below).
- **Files:** `data/tests/validationF3/<age-gender>`. The score's "gap to photo" column compares with the photo as taken, so it is no fair measure here: judge by the ranks. Ranks are whole numbers; shots tied for a lower place get the same one.
- **Blinding:** letters were shuffled with a random seed, kept in `seed.txt`. Until ranked, don't open or print `key.json`, `seed.txt`, `results/` (each records its tilt) or `predicted.json`. A rebuild needs the same photos in the same order and `--seed` from `seed.txt`, or the letters change.

**Reading rule** (set by the review, before any rating):

- Nose-down tilt steadily lowers NoseHeight, so a win at the largest tilt may only mean "a smaller nose looks better", not that the angle is right.
- A winner at 2–4° is consistent with the game camera's measured angle (female: 3D head 2.3°, detector pose 3.6°) for a photo taken level, but is not support on its own: the order test decides.
- A 9° win on every face, or on Maggie, points to a nose preference: treat the angle explanation as unproven.
- **Order between faces** (the main prediction; it holds whichever angle estimate is right, since both put the faces in the same order). Female: Marisa needs more tilt than the studio portrait, and that more than Maggie (detector pose 3.2 > 1.4 > 0.4°; average-face fit 9.2 > 4.1 > 3.0°). Male: the male selfie more than the passport scan (5.4 > 3.8°; 8.2 > 2.9°). If the angle explanation is right, each face's preferred tilt follows this order, ties allowed. If the largest tilt wins on every face regardless, that points to a nose preference, not the angle. The amounts (2–4° and so on) come second to the order.
- What a pass is worth, if each face's preferred tilt were one of the 4 at random:

| outcome | chance |
|---|---|
| female order, ties allowed (Marisa ≥ studio ≥ Maggie) | 20 of 64, about 1 in 3 |
| female strict order (Marisa > studio > Maggie) | 4 of 64, 1 in 16 |
| male order, ties allowed (selfie ≥ passport) | 10 of 16, about 2 in 3 |

  So only a strict female order is real support for the angle explanation. An inversion (Maggie's preferred tilt above Marisa's, say, or the passport's above the male selfie's) counts against it, and is the more informative result.
- If every face prefers the same middle tilt (3° or 6°), the order test is not confirmed, but the result supports one fixed default tilt for all photos (`conversion_fit.TILT_DEG`). That decision is the user's.
- Limit of the order test: some gaps are smaller than the 3° step between versions (studio and Maggie about 1° in both estimates; Marisa and studio, and the two male photos, under 2° by the detector's). Ties there say little.
- Each face gets exactly one first place; lower places may tie. If two versions are hard to separate, the rater still picks one and writes the near-tie in the notes column (e.g. "A and C close"); for the order test a marked near-tie counts as a tie.
- If 0° wins on every face, tilting as built doesn't help: keep conversion_fit.TILT_DEG at 0. The 0° version matches round 2's winner and may be recognised, so this is weaker evidence than a win by another tilt.
- Any other pattern is inconclusive: no change to defaults.

**Reading the notes** (fixed after the ranks came in, before any answer file was opened): "hard to tell a difference" was written on four of the five faces without naming a pair. Both readings are applied: (a) the top two are a near-tie; (b) all four versions are, so the face has no preferred tilt. A conclusion stands only if it holds under both.

**Judging:** tilt changes the whole face, not only the nose: at 9°, 12–17 sliders move by more than 32 steps (table below). The rater judges the whole face, and adds one line per face in the `notes` column on what differs between their top two. Each face gets exactly one first place; lower places may tie. If two versions are hard to separate, the rater still picks one and writes the near-tie in the notes column (e.g. "A and C close"); for the order test a marked near-tie counts as a tie.

**Blinding limit:** Maggie's and Marisa's 0° version sets the same sliders as a round 2 preset (checked): the half-strength winner. It may be recognised. Don't look at the earlier rounds' sheets while ranking.

**Male set of blind round 1** (`data/tests/validation1/young_adult_male`: same two photos; full, ¾ and ½ strength and capped at ±128): shot, with sheets, never ranked. Ranking it is a free blind check of the male half-strength default. Rank it and round 3 before scoring either, and keep its `key.json`, `results/` and `predicted.json` closed until then: for each of the two faces, one of its presets sets the same sliders as round 3's 0° one (checked without revealing which), presumably the half-strength one, so unblinding it early could give that away.

**Qualification, also noted before rating:** the tilt a photo needs is the game's angle minus the photo's own, so it differs by face. Estimates from the head-angle checks above, in degrees (male game angle: 3D head 2.6°, detector pose 1.9°):

| photo | Maggie | Marisa | studio | male selfie | passport |
|---|---|---|---|---|---|
| detector pose | 0.4 | 3.2 | 1.4 | 5.4 | 3.8 |
| average-face fit | 3.0 | 9.2 | 4.1 | 8.2 | 2.9 |

By the average-face estimate, a 6–9° winner on Marisa or the male selfie would also fit the angle explanation; by the detector's, a Maggie winner near 0° would.

**Sliders each tilt moves by more than 32 steps** against no tilt (all 4 presets of each face differ):

| face | sliders set without tilt | 3° | 6° | 9° |
|---|---|---|---|---|
| Maggie | 16 | 7 | 12 | 17 |
| Marisa | 18 | 5 | 8 | 12 |
| studio | 22 | 7 | 13 | 15 |
| male selfie | 22 | 6 | 11 | 14 |
| passport | 19 | 5 | 11 | 13 |

**After rating:** report every slider change per version, so that side effects (NostrilHeight above all) can be checked against the ranks.

#### Result (ranked 2026-11-30): inconclusive, no change to defaults

Ranks by eye, 1 = most like the person. All sets were ranked before any was scored.

| face | 0° | 3° | 6° | 9° | note |
|---|---|---|---|---|---|
| Maggie | 4 | 2 | 1 | 3 | hard to tell a difference |
| Marisa | 4 | 1 | 3 | 2 | hard to tell a difference |
| studio | 4 | 3 | 2 | 1 |  |
| male selfie | 3 | 2 | 4 | 1 | hard to tell a difference |
| passport | 3 | 4 | 2 | 1 | hard to tell a difference |
| mean | 3.6 | 2.4 | 2.4 | 1.6 | |

**What the notes mean:** the rater confirmed, after the result was reported, that "hard to tell a difference" meant all four versions (reading (b)). So Maggie, Marisa, the male selfie and the passport scan have no preferred tilt; their ranks above carry no preference, and the mean row (and `validation-score`, which counts them) shouldn't be read as a win for 9°. Only the studio portrait has one: 9°, with the rest in tilt order.

**Against the reading rule:**

| rule | outcome |
|---|---|
| order between faces (female and male) | untestable: only one face has a preference |
| same tilt preferred on every face, or 9° or 0° on every face | no: four faces have none |
| 9° on Maggie | no preference on Maggie |

So the angle explanation is neither supported nor contradicted: no change to defaults (`TILT_DEG` stays 0).

**Decision (user, 2026-11-30):** go forward with 0° tilt and keep the other changes: young adult half strength, the `fit --tilt` option (off), `--seed` and the ranked-folder guard. Camera terms and cleaned data stay selectable and off.

**One face only, not part of the rule:** the studio portrait's NoseHeight is 0 at 3, 6 and 9°, so its preference for more tilt is not about nose lift between those three: mouth, eye corners and nose bridge differ.

**Shot check** (after ranking): female 12 of 12 shots closest to their own preset's prediction; male 6 of 8, each miss nearer a neighbouring tilt by 2% or less.

**Male set of blind round 1:** only the selfie got a first place, which went to half strength; the passport scan was not ranked. The rater's note on both: none look accurate. (Shot check: selfie 4 of 4, passport 1 of 4, misses by 4% or less between strengths that look alike.)

**What this means:** on four of five faces, tilts of up to 9° could not be told apart by eye, although 9° moves 12–17 sliders by more than 32 steps: changes of that size are not a useful thing to test by eye here. Also, the male fits did not look like the person at any strength tried. That bears on go/no-go criterion 3 of the handoff (results recognisable to people who know the subject).

##### Slider values per tilt (MasterController)

*Maggie*

| slider | 0° | 3° | 6° | 9° |
|---|---|---|---|---|
| **rank by eye** | 4 | 2 | 1 | 3 |
| MouthDefinition | +0 | +0 | +113 | +128 |
| UpperLipWidth | +128 | +72 | +12 | +23 |
| EyesUpperLidFlat | +99 | +0 | +0 | +0 |
| BridgeWidth | +0 | +0 | +68 | +94 |
| ChinScale | +0 | -60 | -85 | -91 |
| MouthCurve | +0 | +0 | +0 | -89 |
| MouthHeight | +0 | +0 | +0 | -77 |
| BrowHeight | -66 | -80 | -110 | -128 |
| LowerLipThickness | -57 | -56 | +0 | +0 |
| EyeShape | +0 | -55 | -45 | -41 |
| ChinHeight | +51 | +0 | +0 | +0 |
| EyeCornerHeight | +78 | +124 | +128 | +128 |
| NoseHeight | +46 | +24 | +0 | +0 |
| JawShape | -41 | +0 | +0 | +0 |
| BrowRotate | +15 | +30 | +47 | +48 |
| FaceHeight | +33 | +19 | +13 | +0 |
| JawHeight | -33 | -26 | -19 | +0 |
| MouthWidth | +102 | +125 | +128 | +128 |
| HeadWidth | -103 | -113 | -128 | -128 |
| EyeHeight | +0 | +0 | +4 | +18 |
| EyeDistance | +58 | +57 | +61 | +64 |
| UpperLipThickness | +0 | +0 | +0 | -4 |

Same at every tilt: EyesApex +128, NoseWidth +128.

*Marisa*

| slider | 0° | 3° | 6° | 9° |
|---|---|---|---|---|
| **rank by eye** | 4 | 1 | 3 | 2 |
| JawShape | -128 | -95 | +0 | +0 |
| EyeCornerHeight | +0 | +0 | +31 | +108 |
| EyeShape | -10 | -4 | -54 | -106 |
| MouthHeight | +0 | -53 | -78 | -98 |
| NoseBridgeHeight | +34 | +48 | +127 | +128 |
| UpperLipShape | +84 | +0 | +0 | +0 |
| JawHeight | -13 | -2 | +0 | +69 |
| ChinScale | +80 | +0 | +0 | +0 |
| NoseHeight | +128 | +105 | +73 | +53 |
| ChinHeight | +71 | +57 | +67 | +5 |
| EyeScale | -63 | -73 | -56 | -24 |
| MouthWidth | +78 | +37 | +36 | +39 |
| BrowCurve | +28 | +0 | +0 | +0 |
| EyesApex | +106 | +111 | +101 | +128 |
| BrowHeight | -79 | -79 | -90 | -93 |
| FaceHeight | +3 | +10 | +14 | +0 |
| HeadWidth | -50 | -54 | -53 | -55 |
| EyeHeight | +0 | +0 | +0 | +4 |
| NoseScale | -2 | +0 | +0 | +0 |

Same at every tilt: EyeDistance +128, NoseWidth +128.

*studio*

| slider | 0° | 3° | 6° | 9° |
|---|---|---|---|---|
| **rank by eye** | 4 | 3 | 2 | 1 |
| BridgeWidth | +0 | +53 | +128 | +128 |
| MouthCurve | +0 | +0 | -53 | -128 |
| MouthDefinition | +0 | +0 | +53 | +128 |
| EyeCornerHeight | +22 | +73 | +119 | +128 |
| MouthHeight | -11 | -35 | -74 | -105 |
| NostrilHeight | +23 | +94 | +58 | +13 |
| EyesApex | +1 | +45 | +76 | +45 |
| JawShape | -53 | -19 | +0 | +18 |
| ChinHeight | +52 | +35 | +3 | +0 |
| JawDepth | +48 | +0 | +0 | +0 |
| LowerLipWidth | -48 | -21 | +0 | +0 |
| UpperLipWidth | +44 | +28 | +0 | +0 |
| FaceHeight | +42 | +3 | +0 | +0 |
| JawHeight | -32 | -17 | -6 | +10 |
| BrowHeight | -57 | -64 | -60 | -97 |
| EyeShape | -70 | -71 | -75 | -103 |
| ChinScale | +0 | -2 | -31 | -29 |
| EyeHeight | +0 | +26 | +24 | +30 |
| NoseHeight | +26 | +0 | +0 | +0 |
| UpperLipShape | +25 | +13 | +0 | +0 |
| JawWidth | +12 | +10 | +0 | -12 |
| NoseBridgeHeight | +0 | +0 | +0 | +22 |
| LowerLipShape | +19 | +0 | +0 | +0 |
| NoseWidth | +18 | +0 | +0 | +0 |
| EyeScale | -26 | -33 | -39 | -22 |
| BrowRotate | +5 | +10 | +7 | +21 |
| EyeDistance | -33 | -32 | -26 | -19 |
| HeadWidth | -33 | -33 | -35 | -45 |
| EyeRotation | +0 | +0 | +0 | +1 |

Same at every tilt: .

*male selfie*

| slider | 0° | 3° | 6° | 9° |
|---|---|---|---|---|
| **rank by eye** | 3 | 2 | 4 | 1 |
| JawWidth | +128 | +128 | +46 | -47 |
| NostrilHeight | +33 | -33 | -103 | -128 |
| LowerLipThickness | +0 | +65 | +128 | +128 |
| UpperLipThickness | +121 | +64 | +22 | +0 |
| JawDepth | -128 | -121 | -80 | -18 |
| JawCheekJowls | +0 | +0 | +53 | +106 |
| EyeLidHeight | +0 | +0 | +40 | +78 |
| CheekFullness | +6 | +5 | +30 | +65 |
| BrowHeight | +128 | +118 | +97 | +73 |
| BrowRotate | +30 | +49 | +69 | +83 |
| ChinScale | -78 | -126 | -128 | -128 |
| JawShape | -38 | +0 | +0 | +0 |
| NoseRotate | +36 | +0 | +0 | +0 |
| EyeRotation | +0 | +0 | +9 | +34 |
| BrowCurve | +26 | +0 | +0 | +0 |
| HeadWidth | -120 | -128 | -120 | -103 |
| ChinHeight | -128 | -128 | -128 | -107 |
| NoseHeight | +90 | +97 | +90 | +76 |
| EyeScale | +0 | -2 | -4 | -12 |
| EyeDistance | +23 | +20 | +23 | +29 |
| FaceHeight | +0 | +6 | +3 | +0 |
| JawHeight | -6 | -4 | +0 | -2 |
| EyeHeight | +0 | +0 | +0 | +1 |

Same at every tilt: EyeShape -128, EyesUpperLidFlat +128, MouthHeight -128, MouthWidth +128, NoseWidth +128, UpperLipShape +128.

*passport*

| slider | 0° | 3° | 6° | 9° |
|---|---|---|---|---|
| **rank by eye** | 3 | 4 | 2 | 1 |
| JawWidth | +128 | +52 | -75 | -128 |
| ChinScale | +0 | -60 | -102 | -128 |
| EyeLidHeight | +0 | +0 | +52 | +128 |
| LowerLipThickness | -102 | -105 | -59 | +0 |
| CheekFullness | +1 | +38 | +100 | +84 |
| MouthCurve | +47 | +0 | +0 | -44 |
| ChinDepth | +0 | +0 | +30 | +81 |
| NostrilHeight | -56 | -86 | -99 | -128 |
| NoseHeight | +53 | +39 | +15 | +0 |
| EyesUpperLidFlat | +77 | +91 | +123 | +128 |
| BrowHeight | +50 | +19 | +0 | +0 |
| EyesApex | +27 | +9 | +0 | -13 |
| BrowRotate | +67 | +85 | +99 | +105 |
| ChinHeight | -92 | -128 | -128 | -111 |
| EyeCornerHeight | +0 | +0 | +0 | +30 |
| MouthWidth | +0 | +0 | +8 | +27 |
| HeadWidth | -112 | -118 | -107 | -94 |
| JawDepth | -128 | -128 | -106 | -123 |
| EyeHeight | +27 | +38 | +37 | +18 |
| EyeScale | +0 | +0 | +0 | -14 |
| JawHeight | -6 | -4 | -9 | -15 |
| NoseRotate | +3 | +0 | +0 | +0 |

Same at every tilt: EyeShape -128, MouthHeight -128, NoseWidth +128.

## What worked

- Fitting against the slider effects measured in game: in game (test 4) the face goes from 2.34% to 0.65–0.69% from the photo; the estimate was 0.47–0.49%.
- Depth weight and region balance improve the mesh fit a little (3.20% → 3.10%), mostly on the outline and lips. They can't fix the mesh model's wrong slider effects.

## What didn't

- The mesh basis's slider effects: the fit tunes sliders the detector barely sees in game (test 2, test 3). In test 4 its fit left the face further from the photo than the default face.

## Open questions

- ~~Drop the halves within the noise, or keep them?~~ Test 4: a tie within noise (0.69% vs 0.65%); the cut stays the default for its 4 fewer sliders.
- ~~Do slider effects add up?~~ Test 4: nearly. Combined, they land 0.6% from the prediction, against 0.19% noise.
- Few faces so far. Photo distance and angle matter: test 5's close-range selfie pushed 10 sliders to the end of their range. Blind rounds 1 and 2 are ranked (female; Maggie and Marisa both times). Round 3 (female and male, tilt) was ranked and was inconclusive; of round 1's male set only one first place was given.
- The remaining 0.6% gap: is it the camera's perspective, slider combinations, or the detector? A second calibration pass at a different camera distance could tell.
- ~~Should young adult female fits default to half strength, like male ones?~~ Yes, provisionally (blind rounds 1 and 2).
- ~~Blind round 2: do camera terms and a stronger penalty beat half strength by eye?~~ No, not at full strength. Do they help at half strength?
- Does turning the photo to the CAS camera's angle look better by eye, and by how much should it turn? Blind round 3 (above) could not tell.
- Why do the male fits not look like the person at any strength or tilt tried? Which features are wrong has not been asked yet.
- Fitting the difference from an average human face (`offset`) on the game data would need an average of detector output on frontal photos taken from 1 m or more: MediaPipe's canonical face is not that (round 2 review), and there are too few such photos yet.
- ~~Should the cleaned data use a lower noise cut than 0.3 mm?~~ Yes, 0.2 mm (review follow-up above).
