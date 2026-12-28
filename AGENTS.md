# Repository guidance

Read this file and the applicable scoped `AGENTS.md` files before editing;
look for scoped guidance along the paths to the files being changed. More
specific guidance supplements this file. Read other documentation as needed
for the task.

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
- `tests/`: automated tests and test harnesses.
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

## Efficient work and validation

- Read only guidance and source relevant to the task. Search narrowly and use
  existing instructions rather than re-investigating established conventions.
- For local changes, run focused tests and relevant lint.
- For shared contracts or includes, generators, or pipeline wiring, also run
  affected integration tests and build validation.
- For GPU-dependent numerical behavior, run relevant GPU tests where available.
- For release or explicit review gates, run the required broader validation.
  Failures may also warrant broader checks; do not run full suites or GPU
  matrices by default for unrelated changes.
- Use `CONTRIBUTING.md` for setup and task-specific validation commands. Report
  commands and outcomes, including relevant checks not run.
- On Windows, command shells may not inherit the workspace terminal settings
  or a PowerShell profile. Use the PowerShell and `.venv` setup in
  `CONTRIBUTING.md`; enable GPU tests only when relevant.

## Detailed references

- Shader structure and authoring: `doc/SHADER_AUTHORING_CHECKLIST.md`
- Timing theory and implementation: `doc/TIMING_PROFILES_PLAN.md`
- Filter tap generation: `doc/filter_taps.md`
- User usage and installation: `README.md`
