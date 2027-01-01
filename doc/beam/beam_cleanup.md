# Beam cleanup plan: architecture alignment

## Implementation status

In progress. This document is the scope and inventory of work. Decisions are
recorded [below](#decisions). Notes, decisions and deviations from the work are in
[beam_cleanup_log.md](beam_cleanup_log.md).

| Step | Work order | Status |
| --- | --- | --- |
| 0 | Characterization renders of the current setup send and beam pass | Done ([log](beam_cleanup_log.md#step-0-characterization-renders)) |
| 1 | Remove dead code; merge both beam shaders into `crt-beam.slang` (D1) | Done ([log](beam_cleanup_log.md#step-1-dead-code-and-the-merged-shader)) |
| 2 | Leave validation to the setup send; new payload version (D2) | Done ([log](beam_cleanup_log.md#step-2-validation-moves-to-the-setup-send-payload-v4)) |
| 3 | Split files; move dependency resolution out of `beam_render` | Done with step 4 ([log](beam_cleanup_log.md#step-3-and-4-file-split-resolution-procedures)) |
| 4 | Split rendering into procedures, subprocedures and pure functions | Done with step 3; output deviates at edge pixels (accepted, [log](beam_cleanup_log.md#step-3-and-4-file-split-resolution-procedures)) |
| 5 | Unit tests and doc comments | Done ([log](beam_cleanup_log.md#step-5-unit-tests-and-doc-comments)) |
| 6 | Behavior changes, each in its own commit: diagnostic alpha (F3), `BEAM_BYPASS` (D4) | Done: 6a ([log](beam_cleanup_log.md#step-6a-diagnostic-alpha-at-level-zero-f3)), 6b ([log](beam_cleanup_log.md#step-6b-beam_bypass-debug-passthrough-d4)) |
| 7 | Compilation testing and final validation | Done ([log](beam_cleanup_log.md#step-7-compilation-testing-and-final-validation)) |

Steps 1 to 5 must not change rendered output. Step 6 is the only place where it
may.

## Goal

Make each beam function belong to one layer of the hierarchy in
[`shaders/AGENTS.md`](../../shaders/AGENTS.md) (contract, state, dependency
resolution, procedure, subprocedure, pure function), validate once at the setup
send, and test the pure functions.

The two beam shaders become one, `shaders/crt-beam.slang`, matching `crt-linear`
and `crt-curve`.

## Scope

| File | Role today |
| --- | --- |
| `shaders/beam.slang` | Validates the setup payload, builds geometry, calls the renderer |
| `shaders/beam-vga.slang` | Same as `beam.slang`, written with macros |
| `shaders/include/beam-render.inc` | Geometry state, geometry math, frame mapping, bloom, resampling |
| `shaders/include/display-beam-frame.inc` | Frame derivation for the setup send |
| `shaders/include/cfetch-display-beam-setup.inc` | Payload accessors and output height fit |
| `shaders/send-display-beam-setup.slang` | Setup send |
| `shaders/send-display-beam-vga-setup.slang` | Setup send with a requested sample rate |
| `shaders/include/geometry.inc` | Distortion and correction math |
| `shaders/include/texture.inc` | Only the parts beam uses: `bicubic_weights` and the two `lod0` samplers |

Out of scope: `crt-curve.slang` (it has its own `barrel_theta` and geometry),
`framev`, `mask`, pipeline order, parameter names and defaults, and the Timing
payload.

## Findings

These came out of reading the code for this plan. None has been confirmed with a
render.

| # | Finding | Handled in |
| --- | --- | --- |
| F1 | Both beam shaders re-validate every payload value after the version check. Consumers check size and version only. | Step 2 |
| F2 | The send already checks its inputs from parameters and the core. Values read from `Timing` are trusted and need no checks. | Step 2 |
| F3 | The diagnostic paths read alpha with implicit-derivative `texture()` from the mipmapped source. The normal path reads level zero. Fix with `textureLod(Source, vTexCoord, 0.0)`. | Step 6 |
| F4 | `input_uv` is clamped to the source texture. | No change (D3) |
| F5 | `beam.slang` and `beam-vga.slang` make the same calls with the same parameters. The only real difference in the VGA route is its send. | Step 1 |
| F6 | `beam_render` takes 18 arguments, several of them unnamed `vec4` components unpacked in `main`. | Steps 3, 4 |
| F7 | The mapping from geometry UV to source UV is written twice. | Step 4 |
| F8 | The two geometry pipeline functions duplicate the positioning code. | Step 4 |
| F9 | The bloom comment mentions the terminal mip level, but the loop reads every level. Keep the behavior, fix the comment. | Step 4 |
| F10 | `display-beam-frame.inc` includes `beam-render.inc` only for `active_center_offset`, so the sends pull in render code. | Step 3 |

Dead or redundant code (step 1):

- `pincushion`, `pincushion_nl` and `barrel` in `geometry.inc` have no callers.
- `bicubic` and `bicubic4` in `texture.inc` appear unused. Confirm before removing.
- `ASPECT` in the beam push block is never read. The parameter include stays.
- `beam-render.inc` includes `dsp.inc` and appears to use nothing from it.
- The `EPS` early exit in `pincushion_theta` and `pincushion_nl_theta` is
  unreachable: the caller only passes angles of at least 1°.
- `theta_h` and `theta_v` are always equal, so one angle is enough.
- The correction guard (`0.0001`) in `apply_geometry_pipeline` repeats the one
  inside `geometric_correction` (`0.001`). Parameter steps are 1%, so removing
  the outer guard changes nothing.
- `active_uv = uv` alias in `beam_render`.
- `beam-vga.slang` and its macro bindings.

## Target design

### File layout

| File | Layer | Contents |
| --- | --- | --- |
| `crt-beam.slang` (replaces both) | Entry points | Push block, parameters, stages |
| `include/beam-math.inc` (new) | Pure functions | `BeamGeometry`, `BeamSurface` and the beam-specific geometry, mapping, kernel, footprint and bloom functions |
| `include/geometry.inc` | Pure functions | General CRT correction primitives on plain coordinates and strengths; no beam types |
| `include/display-beam.inc` (new) | Dependency resolution | Builds the state and runs the resolve-and-render entry procedure |
| `include/beam-render.inc` | Procedures and subprocedures | Only functions that sample `Source`, and their coordinator |
| `include/display-beam-frame.inc` | Send side | Frame derivation and record packing |
| `include/cfetch-display-beam-setup.inc` | Contract | `BeamFrame`, validity check and one unpack function |

`magnetic_correction`, `trapezoid`, `corner_correction`, `s_correction` and
`geometric_correction` stay in `geometry.inc`. They describe CRT correction
circuits and depend on nothing beam-specific, so `beam-math.inc` includes and
calls them. The deflection functions move to `beam-math.inc` because they are
the beam pass's own model, with its angle threshold and blend limits.

### State

```glsl
// Controls, converted from percent and degrees once.
struct BeamGeometry {
    vec2 size;          // electronic size, underscan applied
    vec2 offset;        // electronic position, 0 is centered
    float theta;        // deflection half-angle term in radians
    float magnetic;     // magnetic correction strength
    bool bypass;        // debug geometry bypass
    float trapezoid;
    float corner;
    vec2 s_correction;
};

// Unpacked setup payload; see "Setup payload, version 4".
struct BeamFrame {
    float mask_aspect;
    float output_width;
    float presentation_height;
    vec2 reference_scale;
    float field_height;
    vec2 active_center;
};

// Resolved against the actual source image.
struct BeamSurface {
    vec2 stored_size;   // stored frame in samples and rows
    vec2 uv_scale;      // stored frame over source texture
    vec2 data_center;
};
```

`BeamGeometry` and `BeamSurface` are declared in `beam-math.inc`, and
`BeamFrame` in the contract include. `beam-math.inc` does not include the
contract: its functions take the `BeamFrame` values they need as arguments.

The renderer signature becomes
`beam_render(Source, source_size, frame, surface, geometry, kernel, bloom, filter_type, uv, output_step)`.

### Setup payload, version 4

A 3 × 1 RGBA32F texture. "Frame" below means the frame the beam presents.

| Texel | Channel | Field | Meaning | From |
| --- | --- | --- | --- | --- |
| 0 | r | version | `4.0`; `0.0` when the send rejects its inputs | constant |
| 0 | g | `mask_aspect` | Selected display aspect, width over height | `ASPECT` |
| 0 | b | `output_width` | Stored frame width in samples; may be fractional | `output_width` |
| 0 | a | `presentation_height` | Lines in the presented frame before the integer fit: the field height when progressive, the full frame height when interlaced | `output_height` |
| 1 | r | `reference_scale.x` | Horizontal fill magnification of the 4:3 raster, at least 1 | see below |
| 1 | g | `reference_scale.y` | Vertical fill magnification, at least 1 | see below |
| 1 | b | `field_height` | Lines in one source field: half the full height when interlaced, so it may be fractional. Used only by bloom | `original_height` |
| 1 | a | reserved | `0.0` | |
| 2 | r | `active_center.x` | Active image center minus frame center, in frame widths, positive right | `active_center.x` |
| 2 | g | `active_center.y` | The same in frame heights, positive down | `active_center.y` |
| 2 | ba | reserved | `0.0` | |

"From" names the `DisplayBeamFrame` field. That structure does not change; a
new pure `display_beam_setup_record(frame, record)` packs it for both sends.

`reference_scale` is
`beam_reference_fill_scale(pixel_aspect * original_width / max(presentation_height, 1.0))`.
`presentation_height` is the same value `beam_render` computes today as the
full-frame height.

Version 3 published the interlace flag, full height, line width and pixel
aspect. Version 4 drops them; nothing else reads them.

The change includes `cfetch-display-beam-setup.inc` (the `frame`, `output`,
`active_center` and `pixel_aspect` accessors become one
`cfetch_display_beam_setup(setup)` returning `BeamFrame`) and the contract
documents:

- `doc/cfetch/CONTRACT_FETCH_API.md`: the `DisplayBeamSetup` table row and
  paragraph, with the table above.
- `doc/cfetch/CONTRACT_FETCH_INTEGRATION_MATRIX.md`: the accessor list.
- `doc/cfetch/CONTRACT_FETCH_DEPENDENCY_MAP.md`: the beam shader names.

The other documents under `doc/` and `evidence/` that mention these names are
historical records and stay as they are.

### Entry flow

1. `BEAM_BYPASS` (debug): texel passthrough, nothing else read or checked.
2. Setup size and version check. On failure, the diagnostic color.
3. Resolve: unpack `BeamFrame`, fit the output height, build `BeamSurface`,
   `BeamGeometry` and the kernel.
4. Render.

These values are resolved before the render procedure and no longer computed
inside it: stored frame size, UV scale and center, Mitchell-Netravali `B`/`C`,
and the bloom coefficient. Full-frame height, display aspect and reference scale
move to the send.

Conversions from push constants stay in the fragment stage. Moving them to the
vertex stage would save a few operations and cost several flat varyings.

### Fast exits and bypasses

| Bypass | Kind | Work |
| --- | --- | --- |
| `BEAM_BYPASS` (debug, new) | Full | First in `main`; see below |
| `GEOMETRY_BYPASS` (debug) | Partial | Resolved in step 3; skips distortion and positioning, as today |
| `OPTION_FLAT` | Partial, compile time | Positioning only, as today |
| Bloom off (`BEAM_BLOOM` is 0, or no `ENABLE_MIPMAPPING`) | Partial | Skip the mip loop; output is unchanged |
| Deflection 4° or less, magnetic 0, corrections 0 | Partial | Keep the existing skips, inside the pure functions |
| One vertical tap | Partial | Already covered by the loop count |

### `BEAM_BYPASS`

```glsl
ivec2 texel = clamp(ivec2(floor(vTexCoord * config.SourceSize.xy)),
    ivec2(0), textureSize(Source, 0) - ivec2(1));
FragColor = texelFetch(Source, texel, 0);
```

All four channels pass through from level zero, with no filtering. It ignores
the setup texture, geometry, `OPTION_FLAT`, `BEAM_FILTER_TYPE` and bloom. The
pass writes at viewport size, so the picture is the whole source texture,
including any unused area, scaled by nearest texel. The parameter and its push
member follow the clamp passes: `OPTION_DEBUG` only.

### Function inventory

Every function in the scoped files, and where it goes. "Math" is
`beam-math.inc`, "render" is `beam-render.inc`, "frame" is
`display-beam-frame.inc`.

| Today | Disposition |
| --- | --- |
| `active_center_offset` (render) | Move to frame |
| `pincushion_theta`, `pincushion_nl_theta` (render) | Math, as `beam_pincushion`, `beam_pincushion_nl`, one angle |
| `apply_geometry_pipeline` (render) | Math: `beam_deflect`, `beam_position`, then `geometric_correction` |
| `apply_geometry_pipeline_nodistort` (render) | Removed; the flat path calls `beam_position` |
| `beam_full_mip_count` (render) | Math, unchanged |
| `beam_reference_fill_scale` (render) | Move to frame; the send is its only caller after version 4 |
| `beam_row_footprint` (render) | Math; takes `reference_scale.y` and `BeamGeometry`, whose `size` already has underscan |
| `beam_vertical_taps` (render) | Math, unchanged |
| `beam_sample` (render) | Stays in render, unchanged |
| `beam_render` (render) | Stays in render as the coordinator, new signature |
| `cfetch_display_beam_setup_valid` | Unchanged, version 4 |
| `cfetch_display_beam_setup_frame`, `_output`, `_active_center`, `_pixel_aspect` | Replaced by `cfetch_display_beam_setup` |
| `cfetch_display_beam_setup_output_height` | Math, as `beam_fitted_output_height` |
| `display_beam_clock_pixel_aspect`, `display_beam_fallback_pixel_aspect`, `display_beam_frame_from_timing`, `display_beam_frame_from_timing_texture` | Unchanged |
| `magnetic_correction`, `trapezoid`, `corner_correction`, `s_correction`, `geometric_correction` (`geometry.inc`) | Stay in `geometry.inc`, unchanged; see "File layout" |
| `pincushion`, `pincushion_nl`, `barrel` (`geometry.inc`) | Removed |
| `bicubic_weights`, `sample_bicubic_lod0`, `sample_bicubic_fast_lod0` (`texture.inc`) | Unchanged |
| `bicubic`, `bicubic4` (`texture.inc`) | Removed after confirming no caller |
| Other `texture.inc` samplers | Out of scope; `crt-curve` uses them |

New functions split out of the current `main` and `beam_render` bodies:

| Function | Layer | Replaces |
| --- | --- | --- |
| `beam_geometry(...)` | Pure | Percent conversions in both pipeline functions |
| `beam_screen_to_frame(uv, reference_scale, mask_aspect, geometry)` and the flat variant | Pure | Fill zoom plus geometry pipeline |
| `beam_frame_to_source(uv, center, surface)` | Pure | Both copies of the remap |
| `beam_kernel(focus)` | Pure | Inline `B`/`C` math |
| `beam_bloom_term(mean, bloom, level, count)` | Pure | Body of the mip loop |
| `beam_bloom_uv(uv, integrated)` | Pure | Inline center scaling |
| `beam_tap_offset(tap, taps, footprint, texel)` | Pure | Inline tap offset |
| `beam_integrate_bloom(Source, ...)` | Subprocedure | Mip loop |
| `beam_integrate_footprint(Source, ...)` | Subprocedure | Vertical tap loop |

`magnetic_correction` and `s_correction` update `x` before computing `y` from it.
Preserve that order and say so in their comments.

## Validation (step 2)

Three kinds of check, kept separate:

| Kind | Where | On failure |
| --- | --- | --- |
| Validation of preset parameters and core values | Setup send only | The send writes zero |
| Contract check: size and version | Beam shader | Diagnostic color |
| Resolution guards: clamps that keep arithmetic defined | Beam shader | None; they never reject or show a diagnostic |

Values from `Timing`, from constants and from the setup payload are trusted.

| Input to the send | Source | Check |
| --- | --- | --- |
| `OriginalSize` | Core | Positive and finite (exists) |
| `OriginalAspectRotated` | Core | Through the resulting pixel aspect, positive and finite (exists) |
| `TimingSize` | Core | Minimum width and exact height (exists) |
| `VGA_OUTPUT_FS` | Parameter | Non-negative and finite, and a usable output width (exists) |
| `ASPECT` | Parameter | Every value selects a defined aspect; no check needed |

No new checks are needed in the send.

The beam shader's value checks and output-height check are deleted. The fitted
height and the resolved structures are not re-validated.

The beam shader's `SourceSize` is the size of the texture bound as its `Source`:
the packed frame image written by the preceding pass. It is not `OriginalSize`,
the core's frame size, which the send receives and validates. The send runs
before that texture exists and cannot see its size, so the beam shader covers it
with guards, all of which exist today:

- `max(source_size, 1)` and `min(stored_size, source_size)` for the surface.
- `max(presentation_height, 1)` and a fit scale of at least 1 in
  `beam_fitted_output_height`.
- `max(magnification, EPS)` in `beam_row_footprint`.
- The focus clamp and the source coordinate clamp.

## Doc comments (step 5)

Every global gets a comment; every function also gets `Parameters:` and
`Returns:` blocks.

Files are the targets after the moves above.

| Target file | Needs comments |
| --- | --- |
| `crt-beam.slang` | Push block, UBO, stage inputs and outputs, samplers, debug parameters, both `main` functions |
| Both setup sends | Push block, stage inputs and outputs, sampler, both `main` functions |
| `beam-math.inc` | Include guard, `BeamGeometry`, `BeamSurface`, every function, including the moved `beam_full_mip_count`, `beam_vertical_taps` and `beam_row_footprint` |
| `display-beam.inc` | Include guard and every function |
| `beam-render.inc` | Include guard, `beam_sample`, `beam_integrate_bloom`, `beam_integrate_footprint`, `beam_render` |
| `display-beam-frame.inc` | Include guard, the moved `active_center_offset` and `beam_reference_fill_scale`, `display_beam_setup_record` |
| `cfetch-display-beam-setup.inc` | Include guard, `BeamFrame`, `cfetch_display_beam_setup` |
| `geometry.inc` | Include guard, structured blocks for every remaining function, and the file header, which describes the removed functions |
| `texture.inc` | Structured blocks for `bicubic_weights` and the `lod0` samplers |

## Unit tests (step 5)

Expected values must be derived independently of the shader code.

Already covered: `beam_row_footprint`, `beam_vertical_taps`,
`beam_full_mip_count`, `beam_reference_fill_scale`,
`display_beam_clock_pixel_aspect`, `display_beam_fallback_pixel_aspect`,
`display_beam_frame_from_timing`.

Pure functions, in `tests/shader_tests/test_beam_pure_functions.py` with one
compute wrapper:

| Function | Cases |
| --- | --- |
| `active_center_offset` | Progressive, interlaced, clock factor above 1 |
| `beam_pincushion`, `beam_pincushion_nl` | Origin, axes, corners, blend limits 0.05 and 0.3 |
| `magnetic_correction` | Strength 0, below threshold, normal |
| `magnetic_correction` order | An off-axis point where `y` from the corrected `x` differs from `y` from the input `x`; expect the former |
| `s_correction` order | The same, with both strengths non-zero |
| `trapezoid`, `corner_correction` | Identity at 0, both signs |
| `geometric_correction` | All three active, expecting trapezoid, then S, then corner; thresholds |
| `beam_geometry`, `beam_position` | Neutral controls, underscan on and off, offsets |
| `beam_screen_to_frame`, `beam_frame_to_source` | Identity, 16:9 fill, bypass, center offset |
| `beam_kernel` | Focus 0, 50, 100 and out of range |
| `beam_bloom_term` | Zero bloom; every level of a chain, including the last |
| `beam_bloom_uv` | Center fixed point; expected displacement at an edge and a corner |
| `beam_tap_offset` | 1 to 4 taps, symmetry about 0 |
| `beam_fitted_output_height` | Shorter than, equal to and several times the presentation height |
| `bicubic_weights` | Sum, mirror symmetry, Catmull-Rom at 0 |
| `display_beam_setup_record` | Every texel and channel of the version 4 table, reserved channels zero |

Stage behavior, in `tests/shader_tests/test_beam_stage.py`, running the
production `crt-beam` fragment stage. The source has a marker in its coarser
mip levels.

| Case | Expected |
| --- | --- |
| Bypass on | Exact RGBA of the mapped texel, checked on the first and last rows and columns |
| Bypass on, invalid setup payload | Same output |
| Bypass on, each `BEAM_FILTER_TYPE` | Identical output |
| Bypass off, wrong version, width or height | Diagnostic color, with level-zero alpha (F3) |
| Bypass off, valid setup, each filter type | Level-zero color and alpha |
| Bloom on, known level-zero and marker values | Displacement matching a hand-computed integral over the mip chain |

Choose output sizes for which no output pixel center falls on a texel boundary.

## Tests and harnesses that change

| File | Why |
| --- | --- |
| `tests/shadercases/integration/beam-level-zero-reader.frag` | New `beam_render` signature |
| `tests/shadercases/unit/beam-row-footprint.comp` | New footprint signature |
| `tests/shadercases/integration/beam-mip-count.comp` | Includes `beam-math.inc` |
| `tests/shadercases/unit/display-beam-frame.comp` | Fill scale now comes from the frame include |
| `tests/shadercases/integration/reference-beam-width.comp` | Includes `beam-render.inc` |
| `tests/shadercases/integration/setup-fetch-reader.frag`, `tests/test_contract_fetch_api.py` | Version 4 layout and unpack function; the output-height cases move to the pure tests |
| `tests/shader_tests/timing_texture/test_timing_texture_setup.py`, `tests/shader_tests/test_display_beam_frame.py` | Version 4 layout; invalid core and parameter inputs |
| `tests/harness/presentation_filter.py` and `display-beam-setup-wrapper.frag.in` | Compile the send bodies by splitting the source text |
| `tests/experiments/harness/pseudo64_consumer_compilation.py` | Extracts `DisplayBeamFrame` and `active_center_offset` by source text; the latter moves |
| `tests/experiments/shadercases/integration/pseudo64-beam-transport.comp` and `.inc` | Use `display_beam_frame_from_timing` through that harness |
| `tests/shader_tests/consumer_precision/test_consumer_presentation.py`, `test_consumer_storage_raster.py` | Use the beam setup harness and the mip count |
| All nine `presetdata/pipelines/disp/crt-*.json` files | The `beam` stage uses `crt-beam`; the stage name stays `beam` |
| `tests/test_build.py`, `tests/test_shader_compilation_presets.py`, `tests/presetdata/shaders.json` | Shader names `beam` and `beam-vga` become `crt-beam`; the preset test also asserts on beam source text |

Keep this list current with a search at the end of steps 1, 3 and 4:

```bash
git grep -nE "beam-vga|beam\.slang|BeamGeometry|DisplayBeamFrame|active_center_offset|beam_[a-z_]+\(|cfetch_display_beam_setup|display-beam|beam-render" -- shaders presetdata tests scripts tools '*.py' README.md CONTRIBUTING.md
```

Every hit must be updated or be a name that did not change. `build.py` copies
shader sources, so it has no catalog of names to update; check `out/` after the
build for both `crt-beam.slang` and the absence of the old files.

## Step 0: characterization renders

The baseline covers production usage only. The 81 built presets that use a beam
shader have seven distinct sets of beam values:

| Presets | Deflection | Magnetic | H = V size | Underscan toggle | Trapezoid | S vertical | `ASPECT` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 54 | 90 | 30 | 56 | off | 8 | 2 | 4:3 |
| 13 | 110 | 40 | 56 | off | 0 | 0 | 4:3 |
| 7 | 110 | 40 | 53 | off | 0 | 0 | 4:3 |
| 2 | 90 | 20 | 50 | on | 0 | 0 | 4:3 |
| 2 | 110 | 30 | 45.5 | off | 7 | 14 | 16:9 |
| 2 | 110 | 30 | 45.5 | off | 7 | 7 | 16:9 |
| 1 | 110 | 40 | 54 | off | 0 | 0 | 4:3 |

All use centered position, underscan 10%, no corner or horizontal S-correction,
focus 50, bloom 0.7 and the fast filter.

For each set, render a progressive and an interlaced input, with
`ENABLE_MIPMAPPING` on and off, including one case that takes two vertical taps.
Capture the chain from the same `Timing` input: the old send into the old beam
pass before editing, and the new send into `crt-beam` afterwards. Sizes and
`Timing` inputs are recorded with the baseline.

A render passes when every channel of every pixel satisfies
`|new - old| <= max(1e-4, 1e-4 * |old|)`, on the same GPU and compiler. Report
the largest difference and its pixel. The captures are temporary.

Debug filters, geometry bypass, `OPTION_FLAT`, deflection of 60° or less and
invalid payloads are not production preset values. The unit and stage tests
cover them.

## Validation

- `python scripts/lint_shaders.py --strict-structure` (passes on the current tree).
- After each step, the focused tests with `SCANLINE_VULKAN_TESTS=1`:
  `test_beam_footprint`, `test_beam_level_zero`, `test_display_beam_frame`,
  `test_timing_texture_setup`, `test_contract_fetch_api`, and the new tests.
- At step 7: `test_build`, `test_shader_compilation_presets`,
  `test_generated_preset_sampler_bindings` and a build.
- At step 7, RetroArch compilation of only what changed. No full compilation
  profile.
  - [Single-shader](../SINGLE_SHADER_TESTING.md): `crt-beam.slang` and both
    setup sends, on Vulkan stable, Vulkan nightly and D3D12.
  - Integration: one preset on the standard route and one on the VGA route.


## Decisions

| # | Question | Decision |
| --- | --- | --- |
| D1 | One shader or two? | One, named `crt-beam.slang`. |
| D2 | Publish resolved frame values (reference scale, field height) in place of pixel aspect, line width and interlace flag? The texture stays 3 × 1 and the version goes from 3 to 4. | Yes. |
| D3 | Add handling for positions outside the picture? | No. RetroArch returns 0 outside texture space. The existing coordinate clamp stays as it is. |
| D4 | Add a debug full bypass? | Yes, `BEAM_BYPASS`. |
