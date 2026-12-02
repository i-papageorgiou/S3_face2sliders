# Sims 3 slider formats and the MasterController value mapping

Reference notes for Goals 1–3. They are compiled from the SimsWiki format pages and from the source code of community tools, with copies in [reference_repos/](reference_repos/). Nothing here has been verified against game files or in-game yet. Unverified points are marked as such.

## 1. Resource types

A face slider involves several resource types inside a `.package` file. These type IDs come from s3pi's [Extensions.txt](reference_repos/ChaosMageX_s3pi-wrappers/lib/s3pi_current/Extensions.txt).

| Tag | Type ID | Extension | Role |
|---|---|---|---|
| FACE | `0x0358B08A` | `.faceblend` | One slider direction. References morphs (BGEO) and/or bone deltas (BOND). |
| BGEO | `0x067CAA11` | `.blendgeom` | Morph data: per-vertex position and normal deltas. |
| BOND | `0x0355E0A6` | `.bonedelta` | Bone (slot) position, scale and rotation adjustments. |
| FBLN | `0xB52F5055` | `.facialblend` | Pairs the two FACE resources of a bidirectional slider. **Format undocumented.** |
| CBLN | `0x051DF2DD` | `.compblend` | A face preset: a list of (amount, FACE key) pairs. |
| GEOM | `0x015A1849` | `.simgeom` | Mesh geometry (the base head). |
| VPXY | `0x736884F1` | `.proxy` | Proxy/index resource that FACE entries point into. |
| BONE | `0x00AE6C67` | `.skcon` | Skeleton. |

