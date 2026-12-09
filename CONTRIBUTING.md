# Contributing Handbook

Thank you for contributing to Scanline Classic.

This repository is a **data-driven RetroArch shader/preset build system**. Contributions are expected to preserve deterministic generation, schema compatibility, and shader structure/lint quality.

## 1) Repository model and source of truth

Scanline Classic is generated from source inputs:

- `presetdata/input/*.json` (+ nested folders)
- `presetdata/pipelines/*.json`
- `presetdata/params/*.json`
- `shaders/*.slang` and `shaders/*.inc`
- `scripts/*.py`

Generated output folders are:

- `out/`
- `out-trim/`

### Standard

- Edit source-of-truth files only.
- Do **not** manually edit files in `out/` or `out-trim/` except one-off debugging.

## 2) Local environment

### Required

- Python 3.12 recommended (CI-aligned).
- Dependencies:

```bash
python -m pip install -r external/presetgen/requirements.txt
```

### Optional

- Local `.venv` at repo root. `build.py` will prefer `.venv/Scripts/python.exe` on Windows when present.

## 3) Build and validation commands

Run from repository root.

### Core build

```bash
python build.py
```

### Build with lint gate

```bash
python build.py --lint-shaders
```

### Build with strict structure gate

```bash
python build.py --lint-shaders --strict-structure
```

### Shader lint only

```bash
python scripts/lint_shaders.py
```

### Noise streams

Independent effects and dither channels need distinct stream salts; coordinate
offsets alone reuse another pixel's random values. Keep a single salt for the
neighbor samples of a spatially filtered noise field. The trace pass uses
deterministic mean spans, while pixel, DSP and IQ Tx/Rx span sampling use
separate streams. Hashes are deterministic pseudorandom values, not a guarantee
of statistical independence or collision-free values.

### Strict shader lint only

```bash
python scripts/lint_shaders.py --strict-structure
```

### Tests

Run all tests from the repository root:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

In PowerShell, run an individual suite with:

```powershell
python -m unittest discover -s tests\timing -t tests -v
python -m unittest discover -s tests\unit -t tests -v
python -m unittest discover -s tests\integration -t tests -v
```

Use the platform's path separator in other shells. Shader-derived tests execute
generated or extracted functions in a C++17 compatibility harness, not GLSL on
a GPU. They require `g++`; the timing suite fails if it is unavailable, while
other shader-derived tests currently skip. Harnesses use `-O0` because they test
behavior, not performance.

#### Test architecture and guidance

- **Timing** (`tests/timing/`) is the highest-priority, separate suite for
  timing generation and the timing/contract API. Test reported texture size and
  FPS through profile selection and contract functions against expectations
  independently derived from `presetdata/timing-profiles.json`. Exercise every
  profile and mode, as well as relevant boundaries and invalid inputs. Use exact
  arithmetic where appropriate for clocks and phase; state justified tolerances
  for floating-point results. A few focused regressions may use independent
  fixed references, but generated output must not be its own oracle.
- **Unit** (`tests/unit/`) tests individual, self-contained functions. Name a
  file `test_<source_filename>.py` (normalize hyphens to underscores and omit
  the source extension), and name tests `test_<function>[_<case>]` so the
  function under test is clear.
- **Integration** (`tests/integration/`) tests meaningful behavior across
  functions or components. Name tests for the relationship and observable
  result rather than treating them as unit tests.

Add focused tests for behavior introduced or fixed, including meaningful edge
cases; avoid tests for visual output, fixed preset/pipeline inventories or
layouts, and static checks better handled by lint or IDE tooling. This does not
preclude unit tests of the lint tool's own behavior. Prefer independent expected
results and stable interfaces over assertions on source text or implementation
details. The timing suite covers selection, geometry, phase and raster
boundaries, but not every possible input combination or actual GPU execution.
See [the testing plan](doc/TESTING_PLAN.md) for verified gaps and priorities.

Python functions and methods in the root scripts, `scripts/`, and `tools/`
require nonempty docstrings, including nested and asynchronous functions;
`main` is exempt. The unit suite checks this requirement.

