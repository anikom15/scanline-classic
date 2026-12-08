# Copilot Instructions for scanline-classic

## Project purpose and architecture
- This repo is a data-driven RetroArch shader/preset build system, not just shader source files.
- Core flow: `presetdata/input/*.json` (preset definitions) + `presetdata/pipelines/*.json` + `presetdata/params/*.json` -> `external/presetgen/presetgen.py` -> `.slangp` presets in `out/presets/<type>` (for example `arcade`, `consumer`, `professional`).
- Shader passes are modular; output-stage bezel integration is wired via pipeline JSON (example: `presetdata/pipelines/misc/post.json` uses `bezel`).

## Critical workflow commands
- Always run Python with the project virtual environment: `.\.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on other platforms. Do not use a system `python` command.
- Full build (recommended): `<venv-python> build.py` (or `<venv-python> build.py --jobs 8 -v`).
- Optional lint-gated build: `<venv-python> build.py --lint-shaders`.
- Optional strict lint-gated build: `<venv-python> build.py --lint-shaders --strict-structure`.
- Trimmed distribution build: `<venv-python> build-trim.py` (expects `out/` already generated).
- Local install helper: `install.bat` copies `out/*` to a user-local RetroArch path.
- Libretro merge helper: `merge.bat` runs build + trim and copies `out-trim/*` into `../slang-shaders/bezel/scanline-classic`.
- Replace `<venv-python>` with the platform-specific executable above when running these commands.

## Copilot shader authoring expectations
- Include guards using `#ifndef` work in RetroArch. Guard shared helper includes;
  leave stage templates and parameter includes unguarded unless their inclusion
  semantics require otherwise.
- Keep stage includes containing `main` in `shaders/`, and shared helpers in
  `shaders/include/`.
- Keep includes near the top of the file, before its own declarations; place
  required options and variant macros before the includes that consume them.
- `shaders/include/filter-taps.inc`, `shaders/include/rf-taps.inc`, and
  `shaders/include/timing-profiles.inc`
  are IDE-only prototypes. Update their declarations when the corresponding
  generator API changes; runtime includes are generated in `out/shaders/include/`
  and prototypes must not be copied into the output.
- Keep included functions' data dependencies explicit: pass shader state through
  parameters rather than accessing external variables. Includes may depend on
  other includes, but must explicitly `#include` their dependencies outside
  their include guards and all other preprocessor conditional blocks.
- Avoid the `*common.inc` pattern except for trivial shared code; prefer focused includes and explicit interfaces.
- Favor structured designs and ordinary functions over preprocessor-based branching and macro-driven shader variants. Keep necessary compile-time decisions in consumers.
- Before finalizing shader edits in `shaders/*.slang` or `shaders/*.inc`, run `<venv-python> scripts/lint_shaders.py` and address reported issues for touched files when feasible.
- Preserve shader flow and declaration conventions documented in `doc/SHADER_AUTHORING_CHECKLIST.md`.
- For shader changes, prefer proposing edits that keep lint-compatible ordering and stage structure rather than post-hoc cleanup.

## Where to edit for common tasks
- Edit shader behavior and stage templates in `shaders/*.slang` and `shaders/*.inc`, and shared includes in `shaders/include/*.inc`.
- Edit user-facing parameter ranges/defaults in menu include files (example: `shaders/menus/parameters/output-bezel.inc`).
- Edit preset composition in `presetdata/input/**` (example: `presetdata/input/consumer/sfc.json`).
- Edit pipeline stage wiring in `presetdata/pipelines/**`.
- Edit reusable parameter packs in `presetdata/params/**`.

## Project-specific conventions
- Prefer changing source-of-truth inputs (`presetdata`, `shaders`, `scripts`) over generated outputs.
- Do not manually edit generated files in `out/` or `out-trim/` unless explicitly doing a one-off debug check.

## Test architecture
- Prioritize `tests/timing/`: verify reported texture size and FPS through timing selection and contract APIs against independent expectations derived from every profile and mode in `presetdata/timing-profiles.json`. Cover meaningful boundaries, invalid inputs, field order, phase and raster geometry; use exact arithmetic where appropriate and justify floating-point tolerances. Do not use generated output as its own oracle.
- Put tests of individual self-contained functions in `tests/unit/test_<source_filename>.py`, replacing hyphens with underscores and omitting the source extension. Name each test `test_<function>[_<case>]`.
- Put tests of relationships between functions or components in `tests/integration/`; name them for the behavior exercised. Timing generation and contract tests remain in the separate timing suite.
- Add focused behavioral tests for changes, not visual-output tests, fixed preset/pipeline inventories or layouts, or checks better handled by lint or IDE tooling. Tests of the lint tool's own behavior are useful. Avoid brittle source-text assertions and implementation-derived expected values.
- Base numeric checks on genuine physical-model or implementation constraints, not arbitrary implementation selections. For example, a sampling count must be at least one, but an adjustable maximum is not inherently fixed; test observable behavior and meaningful boundaries.
- Do not assert parameter declaration metadata or exact shader statements and constants merely to preserve arbitrary defaults, ranges, steps, or implementation choices. Tests of genuine constraints should remain valid across equivalent refactoring.
- Run all tests with `<venv-python> -m unittest discover -s tests -p "test_*.py" -v`. For a focused suite, use `-s tests/timing -t tests`, `-s tests/unit -t tests`, or `-s tests/integration -t tests` with the platform's path separator.
- Shader-derived tests use `g++` and a C++17 compatibility harness compiled with `-O0`, not a GPU. Missing `g++` fails the timing suite but currently skips other shader-derived tests. Do not claim these tests validate full shader compilation or rendering.
- Consult `doc/TESTING_PLAN.md` for current coverage gaps and priorities.

## Function documentation
- Add concise doc comments to functions when they clarify the function's purpose, contract, or non-obvious behavior, and keep them accurate as functions change.
- Avoid boilerplate comments for trivial or self-explanatory functions.

## DSP frame contract (`frameh` -> resamplers -> DSP -> resamplers -> `framev`)
- Treat `shaders/frameh.slang` as the canonical start of the framed DSP section. It derives invariant timing/geometry values from uniforms via `shaders/include/contract.inc` and writes the horizontally framed raster.
- The texture contract from `frameh` to `framev` is intentionally minimal: **RGB carries the signal**, and **alpha carries only mutable per-sample state** (currently `phase_rel_sample`). Do not reintroduce packed metadata texels.
- Reconstruct invariant metadata (`FS_ORIGINAL`, frame width/height, full frame height, interlace state, field, initial field phase, data length) from uniforms with `contract.inc`, not from texture reads.
- `contract_*()` helpers are **vertex-stage setup only** in this pipeline. If a fragment stage needs one of those invariant values, compute it in the vertex shader and pass it as a `flat` varying/attribute.
- Keep `contract_*()` getters **independent**: derive their values from first principles or `modulation.inc`, and do not have one `contract_*()` helper call another.
- `shaders/framev.slang` consumes the `frameh` output and performs vertical centering, zero-stuffing, and scanline blanking from vertex-precomputed state; it should not depend on a metadata texture payload.
- Downstream DSP resamplers such as `shaders/sys-bandlimit.slang` and `shaders/display-rgb-bandlimit-fir.slang` should derive `Delta`, `Delta_in`, and related timing from `contract_data_length(...)`, `FS_ORIGINAL`, `DSP_WORKING_FS`, and `DSP_OUTPUT_FS`. Use `SourceSize`/`OutputSize` only for final texture-coordinate mapping and output bounds.
- Use `contract_working_sample_rate()` and `contract_output_sample_rate()` instead of open-coding DSP rate fallback/snap logic inside individual shaders. This keeps working/output sample-rate derivation consistent across the pipeline.
- **Sample rate snapping / integral-width contract (2026-04):** The framed 1D signal is stored in 2D using integer row/column decomposition, so `contract_frame_width()` is integral by definition and downstream stored widths must also remain integral. Both resamplers therefore snap their effective sample rates so that `BaseFrameWidth × fs/fs_original` rounds to the nearest integer before computing downstream frame widths. This avoids a row-boundary fractional-sample drift that corrupts FIR coefficients and produces periodic brightness artifacts. The snapping adjustment is < 0.1 % for typical rates. Keep width varyings as `float` for driver portability, and convert to `int` only locally within a shader stage when exact integer arithmetic is needed.

## Current clock-domain presentation model (2026-04)
- Current mental model is: `frameh` -> pixel-clock-domain processing -> system resampler (`sys-bandlimit`) -> DSP / time-domain processing -> output resampler (`display-rgb-bandlimit`), which is the last suitable stage for horizontal deskew before any vertical cross-line presentation sampling -> presentation (`beam`, `mask`, `curve`). This is **not** a typical image-first shader stack.
- `sys-bandlimit` is the boundary between the pixel-clock domain and the DSP working domain. Before it, use `contract_frame_width()` and `contract_fs_original()`; after it, use `contract_working_frame_width()` and `contract_working_sample_rate()`. Texture dimensions include padding and must not be used to infer the active domain or line width.
- For RGB output, system bandlimiting follows the noise and signal calculations so their contributions include the full pixel-clock bandwidth. For S-Video and further encoded formats, the encoding process is generally the bandwidth bottleneck, so system bandlimiting precedes video encoding and its subsequent processing.
- Select `noise-txrx-pixel` before `sys-bandlimit`, `noise-txrx-dsp` in the full-rate DSP domain, and `noise-txrx-iq` between `cv-iq` and `iq-cv`. Each reads causal differences directly from its preceding source in its own domain.
- `sys-sync` and `noise-dac` operate only in the pixel-clock domain and must be placed before `sys-bandlimit`. When moving or adding stages, check the domain of every consumer and preserve the active-width, row-boundary, and mip geometry contract.
- `shaders/frameh.slang` now writes a **true clock-domain raster**: each stored line is `ClocksPerLine` samples wide, active source pixels are ZOH-held for `ClockFactor` clock samples, and blanking remains at 1-clock resolution.
- `contract_fs_original()` represents the stored raster's native sample rate (the pixel clock), and `contract_frame_width()` represents the stored clock-domain width. For presentation geometry, divide the clock-domain width by the selected profile's clock factor.
- Profile-backed presentation deskew follows physical raster boundaries rather than a legacy line-carry estimate.
- `shaders_legacy/deskew.slang` is a **prototype / diagnostic** carry-correction stage. Because deskew must happen before stages that sample above and below the current line, the correction belongs in a horizontally-only display filtering stage, not `shaders/beam.slang`.
- `shaders/beam.slang` should treat stored clock-domain width and intended display width separately: use the clock-domain width for packed signal mapping and the profile clock factor for presentation geometry.
- For isolation tests, add source-of-truth debug presets under `presetdata/input/debug/` with matching debug pipelines / params under `presetdata/pipelines/debug/` and `presetdata/params/debug/` rather than mutating main production presets.

## Precision / numeric stability guidance (2026-04)
- Recent PSX 256px debugging showed that **wrapped phase and carry logic can fail catastrophically when computed from large accumulated floats**. A representative failure was in `deskew.slang`: `mod(y * CarryShiftPerLine, CarryCycleWidth)` landed just below an integer cycle boundary at lines like 130 and 150, so `floor()` chose the wrong quotient and produced an almost full-cycle jump instead of zero carry.
- **Prefer integer math for wrapped / cyclic quantities whenever the underlying quantity is logically integral**. Examples: line carry in clocks, modulo cycle counters, row-phase clocks, integer sample bases, and row/column decomposition for texture fetches.
- Current preferred pattern is: **do modular reduction in integer domain first, then convert/rescale to float once at the end**. This is now the recommended approach for `frameh.slang` and `deskew.slang` carry bookkeeping.
- For the resamplers (`sys-bandlimit.slang`, `display-rgb-bandlimit-fir.slang`), the analog filter design and convolution coefficients should remain floating-point, but precision risk is reduced by splitting large addressing expressions into **whole/integer base + small fractional residual**. Preferred examples include: separate `input_index_int` from `frac_offset`, compute row/column fetch coordinates explicitly, and avoid calling `fract()` or `mod()` on unnecessarily large accumulated floats when a base-plus-residual decomposition is available.
- Practical float32 rule of thumb for resampler addressing: once phase/index magnitudes approach the low millions of samples, sub-sample precision becomes coarse enough that `fract()` / `mod()` on the raw accumulated value can become unreliable. Around ~`2^22` to `2^23` samples (~4.2M to ~8.4M), precision hardening becomes increasingly valuable; by `2^24` (~16.8M), exact integer representation is no longer guaranteed in float32.
- When debugging precision-sensitive artifacts, inspect whether a variable is representing **(a) a genuinely continuous analog quantity** or **(b) an integer-like counter plus a small fractional phase**. Use float math for (a), but strongly prefer integer/base-plus-fraction decomposition for (b).

## Integration and dependency boundaries
- `external/presetgen/` is a vendored dependency used by `build.py`; keep compatibility with its schemas and CLI behavior.
- JSON schema expectations live in `external/presetgen/*.schema.json`; invalid preset/pipeline/param JSON will break generation.
- `build.py` runs generation in parallel (`ThreadPoolExecutor`), so avoid introducing non-thread-safe shared mutable state in scripts.

## Validation expectations for AI edits
- If touching preset generation or scripts, run at least: `<venv-python> build.py`.
- If changing shader code or shader-related scripts, prefer: `<venv-python> build.py --lint-shaders`.
- If shader structure/layout rules are relevant, prefer: `<venv-python> build.py --lint-shaders --strict-structure`.
- If touching trim logic, also run: `<venv-python> build-trim.py`.
- If touching bezel/glow shader params, verify both source and menu parameter includes stay aligned (for example `bezel-base.slang` push constants vs `output-bezel.inc` pragmas).
- Keep edits minimal and preserve existing naming/layout conventions in shader params and JSON keys.
