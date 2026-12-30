# Clamp simplification: implementation log

Commentary, decisions and deviations for the [alignment plan](../CLAMP_SIMPLIFICATION_PLAN.md).
The plan holds the status table and progress metrics; this file records why each
step was done the way it was. Each work order is its own commit; `git log` has the hashes.

## Environment

Checked before any edit, on Windows with PowerShell and the repository `.venv`
(Python 3.14.2, numpy 2.6.0):

| Tool | Result |
| --- | --- |
| Vulkan GPU | NVIDIA GeForce RTX 4060 Ti, discrete; `vulkaninfo --summary` works |
| `slangc`, `glslangValidator`, `spirv-val` | Vulkan SDK 1.4.370.0 at `C:\VulkanSDK\1.4.370.0\Bin` |
| `gcc` | `C:\msys64\mingw64\bin\gcc` |
| PresetGen submodule | Present at the pinned revision |
| RetroArch | Not installed; `.vscode/retroarch.local.json` is absent |

RetroArch preset compilation, the step 7 compilation suite, cannot run here. It is
reported as not run, not as passing.

### Baseline (before work order 1)

Focused tests with `SCANLINE_VULKAN_TESTS=1`, through `scripts/run_unittests.py -p`:

| Test file | Result |
| --- | --- |
| `test_clamp_pure_functions.py` | 12 passed |
| `test_consumer_deskew_clamp.py` | 14 passed |

The runner takes one `-p` pattern per call, so the files were run one at a time.

## Work order 1: remove agc, clamp.inc, the sync measurement path and unused parameters

### Changes

- Deleted `shaders/agc.slang` and `shaders/include/clamp.inc`, and the `agc.slang`
  entry in `tests/presetdata/shaders.json`.
- `clamp-render.inc`: removed `sync_measurement` from `clamp_horizontal_window` and
  `clamp_reference`; removed `source_width` from `clamp_active_left` and
  `clamp_reference`; removed `original_size` from `clamp_sample_components`,
  `clamp_sample` and `clamp_ybr_sample`. The `vertical_sync != sync_measurement`
  test becomes `if (vertical_sync)`, which is the same for `sync_measurement` false.
- `display-clamp-rgb.slang` and `display-clamp-rgb-vga.slang`: include
  `clamp-timing.inc` directly, define `FRAMEH_STATE_DATA_ONLY` first, and drop the
  `OriginalSize` push member. `display-clamp-ybr.slang` already defined the macro.
- Test harnesses: `clamp-pure-functions.frag.in`, `reference-profile-clamp-reference.comp`,
  `send-clamp-safety.frag`, `reference-clamp-texture.frag`, `pixel-clamp-texture.frag`
  take the new argument lists.
- `test_clamp_pure_functions.py`: the horizontal-window cases lost the measurement
  argument. Two cases existed only to exercise it and were removed; the four that
  remain cover the porch branch and the vertical-sync branch, profiled and unprofiled.
- `test_consumer_deskew_clamp.py`: the `sync_measurement` loop is gone; the reference
  input is generated for the two `tracks` values only.

### Decisions

1. **Word 17 stays in the reference input layout, always zero.** The experiment
   candidate `pseudo64-profile-clamp-reference.comp` reads word 17 and is not
   edited (the plan keeps experiments unchanged). Shifting the layout would have
   meant editing the experiment, so the production reference shader ignores the
   word and the comment says so.
2. **`clamp_sample`, `clamp_ybr_sample` and `clamp_sample_components` keep their
   shapes apart from the removed argument.** Removing the renderers is step 5; this
   step only changes signatures that would otherwise carry dead parameters.
3. **`clamp_state` and `clamp_state_set_texture_fit` are not touched here.**
   `clamp_state` lived in `clamp.inc` and is removed with it. The texture-fit
   function is tied to `ClampState.valid` and belongs to step 4.

### Deviations

- **A caller was missed on the first pass.** `display-clamp-ybr.slang` calls
  `clamp_ybr_sample` with the removed `original_size` argument. Its call site was in
  my first caller search, but I left it out of the edit list. The stage check below
  caught it, and it was fixed before the step was committed. Lesson for later steps:
  every shader that includes a changed include must compile, so the include graph
  is the check, not the name search alone.

### Validation

| Check | Result |
| --- | --- |
| `python scripts/lint_shaders.py --strict-structure` | Passed, 226 files |
| `python scripts/lint_py.py` | Passed, 90 files |
| `test_clamp_pure_functions.py` (GPU) | 12 passed |
| `test_consumer_deskew_clamp.py` (GPU) | 14 passed; the pixel-clamp audit still reports 3056 windows and the PCE send reports 12600 |
| `test_shader_harness_stages.py` | 5 passed |
| `test_shader_compilation_presets.py` | 11 passed |
| Stage compile of the five clamp passes (glslangValidator and spirv-val, vertex and fragment) | All pass; the check script is outside the repository |
| Search for `agc.slang`, `include/clamp.inc`, `sync_measurement` in `shaders/`, `tests/` (excluding experiments), `scripts/`, `presetdata/` | No matches |

The stage check splits each pass at `#pragma stage`, enables
`GL_GOOGLE_include_directive`, and compiles both stages with the shader and include
directories. It is a compile check only. It does not replace RetroArch compilation
or GPU rendering validation.

Not run: `test_generators.py` (it covers the timing generator, which step 1 does not
change) and the full suite. Both are deferred to step 2's focused set and step 7.

## Work order 2: remove the raster exception global

Recorded when the step is complete.
