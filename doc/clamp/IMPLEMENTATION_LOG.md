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

Four steps, as [RASTER_EXCEPTIONS.md](RASTER_EXCEPTIONS.md) orders them. The step is
one commit, with the generator, shaders, harnesses and docs together.

### Changes

- **Generator (step 1 and 2).** `scripts/generate_timing_profiles.py` rejects a
  second line override for the same mode, scan and field (`Multiple line overrides`).
  `timing_profile_raster_descriptor` now returns `out ivec2 exception`: `(line, delta)`,
  `(0, 0)` none, `(-1, 0)` uniform, `(-2, 0)` invalid. The `TIMING_RASTER_EXCEPTIONS`
  table and `exception_sets` are no longer emitted.
- **Source prototype.** `shaders/include/timing-raster.inc` declares the descriptor
  with `out ivec2 exception` and no global.
- **Raster functions.** `raster-mapping.inc`, `p64-raster.inc`: every loop over a
  span and table is one test of the pair. `raster_clock_start` takes one pair.
- **State and fetch.** `cfetch-timing.inc`: `cfetch_timing_frameh_state` takes record 6
  as an extra argument and derives `exception` from record 5 and record 6. It gives
  `(0, 0)` for count 0, the pair for count 1 with line at least 1, and `(-2, 0)`
  otherwise. `cfetch_timing_raster_exception` and `cfetch_timing_exception` are removed
  (step 4). The new `cfetch_timing_raster_record` returns record 6 as stored.
- **Setup payload.** `cfetch-display-clamp-setup.inc` version 2.0 (was 1.0).
  `display-clamp-setup.inc` carries the pair in record 5. The payload stays 7 x 1.
- **Writers.** 18 passes: `display-cv`, `display-yc-demod`, `display-rgb-filter`,
  `display-rgb-vga-filter`, `display-ybr-filter`, `noise-dac`, `noise-trace`,
  `noise-txrx-dsp`, `noise-txrx-iq`, `noise-txrx-pixel`, `sys-bandlimit-cv`,
  `sys-sync`, `sys-ybr-yc`, `sys-ybr-yc3-pixel`, `sys-yc`, `frameh-fetch`. Each passes
  record 6 to `cfetch_timing_frameh_state` and checks `exception.x < -1`. The global
  rebasing blocks are gone.
- **Send side.** `send-timing.slang` reads the pair from `vFrameH.exception` and
  writes record 5 with count `exception.x > 0`. `timing-send.inc` matches.
- **Other passes.** `famicom-rgb` (the latent bug, see below), `famicom-special`,
  `display-ypbpr`, `send-display-clamp-setup` and `send-display-rgb-vga-clamp-setup`
  (the record signature changed) and the pass-through renames.
- **Naming.** `exception_span`, `exceptions` and `raster_exceptions` are now
  `exception` and `raster_exception`; `vRasterExceptions` is `vRasterException`.
  Comments that said "exception range" or "span" now say "exception pair".
- **Tests.** `test_generators.py` (one-override test; asserts the table is gone and the
  prototype declares `out ivec2 exception`), `test_contract_fetch_api.py` (record 6
  pair, count-gated frameh state, version 2 fixture), the timing-texture harnesses,
  the pseudo64 and descriptor reference shaders, `presentation_filter.py` regexes,
  and the shadercase field renames. The experiments changed only where they
  would not compile: `timing-cfetch-candidate.frag` (one accessor) and
  `adjusted-raster-audit.comp` (one field name).
- **Docs.** `doc/cfetch/CONTRACT_FETCH_API.md`: removed accessors, record 6 and
  tail descriptions, the frameh-state gating, and clamp setup version 2.0.

### Decisions

1. **One pair end to end.** The descriptor returns the pair, so there is no
   span to decode. Consumers read record 6 through `cfetch_timing_raster_record`, and
   `cfetch_timing_frameh_state` gates it on the record 5 count.
2. **Count above one is rejected by `cfetch_timing_frameh_state` only.** The send side
   cannot produce such a payload: the generator rejects a second override, and the
   send writes count 1 for a pair and 0 otherwise. The payload format does not change,
   so a count above one from another writer is still rejected by the consumer.
3. **Payload values for uniform and invalid descriptors are unchanged.** Record 5 and
   record 6 are written as before: count 0, and `(0, 0)`. Uniform and invalid
   descriptors are not transported; this matches the old behaviour.
