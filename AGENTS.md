# Repository guidance

Read this file first, then the nearest `AGENTS.md` for the files being changed.
More specific guidance supplements this file; human-facing usage and
contribution details belong in `README.md` and `CONTRIBUTING.md`.

## Purpose and architecture

Scanline Classic is a data-driven RetroArch Slang shader and preset suite. The
build combines JSON preset, pipeline, parameter, and timing-profile inputs with
shader sources, invokes the vendored PresetGen dependency, and writes packaged
presets and shaders to `out/`.

## Source map

- `presetdata/`: source-of-truth JSON for presets, pipelines, parameters, and
  timing profiles.
- `shaders/`: active Slang passes and shared includes.
- `scripts/`: shader linting and generated filter/timing shader data.
- `build.py`, `build-trim.py`: full and trimmed distribution build workflows.
- `external/presetgen/`: PresetGen git submodule; preserve its pinned revision
  and schemas. Make dependency changes only when required by the task, and keep
  them coordinated with the upstream project.
- `tests/`: automated tests and test harnesses. Check the actual tree before
  assuming a suite or harness exists.
- `tools/`: standalone analysis and plotting utilities.
- `.github/`, `.githooks/`: CI, contribution templates, and optional local hooks.
- `doc/`: detailed shader, timing, filter, parameter, and design references.
- `share/`, `config/`, `resource/`: packaged assets, options, and resources.

## Repository-wide constraints

- Change source inputs, not generated output. `out/` and `out-trim/` are build
  products; do not hand-edit or commit generated files. Build-generated shader
  includes belong under `out/shaders/include/`, not in shader sources.
- Keep changes focused and preserve compatibility with PresetGen schemas and
  the RetroArch Slang pipeline.
- Follow the conventions of the touched file, preserve its interfaces, and
  surface failures rather than silently ignoring them.
- Update the relevant human-facing documentation when contributor workflows,
  user behavior, or build commands change.

## Build and validation

Run commands from the repository root. `build.py` uses `.venv` when available,
otherwise it falls back to `python`.

- Full build: `python build.py`
- Shader lint and strict structural checks: `python build.py --lint-shaders --strict-structure`
- Shader lint only: `python scripts/lint_shaders.py --strict-structure`
- Trimmed distribution (after a full build): `python build-trim.py`
- Python test discovery, when `test_*.py` files are present:
  `python -m unittest discover -s tests -p "test_*.py" -v`

CI runs unittest discovery before the shader-lint build gate. Python discovery
returns status 5 when no tests are found; the current tree has no
`test_*.py` files, so CI stops before the build gate until tests are added.
Consult `CONTRIBUTING.md` for environment setup and submission checks.

## Detailed references

- Shader structure and authoring: `doc/SHADER_AUTHORING_CHECKLIST.md`
- Current timing theory reference:
  [scanlineclassic.com/theory/timings.html](https://www.scanlineclassic.com/theory/timings.html)
- Timing profile implementation: `doc/TIMING_PROFILES_PLAN.md` and
  `doc/TIMING_CONTRACT_IMPLEMENTATION_PLAN.md`
- Filter tap generation: `doc/filter_taps.md`
- User usage and installation: `README.md`
