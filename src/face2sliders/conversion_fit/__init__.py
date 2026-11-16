"""Goals 2, 5 and 6: photo landmarks → slider weights → MasterController values.

Connects ``face_digestion`` (photo → 478 landmarks) to ``slider_basis`` (Sims head and slider
effects at the same 478 landmarks). Modules, in pipeline order:
- ``align``: photo landmarks → fit target in the Sims head's frame (raw shape or offset)
- ``fit``: bounded elastic-net fit of one weight per FACE half, with a slider cap
- ``mapping``: weight ↔ MasterController value, region flags → CAS panel
- ``pipeline``: all of the above for one face, shared by ``face2sliders fit`` and the server
"""

AGE_GENDERS = ["young_adult_female", "adult_female", "young_adult_male", "adult_male"]

# Defaults of `face2sliders fit`. The server uses them too, with the page's age and gender.
AGE_GENDER = "young_adult_female"
STRATEGY = "raw"
L1 = 1.0
L2 = 1.0
HOLDOUT = 0.0