Timing profiles are defined in `presetdata/timing-profiles.json`; `build.py`
validates them and generates `out/shaders/include/timing-profiles.inc`. Profile ID 0
means no profile is implemented; its bounded fallback is not a timing reference.
SFC uses ID 1, which selects PAL at
55 Hz or below and NTSC above 55 Hz; the PAL-M option remaps only NTSC. The
profile fixes timing values independently of the reported rate. PSX uses ID 2
and the same 55 Hz NTSC/PAL boundary. Its NTSC field alternates 3,412 and
3,413 clocks per line, starting with 3,412 on line 1; PAL lines are 3,405
clocks. Interlace is inferred from source height, so cropping or overscan
across the field-height threshold is ambiguous. Neo Geo uses profile 5 and
selects AES PAL timing at or below 55 Hz, then MVS at or below 59.392545 Hz,
otherwise AES; a rounded 60 Hz report selects AES. The MVS RGB reference has no
specified subcarrier, so the profile disables the system subcarrier. MVS and
AES specify independent fixed pixel clocks of 24 MHz and 24.167829 MHz,
respectively; AES supports NTSC and PAL subcarriers.
Each mode specifies either `pixel_clock_hz` as a positive integer up to
500,000,000 Hz, or `pixel_clock_multiplier` as a positive
`[numerator, denominator]` ratio to the subcarrier. Reduced multiplier components
are at most 2^24 and the ratio at most 500. Phase calculation uses exact clock
and carrier values rather than a decimal approximation.

Each timing mode supplies even and odd physical field line counts in
`field_lines`. For SFC NTSC interlace these are 263 even and 262 odd.
`raster` specifies the interlace detection threshold. The shaders use the
selected field's line count for geometry and `field_clocks` for phase.
It also specifies `vertical_sync_lines`, `vertical_back_porch_lines`,
`horizontal_sync_cycles`, and `horizontal_back_porch_cycles`. SFC uses 3 sync
lines followed by 15 blank lines, and 100 sync clocks followed by 152 blank
clocks. Sync is asserted throughout the vertical pulse and at the start of each
line; the rest of each porch is blank but not sync. Picture starts at line 19
and clock 252 (zero-based). A 1,024-clock picture in a 1,364-clock line has
88 trailing blank clocks. Unused picture lines and additional field lines
remain blank at the bottom. Presentation centers the active area independently
of storage padding. Profile 0 has no defined sync timing.
`line_overrides` records exceptional line lengths by scan type, field parity,
and one-based line number, with line 1 at the start of vertical sync. SFC
NTSC/PAL-M progressive odd line 259 has 1,360 clocks; PAL interlaced odd line
18 has 1,368. Profile line numbers need not match the timing reference's
numbering. The generator checks
overridden fields against `field_clocks`, and the packed signal follows those
line boundaries until the display resampler maps it to presentation rows.
The resampler corrects the fractional displacement between the physical
H-sync boundary and the first stored sample of each presentation row. The
debug deskew bypass leaves those rounded boundaries uncorrected.
PSX's nominal picture starts on line 13 after one vertical sync and 11
back-porch lines. Horizontal sync is 100 clocks; the front porch is 100 clocks
on the first line and 101 on the longer NTSC lines, keeping the picture aligned
to H-sync. Nominal heights are 240 NTSC or 288 PAL lines. Source images are
centered on the nominal picture and clipped at physical field boundaries.
Horizontal mode inference chooses the largest supported width not exceeding
the reported width (256 minimum); cropping or overscan can select the wrong
mode. See `doc/TIMING_PROFILES_PLAN.md` for the supported widths, field
patterns and detection thresholds.
Fractional-clock field durations are supported for phase, not yet as a general
sub-clock storage format.
Durations are pixel-clock counts: either positive integers
or `[numerator, denominator]` pairs. Reduced numerators must be less than
2^52 and denominators at most 2^20. `first_field` specifies the field-zero
parity; `FIELD_ODD` reverses it. Tests include equal half-line fields and
fractional clocks at long field counts. The Famicom waveform shader also uses
these explicit durations; SFC profile 1 may be used as an estimate for Famicom.

### Trim distribution

```bash
python build-trim.py
```

## 4) CI expectations

Current CI lint gate (`.github/workflows/shader-lint.yml`) runs:

- All test suites: `python -m unittest discover -s tests -p "test_*.py"`
- Default: `python build.py --lint-shaders --jobs 1`
- Strict for pushes to `master` and PRs targeting `master`:
  - `python build.py --lint-shaders --strict-structure --jobs 1`

