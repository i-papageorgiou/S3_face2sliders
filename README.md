# face2sliders

Takes a photo of a real person's face and recommends Sims 3 Create-a-Sim facial slider values, on the NRaas MasterController numeric scale. You type the values into CAS by hand to build a Sim that resembles the person.

It covers face **shape** only. Hair, skin, eyes, brows, makeup and body are out of scope. It never writes to game files, saves or Sim files.

The facial recognition is sourced from Google's MediaPipe Face Mesh [https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker]


**Phase:** research and feasibility. The full plan is in [docs/HANDOFF_sims3_face_to_sliders.md](docs/HANDOFF_sims3_face_to_sliders.md).

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```sh
uv sync
cp config.example.toml config.local.toml   # then edit paths for your machine
uv run face2sliders config                 # check the resolved paths
```

The game and Mods paths default to Windows locations. Override them in `config.local.toml` or with the `F2S_GAME_DIR` and `F2S_MODS_DIR` environment variables.

## Development

```sh
uv run pytest
uv run ruff check .
uv run ruff format .
```

## Legal

Do **not** commit or redistribute EA game assets, custom slider mod data, or anything extracted from them. The tool reads these from the user's own installation at run time. `data/` and package files are git-ignored for this reason. Check the license of any face reconstruction model before using it, since several FLAME-based models are non-commercial.

## Feasibility goals

| Goal | Topic | Code | Findings |
|---|---|---|---|
| 1 | Extract EA slider data | `slider_basis/` | [notes](notes/goal1_extraction.md) |
| 2 | Slider model and MasterController mapping | `conversion_fit/` | [notes](notes/goal2_mapping.md) |
| 3 | Custom slider mods | `slider_basis/` | [notes](notes/goal3_custom_sliders.md) |
| 4 | Photo-to-3D reconstruction | `face_digestion/` | [notes](notes/goal4_reconstruction.md) |
| 5 | Correspondence and alignment | `conversion_fit/` | [notes](notes/goal5_correspondence.md) |
| 6 | Fitting prototype | `conversion_fit/` | [notes](notes/goal6_fit.md) |
| 7 | Evaluation | `eval/` | [notes](notes/goal7_evaluation.md) |
| 8 | Face Preset Editor export | `export/` | [notes](notes/goal8_export.md) |

Code paths are relative to `src/face2sliders/`. [src/README.md](src/README.md) explains each folder and how the stages connect.
