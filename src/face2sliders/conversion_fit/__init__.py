"""Goals 2, 5 and 6: photo landmarks → slider weights → MasterController values.

Connects ``face_digestion`` (photo → 478 landmarks) to ``slider_basis`` (Sims head and slider
effects at the same 478 landmarks). Modules, in pipeline order:
- ``align``: photo landmarks → fit target in the Sims head's frame (raw shape or offset)
- ``fit``: bounded elastic-net fit of one weight per FACE half, with a slider cap
- ``mapping``: weight ↔ MasterController value, region flags → CAS panel
"""