4. **`cfetch_timing_raster_record` does not gate on the count.** Consumers must check
   count before using the pair. The frameh state does this, and the validation reader
   test shader does it too.
5. **Setup version 2.0.** The pair is carried in clamp setup record 5, so the payload
   changes and the version changes with it. The payload size stays 7 x 1.
6. **Local names in test references keep `exception_span`.** They are test-only
   references whose meaning is now the pair. Renaming them would not change any
   result, and they are not production code.
7. **`famicom-rgb` takes the exception from `cfetch_timing_frameh_state`.** The
   pair is read as record 6 through the same count gate as every other consumer.
   The old span bug was found by reading the code and is not reproduced; the current
   profiles have no exception for its modes.

### Deviations

- **Count-two tests were rewritten.** `test_cfetch_multi_exception_tail` and the
  second half of `test_production_exception_tail_boundaries` built a two-exception
  payload through the test producer. The new contract transports no tail for that
  request (count 0, pair `(0, 0)`), so those assertions now check that. The
  consumer-side rejection of count above one stays covered by
  `test_frameh_state_composition`.
- **Frameh reader expectation.** The third field of the frameh reader output is the
  exception delta, not the old 0/1 indicator. The expectation changed to the delta.
- **Validation reader gates the pair on count.** It returns the pair only when count is
  1, as the consumer does. Without this it reported a stray record 6 value.
- **Loop variable shadowing in the contract harness.** My first edit reused `record`
  as a loop variable in `run_cases`, so the case pair was overwritten by the pattern
  words. The contract test caught it; it was fixed before the step was committed.
- **Stage check needed the generated includes.** The first stage check failed because
  it compiled against `shaders/include`, which holds prototypes. The check now
  overlays the generated timing includes onto a copy of `shaders/`, as the build
  does with `out/`. The check script is outside the repository.
- **`famicom-rgb` read record 6 without the count gate.** It was caught in review after
  the step was committed. It now calls `cfetch_timing_frameh_state` and rejects
  `(-2, 0)`. A count-0 case with a stray record 6 was added to
  `test_frameh_state_composition` to cover this.
- **Experiment `adjusted-raster-audit.comp` keeps old-encoding logic.** Only the field
  name was changed to compile. Its `span.y == 0` test now reads the delta, not the
  count. It is an audit experiment and is not used for any production result.

### Validation

Environment as above. Focused tests with `SCANLINE_VULKAN_TESTS=1` through
`scripts/run_unittests.py -p`, one file per call:

| Check | Result |
| --- | --- |
| `scripts/lint_shaders.py --strict-structure` | Passed, 226 files |
| `scripts/lint_py.py` | Passed, 90 files |
| Stage compile, all 69 passes with `#pragma stage` (glslangValidator and spirv-val, both stages) | All pass, exit 0 |
| `test_generators.py` | 19 passed |
| `test_contract_fetch_api.py` (GPU) | 14 passed |
| `test_timing_texture_transport.py` (GPU) | 16 passed |
| `test_timing_texture_setup.py` (GPU) | 16 passed |
| `test_consumer_storage_raster.py` (GPU) | 26 passed |
| `test_consumer_presentation.py` (GPU) | 16 passed |
| `test_consumer_sampling.py` (GPU) | 8 passed |
| `test_consumer_field_rate.py` (GPU) | 7 passed |
| `test_consumer_deskew_clamp.py` (GPU) | 14 passed |
| `test_clamp_pure_functions.py` (GPU) | 12 passed |
| `test_display_beam_frame.py`, `test_region_select.py`, `test_yc_limiter_amp.py` | 6, 6, 5 passed |
| `test_vulkan_noise_render.py`, `test_shader_harness_stages.py`, `test_shader_compilation_presets.py` | 1, 5, 11 passed |
| `test_lint_py.py` | 7 passed |

Baseline: the two timing-texture files were run at `HEAD` (`27d51c15`, in a scratch
worktree that was then removed). They passed 16 of 16 each, so every failure seen
during this step came from the change and was investigated, not left as an
existing failure.

Not run: RetroArch compilation (not installed), the full suite, and the
step 7 compilation suite. The GPU list above is the focused set for this step. The
other GPU files under `tests/shader_tests/` were not run.

Remaining mention: `test_generators.py` keeps one string assertion that
`TIMING_RASTER_EXCEPTIONS` is absent. It is the check the plan asks for.

