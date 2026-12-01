# face2sliders

face2sliders aims to help you recreate someone’s face shape in The Sims 3. The goal is to take a portrait and calculate the facial slider values you can enter in Create-a-Sim using NRaas MasterController. The current prototype checks photos and uses MediaPipe to locate features such as the eyes, nose, and mouth. It also reads facial slider data from your Sims 3 installation. You can try the photo analysis in CAS Studio, which shows sample slider values while the feature that calculates them from a portrait is in development. [Project handoff and research goals](docs/HANDOFF_sims3_face_to_sliders.md)

## Getting Started

Clone or download the repository and open PowerShell in the project root. The steps below set up a local environment for development and testing. See [Deployment](#deployment) to run CAS Studio.

### Prerequisites

Install uv to manage Python and project dependencies. On Windows with WinGet, run the command below. [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/)

```powershell
winget install --id=astral-sh.uv -e
```

The project pins Python 3.12 for development. If you need to install it, use uv. [uv Python installation guide](https://docs.astral.sh/uv/guides/install-python/)

```powershell
uv python install 3.12
```

For slider extraction, you’ll need your own Sims 3 installation with `FullBuild0.package` and `DeltaBuild0.package` under `GameData/Shared/Packages/`. The photo demo uses the MediaPipe model included in the checkout.

### Installing

1. Create the project environment and install the locked dependencies.

   ```powershell
   uv sync --locked
   ```

2. If you need to change the default paths, copy the example configuration to `config.local.toml`. For slider extraction, set `game_install_dir` to the folder that contains `GameData`. The `F2S_GAME_DIR` and `F2S_MODS_DIR` environment variables override the corresponding settings.

   ```powershell
   Copy-Item config.example.toml config.local.toml
   ```

3. Check the resolved paths.

   ```powershell
   uv run face2sliders config
   ```

Try the photo workflow with a centered, straight-on portrait of one person. With the default settings, an accepted image produces `data/faces/portrait.face.json` with 478 facial landmarks, head pose, and expression scores.

```powershell
uv run face2sliders digest "C:\path\to\portrait.jpg"
Get-Content data/faces/portrait.face.json
```

To try slider extraction, run the command below after configuring your Sims 3 installation. It writes a slider basis (`.npz`) and a head mesh with landmark markers (`.obj`) to `data/basis/` by default. [Slider extraction findings](notes/goal1_extraction.md)

```powershell
uv run face2sliders convert --age-gender young_adult_female
```

## Running the tests

Run the automated suite from the repository root. It covers configuration, photo validation, and Sims 3 resource parsing and slider geometry.

```powershell
uv run pytest
```

### End-to-end tests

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

## Deployment

CAS Studio runs as a local development server. Start it from the repository root so it can find the HTML assets and the bundled model. The server listens at `127.0.0.1:8765` by default and opens [CAS Studio](http://127.0.0.1:8765/cas-studio.html) in your browser.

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

- **Ilias Papageorgiou.**
- **Natasha Guharoy**

## License

Keep Sims 3 game files, custom slider data, and extracted datasets local. [Licensing and distribution notes](docs/HANDOFF_sims3_face_to_sliders.md#7-legal--distribution-notes) · [CAS Studio asset credits](html/assets/SOURCES.md)

## Acknowledgments

- The Sims modding community for documenting the game’s package and slider formats. [Slider format references](docs/sims3_slider_formats.md)
- LazyDuchess for Face Preset Editor, which informs the planned preset export. [Face Preset Editor](https://github.com/LazyDuchess/FacePresetEditor)
