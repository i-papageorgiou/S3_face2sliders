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

The preset type values match the FACE region flags. This format is out of scope for writing, since the tool never writes game files, but it shows how slider weights are stored.

## 6. Bidirectional sliders

From the [Face Preset Editor guide](https://modthesims.info/d/664206):
- Most sliders are built from **two FACE resources** that each take positive values, one per direction. Example: Nose Scale is NoseScaleUp plus NoseScaleDown. A Nose Scale of −0.5 is stored as NoseScaleDown = 0.5.
- **Exception:** NoseNostrilScale is bidirectional but has one FACE resource, which takes negative values directly.
- In s3pe's FBLN preview, the top FACE resource is the right side of the slider (MasterController 1 to 256) and the bottom one is the left side (−1 to −256).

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