## Work order 3: bypass at the top of `main`

### Decisions

- **Bypass runs before the setup read.** Each production image pass checks
  `CLAMP_*_BYPASS` at the top of `main`, under `OPTION_DEBUG`. It returns the texel at
  the output pixel centre (`texelFetch`, clamped to the source texture) without reading
  setup, so a bypass works with invalid setup too.
- **`bypass` is removed from the renderers.** `clamp_sample_components`, `clamp_sample`
  and `clamp_ybr_sample` no longer take it. The renderers keep only the magenta check
  for an invalid setup.
- **Mask 4 is no longer a bypass in the renderer.** `reference-clamp-texture.frag` used
  to bypass for `mask_mode == 4u`. It now takes the normal path; the bypass is tested
  at the pass level instead.
- **Bypass stage test.** `tests/shader_tests/test_clamp_bypass_stage.py` compiles each
  production pass body into `tests/shadercases/integration/clamp-pass-wrapper.frag.in`
  (the body replaces `@PRODUCTION_FRAGMENT_BODY@`) and runs it on a generated source
  row. It covers a valid and an invalid setup, texels past the stored data, and source
  widths 5, 11 and 20 against output width 11, with the expected values computed in
  Python.

### Deviations and test changes

- **Operation 2 removed from the deskew records.** In `send-clamp-safety.frag`, the
  YBR path used to skip for operation 2 through the bypass flag. Operation 2 now runs
  the same path as operation 1, so the fourth "bypass" slot in
  `test_consumer_deskew_clamp.py` no longer equals the source texel. The record group
  is now operations 0, 4 and 1. The bypass is covered by the stage test.
- **Mask 4 excluded from the reference-vs-candidate comparison.**
  `test_clamp_sample_selection_and_texture_reads` compares production against
  `tests/experiments/.../pseudo64-clamp-texture.frag`, which keeps its own bypass for
  mask 4. The comparison uses masks 0 to 3 only. The experiment is not edited.
- **Unsupported-raster pixel 2 follows the normal path.** Its record uses mask 4. The
  test now asserts that it equals the same record run with mask 0, not the 0.5 source
  texel.
- **Writer pattern tolerance.** `presentation-send-producer.frag` divides on the GPU.
  Synthesized texels past the 11 stored texels are compared at 1e-6 absolute, because
  SPIR-V float division can be a few ulp off the correctly rounded Python value. Stored
  texels are compared exactly.

### Validation

Environment as in the earlier sections. Run with `SCANLINE_VULKAN_TESTS=1` through
`scripts/run_unittests.py -p`, one file per call.

| Check | Result |
| --- | --- |
| `check_stages` on `display-clamp-rgb`, `display-clamp-rgb-vga`, `display-clamp-ybr`, `send-display-clamp-setup`, `send-display-rgb-vga-clamp-setup` | All ok |
| `scripts/lint_shaders.py --strict-structure` | Passed, 226 files |
| `scripts/lint_py.py` | Passed, 91 files |
| `test_clamp_bypass_stage.py` (new, GPU) | 4 passed |
| `test_consumer_deskew_clamp.py` (GPU) | 14 passed |
| `test_clamp_pure_functions.py` (GPU) | 12 passed |
| `test_timing_texture_setup.py` (GPU) | 16 passed |
| `test_shader_compilation_presets.py` | 11 passed |

Not run: RetroArch, the full suite, and the step 7 compilation suite.

## Work order 4: clamp-math, boundaries, mode in state (uncommitted)

Committed as `b489fb42` on top of `b8352d69`. The notes below were written while the step
was uncommitted, for review.

### Decisions

- **`clamp-math.inc` is the pure layer.** It holds `ClampState`, the constants
  `CLAMP_DIAGNOSTIC`, `CLAMP_MASK_RGBA` and `CLAMP_MASK_YBR`, and the pure window,
  tap and index functions. `clamp-timing.inc` and `clamp-render.inc` both include
  it, so neither needs the other.
- **`clamp-math.inc` includes `dsp.inc`.** `clamp_output_index` takes `DSPStorage`,
  which is defined there. This departs from the include table in the target design,
  which did not list `dsp.inc` for the pure layer. The file still reads no texture.
- **`mode` is in the state; `valid` and `texture_fits` are gone.** A `ClampState`
  exists only after its setup is read and validated, so the renderers take no
  validity check. Every caller of the renderers checks the read result first.
