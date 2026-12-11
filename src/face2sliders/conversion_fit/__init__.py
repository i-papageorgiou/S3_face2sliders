"""Turn photo landmarks into MasterController values (goals 2, 5, 6).

Connects ``face_digestion`` (photo → 478 landmarks) to ``slider_basis``
(Sims head and slider effects at the same 478 landmarks).

Pipeline modules

- ``align``: photo landmarks → fit target in the Sims head's frame (raw
  shape or offset)
- ``fit``: bounded elastic-net fit of one weight per FACE half, with a
  slider cap
- ``mapping``: weight ↔ MasterController value, region flags → CAS panel
- ``pipeline``: a fit for one face, shared by the server and
  ``face2sliders fit``
"""

AGE_GENDERS = [
    "young_adult_female",
    "adult_female",
    "young_adult_male",
    "adult_male",
]
# Calibrated in game by default (`face2sliders calibrate`): the ones
# with a mesh basis today.
CALIBRATED = ("young_adult_female", "young_adult_male")

# Defaults of `face2sliders fit`. The server uses them too, with the
# page's age and gender.
AGE_GENDER = "young_adult_female"
STRATEGY = "raw"
L1 = 1.0
L2 = 1.0
HOLDOUT = 0.0
DEPTH_WEIGHT = 0.3  # mesh basis; a game basis has no depth, so 0
BALANCE = True  # equal weight for the outline, eyes, brows, nose and lips
# A game basis's halves that move less than this (mm, RMS at full
# strength) are left out: one screenshot's noise. Halves with no effect
# in a front view still measured 0.08–0.35 mm in test 3
# (notes/goal7_evaluation.md). A mesh basis has no noise, so 0 there.
NOISE_MM = 0.3
# The same cut for the cleaned game data (``calibrate build``).
# Averaging and smoothing lower the noise: the halves that move nothing
# in the mesh model's front view measure 0.18 → 0.10 mm (female) and
# 0.16 → 0.10 mm (male) median, at most 0.21 and 0.30 mm cleaned. At 0.2
# mm one of them gets through per Sim, as at 0.3 mm on the data as
# measured. A fit picks it only when told to (``--min-effect``, or a
# blind round's version).
NOISE_MM_CLEANED = 0.2
# Every fitted weight is multiplied by this, per age and gender (fixed
# sliders aside). Test 5 (notes/goal6_fit.md): on the young adult male,
# the fit at half strength looked more like the person in game than the
# full fit did, though the landmarks put the full fit closer (1.67%
# against 2.15%). The full fit pushed 10 of 22 sliders to the end of
# their range. Young adult female is provisional: half strength ranked
# best by eye in blind rounds 1 and 2 (the same faces, one rater,
# selfies), as test 5 did on the male. Round 1's mean ranks put it first
# of four; round 2 first of six on both faces. Revisit once the photo's
# head angle is handled.
STRENGTH = {"young_adult_female": 0.5, "young_adult_male": 0.5}
# Degrees the photo's head is tipped nose-down before it is lined up on
# a game basis (``align.tilt_points``, `fit --tilt`). The game's default
# view shows the nose lower than a level head, by an amount not yet
# settled (notes/goal6_fit.md, head angle). 0: blind round 3 was
# inconclusive, and the user kept 0.
TILT_DEG = 0.0
# Off by default (`fit --camera`): no camera version won blind round 2
# (notes/goal6_fit.md).
CAMERA = False
# How strongly each camera term (``align.CAMERA_TERMS``) is held at 0,
# mm² per unit². These are small beside the data; the 2D line-up is left
# free. At 0.1, a 3° head turn changes the fitted sliders about a tenth
# as much as without the camera terms; at 10, more than half as much
# (notes/goal6_fit.md).
CAMERA_PENALTY = {
    "up_deg": 0.1,
    "right_deg": 0.1,
    "closeness": 1.0,
    "shift_x_mm": 1e-6,
    "shift_y_mm": 1e-6,
    "scale_pct": 1e-6,
    "spin_deg": 1e-6,
}
