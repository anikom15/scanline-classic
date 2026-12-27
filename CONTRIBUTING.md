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
python -m pip install -r tools/requirements.txt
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

CI uses Python `unittest` discovery from the repository root:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

When adding tests, use focused regressions for observable behavior and meaningful
edge cases; prefer independent expected values over generated output as the
oracle, and avoid source-text assertions. Timing expectations should be derived
from `presetdata/timing-profiles.json`. Do not treat CPU-side shader
compatibility checks as GPU validation.

Evaluation-only tests and their support live in `tests/experiments/`: they
investigate candidates or synthetic behavior without testing production code,
the build system, or tools. Tests that also check production behavior remain in
the main test tree, even when they use experimental support. Shared harnesses
remain in `tests/harness/`. Normal discovery includes both test trees.

### Vulkan shader execution tests

GPU tests execute production geometry and raster calculations, comparing
readback with profile-derived expectations and independent references.
Texture-backed tests exercise selected timing producers and consumers; they
do not establish D3D numerical behavior.

Install the Vulkan SDK and a C11 `gcc`, and put `gcc`, `glslangValidator`, and
`spirv-val` on `PATH`. On Windows, set `VULKAN_SDK` to the SDK root if the
environment does not already contain it. The selected physical GPU must support
Vulkan compute and `shaderFloat64`. Set `SCANLINE_VULKAN_TESTS=1` to request
the tests; without it, normal test discovery reports them as skipped. For
example, in PowerShell:

```powershell
$env:VULKAN_SDK = 'C:\VulkanSDK\1.4.370.0' # Replace with the installed SDK.
$env:SCANLINE_VULKAN_TESTS = '1'
python -m unittest discover -s tests -p "test_vulkan_pseudo64_width.py" -v
```

The runner selects a GPU automatically only when exactly one discrete or
integrated GPU is available. If there are multiple GPUs, set
`SCANLINE_VULKAN_DEVICE` to the Vulkan physical-device index reported by
`vulkaninfo --summary`. A missing tool, unsupported device, or GPU error fails
the requested test rather than falling back to software. Generated timing
includes, preprocessed GLSL, SPIR-V, and native binaries are cached in
`var/vulkan-tests/`; compilation and readback do not use RetroArch.