- **Boundaries return booleans and validate once.** `clamp_state_from_timing` and
  `clamp_state_from_records` return false on an invalid input. `clamp_storage`
  checks both texture fits and converts the layout to integers. `clamp_read_setup`
  fetches the seven records, then calls the two.
- **Integer layout.** `DSPStorage` takes `max(int(x + 0.5), 1)` of the packed width
  and `max(int(x + 0.5), 1)` of the data length. `fetch_input_sample` rounds the
  limit as `int(data_length - 1 + 0.5) + 1`, and the two agree for every value. The
  texel fetch is `fetch_input_sample_new`, which has no clamp, because the fit check
  has already run.
- **`clamp_line_taps` holds the per-line rules** that `clamp_reference` used to
  apply: the clock window must be non-empty and fit the line's clocks, and the
  sample window must be non-empty after the data-length cut. `clamp_reference` now
  calls it for both lines.
- **`clamp_sample_range` is a new pure helper.** It picks the pixel or working
  range for a line, so callers no longer pass a domain flag to the window function.
  Its name and the flag are kept only until work order 5, which removes the domain
  flag from the renderers.
- **Renderer signatures.** `clamp_sample_components`, `clamp_sample`,
  `clamp_ybr_sample` and `clamp_reference` take `ClampState` and `DSPStorage`
  instead of `mode`, the source size, and the validity fields. The source size was
  used only for a clamp that never changes a texel after the fit check.
- **Record 0 holds the mode.** `display_clamp_setup_record` reads `state.mode`; the
  packed layout is unchanged, so setup version 2 stays.

### Deviations and test changes

- **Clamp window oracle.** `clamp_sample_window` takes the line's sample range and
  data length. `test_clamp_pure_functions.py` supplies the range explicitly: line 3
  of the pixel domain is (12, 4), and of the working domain is (6, 2). The working-domain
  zero-width case was removed, because the range check now belongs to the caller.
- **Window values on an empty window.** The function writes the window before it
  returns false for an empty window, so the oracle still sees the same numbers. Only
  a failed clock mapping writes NaN.
- **State-reader output.** It returns `(1, mode, width, data_length)` for a read
  that fits, and zeros for a read that does not, instead of `(valid, texture_fits,
  width, data_length)`. `test_display_rgb_clamp_setup_consumer_checks_actual_allocations`
  was updated to match.
- **Reference harness, mask 3.** The reference and pixel harnesses fix the stored
  layout and the texture fit, as before, instead of setting the removed validity
  fields. Mask 3 in the reference harness now returns the diagnostic colour directly,
  which is what the invalid-state branch did before.
- **Send-safety harness.** `send-clamp-safety.frag` calls `clamp_line_taps` for the
  two lines in place of the copied per-line steps. A rejected line now renders the
  diagnostic colour. The deskew test passed unchanged, so no record in it was
  rejected.
- **Reference-profile compute shaders.** Both call the new window function and
  `clamp_sample_range`. A rejected range writes NaN, as the raster failure did.
- **Output index at negative coordinates.** `clamp_output_index` rejects a negative
  pixel and returns zero. Fragment coordinates are never negative, so this does not
  change any rendered texel.
- **Non-integral data length.** The old float comparison and the integer layout
  differ only when the data length is not a whole number. Setup values from the
  producer are whole numbers, so this does not apply to shipped output.

### Not done in this step

- Unit tests for `clamp_line_taps`, `clamp_output_index`, `clamp_horizontal_count`,
  `clamp_storage`, `clamp_state_from_timing` and `clamp_state_from_records` are not
  written. The cleanup plan puts them in step 6, with `clamp-state-functions.frag.in`.
  The new functions run through the GPU tests listed below, but their edge cases are
  not checked directly yet.
- Renderer split and shared pass procedures (`display-clamp.inc`,
  `clamp_render_working`, `clamp_render_pixel`, `display_clamp_setup_render`) are
  work order 5.

### Validation

Run with `SCANLINE_VULKAN_TESTS=1` through `scripts/run_unittests.py -p`, one file
per call.

