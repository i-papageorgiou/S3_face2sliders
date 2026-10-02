# Source layout

All code lives in the `face2sliders` package. Each subpackage maps to one or more feasibility goals in [docs/HANDOFF_sims3_face_to_sliders.md](../docs/HANDOFF_sims3_face_to_sliders.md). Findings for each goal go in [notes/](../notes/).

> **Status:** the subpackages are empty placeholders. Everything below describes the *intended* design, which is the handoff's working hypothesis. Each goal exists to test part of it, so expect the design to change.

## Folders

```
src/face2sliders/
├── cli.py              Command-line entry point (`uv run face2sliders ...`)
├── config.py           Resolves game/Mods paths and user settings
├── extraction/         Goals 1 + 3: read slider data out of .package files
├── mapping/            Goal 2: MasterController number <-> morph weight
├── reconstruction/     Goal 4: photo -> 3D face
├── correspondence/     Goal 5: line the 3D face up with the Sims head
├── fit/                Goal 6: solve for slider weights
└── eval/               Goal 7: measure whether the result looks like the person
```

### `cli.py`
The `face2sliders` command. It currently has `--version` and `config`. As each stage becomes usable, it gets a subcommand here (for example `extract`, `fit <photo>`, `eval`).

### `config.py`
The single source for every machine-specific setting:
- the game install and Mods folder (Windows by default; the game lives on a Windows PC),
- `data_dir`,
- the MasterController range multiplier,
- the cap on how many sliders to report.

Settings come from `config.local.toml` and the `F2S_GAME_DIR` / `F2S_MODS_DIR` env vars. **No other module should hard-code a path to game or mod files.** Call `load_config()` instead.

### `extraction/`: Goals 1 and 3
Reads Sims 3 `.package` files and turns them into plain numeric data:
- the **base head mesh** (vertices + faces) for an age/gender,
- every facial slider's **FACE resource**, resolved to a per-vertex delta (and bone adjustments, if sliders turn out to use them),
- metadata per slider: name, source (EA or which mod), CAS panel, and whether it is one half of a bidirectional pair.

It runs against both the EA game files (Goal 1) and the user's Mods folder (Goal 3, custom slider packs and override packs). Output goes to `data/`, which is git-ignored, as NPZ or OBJ + JSON. Extraction happens on the user's machine at setup time; the extracted data is never shipped.

Likely also home to: redundancy detection between sliders (cosine similarity of deltas).

### `mapping/`: Goal 2
Converts between the number MasterController shows in CAS (about -256…256, scaled by the user's multiplier) and the weight stored on the morph. It handles the bidirectional case: one signed MasterController value ↔ two non-negative FACE weights. It also records any sliders that don't combine additively.

### `reconstruction/`: Goal 4
Thin wrappers around off-the-shelf photo-to-3D face models (MediaPipe, 3DDFA_V2, DECA/EMOCA, MICA, ...). Every wrapper exposes the same interface: photo(s) in, 3D points or a mesh out. That way the later stages don't care which model is behind it. Heavy ML dependencies get added here only when a candidate is chosen, and only after its license has been checked.

### `correspondence/`: Goal 5
Puts the reconstructed face and the Sims head into the same coordinate frame:
- a **landmark map**: about 50–100 named points (eye corners, nose tip, mouth corners, jawline, ...) with their vertex index on the Sims head and on each reconstruction model's topology,
- **similarity alignment** (scale, rotation, translation),
- possibly **dense correspondence** (non-rigid ICP), if sparse landmarks turn out not to be enough.

### `fit/`: Goal 6
Solves for the slider weights that best reproduce the aligned face, treating the head as `base + Σ weight_i × delta_i`:
- bounded least squares (bounds = the user's legal slider range),
- an elastic net penalty, so the result is sparse and stable,
- each direction of a bidirectional slider as its own weight, never both active,
- a cap on the number of non-zero sliders,
- stylization handling (fit raw geometry vs. fit the offset from an average human face).

### `eval/`: Goal 7
Tools to judge whether the output is any good:
- a **preview renderer** for the fitted Sims head, so results can be checked without the game,
- **round-trip tests**: screenshot Sims with known slider values, run the pipeline, compare recovered vs. true values,
- **identity similarity** (for example ArcFace embeddings) between photo and render, as a rough automatic score.

## Workflow

There are two phases: a one-time **setup** per game install, and a **per-photo** run.

```
SETUP (once per install / whenever mods change)

  game install + Mods folder ──► extraction ──► data/
     (.package files)                           base head mesh
                                                per-slider deltas
                                                slider metadata


PER PHOTO

  photo(s)
     │
     ▼
  reconstruction ──► 3D face (model's own topology)
     │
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
  ranked list: slider name · source · CAS panel · value
     │
     ▼
  user types the values into CAS by hand


EVALUATION (development only)

  known Sim ──► screenshot ──► per-photo pipeline ──► recovered values
                                                         │
                     true values ───────── compare ◄─────┘

  fitted weights ──► eval renderer ──► preview image ──► identity score / human check
```

### Order of work
The goals depend on each other in roughly this order, so build in this order:

1. **extraction** (Goal 1). Nothing else can be tested without the base mesh and deltas. This is also the biggest risk.
2. **mapping** (Goal 2). Needs in-game experiments on the Windows PC.
3. **reconstruction** (Goal 4) and **correspondence** (Goal 5). These can proceed in parallel with 1–2.
4. **fit** (Goal 6), once 1, 2 and 5 exist.
5. **eval** (Goal 7). The round-trip test is the deciding feasibility check.
6. **extraction for custom mods** (Goal 3), at any point after Goal 1. It doesn't block the rest.

Each stage should be runnable on its own from saved intermediate files, so one stage can be iterated on without re-running the stages before it.
