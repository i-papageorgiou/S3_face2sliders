# face2sliders

face2sliders is a research prototype for estimating The Sims 3 Create-a-Sim (CAS) facial slider values from a portrait. It detects facial landmarks with MediaPipe, compares them with measured Sims 3 slider movements, and writes a ranked result on the NRaas MasterController scale. Results can also be exported as a face preset.

This is not a finished likeness tool. It fits 2D landmarks rather than reconstructing a complete 3D face, and the results depend on the available slider basis and the photo. The most useful current basis comes from screenshots of sliders measured in CAS. Validation is still limited, so treat estimates and presets as experimental and check them in game.

## Current state

- The first EA slider-extraction pass is feasible with caveats. Young adult female and male heads have been studied; other age and gender combinations are not yet comparably validated. Custom slider mods have not been surveyed.
- The fitting and export commands work. In-game tests show improvements on several young-adult examples, but the samples are small and do not establish reliable results for arbitrary photos. The blind visual checks so far favored half-strength fits over full-strength fits on two female examples.
- JSON output is available, as are Face Preset Editor XML and direct `.package` exports. In-game verification of the direct package output and exact agreement between exported preset values and JSON are still open checks.
- Photo-to-3D reconstruction and broader validation remain research questions, not implemented product features.

The [handoff](docs/HANDOFF_sims3_face_to_sliders.md) defines the goals and scope. The [goal notes](notes/) contain the evidence, caveats, and open questions behind this status.

## Getting Started

Clone the repository and open PowerShell in the project root. These steps set up the development environment. The photo-analysis command works without a Sims 3 installation; extracting the game slider data and fitting faces require a local slider basis.

### Prerequisites

Install uv to manage Python and project dependencies. On Windows with WinGet, run the command below. [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/)

```powershell
winget install --id=astral-sh.uv -e
```