| Check | Result |
| --- | --- |
| `check_stages` on `display-clamp-rgb`, `display-clamp-rgb-vga`, `display-clamp-ybr`, `send-display-clamp-setup`, `send-display-rgb-vga-clamp-setup` | All ok |
| `scripts/lint_shaders.py --strict-structure` | Passed, 227 files |
| `scripts/lint_py.py` | Passed, 91 files |
| `test_clamp_bypass_stage.py` (GPU) | 4 passed |
| `test_clamp_pure_functions.py` (GPU) | 12 passed |
| `test_consumer_deskew_clamp.py` (GPU) | 14 passed |
| `test_timing_texture_setup.py` (GPU) | 16 passed |
| `test_shader_compilation_presets.py` | 11 passed |

Not run: RetroArch, the full suite, and the step 7 compilation suite.

### Review follow-up

- **Setup-record validation.** `clamp_state_from_records` now requires whole numbers
  where the clamp converts to integers: mode, base width, data length, packed width,
  clock factor, horizontal phase (`x >= 1`, `0 <= y < x`), and the raster exception
  (`x >= -1`, and `y == 0` when `x <= 0`). The check is `clamp_whole_at_least`.
  Widths and porch values stay finite and positive, since the working width is
  fractional. Tracks is still only finite; it is compared with 0.5.
- **Direct tests for the new helpers.** `test_clamp_pure_functions.py` now has
  `VulkanClampStateFunctionTests`, backed by `clamp-state-functions.frag`, a 32-word
  record harness. It covers `clamp_sample_range` (both domains, zero width),
  `clamp_line_taps` (porch, empty and too-wide sync, mode 0, data cut, count above
  the window), `clamp_output_index` (bounds), `clamp_horizontal_count` (rounding and
  limits), `clamp_state_from_records` (valid payload and each rejection), and
  `clamp_storage` (fit, and integer rounding). The walk and taps are evaluated in Python.
- **Not covered yet:** `clamp_state_from_timing` has no direct cases, and the round
  trip through `display_clamp_setup_record` is not tested. Both belong to step 6.

Checks: `test_clamp_pure_functions.py` 18 passed; `test_timing_texture_setup.py` 16;
`test_consumer_deskew_clamp.py` 14; `test_clamp_bypass_stage.py` 4;
`test_shader_compilation_presets.py` 11; stage check on the five passes; lint on
227 shader files and 91 Python files.

## Work orders 5 and 6: renderers, procedures, tests and comments

Batched: all edits were made first, then the focused tests were run once, as the
run instructions asked. Steps 5 and 6 were committed together as `0b291951`, because
their harness changes are in the same files. The notes below were written before that.

### Work order 5: renderers by domain; pass and send procedures

#### Changes

- `clamp-math.inc`: `clamp_sample_range`, which took a domain flag, is replaced by
  `clamp_pixel_line_range` and `clamp_working_line_range`. `clamp_previous_line` gives the
  line above, using line 1 for line 0.
- `clamp-render.inc`: `clamp_reference`, `clamp_sample_components`, `clamp_sample` and
  `clamp_ybr_sample` are removed. Added:
  - `clamp_line_pair_reference`: the taps and windows of both lines, reads the source only
    when both lines are accepted, returns the mean.
  - `clamp_render_working` and `clamp_render_pixel`: take the validated output index and
    the mask. Each finds its own line and ranges, then calls `clamp_line_pair_reference`
    and subtracts. Neither takes a domain flag or a bypass argument.
- `display-clamp.inc` (new): `display_clamp_working` and `display_clamp_pixel`. Each reads
  the setup (diagnostic colour on failure), resolves the output index (zero outside the
  stored data), then calls its renderer.
- `display-clamp-setup.inc`: `display_clamp_setup_render`, the body both setup sends
  share. Its native-pixel flag stays, as the target design says.
- `display-clamp-rgb.slang`, `display-clamp-rgb-vga.slang`, `display-clamp-ybr.slang`:
  include `display-clamp.inc`; `main` is the bypass, the horizontal count and one call.
  The two RGB passes use `mvp-ubo.inc` and the MVP push block as the YBR pass does.
- `send-display-clamp-setup.slang`, `send-display-rgb-vga-clamp-setup.slang`: `main` is one
  call to `display_clamp_setup_render`.
- Harnesses now call the new functions: `reference-clamp-texture.frag`,
  `pixel-clamp-texture.frag`, `send-clamp-safety.frag`, `reference-profile-clamp.comp`,
  `reference-profile-clamp-reference.comp`, and `clamp-pass-wrapper.frag.in`, which
  includes `display-clamp.inc`.

#### Decisions