The EA FACE resources are in `FullBuild0.package` and `DeltaBuild0.package`, where s3pe can filter by the FACE tag ([Face Preset Editor guide](https://modthesims.info/d/664206)). Custom slider mods use the same resource type.

## 2. FACE (`0x0358B08A`)

Source: [SimsWiki FACE](https://simswiki.info/wiki.php?title=Sims_3:0x0358B08A), last edited December 2012. The page's author writes "I've not worked out the entry format exactly", so expect to check this against real files.

| Field | Type | Notes |
|---|---|---|
| Version | DWORD | Known values: 7 (possibly store content only), 8, and 10 (Sims Medieval, otherwise like 7). |
| TGI offset | DWORD | Points to the resource key table. |
| TGI size | DWORD | 4 + count × 16. Version 8 adds 8 unexplained bytes. |
| Part name | String | Length-prefixed, UnicodeBE. |
| Constant | DWORD | Always 2. |
| BGEO key | DWORD type, DWORD group, QWORD instance | **Version 8 only.** References the BGEO resource. |
| Entry count | DWORD | |
| *For each entry:* | | |
| Facial region flags | DWORD | See the table below. |
| GEOM count | DWORD | |
| *For each GEOM:* flags, amount, index | DWORD, FLOAT, DWORD | Age/species/gender/handedness flags, blend amount, index into the TGI table (VPXY). |
| Bone count | DWORD | |
| *For each bone:* flags, amount, index | DWORD, FLOAT, DWORD | Same layout as the GEOM entries. |
| Resource key table | | Versions 7 and 10 point to VPXY resources here. |

Facial region flags:

| Bit | Value | Region |
|---|---|---|
| 0 | `0x001` | Eyes |
| 1 | `0x002` | Nose |
| 2 | `0x004` | Mouth |
| 3 | `0x008` | TranslateMouth |
| 4 | `0x010` | Ears |
| 5 | `0x020` | TranslateEyes |
| 6 | `0x040` | Face |
| 7 | `0x080` | Head |
| 8 | `0x100` | Brow |
| 9 | `0x200` | Jaw |
| 10 | `0x400` | Body |
| 11 | `0x800` | Eyelashes |

The age/species/gender/handedness flags are defined on the SimsWiki CAS Part Flags page.

**Implications for this project:**
- A single slider can carry both morph entries and bone entries, each with its own amount and age/gender flags. Some sliders will need a skinning step on top of the linear blend-shape model. How many is a Goal 1 question.
- The region flags probably decide which CAS panel shows the slider (unverified).

## 3. BGEO (`0x067CAA11`)

Source: [SimsWiki BGEO](https://simswiki.info/wiki.php?title=Sims_3:0x067CAA11), researched by Karybdis with contributions from Cmar. Last revised February 2012.

One BGEO holds the morph for all three LODs of a mesh, sharing one vertex list and one delta list.

**Header (11 DWORDs):**

| Field | Value / meaning |
|---|---|
| Magic | Signature |
| Version | 768 (`0x00000300`) |
| Section 1 count | Number of entries |
| Section 1 sub-entry count | 4 per entry |
| Section 1 pre-sub-entry size | 8 bytes |
| Section 1 sub-entry size | 12 bytes |
| Section 1 offset | |
| Section 2 count | Number of vertex index words |
| Section 2 offset | |
| Section 3 count | Number of delta triplets |
| Section 3 offset | |

Check this order against a real file before relying on it.

**Section 1 (56-byte records):**
- Age/gender flags (invariant for clothing).
- Facial or body region ID.
- 4 sub-entries of 12 bytes, one per LOD: first vertex number, number of vertex IDs, number of delta triplets. All zeros means the LOD doesn't exist. The fourth sub-entry is unexplained.

**Section 2 (one 16-bit word per vertex, sequential across all LODs):**
- Upper 14 bits: offset into section 3 to this vertex's data. Zero means no data, unless the vertex starts a LOD.
- Bit 1: normal delta present.
- Bit 0: position delta present.
- At each LOD boundary, the pointer advances by the previous LOD's triplet count.

**Section 3 (6-byte triplets):**
- Three 16-bit values (X, Y, Z), each the float × 2000, rounded, with the sign bit flipped.
- A vertex with both deltas stores the position triplet first, then the normal triplet.
- All-zero deltas are omitted, so unlisted vertices don't move.

**Implications for this project:**
- Deltas are offsets from the base GEOM, not absolute positions. This matches `base_head + Σ wᵢ·deltaᵢ`.
- Quantization is 1/2000 of a game unit. Rounding error is negligible for fitting.
- Use LOD0 for fitting. CmarNYC's tools and the [Blender GEOM Tools](https://direct.modthesims.info/d/627962) add-on already extract BGEO morphs as GEOM shape keys, which is useful for checking a Python parser.

## 4. BOND (`0x0355E0A6`)

Source: [SimsWiki BOND](https://simswiki.info/wiki.php?title=Sims_3:0x0355E0A6). Also called "Slot Adjust". Unlike most RCOL chunks, it has no 4-byte tag at the start.

| Field | Type |
|---|---|
| Version | DWORD |
| Count | DWORD |
| *For each entry:* | |
| Bone/slot name hash | DWORD |
| Position offset X, Y, Z | 3 × FLOAT |
| Scale X, Y, Z | 3 × FLOAT |
| Rotation quaternion X, Y, Z, W | 4 × FLOAT |

Each entry is 44 bytes, so the resource is 8 + 44 × count bytes. That size is derived from the field list, not stated on the wiki.

## 5. CBLN face presets (`0x051DF2DD`)

Source: [CBLNFile.cs](reference_repos/LazyDuchess_FacePresetEditor/FacePresetEditor/S3/Formats/CBLNFile.cs) in Face Preset Editor. All values are little-endian.

| Field | Type | Notes |
|---|---|---|
| Version | int32 | The editor writes 2. |
| Name | int32 length + UTF-16LE chars | |
| Preset type | int32 | Eyes = 1, Nose = 2, Mouth = 4, Face = 640 (`0x280` = Head \| Jaw). The value 128 is read as Face. |
| Format flags | int32 | The editor writes 73744. |
| Count | int32 | |
| *For each slider:* amount | float32 | Stored weight. Same scale as in section 7. |
| *For each slider:* FACE key | 16 bytes | Instance (uint64), group (uint32), type (uint32). The type is `0x0358B08A`. |

The preset type values match the FACE region flags. EA's own head presets store 128, while Face Preset Editor writes 640. A preset with 640 was confirmed in game to appear in the Head & Ears panel.

**Checked against real files.** All 60 CBLN resources in `FullBuild0.package` follow this layout, with version 2 and format flags `0x12010`. The resource instance of a custom preset is FNV64 of its name (lower-cased, `slider_basis.formats.fnv64`), as Face Preset Editor's s3pe file names use.

face2sliders writes CBLN itself in [package.py](../src/face2sliders/export/package.py) (`fit --package`), as an uncompressed resource in a one-resource DBPF 2.0 package. Its output is byte-identical to Face Preset Editor's for the four presets of the first in-game test. The XML below remains an alternative route through Face Preset Editor.

### Face Preset Editor XML (the format face2sliders writes)

Sources: the reader in [XMLFile.cs](reference_repos/LazyDuchess_FacePresetEditor/FacePresetEditor/Formats/XMLFile.cs) and the element names in the companion mod [ld_PresetMaker.package](sims3_face-preset-program/Mod/ld_PresetMaker.package), which exports one file per region from CAS. The shipped `FacePresetEditor.exe` includes the same XML reader and the Batch Convert XMLs command.

```xml
<?xml version="1.0" encoding="utf-8"?>
<FacePreset>
  <Name>f2s_person_Nose</Name>
  <Region>Nose</Region>
  <FaceBlend>
    <Name>NoseScaleDown</Name>
    <Amount>0.375</Amount>
    <Type>56144010</Type>
    <Group>0</Group>
    <Instance>12345678901234567890</Instance>
  </FaceBlend>
  <!-- one FaceBlend per slider -->
</FacePreset>
```

Rules from the reader code:

- **Order matters.** The preset `Name` must come before the first `FaceBlend`. Any `Name` after that is read as a slider label.
- **`Region`** must be exactly `Head`, `Eyes`, `Nose` or `Mouth`. `Head` becomes preset type Face (640). Any other text is silently ignored, and the preset keeps the default type, Eyes.
- **`Type`, `Group` and `Instance` are decimal integers, not hex.** `Type` is always 56144010 (`0x0358B08A`, FACE).
- **`Amount`** is the stored weight (section 7), written with a `.` decimal point. For a two-resource bidirectional slider, it is the positive amount on the active direction's FACE resource. face2sliders never writes a negative amount (section 6).
- The slider `Name` is only a label in the editor. The game uses the key.
- Batch Convert writes `<file name>.compblend` next to each XML, or `S3_051DF2DD_00000000_<FNV64 of preset name>%%+CBLN.compblend` in s3pe mode.

**`Region` text, confirmed from code.** `ld_PresetMaker.package` writes `Region` as the game enum `FacialBlend.PresetFacialRegions` converted to text. That enum is `Head = 0x280`, `Eyes = 1`, `Nose = 2`, `Mouth = 4` (plus pet values), so the head preset's text is `Head`. The `Head and Ears` string in the mod is used only in its "Preset for category … written" notification. The mod's optional `force` argument exports every non-zero slider on the Sim into a single `Head` preset.

### How CAS shows and applies a preset

Confirmed by decompiling the game's scripts (`gameplay.package` and `scripts.package` in the Mac install; s3pi's ScriptResource decryption). Line references are to the IL, so the C# shown below is a paraphrase.

**Which panel shows a preset.** `OutfitUtils.GetPresetBlendsForRegion` lists a preset only in the panel whose region **equals** the preset's type field exactly. Traced panel values: `CASHeadEars.Init` passes 640, `CASNose.Init` 2, and `CASJaw.Init` 4. The eyes panel builds its grid through a different method, which wasn't traced. These values match Face Preset Editor's `PresetType` values: Head 640, Eyes 1, Nose 2, Mouth 4.

**What applying a preset does.** Clicking a preset calls `CASLogic.SetBlendAmount(compoundBlend, 1.0)`:

```
regions = preset.Region | region flags of every FACE in the preset with a non-zero amount
                                        (OutfitUtils.GetCompoundBlendRegions)
for every FACE in the preset, and every FACE currently non-zero on the Sim whose region flags overlap `regions`:
    new value = (1 - t) × current value          → 0 at t = 1
for every FACE in the preset:
    new value += t × preset amount
set each FACE to its new value, looking it up as (type FACE, group = the preset's own group, instance)
```

What this means:

- **Every slider in the preset is applied, whatever its region.** A `Head` preset that also contains eye, nose and mouth sliders sets all of them. The game doesn't filter by region. One preset per face is therefore enough. EA's own head presets `HeadPreset6` and `HeadPreset11` already include a Mouth-panel slider (Mouth Height). See [example_face.json](example_face.json).
- **Applying a preset clears the regions it touches.** Any other non-zero slider whose region overlaps the preset's regions is set to 0. Sliders in untouched regions keep their values, so a preset gives an exact result only on a Sim whose other face sliders are at 0. A preset that lists every face part, unused ones at 0, sets the whole face whatever it is applied to, since every listed part is set. The tool's presets do this (`export/fpe_xml.face_parts`).
- **The per-slider `Group` is ignored.** Each FACE is looked up with the preset's group. All base-game human FACE resources (FullBuild0 and DeltaBuild0) and EA's human presets use group `0x00000000`. Pets' FACE resources and presets both use `0x48000000`. A custom slider whose FACE resource has a non-zero group would not be found by a group-0 preset. That still has to be checked against real slider mods (Goal 3).
- The panel list also filters presets by species bits (`CompoundBlend.AgeGender & 0xCF00`). A value of 0 passes for humans. Which CBLN field holds `AgeGender` is unconfirmed. It may be the fixed `formatFlags` value Face Preset Editor writes, 73744 (`0x12010`), which has no species bits.

**Where a preset appears in its row.** `OutfitUtils.get_CompoundBlends` collects every CBLN resource the game has loaded (a `KeySearch` over type `0x051DF2DD`, so Mods are included). It then sorts them with `BlendSortOrderCompare`, highest `SortOrder` first. The sort orders come from the `BlendPresets` XML table in `Gameplay/GameplayData.package`, keyed by `HashString64(BlendName)`. A preset missing from the table, which includes every custom preset, counts as 0. All 72 base-game entries are between 1 and 15.5, so **custom presets always appear at the end of the row**. Their order among themselves is not fixed, since the sort is unstable on ties.

**The preview picture.** `CASFacialBlendPanel.PopulatePresetsGrid` asks the engine for a thumbnail keyed by the preset's resource key plus the current species, age and gender (`UIManager.GetCASThumbnailImage`). The engine renders it and caches it in `Documents\Electronic Arts\The Sims 3\Thumbnails\CASThumbnails.package`. A CBLN carries no picture of its own. EA's presets have ready PNGs in the install's `Thumbnails/CasThumbnails.package`: types `0x626F60CC`, `0x626F60CD` and `0x626F60CE` (32, 128 and 256 px square, RGBA), group = age and gender flags (`0x11002`–`0x11040` male, `0x12002`–`0x12040` female), instance = the preset's ID. The game also reads them from a Mods package: PNGs with the preset's ID in the preset's own `.package` replace the rendered thumbnail (confirmed in game with `data/tests/test2`, 2026-11-16, on the Mac install). The grid sets each preset's tooltip to its name, but no tooltip shows in game.

## 6. Bidirectional sliders

From the [Face Preset Editor guide](https://modthesims.info/d/664206):
- Most sliders are built from **two FACE resources** that each take positive values, one per direction. Example: Nose Scale is NoseScaleUp plus NoseScaleDown. A Nose Scale of −0.5 is stored as NoseScaleDown = 0.5.
- **Exception, per the guide:** NoseNostrilScale is bidirectional but has one FACE resource, which takes negative values directly. face2sliders does not follow this (see below).
- In s3pe's FBLN preview, the top FACE resource is the right side of the slider (MasterController 1 to 256) and the bottom one is the left side (−1 to −256).

**Project assumption (2026-11-30): a slider with one FACE resource is one-way**, from 0 upwards. The fit, calibration, presets and CAS Studio never give it a negative value. Not checked in game. In the young adult data this covers 14 sliders with an in-game slider: FaceProfileOut, ChinDepth, BrowCurve, BrowRotate, EyeRotation, NoseBridgeHeight, NoseBridgeRotate, NoseTipRotate, NoseNostrilDefinition, NoseNostrilScale, LowerLipShape, MouthCornersRotate, EarsRotateY and EarsBig (besides those already listed as one-way in `html/sims3.js`). EyeShape is not one of them: it has two FACE resources, though only EyesAsian moves the young adult head.

The FBLN binary layout is undocumented. Reverse-engineering it is needed to pair FACE resources automatically (Goal 1/3).

## 7. MasterController value ↔ stored weight

Source: [CASFacialBlendPanelAdjustment.cs](reference_repos/nraas/NRaasMasterController/MasterControllerSpace/CAS/CASFacialBlendPanelAdjustment.cs) and [PersistedSettings.cs](reference_repos/nraas/NRaasMasterController/MasterControllerSpace/PersistedSettings.cs) in the NRaas source.

```csharp
int dataValue = (int)Math.Round((double)(sliderData.Value * 256f));
...
if (sliderData.mBidirectional)
    slider.MinValue = -256 * NRaas.MasterController.Settings.mSliderMultiple;
else
    slider.MinValue = 0x0;
slider.MaxValue = 256 * NRaas.MasterController.Settings.mSliderMultiple;
```

`sliderData` is the game's `FacialBlendData`, which represents the whole slider. A bidirectional slider is one signed value, not the FACE pair.

**Mapping:**

```
display = round(256 × weight)
weight  = display / 256
```

- The mapping is linear, with integer display values, so the resolution is 1/256 of a weight unit.
- Face Preset Editor uses the same inverse in [NRaasForm.cs](reference_repos/LazyDuchess_FacePresetEditor/FacePresetEditor/NRaasForm.cs): `(float)parsedInt / 256f`.
- A negative display value on a two-resource slider presumably maps to the opposite-direction FACE resource with amount `|display| / 256` (see section 6; unverified).

**Range and the "Slider Multiple" setting:**

| Setting | Field | Default | Effect |
|---|---|---|---|
| Slider Multiple | `mSliderMultiple` | 1 | Widens the range to ±256 × multiple. **It does not change the scale**: a display of 128 means weight 0.5 at any multiplier. |
| Show slider values | `mShowCASSliderValues` | true | Shows the number next to each slider name. |
| Max CAS sliders | `mMaxCASSliders` | 100 | Size of the per-panel slider table. It replaces the game's default of 25. |

- One-direction sliders have a minimum of 0. Bidirectional sliders have a minimum of −256 × multiple.
- The fit's bounds are therefore `[0 or −m, +m]` in weight units, where `m = mSliderMultiple`.
- **Shift+click** on a slider opens a dialog for typing an exact integer value.
- The Japanese MasterController docs describe Slider Multiple as "how many facial sliders to add". The code shows it is a range multiplier.

**Still to verify in-game (Goal 2):** save a Sim with known display values and confirm the stored weights are `display / 256`. For a bidirectional slider, also confirm which FACE resource holds a negative value.

## 8. Reference code in `reference_repos/`

| Folder | Source | License | Useful for |
|---|---|---|---|
| [nraas/](reference_repos/nraas/) | [Chain-Reaction/NRaas](https://github.com/Chain-Reaction/NRaas). Sparse copy: `NRaasMasterController/` only. | None stated | Section 7 |
| [LazyDuchess_FacePresetEditor/](reference_repos/LazyDuchess_FacePresetEditor/) | [LazyDuchess/FacePresetEditor](https://github.com/LazyDuchess/FacePresetEditor) | None stated | CBLN format, display/256 conversion |
| [ChaosMageX_s3pi-wrappers/](reference_repos/ChaosMageX_s3pi-wrappers/) | [ChaosMageX/s3pi-wrappers](https://github.com/ChaosMageX/s3pi-wrappers) | GPL-3.0 | Resource type IDs, s3pi plugin code, prebuilt s3pi DLLs |
| [s3pi_s3pi/](reference_repos/s3pi_s3pi/) | [s3pi/s3pi](https://github.com/s3pi/s3pi) | — | Nothing: it only holds a GitHub profile README |

Use these as references only. Write the project's own parsers from the format descriptions above, without copying code. Two of the repos have no license, and s3pi-wrappers is GPL-3.0.
