# Source layout

All code lives in the `face2sliders` package. The plan behind each subpackage is in [docs/HANDOFF_sims3_face_to_sliders.md](../docs/HANDOFF_sims3_face_to_sliders.md), and findings so far go in [notes/](../notes/).

> **Status:** `face_digestion/` (photo checks, face landmarks, the local CAS Studio server) and `slider_basis/` (the EA slider basis) work. `conversion_fit/` and the JSON part of `export/` have a first, unvalidated version; `eval/` has a first landmark comparison (`compare.py`: photo vs model vs in-game screenshot). Everything else below describes the *intended* design, which is the handoff's working hypothesis. The research phase exists to test it, so expect the design to change.

The pipeline has three steps:

1. **Read in the face.** Turn a photo into face landmarks.
2. **Understand the Sims face data.** Work out how each slider moves those landmarks on a Sims head.
3. **Apply it to Sims 3.** Line the photo's landmarks up with the Sims head, solve for slider weights, and convert them to MasterController values.

The sections below follow that order.

## Folders

```
src/face2sliders/
├── __init__.py         Package version
├── cli.py              Command-line entry point (`uv run face2sliders ...`)
├── config.py           Resolves game/Mods paths and user settings
│
│   Step 1: read in the face
├── face_digestion/     photo -> checks + 478 face landmarks
│
│   Step 2: understand the Sims face data
├── slider_basis/       read EA slider data out of .package files and sample it at the face landmarks
│
│   Step 3: apply it to Sims 3
├── conversion_fit/     align the landmarks, fit slider weights, convert to MasterController values
├── export/             write the JSON result and Face Preset Editor XML
│
│   Checking the result
└── eval/               measure whether the result looks like the person
```