1. **One shared line-pair subprocedure.** The target design has each renderer call
   `clamp_line_taps` and `clamp_read_samples` itself. Both renderers do the same reference
   work, so it is `clamp_line_pair_reference`. Each renderer keeps only its position and
   range lookup, and the renderers stay separate functions (plan decision 4).
2. **Two range functions instead of a flag.** Work order 4 noted that the domain flag of
   `clamp_sample_range` would go in this step. The two ranges are now pure functions, and
   the reference harnesses call them directly.
3. **Two pass procedures, not one with a flag.** `display_clamp_working` and
   `display_clamp_pixel` repeat three lines of setup and index handling. The plan keeps
   the domains separate, so the repetition stays.
4. **The forced-invalid mask is removed from the reference harness.** Mask 3 used to
   return the diagnostic colour directly, which simulated an invalid setup. Rejection is
   now tested with real states in `test_clamp_render_cases.py`. The deskew comparison
   against the Pseudo64 candidate uses masks 0 to 2. The candidate returns magenta for
   mask 3 and is not edited, as with mask 4 in work order 3.
5. **RGB passes follow the YBR UBO pattern.** `OPTION_UBO_NONCOMPATIBLE` is commented out
   in `config/options.skel.cfg`, so the default push layout does not change. With the
   option set, the RGB passes now read MVP from the push block, as the YBR pass does.

#### Deviations

- **The send-safety harness lost its reference gate.** It called `clamp_reference` to
  reject a line before the per-line loop. The loop already returns the same diagnostic for
  a rejected line, so the gate is gone; no expected value changed.
- **The render harnesses mirror the pass procedures.** `display_clamp_*` read a setup
  texture, and the hand-built harnesses have none. They call `clamp_storage` or
  `clamp_output_index` and then the renderer, in the same order as the procedures.

### Work order 6: tests, doc comments and redundant tests

#### Changes

- **New unit coverage** (`clamp-state-functions.frag`, `clamp-render-cases.frag`):
  - `clamp_pixel_line_range` and `clamp_working_line_range` (op 10, op 16).
  - `clamp_state_from_timing` (op 17): derived sync for mode 0 and for another mode,
    and one rejection for each validated input group.
  - The setup round trip through `display_clamp_setup_record` (op 18), for the valid
    payload and one with exception (2, 5).
  - `clamp_sample_window` with a data-length cut that leaves a window and one that leaves
    it empty (`test_clamp_pure_functions.py`).
  - Rejection coverage on hand-built states (`test_clamp_render_cases.py`, new): the
    current line alone, the previous line alone and both rejected give the diagnostic
    colour in all four channels; both accepted gives the corrected value, in both domains
    and for both masks; line 0 uses line 1 as its previous line; texels outside the data
    are zero; a zero working width is diagnostic.
- **Shared test helper:** `tests/harness/reference_math.py` (new) holds the binary32
  rounding, the hash, the walk and the tap formulas. The clamp tests use it, and no shader
  output is used as an expected value.
- **Moved:** the limiter and amplifier pure tests moved from `test_clamp_pure_functions.py`
  to `test_limiter_amp_pure_functions.py`, with the wrapper
  `limiter-amp-pure-functions.frag.in` and `compile_limiter_amp_pure_functions`. Their
  values are unchanged. The clamp harness `clamp-pure-functions.frag.in` now holds clamp
  code only.
- **Trimmed, exact matches only** (the plan's rule: a case goes only when its input and
  expected value remain elsewhere):
  - `test_yc_limiter_amp.py`: five hard-knee rows and four soft-knee rows removed, because
    the pure tests hold the same inputs and expected values. The unity amplifier row was
    removed, because the pure amplifier test's first record is the same. The bypass loop
    still runs for every remaining amplifier row. The amplifier row with all components
    stays, because its expected value differs from the pure test.
  - `test_shader_harness_stages.py`: three tests that asserted spliced source text were
    removed. The two rejection tests remain.
- **Structure:** the `__main__` guard in `test_clamp_pure_functions.py` sat between two
  test classes. It is now at the end of the file.
- **Doc comments:** the new and touched includes (`display-clamp.inc`, `clamp-render.inc`,
  `clamp-math.inc`, `display-clamp-setup.inc`), the push blocks, stage interfaces, samplers
  and `main` of the three image passes and both setup sends, the globals of the new and
  changed harnesses, and the new Python globals and helpers.

#### Decisions

1. **Rejection coverage uses real states.** The earlier harness forced a diagnostic with
   mask 3. That case is removed, so each rejection in the test now comes from a rule.
