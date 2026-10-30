# Source layout

All code lives in the `face2sliders` package. The plan behind each subpackage is in [docs/HANDOFF_sims3_face_to_sliders.md](../docs/HANDOFF_sims3_face_to_sliders.md), and findings so far go in [notes/](../notes/).

> **Status:** `reconstruction/` has a first MediaPipe Face Landmarker setup. The other subpackages are empty placeholders. Everything below describes the *intended* design, which is the handoff's working hypothesis. The research phase exists to test it, so expect the design to change.

The pipeline has two steps:

1. **Read in the face.** Turn a photo into a 3D face.
2. **Apply it to Sims 3.** Line that face up with the Sims head, solve for slider weights, and convert them to MasterController values.

The sections below follow that order.

## Folders

```
src/face2sliders/
├── cli.py              Command-line entry point (`uv run face2sliders ...`)
├── config.py           Resolves game/Mods paths and user settings
│
│   Step 1: read in the face
├── face_digestion/     photo -> 3D face with landmarks
│
│   Step 2: initialize understanding of sims 3 facial data
├── conversion/         read in slider data out of .package files and set it equal to face landmarks
|
│   Step 3: apply it to Sims 3
├── correspondence/     line the 3D face up with the Sims head
├── fit/                solve for slider weights
├── mapping/            slider weight <-> MasterController number
├── export/             write the JSON result and Face Preset Editor XML
│
│   Checking the result
└── eval/               measure whether the result looks like the person
```

### `cli.py`
The `face2sliders` command. It currently has `--version` and `config`. As each stage becomes usable, it gets a subcommand here (for example `reconstruct <photo>`, `extract`, `fit <photo>`, `eval`).

### `config.py`
The single source for every machine-specific setting:
- the game install and Mods folder (Windows by default; the game lives on a Windows PC),
- `data_dir`,
- the MasterController range multiplier,
- the cap on how many sliders to report.

Settings come from `config.local.toml` and the `F2S_GAME_DIR` / `F2S_MODS_DIR` env vars. **No other module should hard-code a path to game or mod files.** Call `load_config()` instead.

## Step 1: read in the face

### `reconstruction/`
Thin wrappers around off-the-shelf photo-to-3D face models (MediaPipe, 3DDFA_V2, DECA/EMOCA, MICA, ...). Every wrapper exposes the same interface: photo(s) in, 3D points or a mesh out. That way the later stages don't care which model is behind it. Heavy ML dependencies get added here only when a candidate is chosen, and only after its license has been checked.

The first candidate is the **MediaPipe Face Landmarker**. It returns 3D face landmarks, face blendshape scores and a facial transformation matrix for one face per image.
- Model file: [docs/face_landmarker.task](../docs/face_landmarker.task). The code loads it by a path relative to the repo root, so run it from the repo root.
- The `mediapipe` package is not yet a project dependency. Install it with `uv add mediapipe` before running this stage.

Output: the face in the reconstruction model's own topology (landmarks or mesh). It knows nothing about Sims yet.

## Step 2: apply it to Sims 3

### `extraction/`
Supplies the Sims side of the comparison. It reads Sims 3 `.package` files and turns them into plain numeric data:
- the **base head mesh** (vertices + faces) for an age/gender,
- every facial slider's **FACE resource**, resolved to a per-vertex delta (and bone adjustments, if sliders turn out to use them),
- metadata per slider: name, source (EA or which mod), CAS panel, and whether it is one half of a bidirectional pair.

It runs against both the EA game files and the user's Mods folder (custom slider packs and override packs). Output goes to `data/`, which is git-ignored, as NPZ or OBJ + JSON. Extraction runs once per install on the user's machine, not per photo, and the extracted data is never shipped.

Likely also home to: redundancy detection between sliders (cosine similarity of deltas).

### `correspondence/`
Puts the face from Step 1 and the Sims head into the same coordinate frame:
- a **landmark map**: about 50–100 named points (eye corners, nose tip, mouth corners, jawline, ...) with their vertex index on the Sims head and on each reconstruction model's topology,
- **similarity alignment** (scale, rotation, translation),
- possibly **dense correspondence** (non-rigid ICP), if sparse landmarks turn out not to be enough.