### `cli.py`
The `face2sliders` command:
- `config`: print the resolved settings,
- `digest <photo>`: check a portrait and save its face landmarks as JSON,
- `serve`: run the CAS Studio page with live photo analysis and slider fitting,
- `convert`: build the EA slider basis at the face landmarks,
- `fit <photo or .face.json>`: fit slider values to the face and write the JSON result.
- `calibrate presets | shoot | crop | build`: measure each slider in game (test 3), once per age and gender. `calibrate fit-test` writes presets of one photo fitted several ways (test 4) in the same folder layout, so `shoot` and `crop` work on them; `shoot` then also checks the default shot against the calibration's camera. `shoot` (macOS) saves a game window screenshot at a key press into the same folder as the presets' manifest (e.g. `data/tests/test3/<age-gender>`), named after the preset under the mouse, which it recognises by the marker on its thumbnail; `build` turns the screenshots into two game bases: as measured (`data/basis/<age-gender>.game.raw.npz`, what fits use) and cleaned (`.game.npz`: each screenshot detected 16 times on nudged copies and averaged, movements made left/right symmetric and lightly smoothed, on the default face as measured). `calibrate validation` writes presets of several faces, each fitted several ways, under shuffled letters (`key.json` holds the answer; `eval/validation.py`): `--set 1` (default) at full, ¾ and ½ strength and capped at ±128; `--set 2` half strength against the camera terms at penalties 15 and 30, on the game data as measured and cleaned (cleaned versions with a 0.2 mm noise cut), and against their 2D line-up alone at 15; `--set 3` half strength with the photo tipped nose-down by 0, 3, 6 and 9 degrees. `--seed` reshuffles the letters, and a folder with a `ratings.csv` is not rewritten. `calibrate round-trip <test folder>` fits game screenshots of known slider values and reports how much is recovered (`eval/round_trip.py`). After `shoot` and `crop`, `validation-sheets` makes one picture per face (photo, then the lettered shots; below, the photo laid over each shot) and a `ratings.csv` to rank them, and `validation-score` unblinds and totals the ranks. `calibrate brows` sets up a brow style run on the default face: `shoot` then files the shots in order (000 the Sim's own brows, then each brow style as CAS lists them; right Command replaces the last), and `brows-build` measures each style's landmark move into `data/basis/<age-gender>.brows.npz`.

As each later stage becomes usable, it gets a subcommand here (for example `eval`).

### `config.py`
The single source for every machine-specific setting:
- the game install and Mods folder (Windows by default; the game lives on a Windows PC),
- `data_dir`,
- the face landmarker model file,
- the MasterController range multiplier,
- the cap on how many sliders to report.

Settings come from `config.local.toml` and the `F2S_GAME_DIR` / `F2S_MODS_DIR` env vars. **No other module should hard-code a path to game or mod files.** Call `load_config()` instead.

## Step 1: read in the face

### `face_digestion/`
Turns a portrait into face landmarks with the **MediaPipe Face Landmarker**: 478 3D landmarks, face blendshape scores and a facial transformation matrix.
- `main.py` decodes the photo and checks it: one face, large enough, centred, facing the camera, neutral expression.
- `landmarks.py` loads the model. Its file is [docs/face_landmarker.task](../docs/face_landmarker.task), found through `config.landmarker_model`.
- `server.py` serves the CAS Studio page in [html/](../html/) and analyses uploaded photos on this computer only. For a usable photo it also runs the slider fit with `fit`'s default settings and the page's age and gender, so the page shows the values `face2sliders fit` would write. A second fit with 30% of the landmarks hidden gives the page its held-out error.

Other photo-to-3D models (3DDFA_V2, DECA/EMOCA, MICA, ...) could be added here behind the same interface, only after their license has been checked.

Output: the face in MediaPipe's own topology. It knows nothing about Sims yet.

## Step 2: understand the Sims face data

### `slider_basis/`
Supplies the Sims side of the comparison. It reads the game's `.package` files and builds a **slider basis**: how each slider moves the 478 landmarks on the Sims head.
- `dbpf.py`: package index, RefPack decompression, name map.
- `formats.py`: the slider, morph, bone-pose, mesh, skin and skeleton formats.
- `sliders.py`: the base head and every slider direction as per-vertex movement. Morph sliders move vertices directly. Bone sliders move face bones through the skeleton.
- `landmark_basis.py`: places MediaPipe's landmarks on the Sims head and samples the sliders there.

It currently reads EA sliders only; custom slider mods (Goal 3) are planned. `face2sliders convert` writes `data/basis/<age_gender>.npz` (git-ignored) plus an `.obj` for a visual check. It runs once per install, not per photo. Findings are in [notes/goal1_extraction.md](../notes/goal1_extraction.md).

Likely also home to: redundancy detection between sliders (cosine similarity of their effects).

## Step 3: apply it to Sims 3

### `conversion_fit/`
Joins Step 1 to Step 2. Both use MediaPipe's landmark numbers, so landmark *i* in the photo already matches landmark *i* on the Sims head; only the coordinate frame differs. Goals 2, 5 and 6, in order:
- `align.py`: photo landmarks → fit target on the Sims head, either the raw face shape (`--strategy raw`, the default) or the face's difference from MediaPipe's average face added to the Sims head (`--strategy offset`). With a game basis (no depth) the raw shape is lined up in 2D. It also gives how the target would move for the camera terms.
- `fit.py`: bounded elastic-net fit, one weight per FACE half, one half per slider. Every slider takes part, with no cap, so the fit gets as close as the sliders allow; the penalty keeps a slider at 0 when it barely helps. Optional `--holdout` for the overfitting check. Depth counts for less (`--depth-weight`, 0.3; 0 with a game basis), the outline, eyes, brows, nose and lips weigh the same (`--balance`, on), and with a game basis halves whose measured effect is within the screenshot noise are left out (`--min-effect`, 0.3 mm). `fit` and CAS Studio use the game basis as measured (`data/basis/<age-gender>.game.raw.npz`, or `.game.npz` from an older build) when it exists, else the mesh basis; `--basis` picks another, such as the cleaned `.game.npz`, best with `--min-effect 0.2`: its noise is lower. `--camera` (off by default, game basis only) also solves for the photo's head turn, camera distance and 2D line-up, so they aren't read as face shape. Young adult fits are made at half strength (`--strength`, 0.5): male after test 5, female provisionally after blind rounds 1 and 2; other ages and genders at full strength. `--tilt N` (off by default, game basis only) first tips the photo's head N degrees nose-down, towards the game's view; it is for photos, never game screenshots. `--cap 128` keeps every slider within ±128 (after `--strength`), refitting the rest.
- `mapping.py`: weight ↔ MasterController value (`round(256 × weight)`, signed by direction) and region flags → CAS panel.
- `pipeline.py`: the three steps above for one face. `face2sliders fit` and the CAS Studio server both call it; the package's `__init__.py` holds their shared default settings.

**Alignment (Goal 5).** Puts the photo's landmarks and the Sims head into the same coordinate frame:
- **similarity alignment** (scale, rotation, translation),
- possibly **dense correspondence** (non-rigid ICP), if sparse landmarks turn out not to be enough.

**Fit (Goal 6).** Solves for the slider weights that best reproduce the aligned face, treating the head as `base + Σ weight_i × delta_i`:
- bounded least squares (bounds = the user's legal slider range),
- an elastic net penalty, so the result is sparse and stable,
- each direction of a bidirectional slider as its own weight, never both active,
- optionally, camera terms solved for beside the sliders,
- stylization handling (fit raw geometry vs. fit the offset from an average human face).

**MasterController values (Goal 2).** Converts the fitted weights into the number MasterController shows in CAS (about -256…256, scaled by the user's multiplier), and back. It handles the bidirectional case: two non-negative FACE weights ↔ one signed MasterController value. A slider with one FACE half is treated as one-way (0 and up). It also records any sliders that don't combine additively.

The result is the list the user sees: slider name, source, CAS panel and value, which they type into CAS by hand.

### `export/`
Writes the result to the output paths it is given. It never writes into the game or Mods folders.
- **JSON** (always, `result.py`): the ranked slider list, plus each slider's FACE resource key and raw weight. The schema is under "Output file" in the [handoff](../docs/HANDOFF_sims3_face_to_sliders.md).
- **Preset package** (with `--package <file>`, `package.py`): a ready `.package` holding one `Head` preset (CBLN) with every slider, plus every other face part at 0 so the result doesn't depend on the face it is applied to. The user copies it into `Mods\Packages`, and it appears at the end of CAS's Head & Ears row. The preset is named `f2s_<photo name>`, and the name sets its in-game ID, so a later run on the same photo replaces the earlier preset. Packages saved from CAS Studio are named instead after a required name the user types (`f2s_<name>`, up to 30 characters) and carry a thumbnail showing that name on a chosen color, at the three sizes CAS reads, since the game shows no preset names.
- **Face Preset Editor XML** (with `--fpe-xml <file>`, `fpe_xml.py`): the same preset for [Face Preset Editor](../docs/sims3_face-preset-program/) on the Windows PC, to check or tweak before converting it. Both formats are in [sims3_slider_formats.md](../docs/sims3_slider_formats.md), section 5.

## Checking the result

### `eval/`
Tools to judge whether the output is any good:
- **in-game calibration** (`calibrate.py`, built): one preset per slider half, screenshots of each applied in CAS, and the measured effects as a game basis. Female and male Sims are calibrated separately and compared, since their heads and slider effects differ,
- a **preview renderer** for the fitted Sims head, so results can be checked without the game,
- **round-trip tests** (`round_trip.py`, built): fit game screenshots of Sims with known slider values and compare recovered vs. true values,
- **identity similarity** (for example ArcFace embeddings) between photo and render, as a rough automatic score.

## Workflow

```
STEP 1: READ IN THE FACE (per photo)

  photo(s)
     │
     ▼
  face_digestion ──► checks + 478 face landmarks              ◄── docs/face_landmarker.task
     │
     │
STEP 2: UNDERSTAND THE SIMS FACE DATA (once per install)
     │
     │    game install + Mods folder ──► slider_basis ──► data/basis/
     │       (.package files)          (once per install,   base head at the landmarks
     │                                  or when mods change) per-slider landmark movement
     │                                                       slider metadata
     │
STEP 3: APPLY IT TO SIMS 3
     ▼
  conversion_fit ──► landmarks aligned to the Sims head       ◄── data/basis/
     │           ──► slider weights (sparse, bounded)          ◄── config
     │           ──► MasterController values                   ◄── config (multiplier)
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

  known Sim ──► screenshot ──► Steps 1 + 3 ──► recovered values
                                                    │
                true values ───────── compare ◄─────┘

  fitted weights ──► eval renderer ──► preview image ──► identity score / human check
```

### Order of work
Build in the same order as the pipeline:

1. **face_digestion**. Get face landmarks out of a photo, starting with MediaPipe, and record the license of each candidate in the [reconstruction note](../notes/goal4_reconstruction.md). Done for MediaPipe.
2. **slider_basis**, for EA sliders. Step 3 can't be tested without it. Done; see the [Goal 1 note](../notes/goal1_extraction.md).
3. **conversion_fit**: alignment once 1 and 2 give a face and a head to align; the MasterController mapping needs in-game experiments and can run alongside; the fit comes once both exist.
4. **eval**. The round-trip test is the deciding feasibility check.
5. **slider_basis for custom mods**, at any point after EA extraction works. It doesn't block the rest.
6. **export** to Face Preset Editor XML, once the fit produces results. The JSON writer comes with the fit.

Each stage should be runnable on its own from saved intermediate files, so one stage can be iterated on without re-running the stages before it.