2. **Expected values are independent.** They come from the documented formulas in
   `reference_math.py`, the stated geometry, or literals. None is read back from the shader.

#### Deviations

- **A zero working width rejects both domains.** The first version of the zero-width test
  assumed the pixel domain would still correct the sample. The GPU run disagreed. The
  sample window scales clocks by the working width, which is zero, so the pixel window is
  rejected too. The shader was not changed (the old renderer did the same), and the test
  now asserts both domains are diagnostic.

### Validation

Environment as above. Focused tests with `SCANLINE_VULKAN_TESTS=1` through
`scripts/run_unittests.py -j 1 -p`, one file per call, run once after the last edit:

| Check | Result |
| --- | --- |
| `scripts/lint_shaders.py --strict-structure` | Passed, 228 files |
| `scripts/lint_py.py` | Passed, 94 files |
| Stage compile of the five clamp shaders, each stage, under default, `OPTION_DEBUG`, `OPTION_UBO_NONCOMPATIBLE` and both (glslangValidator, scratch script outside the repository) | 40 of 40 passed |
| `test_clamp_pure_functions.py` (GPU) | 19 passed |
| `test_limiter_amp_pure_functions.py` (GPU, new file) | 3 passed |
| `test_clamp_render_cases.py` (GPU, new file) | 7 passed |
| `test_clamp_bypass_stage.py` (GPU) | 4 passed |
| `test_yc_limiter_amp.py` (GPU) | 5 passed |
| `test_consumer_deskew_clamp.py` (GPU) | 14 passed |
| `test_timing_texture_setup.py` (GPU) | 16 passed |
| `test_shader_compilation_presets.py` | 11 passed |
| `test_shader_harness_stages.py` | 2 passed |
| Search for `clamp_sample_range`, `clamp_sample_components`, `clamp_sample(`, `clamp_ybr_sample`, `clamp_reference`, `sync_measurement`, `include/clamp.inc` in `shaders/`, `tests/` (excluding experiments), `scripts/`, `presetdata/`, `tools/` | No matches |

Not run: the RetroArch and D3D12 compilation suite (step 7); the full test suite;
`test_generators.py` and `test_contract_fetch_api.py`, which cover generated timing and the
contract, not the clamp shaders changed here; the stage check used glslangValidator only,
without spirv-val. Visual comparison in RetroArch or librashader is not planned.

## Work order 6a: the setup send is the boundary for the setup texture

Added after work order 6, on the decision that send textures are trusted. Until now every
image pass texel validated all seven setup records again.

### Changes

- `clamp-timing.inc`: `clamp_state_from_timing` gains the checks only the consumer had:
  whole numbers for the Timing width, data length, packed width and clock factor, a
  working width below 2^31, and finite raster pattern, guard clocks and mode 0 frame
  height. `clamp_state_from_records` is now a pure unpacker that returns the state.
- `shaders/AGENTS.md`, `cfetch-display-clamp-setup.inc` and `display-clamp-setup.inc`
  state the convention.
- Tests: the record rejection test and its harness operation are removed. Eight cases are
  added to the `clamp_state_from_timing` rejection test. The round-trip test covers
  unpacking.

### Decisions

1. **What stays in the image passes.** The setup size and version check carries the send's
   verdict. The texture fit, output index and per-line window checks depend on the pass or
   the texel.
2. **The setup sends still check Timing.** The change covers trusting the texture a send
   writes, in the code this plan touches. The Timing send was not examined, and these
   checks run for seven texels a frame.
3. **Same version and payload.** A rejected setup already wrote zeros, so version 2 did not
   need to change.

### Consequence

A 7 x 1 texture with version 2 is now accepted whatever its other values are. Only the
setup send writes that texture.

### Validation

Lint on 228 shader files and 94 Python files; 40 of 40 stage compiles as in work orders 5
and 6. GPU: `test_clamp_pure_functions.py` 18, `test_clamp_render_cases.py` 7,
`test_clamp_bypass_stage.py` 4, `test_consumer_deskew_clamp.py` 14,
`test_timing_texture_setup.py` 16 passed. CPU: `test_shader_compilation_presets.py` 11,
`test_shader_harness_stages.py` 2 passed. Not run: the full suite, the step 7 compilation
suite, `test_contract_fetch_api.py` (the accessors did not change), and GPU timing, so the
speed gain is not measured.
