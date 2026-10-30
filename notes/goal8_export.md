# Goal 8: Face Preset Editor export

**Status:** in progress (desk research done; export written in `export/fpe_xml.py`, not yet converted or checked in game)
**Verdict:** (pending)

## Question
Can a fit result become a working in-game preset through Face Preset Editor?

## Evidence

Everything below was read from code, without running the game. Details are in [sims3_slider_formats.md](../docs/sims3_slider_formats.md), section 5.

- **Region text is `Head`.** The CIL of `ld_PresetMaker.package` (`PresetMaker.OnPresetDump`) writes `Region` as `FacialBlend.PresetFacialRegions.ToString()`. That enum, in the game's `SimIFace.dll`, defines `Head = 0x280`, `Eyes = 1`, `Nose = 2`, `Mouth = 4`. The string `Head and Ears` appears only in the mod's notification text.
- **One Head preset can carry every slider.** `CASLogic.SetBlendAmount` (in `Sims3GameplaySystems.dll`) applies every FACE in a preset without filtering by region. It also zeroes other non-zero sliders in any region the preset touches (`OutfitUtils.GetCompoundBlendRegions`). The mod's own `force` option exports all sliders as one Head preset, which is consistent with this.
- **Panels match presets by exact region value.** `OutfitUtils.GetPresetBlendsForRegion` compares the preset's region with the panel's: Head & Ears = 640, Eyes = 1, Nose = 2, Mouth = 4.
- **New risk: groups.** Preset entries are looked up with the preset's group, not their own. Base-game human FACE resources and presets all use group 0. Pets (EP05) use `0x48000000` for both. Custom slider mods are unchecked.

How the code was read:

- The game's script assemblies were decrypted from the Mac install's `gameplay.package` and `scripts.package` with the S3SA scheme from s3pi's `ScriptResource`.
- They were disassembled with `dnfile` + `dncil`, and with `monodis` for enum definitions.
- The scripts used are throwaway and live outside the repo.

## What worked

## What didn't

## Open questions
- Do common custom slider mods use group 0 for their FACE resources?
- In-game confirmation that a single Head preset reproduces the JSON's MasterController values.
