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
- Support for EA sliders **and** custom slider mods installed in the user's Mods folder.
- Respect for the user's MasterController slider-range multiplier.

### Out of scope

- Writing anything into game files, saves, or Sim files.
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
- **Slider cap.** Add a cap on the number of non-zero sliders reported (e.g. 25), configurable by the user.
- **Stylization normalization.** Try at least two strategies:
  - (a) fit raw geometry,
  - (b) fit the difference from an average human face, applied on top of the average Sim face.

  Compare the results visually.
- **Overfitting check.** Hold out a subset of landmarks from the fit and measure error on them. If adding sliders lowers fitted error but raises held-out error, the extra sliders are fitting noise.

Deliverable: a CLI that takes a photo and outputs a JSON list of slider weights.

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
/extraction/       Goal 1 + 3 scripts, parsed datasets (do not commit game assets publicly)
/mapping/          Goal 2 value-mapping notes and code
/reconstruction/   Goal 4 wrappers and comparison results
/correspondence/   Goal 5 landmark map and alignment code
/fit/              Goal 6 solver and CLI
/eval/             Goal 7 renderer, round-trip tests, likeness results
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
- What is the minimum photo quality (resolution, angle, expression) that still gives usable results?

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
- **Face Preset Editor** (Mod The Sims): creates face presets from slider values, including MasterController numeric values. Its source or documentation may help with the FACE format.
- **TS3 Face Template Creator**: reads facial slider data from .sim files. It shows that slider data can be read from saved Sims.
- **Pleasant Sims Sims 3 CAS generator**: a Python random-face generator that outputs MasterController values. It is a precedent for the output format.
