# Handoff: Photo → Sims 3 Face Slider Values

**Phase:** Research & feasibility
**Status:** Not started. No code exists yet.

---

## 1. Project summary

The goal is a program that takes a photo of a real person's face and outputs a list of Sims 3 Create-a-Sim (CAS) facial slider values. A user then enters those values by hand in-game to produce a Sim that resembles the person.

The program works on face **shape** only. It recommends values; it does not apply them.

### In scope (eventual product)

- Input: one or more photos of a face.
- Output: a ranked list of facial sliders. Each entry gives:
  - the slider name,
  - the source (EA or a specific custom slider mod),
  - the CAS panel where the slider appears,
  - the target value on the NRaas MasterController numeric scale.
- The list is saved as a JSON file (see "Output file" below).
- Optionally, the same result is also written as a ready face preset (`.package`) the user copies into Mods and picks in CAS, or as input files for **Face Preset Editor** (see "Preset export" below). This saves the user from moving every slider by hand.
- Support for EA sliders **and** custom slider mods installed in the user's Mods folder.
- Respect for the user's MasterController slider-range multiplier.

### Output file

Each run writes one JSON file per photo. Each slider entry carries two kinds of data:

- **What the user needs to enter it in CAS:** the slider's name, source, CAS panel and MasterController value.
- **What the game uses to identify it:** the key of the FACE resource and the raw weight.

Names can be missing or duplicated across mods, so the FACE key is what ties an entry to exactly one slider. The raw weight is the value the game stores. The MasterController value is a rounded display of it.

