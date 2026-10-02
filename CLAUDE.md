# CLAUDE.md

Photo → Sims 3 CAS facial slider values (NRaas MasterController scale). Currently in the research and feasibility phase. `docs/HANDOFF_sims3_face_to_sliders.md` is the source of truth for goals, scope and go/no-go criteria.

## Commands

- `uv sync`: install deps into `.venv`
- `uv run pytest`: run tests
- `uv run ruff check .` / `uv run ruff format .`: lint and format
- `uv run face2sliders config`: print the resolved config
- Add deps with `uv add <pkg>` (dev: `uv add --dev <pkg>`). Add heavy ML deps only when a goal needs them.

## Layout

- `src/face2sliders/`: one subpackage per goal (`extraction` for Goals 1 and 3, `mapping`, `reconstruction`, `correspondence`, `fit`, `eval`), plus `config.py` and `cli.py`
- `notes/`: one findings note per goal, copied from `notes/_TEMPLATE.md`. Each must end with a verdict (feasible / feasible with caveats / not feasible) and its evidence.
- `data/`: extracted datasets. It is git-ignored and must stay that way.
- `tests/`: pytest

## Constraints

- **Never commit game or mod assets** or data derived from them (`.package`, extracted meshes and morphs). The tool extracts from the user's own install at run time.
- **The game is installed on a Windows PC** and development happens on macOS. Never hard-code game or Mods paths. Always go through `face2sliders.config.load_config()`, which reads `config.local.toml` and the `F2S_GAME_DIR` / `F2S_MODS_DIR` env vars.
- Check a reconstruction model's license (Goal 4) before adopting it.
- The scope is face shape only. The tool recommends values and never writes game files.
