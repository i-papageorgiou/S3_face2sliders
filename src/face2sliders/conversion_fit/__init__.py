"""Goals 2, 5 and 6: photo landmarks → slider weights → MasterController values.

Connects ``face_digestion`` (photo → 478 landmarks) to ``slider_basis`` (Sims head and slider
effects at the same 478 landmarks). Modules, in pipeline order:
- ``align``: photo landmarks → fit target in the Sims head's frame (raw shape or offset)
- ``fit``: bounded elastic-net fit of one weight per FACE half, with a slider cap
- ``mapping``: weight ↔ MasterController value, region flags → CAS panel
- ``pipeline``: all of the above for one face, shared by ``face2sliders fit`` and the server
"""

AGE_GENDERS = ["young_adult_female", "adult_female", "young_adult_male", "adult_male"]
# Calibrated in game by default (`face2sliders calibrate`): the ones with a mesh basis today.
CALIBRATED = ("young_adult_female", "young_adult_male")

# Defaults of `face2sliders fit`. The server uses them too, with the page's age and gender.
AGE_GENDER = "young_adult_female"
STRATEGY = "raw"
L1 = 1.0
L2 = 1.0
HOLDOUT = 0.0
DEPTH_WEIGHT = 0.3  # mesh basis; a game basis has no depth, so 0
BALANCE = True  # equal weight for the outline, eyes, brows, nose and lips
# A game basis's halves that move less than this (mm, RMS at full strength) are left out: one
# screenshot's noise. Halves with no effect in a front view still measured 0.08–0.35 mm in
# test 3 (notes/goal7_evaluation.md). A mesh basis has no noise, so 0 there.
NOISE_MM = 0.3
# Every fitted weight is multiplied by this, per age and gender (fixed sliders aside). Test 5
# (notes/goal6_fit.md): on the young adult male, the fit at half strength looked more like the
# person in game than the full fit did, though the landmarks put the full fit closer (1.67%
# against 2.15%). The full fit pushed 10 of 22 sliders to the end of their range.
STRENGTH = {"young_adult_male": 0.5}
