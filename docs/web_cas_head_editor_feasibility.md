# Feasibility: a web replica of the Sims 3 Create-a-Sim head editor

## Context
Question: can the Sims 3 head editor (3D head that changes live as face sliders move) be rebuilt in a web page?
Current state: `html/cas-studio.html` is a 2D mockup with disabled sliders and no 3D head. Goal 1 (extracting the head mesh and slider data) has not started (`notes/goal1_extraction.md`). The full game is installed on the dev Mac, so the raw data is reachable.

## Verdict
- **Face shape editor (head + all EA face sliders, live 3D): feasible.** Roughly 2–4 weeks of focused work.
- **Looks like the game (skin tones, makeup, eyes, brows, hair, lighting): feasible with caveats.** Close, not pixel-identical. Several more weeks; hair and skin blending are the hard parts.
- **"Totally" identical to the game: not feasible.** The game's renderer and some behaviours are not documented; only approximations are possible.

## Why it works
How the game stores a face slider (well documented by the modding community, readable with tools like s3pe):
1. A base head mesh per age and gender (GEOM resources).
2. Each slider = one "facial blend" entry (FBLN) pointing to:
   - vertex offsets (BGEO): how far each point of the mesh moves at full slider, and
   - bone offsets (BOND): small shifts of the face skeleton, which then drag the skin.
3. Slider value = a weight on those offsets. Final face = base + sum of weighted offsets.

Web browsers handle exactly this through three.js "morph targets" (built-in mesh blending) plus bone skinning. 60+ sliders animate in real time on any laptop.

## Hard parts / risks
| Risk | Severity | Note |
|---|---|---|
| Skeleton file (RIG) is in Granny format | Medium | Only bone names/positions are needed; s3pi has a reader to copy from. |
| Bone-offset sliders (BOND) | Medium | Must replicate the game's bone math exactly or sliders like jaw width look off. Check visually against in-game screenshots. |
| Skin, makeup, eye textures | Medium | Game blends several texture layers with its own shader; can be approximated. |
| Hair and transparency | High (if wanted) | Out of scope for face shape; skip. |
| Asset distribution | Blocking for public hosting | EA assets can't be served publicly. Either keep the page private/local, or have the page read the user's own game files in the browser. |
| Scope creep | — | CLAUDE.md limits the project to face shape. Skin/hair/makeup go beyond it. |

## Recommended route (fits the existing goals)
1. **Goal 1 in Python** (`src/face2sliders/extraction/`): read the head GEOM, every FBLN → BGEO/BOND, and the rig from the install via `load_config()`. Export one glTF file: head mesh + skeleton + one morph target per slider, plus a JSON slider list (name, tab, range on the MasterController scale).
2. **Web viewer**: add three.js (pinned version from cdnjs) to `html/cas-studio.html`; load the glTF; wire the existing slider rows (currently disabled) to morph weights and bone offsets.
3. **Validation**: set a few sliders to extreme values in-game and in the page, compare screenshots side by side (also feeds Goal 7).
4. Optional later: approximate skin tone and eyes; skip hair.

## Verification
- Base head in the page matches an in-game neutral head (same camera angle screenshot).
- 5–10 sliders at min/max match in-game screenshots by eye.
- Slider values round-trip into the existing JSON/Face Preset Editor export unchanged.

## Deliverable of this planning step
A findings note (`notes/goal1_extraction.md` evidence section, or a new note for the web editor) recording this verdict, then a spike: extract one slider (e.g. nose width) end to end into the page to prove the pipeline before building all sliders.