For the experimental FP32 raster-boundary and integer-limb timing comparisons
and their isolated RetroArch compilation probes, see
[`doc/RETROARCH_NIGHTLY_COMPATIBILITY.md`](doc/RETROARCH_NIGHTLY_COMPATIBILITY.md#initial-gpu-prototype-uniform-raster-boundaries).
Run their focused GPU regression cases with
`python -m unittest discover -s tests -p "test_vulkan_pseudo64_*.py" -v` after
setting `SCANLINE_VULKAN_TESTS=1`. The experiments are not validated
replacements for FP64.

### RetroArch preset compilation

Build first with `python build.py`. Copy `.vscode/retroarch.example.json` to
`.vscode/retroarch.local.json` and replace the example paths. Configure both
stable and nightly RetroArch executables, a Vulkan cfg, and on Windows a D3D12
cfg. Cores and content are shared between the two releases. The local file
contains only executable, cfg, core, and content paths. Add a local system for
each core/content pair available on the machine.

The shared `.vscode/retroarch.json` contains `preset_dir`, `timeout_seconds`,
and system `presets` patterns. Patterns match paths relative to `preset_dir`,
using case-sensitive shell-style wildcards (`*` also matches directory
separators). An unmapped system-specific preset is warned about and skipped; a
preset matching multiple systems is an error. A preset mapped to a system not
configured locally is also warned about and skipped. Generic
`aaa-generic-*.slangp` presets automatically run on every locally configured
system, including systems without portable mappings. Portable mappings can
include systems that are not configured locally.

Relative paths are resolved against their respective JSON file, not the current
directory. Use `--config PATH` to select a different local file and
`--portable-config PATH` to select a different portable file. To upgrade an
older local configuration, move its `preset_dir`, `timeout_seconds`, and each
system's `presets` patterns into the portable file; these fields are rejected
in the local file so they cannot be silently ignored.

For rapid development, select one system and, optionally, one preset:

```bash
python tests/harness/compile-retroarch.py --system sfc --release stable --driver vulkan
python tests/harness/compile-retroarch.py --system sfc --preset consumer/sfc_snes.slangp --release stable --driver vulkan
```

Use `--backend retroarch` (the default), `--backend librashader`, or
`--backend both` to select the compilers. Librashader runs each selected preset
and driver for every supported timing-profile size/mode pair; `--release` does
not duplicate its cases. Librashader-only runs use portable system mappings and
do not require local RetroArch configuration; supply `--system` when the
portable configuration has no system mappings.
Static image fixtures and FPS selection are described in
[`doc/LIBRASHADER_COMPATIBILITY_TESTING.md`](doc/LIBRASHADER_COMPATIBILITY_TESTING.md).

An unmapped preset can be run by explicitly providing both `--preset` and
`--system`. Selectors can be repeated, and `--preset` requires an exact path
relative to `preset_dir`. For RetroArch runs, both releases, the platform's
required cfg files, and every configured system are validated even when running
a subset.

Add `--dry-run` to list the cases that would run, including for the full matrix:

```bash
python tests/harness/compile-retroarch.py --system sfc --release stable --driver vulkan --dry-run
```

Dry runs perform the same configuration and selection validation and report
mapping warnings, but do not launch RetroArch, compile shaders, or create logs.
A successful dry run exits with code 0; configuration and selection errors
return code 3.

Add `--timings` to write a `.timings.json` sidecar for each case. It records
monotonic observation times for shader-start, RSLC-complete, direct-HLSL,
display-server-found, and audio-start log markers, plus the outcome and any
natural process exit code.
Times are measured from immediately after process launch and observed by polling
the log; buffering and multiple markers in one poll limit their precision.
Markers found only in the final log read are assigned the stopping time. Intervals
include all work between markers, not just compiler time. The last interval is
censored at the recorded stopping time, and an exit code of `null` means the
process was still running when the harness stopped it. A timeout is not a
successful compile. Librashader timing sidecars record total CLI elapsed time
instead of RetroArch log markers.

Before committing, consider running the full matrix from the repository root:

```bash
python tests/harness/compile-retroarch.py
```

The **Compile Scanline Classic presets** VS Code task runs the full matrix.
Resolve mapping warnings first for complete coverage; warnings do not cause a
failure status.

Each case starts a separate RetroArch process, passes the preset explicitly,
and uses the selected cfg with a temporary override for the video driver,
shader enablement, and disabling config saves. Each case gets an empty temporary
RetroArch shader cache so an earlier run cannot substitute cached compilation
results. Use cfg files appropriate for automated startup with the selected
cores and content. RetroArch and cores may still write saves or other data
according to those cfg files; use dedicated test configurations and content if
isolation is required. The harness stops only the process it started.

The harness stops at RetroArch's debug audio-driver-start marker and reports a
pass if no `[ERROR] [Slang]`, `[ERROR] [Vulkan]`, `[ERROR] D3DCompile`, or
`[ERROR] [GLCore]` marker appears before termination. The final log is checked
again after termination. Nightly runs treat the exact two-channel format lookup
errors tracked by [RetroArch #20365](https://github.com/libretro/RetroArch/issues/20365)
as expected failures (`XFAIL`), but continue to the usual stopping point to
look for other errors. Any other video error still makes the case fail, even if
it may be a consequence of the format error; both are reported. Stable runs
do not have this exception. A case without the diagnostic reports `PASS`,
not `XPASS`. Other errors and warnings do not fail compilation tests; a process
exit before the stopping point and a timeout are errors. The checks require
English RetroArch messages and an enabled audio driver that emits the debug
startup marker.

Audio startup is a stopping point, not positive confirmation that the requested
preset or video driver loaded. Errors after the process is stopped cannot be
detected, and the harness does not verify rendered output or visual correctness.
Logs are retained under `var/retroarch-test-logs/` across builds. The exit code is
0 for passes and expected failures, 1 for other matching video errors, 2 for
timeouts, and 3 for configuration or process errors. If several outcomes occur,
the highest applicable code is returned. An expected failure is not a successful
compilation and may prevent later shader passes from being tested.

Python functions and methods in the root scripts, `scripts/`, and `tools/`
require nonempty docstrings, including nested and asynchronous functions;
`main` is exempt.

### Single-shader compilation

For quick shader iteration, use the same local RetroArch configuration described
above and generate one standalone harness:

```bash
python tests/harness/build-shader-presets.py --shader display-ybr-filter.slang
python tests/harness/compile-retroarch.py --portable-config .vscode/retroarch.shaders-stable-vulkan.json --system sfc --release stable --driver vulkan --preset shaders/aaa-generic-display-ybr-filter.slangp --dry-run
python tests/harness/compile-retroarch.py --portable-config .vscode/retroarch.shaders-nightly-vulkan.json --system sfc --release nightly --driver vulkan --preset shaders/aaa-generic-display-ybr-filter.slangp --dry-run
```

Remove `--dry-run` to run the selected case. Use a configured local system,
and test both releases with Vulkan and, on Windows, D3D12. Each invocation can
select one preset, release, driver, and system to keep iteration focused.
The preset selector uses `/` separators even on Windows.

The generator uses four explicit shader configuration files in
`tests/presetdata/shader-config/`, one per release and driver. Stable variants
define `OPTION_STABLE_HDR 0`; nightly variants use the runtime `EnableHDR`
semantic. Stable Vulkan and both nightly variants define `ENABLE_MIPMAPPING`;
stable D3D12 leaves it undefined. Each target has its own output tree and
`retroarch.shaders-<release>-<driver>.json` portable configuration. Always
match that file to both `--release` and `--driver`: the compilation harness
does not check for mismatches.

The shader path is relative to `shaders/` and includes `.slang`; for paths in
subdirectories, replace `/` with `--` in the generated preset name. For
example, `menus/menu-base.slang` becomes
`shaders/aaa-generic-menus--menu-base.slangp`. Omit `--shader` to generate all
harnesses, or repeat it to generate selected shaders. Generation writes inputs,
generated includes, shaders, and presets under `var/shader-compilation/<release>-<driver>/`, not
the distribution in `out/`. Repeat `--release` and `--driver` to select
targets; omitting either selects all of its values. Generation replaces each
target's `config/options.cfg` with its explicit test config, independently of
any local options file. For a one-off variant, edit the generated target's
options file after generation; regenerating resets it.

Maintain one entry per source `.slang` in `tests/presetdata/shaders.json`.
List named samplers as stock placeholder pass aliases, self-feedback samplers
by their full `*Feedback` name, or `BORDER` for the bezel texture. A prior
pass's feedback uses the prior alias (for example, `CRTLinear`). PresetGen automatically prepends its
generated menu pass; the menu-base harness tests that generated pass itself.
The placeholders provide bindings, not valid timing or signal data. These are
compilation smoke tests only: use ordinary preset compilation for chain
integration, and separate rendering tests for visual correctness. Add new
shaders and their structural dependencies to the catalog as they are introduced.

Timing profiles are defined in `presetdata/timing-profiles.json`; `build.py`
validates them and generates split timing modules under
`out/shaders/include/`. Profile ID 0 means no profile is implemented; its
bounded fallback is not a timing reference.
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
parity; `FIELD_ODD` reverses it. Timing regressions should cover equal half-line
fields and fractional clocks at long field counts. The Famicom waveform shader
also uses these explicit durations; SFC profile 1 may be used as an estimate
for Famicom.

### Trim distribution

```bash
python build-trim.py
```

## 4) CI expectations

Current CI lint gate (`.github/workflows/shader-lint.yml`) runs:

- Python docstring and syntax lint: `python scripts/lint_py.py`
- Python unittest discovery: `python -m unittest discover -s tests -p "test_*.py"`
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
- Beam inputs require complete mip chains (`mipmap_input: true`) while the
  RSLC `textureQueryLevels` HLSL workaround is in use; partial chains are not
  supported.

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
- The timing module prototypes in `shaders/include/`, plus
  `filter-taps.inc`, `rf-taps.inc`, and `rf-cheb-taps.inc`, are IDE-only.
  Keep their declarations in sync with their generators; the build excludes
  them and writes runtime timing/filter includes under `out/shaders/include/`.
- Use the generated filter-tap caps and coefficients, and filter-design helpers
  for runtime tap counts; do not hardcode filter tap counts or loop limits.
  Keep IDE prototype declarations synchronized with generated output and run
  focused tests when available.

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
- [ ] Relevant tests were run locally when coverage exists for the change.
- [ ] Strict structure checks were run when required.
- [ ] `build-trim.py` was run when trim/packaging logic changed.
- [ ] Documentation was updated when workflow or behavior changed.