### Standard

Before requesting review, contributors should run the strict command locally for shader/pipeline/parameter changes.

## 5) Preset data authoring standards

## 5.1 Input presets (`presetdata/input`)

Input presets should compose reusable pipeline and parameter JSON blocks.

Minimum expected fields:

- `filename`
- `type`
- `title`
- `description`
- `pipeline_root`
- `pipelines`

Commonly used fields:

- `parameter_root`
- `parameter_sets`
- `parameter_overrides`

Use existing category and naming patterns (`consumer`, `professional`, region/signal suffixes like `-rf`, `-composite`, `-svideo`) unless there is a clear design reason not to.

## 5.2 Pipelines (`presetdata/pipelines`)

Pipelines define pass wiring and texture/pass options.

### Standard

- Keep pipelines modular and reusable.
- Prefer adding a new focused pipeline JSON over duplicating large pipeline blocks in multiple input presets.
- Preserve output-stage wiring patterns where applicable (for example post-stage bezel integration in `misc/post.json`).

## 5.3 Parameters (`presetdata/params`)

Parameter sets are grouped by domain (`sys`, `disp`, `misc`) and should remain reusable.

### Standard

- Place new parameter sets in the closest existing domain/category.
- Prefer shared parameter sets over large one-off override dictionaries in input presets.
- Keep numeric defaults/ranges consistent with neighboring files and parameter intent.

## 5.4 Schema compatibility

All preset/pipeline/parameter JSON must remain compatible with PresetGen schemas under `external/presetgen`.

## 6) Shader authoring standards

When editing `shaders/*.slang` or `shaders/*.inc`, follow:

- `doc/SHADER_AUTHORING_CHECKLIST.md`

### Required lint/style behavior

- Spaces only (no tabs)
- No trailing whitespace
- No excessive blank-line runs
- K&R control-flow brace style
- Valid stage flow and strict structure when applicable

### Standard

- Run `python scripts/lint_shaders.py` for touched shader/include files.
- For structure-sensitive changes, run strict mode and build lint gate (`--strict-structure`).
- Each shader owns its stages and `main` functions; `.inc` files must not
  declare either. Guard shared helper includes in `shaders/include/` with
  `#ifndef`/`#define`; parameter includes are not required to have guards.
- Keep includes near the top of the file, before its own declarations; place
  required options and variant macros before the includes that consume them.
- Includes may depend on other includes, but must explicitly `#include` those
  dependencies outside their include guards and all other preprocessor
  conditional blocks.
- `shaders/include/timing-profiles.inc`, `timing-raster-position.inc`,
  `timing-presentation.inc`, `filter-taps.inc`, `rf-taps.inc`, and
  `rf-cheb-taps.inc` are IDE-only
  prototypes. Keep their declarations in sync with their generators; the build
  excludes them and writes the generated runtime includes under
  `out/shaders/include/`.
- Use the generated filter-tap caps and coefficients, and filter-design helpers
  for runtime tap counts; do not hardcode filter tap counts or loop limits.
  `tests/integration/test_filter_generation.py` checks prototype declarations
  against generated output, and `tests/unit/test_generate_filter_taps.py` tests
  the tap calculations.

## 7) Packaging and trim standards

If touching trim behavior, rules, or distribution composition:

- Validate with `python build-trim.py`
- Review `trim-rules.txt` impact and preserve documented exceptions

## 8) Documentation standards

If behavior, commands, or contributor workflow changes:

- Update relevant docs in the same PR (for example `README.md`, `doc/SHADER_AUTHORING_CHECKLIST.md`, CI docs).

## 9) Pull request standards

Each PR should:

- Be scoped to one coherent change.
- Include a clear description of what changed and why.
- Include local validation commands and outcomes.
- Avoid unrelated refactors.
- Keep generated-output churn out of commits unless explicitly requested by maintainers.

## 10) Pre-merge checklist

- [ ] Changes are in source-of-truth files (not manual edits under `out/` or `out-trim/`).
- [ ] Relevant lint/build commands were run locally.
- [ ] Relevant tests were run locally, including the timing suite for timing changes.
- [ ] Strict structure checks were run when required.
- [ ] `build-trim.py` was run when trim/packaging logic changed.
- [ ] Documentation was updated when workflow or behavior changed.