### `fit/`
Solves for the slider weights that best reproduce the aligned face, treating the head as `base + Σ weight_i × delta_i`:
- bounded least squares (bounds = the user's legal slider range),
- an elastic net penalty, so the result is sparse and stable,
- each direction of a bidirectional slider as its own weight, never both active,
- a cap on the number of non-zero sliders,
- stylization handling (fit raw geometry vs. fit the offset from an average human face).

### `mapping/`
Converts the fitted morph weights into the number MasterController shows in CAS (about -256…256, scaled by the user's multiplier), and back. It handles the bidirectional case: two non-negative FACE weights ↔ one signed MasterController value. It also records any sliders that don't combine additively.

The result is the list the user sees: slider name, source, CAS panel and value, which they type into CAS by hand.

### `export/`
Writes the result to disk. It never writes game files.
- **JSON** (always): the ranked slider list, plus each slider's FACE resource key and raw weight. The schema is under "Output file" in the [handoff](../docs/HANDOFF_sims3_face_to_sliders.md).
- **Face Preset Editor XML** (with `--fpe-xml <file>`): one `Head` preset holding every slider. The user loads it into [Face Preset Editor](../docs/sims3_face-preset-program/) on the Windows PC, which turns it into a face preset to install and pick in CAS's Head & Ears panel. The format is in [sims3_slider_formats.md](../docs/sims3_slider_formats.md), section 5.

## Checking the result

### `eval/`
Tools to judge whether the output is any good:
- a **preview renderer** for the fitted Sims head, so results can be checked without the game,
- **round-trip tests**: screenshot Sims with known slider values, run the pipeline, compare recovered vs. true values,
- **identity similarity** (for example ArcFace embeddings) between photo and render, as a rough automatic score.

## Workflow

```
STEP 1: READ IN THE FACE (per photo)

  photo(s)
     │
     ▼
  reconstruction ──► 3D face (model's own topology)           ◄── docs/face_landmarker.task
     │
     │
STEP 2: APPLY IT TO SIMS 3
     │
     │    game install + Mods folder ──► extraction ──► data/
     │       (.package files)          (once per install,   base head mesh
     │                                  or when mods change) per-slider deltas
     │                                                       slider metadata
     ▼
  correspondence ──► face aligned to the Sims base head      ◄── data/ (base mesh)
     │
     ▼
  fit ─────────────► slider weights (sparse, bounded)         ◄── data/ (deltas), config
     │
     ▼
  mapping ─────────► MasterController values                  ◄── config (multiplier)
     │
     ▼
  export ──────────► JSON file: ranked list of slider name · source · CAS panel · value
     │                          (+ FACE key and raw weight per slider)
     │             ► Face Preset Editor XML, one Head preset (optional)
     │
     ├──► user types the values into CAS by hand
     │
     └──► user, on the Windows PC: Face Preset Editor (XML → .compblend)
                                   ──► s3pe (.package in Mods) ──► pick the preset in CAS


CHECKING THE RESULT (development only)

  known Sim ──► screenshot ──► Steps 1 + 2 ──► recovered values
                                                    │
                true values ───────── compare ◄─────┘

  fitted weights ──► eval renderer ──► preview image ──► identity score / human check
```

### Order of work
Build in the same order as the pipeline:

1. **reconstruction**. Get a 3D face out of a photo, starting with MediaPipe, and record the license of each candidate in the [reconstruction note](../notes/goal4_reconstruction.md).
2. **extraction**, for EA sliders. Step 2 can't be tested without the base mesh and deltas. The handoff rates this the biggest risk, so start it early, alongside 1.
3. **correspondence**, once 1 and 2 give a face and a head to align.
4. **mapping**. Needs in-game experiments on the Windows PC. Can run alongside 1–3.
5. **fit**, once 2, 3 and 4 exist.
6. **eval**. The round-trip test is the deciding feasibility check.
7. **extraction for custom mods**, at any point after EA extraction works. It doesn't block the rest.
8. **export** to Face Preset Editor XML, once fit produces results. The JSON writer comes with fit.

Each stage should be runnable on its own from saved intermediate files, so one stage can be iterated on without re-running the stages before it.
