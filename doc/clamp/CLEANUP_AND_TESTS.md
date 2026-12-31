# Clamp cleanup and tests

Removal, documentation and test work for the [alignment
plan](../CLAMP_SIMPLIFICATION_PLAN.md). Function names refer to the [target
design](TARGET_DESIGN.md). Removal and tests for the raster exception global are
listed in [raster exceptions](RASTER_EXCEPTIONS.md).

## Removal

| Item | Replaced by |
| --- | --- |
| `agc.slang` and its entry in `tests/presetdata/shaders.json` | Nothing |
| `include/clamp.inc`, including the includes in the RGB passes | Nothing |
| `sync_measurement` | Nothing |
| `original_size`, `source_width`; `OriginalSize` push constants | Nothing |
| `ClampState.valid`, `ClampState.texture_fits`, `clamp_state_set_texture_fit` | Boundary results and `clamp_storage` |
| `clamp_sample`, `clamp_ybr_sample`, `clamp_sample_components`, `clamp_reference` | The two renderers |

Before removing `clamp.inc`, search again for `clamp_state(`. The profile
accessors it calls stay: the timing send and FrameH code use them. Historical
documents under `doc/cfetch/` and `doc/p64/` are not changed.

`fetch_input_sample` stays for its other users.

## Test harness files to update

Each change lands in the same step as the production change that requires it;
see the order of work in the plan.

| File | Change |
| --- | --- |
| `integration/reference-clamp-texture.frag` | Call `clamp_render_working`; drop the bypass and invalid-state operations |
| `integration/pixel-clamp-texture.frag` | Call both renderers |
| `integration/send-clamp-safety.frag` | Call `clamp_line_taps` in place of the copied per-line steps; drop the bypass operation |
| `integration/reference-profile-clamp-reference.comp`, `reference-profile-clamp.comp` | New argument lists; write NaN when a window is rejected |
| `integration/clamp-pure-functions.frag.in` | Include `clamp-math.inc`; new argument lists |
| `integration/display-clamp-state-reader.frag` | `mode` comes from the state; no validity fields |
| `integration/display-clamp-setup-wrapper.frag.in` | Check it still satisfies the send body |
| `integration/clamp-render-cases.frag` (new) | Hand-built states through the storage, index and renderer steps, for the rejection tests |
| `integration/limiter-amp-pure-functions.frag.in` (new) | The limiter and amplifier helpers, moved out of the clamp pure harness |
| `integration/clamp-state-functions.frag` | Line ranges (replacing the domain-flag range), `clamp_state_from_timing` and the setup round trip |

As built, the trimmed and moved tests and the new cases are listed in the
[implementation log](IMPLEMENTATION_LOG.md#work-order-6-tests-doc-comments-and-redundant-tests).

Paths are under `tests/shadercases/`.

The first and fourth rows are also compared against Pseudo64 experiment shaders.
The experiments keep their own clamp code and are not edited. Restrict those
comparisons to records without sync measurement, bypass or forced-invalid state.

`send-clamp-safety.frag` calling production code makes the check less
independent. Its expected clock limits and channel averages are still computed
in Python, from timing profiles and the source pattern, and stay that way.

## Bypass coverage

Debug bypass is meant to be a true bypass, so this is a bug fix. The bypass moves from the renderer into each shader's `main`, so the renderer
bypass cases above are replaced by a stage test of the three production shaders:

- with a valid setup, bypass returns each source texel exactly;
- with an invalid setup, bypass still returns it;
- a texel outside the stored data is returned, not zeroed;
- with a source both wider and narrower than the output, each output texel is
  source texel `floor((x + 0.5) * source_width / output_width)`, and likewise
  vertically.

Write this in the same step that removes the old cases.

The exact-passthrough promise also depends on equal sizes in the pipelines.
`test_shader_compilation_presets.py` asserts that no clamp stage has scale
options; that check needs no shader compilation.

## Rejection coverage

Using hand-built states, check the diagnostic colour on all four channels when
the current line alone, the previous line alone and both are rejected, and a
corrected value when both are accepted. A vertical sync line with an empty sync
window beside a valid porch line gives each case. Include line 0, whose previous
line is line 1, and confirm that a texel outside the data is still zero.

## Redundant tests

| Overlap | Change |
| --- | --- |
| `limit_yc` hard and soft cases in both `test_clamp_pure_functions.py` and `test_yc_limiter_amp.py` | Keep the values in the pure tests; reduce the stage tests to cases that prove each parameter reaches its channel |
| Amplifier arithmetic in both files | Same |
| Limiter and amplifier helpers inside the "clamp" pure harness | Move them to their own test file and wrapper, so clamp tests hold clamp code only |
| `test_shader_harness_stages.py` assertions on spliced source text | Keep the two rejection tests; drop text assertions, which the GPU tests already exercise |

These change tests of the limiter and amplifier, not their shaders. Remove a case
only when the same input and expected value remain elsewhere.

## New unit tests

State functions take more arguments than a 16-word record holds, so they need a
second wrapper, `clamp-state-functions.frag.in`.

| Function | Cases |
| --- | --- |
| `clamp_sample_window` | Existing cases, plus data-length cut and empty window |
| `clamp_line_taps` | Porch line, vertical sync line, mode 0, rejected window |
| `clamp_output_index` | First and last sample, past the packed width, past the data length |
| `clamp_horizontal_count` | Below 1, rounding at .5, above 32 |
| `clamp_state_from_timing` | One valid case per domain; one rejection per validated input group |
| `clamp_storage` | Fits, source too small, output too small, integer conversion |
| `clamp_state_from_records` | Round trip through `display_clamp_setup_record`; rejections belong to `clamp_state_from_timing` |
| `clamp_active_left`, `clamp_in_vertical_sync`, `clamp_horizontal_window` | Existing cases with new arguments |

Expected values are literals or are computed independently in Python, never read
back from the function under test.

## Doc comments

Comment every global in the files the work touches, with `// Parameters:` and
`// Returns:` blocks on functions:

- `clamp-math.inc`, `clamp-timing.inc`, `clamp-render.inc`,
  `display-clamp.inc`, `display-clamp-setup.inc`;
- push blocks, stage interfaces, samplers and `main` in both setup sends and the
  three image passes;
- new test wrappers and Python globals.

A function that takes validated input says so in its comment.

## Other documentation

| File | Change |
| --- | --- |
| `shaders/AGENTS.md` | Done: rules R1 to R8 |
| `doc/cfetch/CONTRACT_FETCH_API.md` | Setup version 2; the Timing changes in [raster exceptions](RASTER_EXCEPTIONS.md) |
| `TODO.md` | Remove the clamp entry when the work is done |