The project pins Python 3.12 for development. If you need to install it, use uv. [uv Python installation guide](https://docs.astral.sh/uv/guides/install-python/)

```powershell
uv python install 3.12
```

The MediaPipe model used for photo analysis is included in the checkout. To extract EA slider data, configure access to a Sims 3 installation containing `FullBuild0.package` and `DeltaBuild0.package` under `GameData/Shared/Packages/`. Do not hard-code machine-specific paths; configure them as shown below.

### Installing

1. Create the project environment and install the locked dependencies.

   ```powershell
   uv sync --locked
   ```

2. Copy the example configuration and set `game_install_dir` to the folder that contains `GameData`. Set `mods_dir` if you need to point to a specific Mods folder. The `F2S_GAME_DIR` and `F2S_MODS_DIR` environment variables override these paths. `config.local.toml` is local configuration and should not be committed.

   ```powershell
   Copy-Item config.example.toml config.local.toml
   ```

3. Check the resolved paths.

   ```powershell
   uv run face2sliders config
   ```

Use a centered, front-facing photo of one person with a neutral expression. `digest` checks the image and, if usable, saves 478 facial landmarks, head pose, and expression scores as JSON. It does not calculate slider values.

```powershell
uv run face2sliders digest "C:\path\to\portrait.jpg"
Get-Content data/faces/portrait.face.json
```

To extract the EA slider basis, configure your Sims 3 installation and run `convert`. It writes a mesh-derived basis (`.npz`) and a head mesh with landmark markers (`.obj`) to `data/basis/`. This mesh basis is a fallback for fitting; current validation indicates that a basis measured from in-game CAS screenshots gives better young-adult results. Building that game basis requires calibration presets and CAS screenshots; see the [source guide](src/README.md) and [evaluation findings](notes/goal7_evaluation.md).

```powershell
uv run face2sliders convert --age-gender young_adult_female
```

Fit a photo directly, or pass the `.face.json` created by `digest`. The default age and gender is young adult female. `fit` writes the JSON result; `--package` and `--fpe-xml` optionally write presets as well. The command uses a locally available game-measured basis when present, otherwise it falls back to the mesh basis. The output is an estimate, not a guarantee of visual likeness.

```powershell
uv run face2sliders fit "C:\path\to\portrait.jpg" --age-gender young_adult_female --out data/portrait.json --package data/portrait.package
```

The package or XML is an output file only. face2sliders never installs it or writes to the game, Mods folder, or saves; the user copies a package into `Mods\Packages`. See [preset export findings](notes/goal8_export.md) for what has and has not been verified.

To try the browser-based CAS Studio with local photo analysis and fitting, see [CAS Studio](#cas-studio).

## Running the tests

Run the automated suite from the repository root. It covers configuration, photo validation, and Sims 3 resource parsing and slider geometry.

```powershell
uv run pytest
```

### Integration checks

The local HTTP round-trip test checks that CAS Studio’s server can serve a page and return photo analysis as JSON using a test landmarker. A separate smoke test runs the bundled MediaPipe model on a blank image and checks that it reports no face.

```powershell
uv run pytest tests/test_face_digestion.py -k "server_round_trip or real_model"
```

The real-game integration test loads the EA head and sliders and builds a landmark basis. Set `game_install_dir` in `config.local.toml` to run it. Pytest skips the test when it cannot find the game packages.

```powershell
uv run pytest tests/test_slider_basis.py -k real_ea_slider_basis
```

### Coding style tests

Ruff checks Python code for lint issues and verifies formatting. Both commands below report issues without editing files.

```powershell
uv run ruff check .
uv run ruff format --check .
```

## CAS Studio

CAS Studio is a local prototype for photo analysis and slider fitting, not a hosted service. Start it from the repository root so it can find the HTML assets and bundled model. The server listens at 127.0.0.1:8765 by default and opens CAS Studio in your browser. The version on [GitHub Pages](https://i-papageorgiou.github.io/S3_face2sliders/html/cas-studio.html) is a preview of the interface only. Photo analysis needs the Python server, which GitHub Pages cannot run, so uploading a face there shows an error.

```powershell
uv run face2sliders serve
```

## Built With

- **uv** manages Python environments and locks dependencies. [uv documentation](https://docs.astral.sh/uv/)
- **MediaPipe Face Landmarker** detects facial landmarks and scores expressions. [MediaPipe documentation](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker)
- **Pillow** decodes images and applies their stored orientation. [Pillow documentation](https://pillow.readthedocs.io/en/stable/)
- **NumPy** stores mesh geometry, landmarks, and slider movements. [NumPy documentation](https://numpy.org/doc/stable/)
- **SciPy** handles rotations and spatial searches. [SciPy documentation](https://docs.scipy.org/doc/scipy/)
- **pytest** runs the test suite, and **Ruff** checks code style. [pytest documentation](https://docs.pytest.org/en/stable/) · [Ruff documentation](https://docs.astral.sh/ruff/)

## Contributing

Use the source guide to find the relevant pipeline stage. In your pull request, describe what changed and which checks you ran. Record feasibility findings in the relevant goal note. [Source layout](src/README.md) · [Research notes](notes/) · [Findings template](notes/_TEMPLATE.md)

## Versioning

The current project version is `0.1.0`, as recorded in `pyproject.toml`. Check the version in your local environment with the command below.

```powershell
uv run face2sliders --version
```

## Authors

- **Ilias Papageorgiou**
- **Natasha Guharoy**

## License

Keep Sims 3 game files, custom slider data, and extracted datasets local. [Licensing and distribution notes](docs/HANDOFF_sims3_face_to_sliders.md#7-legal--distribution-notes) · [CAS Studio asset credits](html/assets/SOURCES.md)

## Acknowledgments

- The Sims modding community for documenting the game’s package and slider formats. [Slider format references](docs/sims3_slider_formats.md)
- LazyDuchess for Face Preset Editor, which informs the planned preset export. [Face Preset Editor](https://github.com/LazyDuchess/FacePresetEditor)
