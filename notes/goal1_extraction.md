# Goal 1: Extract EA facial slider data

**Status:** done (first pass, 2026-10-30)
**Verdict:** feasible with caveats

## Question
Can the base head mesh and every EA facial slider's effect be extracted programmatically into a usable numeric form?

## Evidence

Code: [slider_basis/](../src/face2sliders/slider_basis/). Run with
`uv run face2sliders convert --age-gender young_adult_female`, which writes
`data/basis/<age_gender>.npz` (slider basis at the 478 MediaPipe landmarks) and an `.obj` for a
visual check. Tests: [tests/test_slider_basis.py](../tests/test_slider_basis.py), including one
against the real game files.

Results on the Mac install (base game `FullBuild0` + `DeltaBuild0`):

| | young adult female | young adult male |
|---|---|---|
| EA sliders with an effect on the head | 66 | 65 |
| slider directions (FACE halves) | 111 | 109 |
| of which bone-driven / morph | 69 / 42 | 69 / 40 |
| landmarks placed on the head | 468 of 478 | 468 of 478 |
| median landmark snap distance | 1.4 mm | 1.3 mm |

Checks that the decoding is right:
- The two halves of every two-way slider point in opposite directions (correlation −0.97 to
  −1.0 for Face Height, Nose Scale, Eye Distance, Jaw Depth).
- Largest vertex movement per slider at weight 1: 1–19 mm.
- The rig's rest pose (`auRig`) matches the skin controller's inverse bind matrices within 0.1 mm.
- Mouth-corner landmarks land within 3–4 mm of the mouth bones, and nose tip on the nose.
- Rendered Nose Scale and Jaw Chin Depth change the head the expected way.

## What worked

How the game stores a slider (correcting `docs/sims3_slider_formats.md` where it differs):
- **FBLN** (`0xB52F5055`) is the slider. Its key table lists 1 or 2 FACE halves, positive side
  first. Named via the package's name map (NMAP).
- **FACE** (all version 8): name (UTF-16BE), BGEO key (same instance), then one entry per
  age/gender: `region, geom_count, geom items, bone_count, bone items`, each item
  `(age/gender flags, amount, key index)`. The bone item points at a per-age VPXY, whose key
  table points at the BOND.
- **Each FACE half is either a morph or a bone pose, never both.** 2/3 of EA halves are bone
  poses, including Face Height, Eye Distance, Nose Scale and Jaw Depth. Their BGEO holds only
  normal (shading) deltas.
- **BGEO** header order is `magic, version, entry count, LOD count, word count, vector count,
  8, 12, entry offset, word offset, vector offset`. Word bit 0 = position, bit 1 = normal,
  upper 14 bits = signed move of a running index that carries on across blocks (+ previous
  block's vector count at each new block). Values: `(raw − 0x8000) / 2000`. Vertex numbers are
  the GEOM `VertexID` element (usage 10), shared by seam duplicates.
- **BOND** is RCOL-wrapped: bone hash (FNV-32 of the lower-case name), offset, scale change
  (0 = none), rotation as a change from identity `(x, y, z, w − 1)`.
- **Head mesh** `afFace_lod0` + `afFace_lod0_2` (the parts with vertex ids); `_1`, `_3` don't morph.
- **Skeleton**: `auRig` in `DeltaBuild0` is the readable non-Granny format (257 bones, parent
  links). The `FullBuild0` copy is Granny/Oodle-compressed. The hierarchy matters: Nose Scale
  scales `b__NoseArea__`, whose children carry the nose vertices.
- Bone sliders: delta applied to the bone's local transform, passed down the hierarchy, then
  linear blend skinning with the head's weights.

## What didn't

- Treating face bones as independent (no hierarchy) under-estimated Nose Scale by about 7×.
- The SimsWiki BGEO pointer description is ambiguous; CmarNYC's TS4 BGEO reader settled it.

## Open questions

- **Exact bone-delta semantics** (offset in parent vs. bone space, order of scale and rotation)
  are a reasonable reading, not confirmed in game. A CAS screenshot comparison at known slider
  values (Goal 7) would confirm it.
- Bone sliders are only approximately linear in the weight (rotation). The basis uses weight 1.
- Landmark placement uses a scaled rigid fit; Sim proportions differ from humans, so single
  landmarks (outer jawline, eyes) can sit a few mm off. Goal 5 may need a non-rigid fit.
- Iris landmarks (468–477) are not placed.
- Custom slider mods (Goal 3) and teen/elder/child heads are not covered yet.