```json
{
  "format_version": 1,
  "photo": "person.jpg",
  "age_gender": "adult_female",
  "masterController_multiplier": 1,
  "sliders": [
    {
      "rank": 1,
      "name": "Nose Width",
      "source": "EA",
      "panel": "Nose",
      "masterController": -96,
      "weight": 0.375,
      "fixed": false,
      "face_key": { "type": "0x0358B08A", "group": "0x00000000", "instance": "0x..." }
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `format_version` | Schema version. Increase it when fields change. |
| `photo`, `age_gender` | What the fit was run on. |
| `masterController_multiplier` | The user's MasterController range multiplier at fit time. Every `masterController` value in the file assumes it. |
| `sliders` | Non-zero sliders only, sorted by impact. |
| `rank` | 1 = largest effect on the face. |
| `name`, `source`, `panel` | As shown in CAS. `source` is `"EA"` or the mod's package name. |
| `masterController` | The signed integer to type into CAS. |
| `weight` | The raw FACE weight from the fit. |
| `fixed` | `true` for a slider set to a default rather than fitted, listed last. Eyelash Thickness is always −102 (30% of the bar from the thin end): it isn't face shape, and the fit used to push it to the maximum. See `FIXED_SLIDERS` in `conversion_fit/mapping.py`. |
| `face_key` | Type, group and instance of the FACE resource that carries `weight`. For a bidirectional slider this is the resource for the active direction. |

The JSON is printed to stdout, or saved with `--out <file>`. Each entry is a (weight, FACE key) pair, the same layout a CBLN preset uses, so the preset export below is built from the same data.

The schema is a draft. Goal 2 settles how `masterController` and `weight` relate, and Goals 1 and 3 settle how `name`, `source` and `panel` are obtained.

### Preset export

The result can become a face preset the user picks in CAS. It is always one `Head` preset that contains every slider in the result, including eye, nose and mouth sliders. The game applies every slider in a preset regardless of region, so one preset is enough.

**Direct (default).** `face2sliders fit <photo> --package <file.package>` writes a ready `.package` holding that preset (a CBLN resource). The user then:

1. copies the file into `Mods\Packages` on the Windows PC. face2sliders never writes into the game or Mods folders itself.
2. In CAS, picks the new preset at the end of the **Head & Ears** row, ideally on a fresh Sim. Custom presets always sort after EA's (section 5 of the formats doc). Applying a preset resets the other sliders in the regions it touches, but leaves the rest alone, so leftover edits elsewhere would remain.

The preset's name sets its resource ID (FNV64 of the name), so every preset needs a distinct name. A duplicate silently replaces the other preset.

**Through Face Preset Editor (alternative).** [Face Preset Editor](sims3_face-preset-program/) (LazyDuchess, Mod The Sims; source in [reference_repos/LazyDuchess_FacePresetEditor/](reference_repos/LazyDuchess_FacePresetEditor/)) is a Windows tool that builds Sims 3 face presets from slider values. It reads a simple XML format: the same one its companion in-game mod, [ld_PresetMaker.package](sims3_face-preset-program/Mod/ld_PresetMaker.package), exports from a Sim in CAS. This route is useful to check or tweak values by hand first.

1. `face2sliders fit <photo> --fpe-xml <file>` writes the XML.
2. In Face Preset Editor, **Tools → Batch Convert XMLs** turns the file into a `.compblend` preset. Answering "yes" to the s3pe question gives it an s3pe-ready file name. Alternatively, **File → Open** the XML to check or tweak the values, then **File → Export**.
3. The user imports the `.compblend` into a `.package` with s3pe and puts it in `Mods\Packages`, as described in the [Face Preset Editor guide](https://modthesims.info/d/664206).

The CBLN and XML layouts, the rules for writing them, and how CAS lists and applies a preset (read from the game's decompiled scripts) are in [sims3_slider_formats.md](sims3_slider_formats.md), section 5. Goal 8 covers building and verifying this export.

### Out of scope

- Writing anything into the game install, Mods folder, saves, or Sim files. face2sliders writes only to the output paths it is given: its JSON, and optionally a preset `.package` or Face Preset Editor XML. Installing the preset (copying it into `Mods\Packages`) is done by the user.
- Hair, skin tone, eye color, brows, makeup. The user handles these manually.
- Body shape.
- A polished UI. A CLI is fine through the feasibility phase.

### Background facts to rely on (verify early)

- In vanilla Sims 3, CAS sliders show no numbers. **NRaas MasterController** adds numeric values in CAS, reportedly on a range of **-256 to 256**.
- Sliders are defined by **FACE** resources inside .package files. Custom slider mods use the same resource type.
- Most "bidirectional" sliders are reportedly implemented as **two FACE resources**, each taking a positive value, one per direction.
- MasterController can multiply the slider range. Users run different multipliers.
- The CAS panel a slider appears in is determined by data in its FACE resource.

None of the above has been verified by this project. Confirming each one is part of Goal 1 and Goal 2.

---

## 2. Technical approach (working hypothesis)

The Sims 3 face is treated as a **linear blend-shape model**:

```
face_mesh = base_head + Σ (weight_i × morph_delta_i)
```

Under that assumption, the pipeline is:

1. **Reconstruct** a 3D face or dense landmarks from the photo, using an off-the-shelf model.
2. **Align** the reconstruction to the Sims base head using a fixed set of corresponding points.
3. **Normalize** for Sim stylization (Sims have larger eyes, smaller chins, and so on).
4. **Fit** slider weights by bounded, regularized least squares:
   - elastic net penalty, so the result is sparse and stable,
   - bounds equal to the user's legal slider range.
5. **Convert** the fitted weights to MasterController display values and rank them by impact.

Every step above is an assumption. The goals below exist to test each one.

---

## 3. Research & feasibility goals

Goals are ordered by dependency and risk. Goal 1 is the biggest unknown and blocks almost everything else. Each goal ends with a written findings note (see Section 5).

### Goal 1: Extract EA facial slider data from the game files

**Question:** Can the base head mesh and every EA facial slider's effect be extracted programmatically into a usable numeric form?

Tasks:

- Locate the base head mesh(es) and EA facial FACE resources in the game install.
  - Start with **one age/gender combination**, such as young adult female. Sims 3 likely uses separate heads per age/gender; confirm this.
- Determine what a FACE resource references:
  - mesh morphs (blend geometry),
  - bone adjustments,
  - or both, and in what proportion across sliders.
- Evaluate existing parsing tools and libraries:
  - s3pe / s3pi (C#),
  - any Python ports or format documentation from the modding community (Mod The Sims, Sims 3 tutorials and wiki pages).
  - Decide whether to call the existing C# libraries or reimplement parsing in Python.
- Write an extraction script. It should dump:
  - the base mesh as vertices and faces,
  - the per-slider vertex deltas,

  into a simple format (e.g. NPZ or OBJ + JSON).
- Load the extracted mesh into Blender or a Python viewer and visually confirm it is the Sims head.

Deliverable: an extraction script plus a dataset for one age/gender.

**Feasibility risk:** HIGH. If sliders are largely bone-driven, the linear model needs a skinning step. That is still workable, but more complex.

### Goal 2: Verify the slider model and the MasterController value mapping

**Question:** Do sliders combine linearly, and how does a MasterController number map to the stored morph weight?

Tasks:

- **Mapping.** In-game, set individual sliders to known MasterController values (e.g. -256, -128, 0, 128, 256). Save the Sim, then inspect the stored weight. Fit the mapping and check whether it is linear.
- **Additivity.** Apply two or three sliders at once in-game. Compare the resulting shape against the sum of the extracted deltas. Test this in Blender or by comparing screenshots.
- **Bidirectional sliders.** Confirm the two-FACE-resource structure and how a single signed MasterController value maps onto the pair.
- **Multiplier.** Confirm how the multiplier changes the allowed range and the value mapping.
- **Undocumented interactions.** Record any sliders that interact non-additively, such as "global" head-shape sliders that move other regions.

Deliverable: a mapping function (displayed value ↔ weight) and a report on additivity, with a list of exceptions.

**Feasibility risk:** MEDIUM.

### Goal 3: Survey custom slider mods

**Question:** Can custom sliders be parsed with the same code, and do they behave the same way?

Tasks:

- Choose 3–5 widely used Sims 3 custom slider packs. Prefer ones that target fine facial detail: nostrils, lips, eyelids, brow bone.
- Run the Goal 1 extraction code against them and record parsing failures or format variants.
- Confirm that MasterController shows numeric values for custom sliders the same way it does for EA sliders.
- Check for **override packs**, i.e. mods that replace EA slider resources instead of adding new ones. Overrides could silently invalidate the EA dataset.
- Prototype **redundancy detection**:
  - compute similarity (e.g. cosine) between all pairs of morph delta vectors,
  - flag near-duplicates.
- Record how the user's Mods folder would be scanned:
  - the expected path is `Documents/Electronic Arts/The Sims 3/Mods/Packages`,
  - packages may be nested or merged.

Deliverable: a compatibility table (pack → parses yes/no, slider count, MasterController display yes/no, overlaps with EA sliders) and a redundancy report.

**Feasibility risk:** MEDIUM.

### Goal 4: Evaluate photo-to-3D reconstruction options

**Question:** Which face reconstruction method gives the best shape accuracy for the effort, and under what license?

Candidates (not exhaustive):

| Method | Output | Notes |
|---|---|---|
| MediaPipe Face Mesh / Face Landmarker | 468 3D landmarks | Easy install, weak depth accuracy |
| 3DDFA_V2 | Dense 3D face | Fast, BFM-based |
| DECA / EMOCA | FLAME mesh | Good detail; check FLAME license terms |
| MICA | FLAME mesh, identity-focused | Designed for metric shape; check license |

Tasks:

- **Licensing.** Check each method's license for this project's intended use. Several FLAME-based models have non-commercial licenses.
- **Installation.** Install the top 2–3 candidates and run them on a small test set of photos: neutral, front-facing, varied faces.
- **Depth judgment.** Assess depth accuracy, especially nose projection, cheekbones, and jaw recession. A single front photo carries little information about these.
- **Multiple photos.** Test whether combining a front and a three-quarter/profile photo is supported and improves results.

Deliverable: a comparison note with a recommended method and its license status.

**Feasibility risk:** LOW to MEDIUM. Tooling exists; the concern is accuracy.

### Goal 5: Correspondence between the reconstruction and the Sims head

**Question:** How should points on the reconstructed face be matched to points on the Sims head mesh?

Tasks:

- Define a landmark set, roughly 50–100 points: eye corners, lid centers, nose tip, alar base, mouth corners, lip midpoints, jawline, chin, brow points.
  - Mark the corresponding vertices on the Sims base head **once, by hand**.
  - Determine the matching points on the reconstruction method's own topology.
- Evaluate whether sparse landmarks are enough or whether dense correspondence is needed, e.g. non-rigid ICP after landmark alignment.
- Implement the rigid/similarity alignment step: scale, rotation, translation.

Deliverable: a landmark mapping file and an alignment script.

**Feasibility risk:** LOW to MEDIUM.

### Goal 6: Fitting prototype

**Question:** Does a bounded, sparse linear fit produce sensible slider values?

Tasks:

- Implement the fit with bounded least squares plus an elastic net penalty. Options include:
  - `scipy.optimize.lsq_linear` with augmented penalty rows,
  - `cvxpy`,
  - a custom solver.
- **Bidirectional sliders.** Model each direction as a separate non-negative weight and constrain the two from both being active. Either enforce it directly or resolve the pair after fitting.
- **Slider cap.** ~~Add a cap on the number of non-zero sliders reported (e.g. 25), configurable by the user.~~ Dropped (2026-11-17): the fit always uses every slider that helps, for the closest face. In `data/tests/test2` the error stopped falling at 40 sliders and an uncapped fit settled on 49 by itself.
- **Stylization normalization.** Try at least two strategies:
  - (a) fit raw geometry,
  - (b) fit the difference from an average human face, applied on top of the average Sim face.

  Compare the results visually.
- **Overfitting check.** Hold out a subset of landmarks from the fit and measure error on them. If adding sliders lowers fitted error but raises held-out error, the extra sliders are fitting noise.

Deliverable: a CLI that takes a photo and writes the JSON output file described in section 1 ("Output file").

**Feasibility risk:** LOW for the math; MEDIUM to HIGH for likeness quality (see Goal 7).

### Goal 7: Evaluation methodology

**Question:** How will "this looks like the person" be measured?

This is the most important feasibility question. Geometric error alone does not guarantee a recognizable result.

Tasks:

- **Preview renderer.** Build one (Blender script, pyrender, or trimesh) that renders the fitted Sims head, so results can be judged without entering the game.
- **Round-trip test, the most valuable feasibility test.**
  1. Create Sims in-game with **known** slider values.
  2. Screenshot them front-on under neutral CAS lighting.
  3. Run the pipeline on the screenshots.
  4. Compare the recovered values to the true ones.

  This isolates pipeline error from the human-vs-Sim stylization gap. If the pipeline can't recover a Sim's own sliders, it won't work on real faces.
- **Identity similarity.** Compute similarity between the input photo and the rendered result with a face-recognition embedding (e.g. ArcFace). Treat it as a rough automatic metric. Note that stylized renders may score poorly regardless of likeness.
- **Human judgment.** Run a small blind check: show several Sims and ask which one matches a given photo.

Deliverable: an evaluation script, round-trip test results, and an initial likeness assessment on 5–10 real faces.

**Feasibility risk:** HIGH. This is where the project succeeds or fails.

### Goal 8: Preset export

**Question:** Can a fit result become a working in-game preset, written directly as a `.package` or through Face Preset Editor?

Tasks:

- Write the export: JSON result → one `Head` preset holding every slider, as a ready `.package` and as Face Preset Editor XML, following [sims3_slider_formats.md](sims3_slider_formats.md) section 5.
- **Format check.** Open a generated XML in Face Preset Editor and confirm that every slider, amount and the region load correctly. Compare against an XML exported by `ld_PresetMaker.package` from a real Sim.
- **In-game check.** Install the `.package` (or convert the XML to `.compblend` and pack it), apply the preset to a default Sim in CAS, and confirm that the MasterController values match the JSON. Use a result with sliders from every region, bidirectional sliders in both directions, and NoseNostrilScale. This confirms in-game what the decompiled code already shows (one preset applies all its sliders).
- **Custom slider groups.** Each slider is looked up with the preset's group, not its own. Check the FACE group IDs of common slider mods (Goal 3). If any are non-zero, either write that group as the preset's group or warn that those sliders must be set by hand.
- **Preset names.** The preset's resource ID is FNV64 of its name, so names must be unique per photo (e.g. `f2s_<photo>`), or presets overwrite each other.

Deliverable: `--package` and `--fpe-xml` options on the fit CLI, and a note confirming the in-game check.

**Feasibility risk:** LOW. The format is small and already handled by an existing tool. How CAS displays and applies presets was confirmed from the game's code (see the Goal 8 note). The remaining unknown is custom sliders with a non-zero group.

---

## 4. Go / no-go criteria at the end of this phase

Proceed to building the actual tool if:

1. EA slider data can be extracted and reproduced outside the game (Goals 1–2).
2. The round-trip test recovers known Sims closely enough that the re-entered Sim is visually near-identical to the original (Goal 7).
3. Real-face results are recognizable to people who know the subject in at least a meaningful fraction of test cases. The threshold is to be decided after seeing the first results.
4. At least some popular custom slider packs parse with the same code (Goal 3). Failure here does not block the project, only that feature.

Reconsider the approach if:

- Sliders turn out to be heavily non-linear or bone-driven in ways that are hard to model. A learned regression approach becomes the fallback (see References).
- Single-photo depth is too poor to be useful. Multi-photo input may then become mandatory.

---

## 5. Expected outputs of this phase

```
/slider_basis/     Goal 1 + 3 scripts, parsed datasets (do not commit game assets publicly)
/face_digestion/   Goal 4 wrappers and comparison results
/conversion_fit/   Goal 5 alignment, Goal 6 solver and CLI, Goal 2 value mapping
/eval/             Goal 7 renderer, round-trip tests, likeness results
/export/           JSON output and Goal 8 Face Preset Editor XML
/notes/            One short findings note per goal (what worked, what didn't, open questions)
```

Each findings note should state clearly: **feasible / feasible with caveats / not feasible**, plus the evidence.

---

## 6. Open questions to resolve during research

- How many EA facial sliders exist per age/gender, and how many are purely geometric?
- Does the in-game CAS camera or lighting matter for the round-trip test?
- Do different ages and genders need separate fits, or can one mapping be transferred?
- How do slider "global" effects (whole-head shape) interact with regional ones?
- Is there a reliable way to identify which mod a FACE resource came from, for display to the user?
- What is the minimum photo quality (resolution, angle, expression) that still gives usable results? Angle: about 3° matters unless the fit solves for it (`fit --camera`; [Goal 7 note](../notes/goal7_evaluation.md), 2026-11-30). Resolution and expression are open.

---

## 7. Legal / distribution notes

- Do not redistribute extracted EA game assets. The tool should extract them from the user's own installation at setup time.
- Do not redistribute custom slider data. Read it from the user's installed Mods folder.
- Check licenses of any reconstruction model before choosing it (Goal 4).

---

## 8. References and related tools

**Research**

- Shi et al., *Face-to-Parameter Translation for Game Character Auto-Creation*, ICCV 2019. The original photo → game slider method.
- Shi et al., *Fast and Robust Face-to-Parameter Translation for Game Character Auto-Creation*, AAAI 2020.
- Lin et al., *MeInGame: Create a Game Character Face from a Single Portrait*, AAAI 2021.

**Sims 3 community tools (useful for understanding formats and values)**

- **s3pe**: package editor for inspecting resources.
- **NRaas MasterController**: provides numeric slider values in CAS and slider range multipliers.
- **Face Preset Editor** (Mod The Sims): creates face presets from slider values, including MasterController numeric values. It imports XML, which is how face2sliders hands results to it (Goal 8). A copy of the program and its in-game export mod is in [sims3_face-preset-program/](sims3_face-preset-program/).
- **TS3 Face Template Creator**: reads facial slider data from .sim files. It shows that slider data can be read from saved Sims.
- **Pleasant Sims Sims 3 CAS generator**: a Python random-face generator that outputs MasterController values. It is a precedent for the output format.
