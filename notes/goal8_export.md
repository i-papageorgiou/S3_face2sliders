# Goal 8: Preset export

**Status:** in progress (export written as `.package` in `export/package.py` and as Face Preset Editor XML in `export/fpe_xml.py`; first in-game test passed, slider values not yet checked against the JSON)
**Verdict:** (pending)

## Question
Can a fit result become a working in-game preset, written directly as a `.package` or through Face Preset Editor?

## Evidence

Read from code, without running the game. Details are in [sims3_slider_formats.md](../docs/sims3_slider_formats.md), section 5.

- **Region text is `Head`.** The CIL of `ld_PresetMaker.package` (`PresetMaker.OnPresetDump`) writes `Region` as `FacialBlend.PresetFacialRegions.ToString()`. That enum, in the game's `SimIFace.dll`, defines `Head = 0x280`, `Eyes = 1`, `Nose = 2`, `Mouth = 4`. The string `Head and Ears` appears only in the mod's notification text.
- **One Head preset can carry every slider.** `CASLogic.SetBlendAmount` (in `Sims3GameplaySystems.dll`) applies every FACE in a preset without filtering by region. It also zeroes other non-zero sliders in any region the preset touches (`OutfitUtils.GetCompoundBlendRegions`). The mod's own `force` option exports all sliders as one Head preset, which is consistent with this.
- **Panels match presets by exact region value.** `OutfitUtils.GetPresetBlendsForRegion` compares the preset's region with the panel's: Head & Ears = 640, Eyes = 1, Nose = 2, Mouth = 4. EA's own head presets store 128, which the game evidently maps to the same panel.
- **New risk: groups.** Preset entries are looked up with the preset's group, not their own. Base-game human FACE resources and presets all use group 0. Pets (EP05) use `0x48000000` for both. Custom slider mods are unchecked.
- **Custom presets sort last.** `OutfitUtils.get_CompoundBlends` loads every CBLN, Mods included, and sorts by `SortOrder` from the `BlendPresets` table in `GameplayData.package`, highest first. Presets missing from the table count as 0, and all base-game entries are 1 to 15.5. Ties between custom presets have no fixed order.
- **Thumbnails: shipped for EA's presets, rendered otherwise.** The preset grid asks the engine for a thumbnail keyed by the preset key plus species, age and gender. EA's presets have ready PNGs in the install's `Thumbnails/CasThumbnails.package`: types `0x626F60CC` / `CD` / `CE` (32, 128 and 256 px), group = age and gender flags (`0x11002`–`0x11040` male, `0x12002`–`0x12040` female), instance = the preset's ID. Rendered ones are cached in the user's `Thumbnails\CASThumbnails.package`.
- **No name on hover.** `PopulatePresetsGrid` sets each preset's tooltip to its name, but the game shows no tooltip (checked in game, 2026-11-16). The thumbnail is the only way to tell custom presets apart.

Checked against files (2026-11-16):

- All 60 CBLN resources in the Mac install's `FullBuild0.package` share the layout: version 2, flags `0x12010`, 20-byte slider entries.
- `export/package.py` reproduces Face Preset Editor's `.compblend` output byte for byte for the four first-test presets. Their IDs equal `fnv64(name)`. `tests/test_export.py` pins the Mouth preset.

How the code was read:

- The game's script assemblies were decrypted from the Mac install's `gameplay.package` and `scripts.package` with the S3SA scheme from s3pi's `ScriptResource`.
- They were disassembled with `dnfile` + `dncil`, and with `monodis` for enum definitions.
- The scripts used are throwaway and live outside the repo.

## What worked

- **First in-game test (2026-11-16, `data/tests/test1`).** Four presets (Face/Head 640, Eyes, Nose, Mouth) were built with Face Preset Editor and s3pe, placed in `Mods\Packages`, and loaded in CAS on a young adult female. The Head preset with type 640 appeared in Head & Ears.
- **Landmark check of the result** (`python -m face2sliders.eval.compare`, neutral-pose screenshot):
  - model's predicted Sim vs photo: 2.3%
  - in-game Sim vs predicted Sim: 3.6%
  - in-game Sim vs default head: 5.1%
  - All values are RMS as a share of the outer eye-corner distance.
  - The first screenshot had the Sim's idle smile, which inflated the lips and eyes numbers.

- **Custom thumbnails work (2026-11-16, `data/tests/test2`).** Each preset's `.package` carries labelled PNGs (types `0x626F60CC`/`CD`/`CE`, the preset's ID, groups for every human age and gender). CAS's Head & Ears row showed the labels instead of rendered faces, so presets can be told apart. Custom presets appeared in no fixed order.
- **CAS Studio writes the thumbnail (2026-11-17).** The page's Face Presets panel has a color (six choices) and a required name of up to 30 characters, shown on the thumbnail. The preset and its file are named `f2s_<name>` (accents dropped, other characters → `_`), so saving under the same name replaces the earlier preset in game. The page draws the 256 px picture; the app (`export/package.thumbnail_pngs`) makes the 128 and 32 px copies and stores all three for every human age and gender, the test2 layout. A package saved this way is not yet checked in game.

## What didn't

- **Presets that list only the fitted sliders depend on the starting face** (test1b/test1c, 2026-11-16). The `max00` preset, with no sliders, left the face sliders at the random Sim's values. As the code reading predicts, the game resets only the parts a preset lists and the regions of its non-zero ones. Fix: every preset now lists every face part (`fpe_xml.face_parts`: the basis's parts plus `EXTRA_PARTS`), unused ones at 0. CAS Studio's save does the same. Not yet checked in game.

## Open questions
- `data/tests/test1d` / `test2`: does a preset listing every face part at 0 reset a random Sim to the default face?
- Do common custom slider mods use group 0 for their FACE resources?
- In-game confirmation that a single Head preset reproduces the JSON's MasterController values.
- In-game check of a package written by `fit --package` (byte-identical to Face Preset Editor's CBLN, but the package container differs: uncompressed, index flags 0).
- A default-Sim screenshot taken the same way as the preset screenshot, to measure what the presets changed.
