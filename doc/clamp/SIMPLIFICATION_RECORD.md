# Clamp simplification record

Record of the clamp simplification, committed as `6a557bee` (the plan was
added in `10e5c08b`). It is kept as history and is not updated for later work.
Current work is in the [alignment plan](../CLAMP_SIMPLIFICATION_PLAN.md).

Source code, preset data and tests are the authority for current behaviour. The
equations, parameter defaults and test case tables of the original plan are not
repeated here; `git show 10e5c08b` has the plan as first agreed.

## Goal

Keep three clamp image shaders: `display-clamp-rgb`, `display-clamp-rgb-vga`
and `display-clamp-ybr`. Move the luma clamp of `display-clamp-yc` into
`display-clamp-ybr`, so luma and chroma are clamped in one pass. No shader was
renamed. Alignment to the general architecture was left for later.

## Decisions

1. `display-yc-sharpen-amp` moved after `display-clamp-ybr` and before
   `display-ybr-filter`. `limiter-yc` stayed before `display-yc-demod`.
2. `limiter-yc` extended its negative luma range to half the positive limits.
3. The amplifier works on three components, with separate B-Y and R-Y drive and
   bias controls. The chroma bias is a deliberate control.
4. `sys-clamp` was removed.
5. The two SD clamp setup sends were merged.
6. Other cleanups found in the inventory were deferred to the architecture work.

## Changes

| Area | Change |
| --- | --- |
| Y/C routes | `display-input-yc` → `limiter-yc` → `display-yc-demod` → `display-clamp-ybr` → `display-yc-sharpen-amp` → `display-ybr-filter` |
| YBR clamp | Subtracts Y, B-Y and R-Y; alpha passes through |
| Renderer | `luma_only` and `clamp_chroma_sample` removed; `clamp_ybr_sample` added |
| Limiter | Negative luma limited to half the positive limits |
| Amplifier | YBR input, `R16G16B16A16`, per-component drive and bias |
| Presets | `clamp-y` stage and the Y/C `ClampInput` alias removed |
| SD sends | `rgb-sd` uses `send-display-clamp-setup` |
| Removed | `display-clamp-yc`, `sys-clamp`, `send-display-rgb-clamp-setup`, `compile_display_rgb_clamp_setup` |

`DISPLAY_GAIN_C` and `DISPLAY_BIAS_C` were replaced by `_BY` and `_RY`
controls. Saved user values are not migrated; `doc/PARAMETERS.md` notes this.

## Expected behaviour changes

These follow from reading the shader source; none has been measured.

- The limiter sees the signal before the drives, so raising drive no longer
  pushes into it.
- The limiter runs before the clamp. A negative porch offset beyond the limits
  cannot be fully corrected.
- Bias Y is applied after the decoder setup gain, so that gain no longer scales
  it.
- Sharpening runs on the clamped signal, so it cannot disturb the porch
  measurement.
- `CLAMP_YBR_BYPASS` bypasses luma and chroma together.

## Implementation decisions and deviations

1. The YBR entry point was named `clamp_ybr_sample`.
2. The amplifier test reads the colour lock from an input word, so one compiled
   shader serves every case.
3. The limiter test wrapper builds its `config` struct with a constructor,
   because the `LIMITER_*` macros expand field names.
4. Pure clamp, limiter and amplifier helpers are tested through one
   record-driven wrapper, `clamp-pure-functions.frag.in`. It was not planned.
5. Shader doc comments use `// Parameters:` and `// Returns:` blocks. Python
   uses the same headings in docstrings.
6. `test_clamp_pure_functions.py` and `test_shader_harness_stages.py` were added
   beyond the plan.
7. Comment lines were added between `#pragma parameter` lines. A full build
   confirmed that PresetGen still reads every parameter.

## Validation reported at completion

| Check | Result |
| --- | --- |
| `lint_shaders.py --strict-structure` | Passed, 228 files |
| `lint_py.py` | Passed, 88 files |
| `test_shader_compilation_presets` | 11 passed |
| `test_yc_limiter_amp` (GPU) | 5 passed |
| `test_clamp_pure_functions` (GPU) | 12 passed |
| `test_shader_harness_stages` (CPU) | 5 passed |
| `test_send_clamp_physical_porch_and_texture_reads` (GPU) | Passed |
| `test_timing_texture_setup` (GPU) | 16 passed |
| `test_contract_fetch_api` (GPU) | 14 passed |
| `build.py`, `build-trim.py` | Succeeded |
| Stale-name search, repository and both output trees | Only the allowed rename note |

The full test suite was not run. GPU tests need `VULKAN_SDK`, a Vulkan device
and `SCANLINE_VULKAN_TESTS=1`, and Python tests run from the repository root.

## Left open at completion

- **Visual comparison.** Spot checks found no discrepancies. A full comparison
  of every preset was ruled out of scope.
- **Preset run.** Presets were compiled but not rendered in RetroArch or
  librashader.
