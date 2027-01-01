# Beam cleanup log

Notes, decisions and deviations from [the cleanup plan](beam_cleanup.md), kept as the
steps are carried out. Each step section says what was built, how it was checked, and
what differs from the plan.

Written for: maintainers who will review the beam cleanup commits.

## Status

| Step | Status |
| --- | --- |
| 0 | Done |
| 1 | Done |
| 2 | Done |
| 3 | Done, with steps 4 (combined commit; see step 3 and 4 section) |
| 4 | Done, with step 3; output deviates from baseline at edge pixels (accepted) |
| 5 | Done: pure-function and stage tests, doc comments |
| 6a | Done: diagnostic alpha at level zero (F3) |
| 6b | Done: `BEAM_BYPASS` debug passthrough (D4) |
| 7 | Done: compilation and final validation (PresetGen lock race noted) |

## Step 0: characterization renders

### What was built

- `tests/harness/vulkan-fragment.c`: four environment options, all off by default, so the
  existing GPU tests run unchanged. `SCANLINE_VULKAN_FULL_MIPS=1` gives the source a complete
  mip chain, filled by linear blits. `SCANLINE_VULKAN_LINEAR=1` selects linear sampling.
  `SCANLINE_VULKAN_SETUP_WORDS=<offset>` uploads a 3 × 1 setup texture from twelve input
  words, bound as the second sampler. The storage buffer also gains a transfer-source usage
  flag.
- `tests/experiments/harness/beam_characterization.py`: runs the production setup send
  (`send-display-beam-setup.slang`) and the production beam pass (`beam.slang`, as a fragment
  body with push values read from input words). It captures 29 cases and compares two captures.
- `tests/shadercases/integration/beam-characterization-source.frag`: the synthetic packed frame.
- `tests/shadercases/integration/beam-characterization-setup-wrapper.frag.in`: the send wrapper.
  It matches the existing display-setup wrapper, but reads `ASPECT` from input word 44.

### How to run

```powershell
$env:SCANLINE_VULKAN_TESTS = '1'
& .\.venv\Scripts\python.exe tests\experiments\harness\beam_characterization.py capture var\beam-characterization\baseline
& .\.venv\Scripts\python.exe tests\experiments\harness\beam_characterization.py compare var\beam-characterization\baseline var\beam-characterization\new
```

Captures are temporary and stay in `var/`, which git ignores.

### Matrix

Seven production sets (from the plan's table) × progressive and interlaced × mipmapping on and
off, 28 cases at 120 output rows. The progressive sets take two or three vertical taps and the
interlaced sets take four, so the matrix covers every tap count the sets produce. The reported
tap count follows the shader's footprint formula, as a description of each case.

Each case sends the setup texture into the beam pass, as the pipeline does. Inputs are fixed:
timing mode 1 (progressive) and mode 4 (interlaced), core width 256, sample rate 16 MHz as the
send hard-codes, and the plan's shared controls (focus 50, underscan 10%, centred position,
bloom 0.7, no corner or horizontal S-correction).

### Result

- The captures are deterministic: two captures from the same tree agree on every value of every
  case (largest difference 0). That is the noise floor; the tolerance in the plan is looser.
- Each baseline setup texture is a valid version-3 payload, and each beam output is non-zero
  and within the range the synthetic picture allows.
- Mipmapping changes the output, as bloom requires.

The baseline captures are in `var/beam-characterization/baseline` on this machine. They are not
committed.

## Deviations from the plan

- **Synthetic input, not RetroArch.** RetroArch is not installed here, so the chain runs on the
  fragment runner. The packed frame is a generated 1024 × 512 picture, not a core frame, and the
  beam output is RGBA32F, not RGBA16F. The mip chain is built with linear blits, not by
  RetroArch's mip generation. The comparison still tests the production send and beam code
  bodies, but it is not a RetroArch render.
- **Standard route only.** The VGA route (`beam-vga`) was not captured. It differs from the
  standard route only in its send, and `test_display_beam_vga_setup_uses_requested_sample_geometry`
  covers that send on the GPU.
- **Two-tap case.** The plan asks for "one case that takes two vertical taps". The matrix already
  has progressive cases at two taps, so no separate case was added.
- **Texel boundaries.** The plan asks for output sizes with no pixel centre on a texel
  boundary. The output grid is fixed at 11 columns by the runner, and the source geometry is not
  chosen per case, so I did not enforce that rule. The comparison tolerance is the check instead.
  The repeat capture shows that the pipeline is deterministic, so any boundary effect would
  appear as a real difference between old and new code rather than as noise.
- **Timing inputs.** The plan says to record the Timing inputs. They are recorded in each
  capture's `manifest.json`, and in the table above.

## Step 1: dead code and the merged shader

### Changes

- `shaders/beam.slang` is now `shaders/crt-beam.slang`. `shaders/beam-vga.slang` is removed: it
  differed only in macro bindings. The VGA route differs in its send, which is unchanged.
- The nine `presetdata/pipelines/disp/crt-*.json` files name the shader `crt-beam`. The stage
  name stays `beam`.
- Removed, with no callers: `pincushion`, `pincushion_nl` and `barrel` (`geometry.inc`), and
  `bicubic` and `bicubic4` (`texture.inc`).
- Removed from the beam push block: `ASPECT`. The parameter stays, because the send reads it.
- Removed from `beam-render.inc`: `#include "dsp.inc"`. Nothing from it is used; the runner
  and GPU tests compile without it.
- `pincushion_theta` and `pincushion_nl_theta` take one angle, since `theta_h` and `theta_v`
  were always equal. The `EPS` early exit is removed. It could not run: both functions run only
  for deflection above 4°, so the angle is at least one degree, far above `EPS`.
- The outer correction guard (`0.0001`) in `apply_geometry_pipeline` is removed.
  `geometric_correction` returns its input unchanged when all four strengths are below `0.001`,
  so the result is the same for every input, not only for the 1% parameter steps.
- The `active_uv = uv` alias in `beam_render` is removed.

### Validation

- Characterization captures (step 0 harness, now reading `crt-beam.slang`): all 28 production
  cases match the step 0 baseline, largest difference 0 in every case.
- Extra sets outside production values, for the paths the production sets do not reach:
  deflection 50° and 60° (the `pincushion_theta` branch), deflection 20°, and zero magnetic
  correction. These were captured from the step 0 commit in a temporary worktree and from the
  working tree, one process per tree. All 12 cases match with largest difference 0.
- `scripts/lint_shaders.py --strict-structure`: passes.
- GPU tests with `SCANLINE_VULKAN_TESTS=1`: `test_beam_level_zero`, `test_beam_footprint`,
  `test_display_beam_frame`, and `test_timing_texture_setup` pass.
- `build.py`: completes. `out/shaders/` holds `crt-beam.slang` and neither old beam shader.
  The VGA presets still use `send-display-beam-vga-setup.slang`.
- `test_build.py` and `test_shader_compilation_presets.py` (13 tests): pass.

### Deviations

- The extra sets are not in the committed harness. They came from a small driver script in the
  scratch area, which ran the harness module from each tree.
- `doc/theory/rendering.md` named `beam.slang` as the pass shader. It is a current description,
  not a historical record, so it now names `crt-beam.slang`. The plan's historical-record rule
  covers only the other documents.
- The RetroArch and single-shader compilation of `crt-beam.slang` is step 7, as the plan says.
  The capture harness compiled the fragment stage and its includes. The vertex stage is unchanged.
- `geometry.inc` still describes the removed functions in its header. Step 5 rewrites that header.

## Step 2: validation moves to the setup send, payload v4

### What changed

- The setup send now writes zeros when its inputs are invalid (timing height, source height,
  or rows), so the fragment stage no longer checks values. The beam keeps only the
  valid-version diagnostic.
- Payload version 4 (decision D2) packs the frame into three texels:
  texel 0 is (version, mask aspect, output width, presentation height), texel 1 is
  (reference scale x, y, field height, 0), texel 2 is (active center x, y, 0, 0).
- The consumer reads one `BeamFrame` through `cfetch_display_beam_setup()`. The per-field
  accessors `_frame`, `_output`, `_active_center` and `_pixel_aspect` are removed.
- `display_beam_setup_record()` in `display-beam-frame.inc` builds the records. Both the
  standard and VGA sends call it.
- `beam_render()` takes a `BeamFrame` instead of separate scalar arguments.

### Validation

- Characterization: the 28 production cases match the step 0 baseline with max diff 0
  (`compare` exit 0). Output: `var/beam-characterization/step2`.
- GPU tests (`SCANLINE_VULKAN_TESTS=1`, from the repo root): `test_display_beam_frame`,
  `test_timing_texture_setup`, `test_contract_fetch_api`, `test_beam_level_zero`,
  `test_beam_footprint`, `test_consumer_presentation`. All pass.
- `scripts/lint_shaders.py --strict-structure`: pass.
- `build.py`: exit 0. `test_build` and `test_shader_compilation_presets`: pass.

### Deviations from the plan

- The send no longer publishes the pixel aspect, so
  `test_display_beam_setup_publishes_pixel_aspect` became
  `test_display_beam_setup_publishes_reference_scale`. It checks the invariant that one
  reference-scale axis is 1 and the other is at least 1, for four timings. The exact
  pixel-aspect values are covered by the characterization captures, which compare the
  full beam output against the step 0 baseline.
- Added `test_display_beam_setup_writes_zero_for_invalid_core_inputs`, which covers the
  validation that moved to the send (timing rows 2, and a zero source height).
- Contract docs updated: `CONTRACT_FETCH_API.md` (v4 payload), the integration matrix
  (accessor list), and the dependency map (`crt-beam` name from step 1).
- `beam-level-zero-reader.frag` and `setup-fetch-reader.frag` updated to the new
  `beam_render` signature and the version 4 records.

### Not run

- RetroArch and single-shader compilation of `crt-beam.slang` (step 7).
- The non-production capture sets (deflection, magnetic, underscan). Step 1 ran them,
  and step 2 changes nothing outside the production path.
- The full test suite and the GPU matrix. Step 2 changes the setup contract, so only the
  focused tests and the build were run.

## Step 3 and 4: file split, resolution, procedures

### State

Steps 3 and 4 are one commit. They were written together, and the plan's separate commits
were not kept. The output deviates from the step 0 baseline (see Deviation below), which the
plan does not allow for steps 1 to 5. The deviation was accepted by the maintainer, who
directed that the baseline not be treated as the reference for this arithmetic.

- New `shaders/include/beam-math.inc`: `BeamGeometry` (converted controls, built by
  `beam_geometry()`), `BeamSurface`, and the pure functions: pincushion (one angle),
  `beam_deflect`, `beam_position`, `beam_screen_to_frame` (and flat), `beam_frame_to_source`,
  `beam_kernel`, `beam_bloom_term`, `beam_bloom_uv`, `beam_row_footprint`, `beam_tap_offset`,
  `beam_fitted_output_height`, plus the moved `beam_full_mip_count` and `beam_vertical_taps`.
- New `shaders/include/display-beam.inc`: `display_beam_surface()` and the entry
  `display_beam_resolve_and_render()`. It checks the setup, fits the height, builds the surface and
  kernel, then calls the renderer. An invalid setup returns the diagnostic.
- `shaders/include/beam-render.inc` now holds sampling (`beam_sample`), the subprocedures
  `beam_integrate_bloom` and `beam_integrate_footprint`, and the coordinator `beam_render`, which
  takes the resolved `BeamFrame`, `BeamSurface`, `BeamGeometry` and kernel. The bloom comment is
  corrected (F9).
- `display-beam-frame.inc` no longer includes `beam-render.inc` (F10). `active_center_offset` and
  `beam_reference_fill_scale` moved into it.
- `cfetch_display_beam_setup_output_height` moved to `beam_fitted_output_height` in the math include.
- `crt-beam.slang` `main` converts the controls and calls `display_beam_resolve_and_render`.
- Tests and harness: `beam-row-footprint.comp`, `beam-level-zero-reader.frag`,
  `setup-fetch-reader.frag`, the pseudo64 generator (active-center helper now read from
  `display-beam-frame.inc`), the output-height cases (moved from the contract test to the timing
  test, with expected values for the 240-line presentation height), and `test_contract_fetch_api.py`.

Arithmetic change: the remap from frame to source coordinate is now one multiply-add,
`(frame_uv + center) * uv_scale`. It is algebraically the same as
`(frame_uv - 0.5 + center) * uv_scale + uv_scale / 2`. `BeamSurface.data_center` is removed.

### Validation

- `scripts/lint_shaders.py --strict-structure`: pass.
- GPU tests (`SCANLINE_VULKAN_TESTS=1`, repo root): `test_beam_footprint`, `test_beam_level_zero`,
  `test_display_beam_frame` (8), `test_timing_texture_setup` (16, after correcting the moved
  expectations), `test_contract_fetch_api` (14), `test_consumer_presentation` (16): all pass.
- `build.py`: passes on a second run. The first run failed in PresetGen on
  `out\shaders\.shader-copy.lock` (`PermissionError`, no lock file present afterwards). Not
  reproduced on retry.
- `test_build`, `test_shader_compilation_presets`: pass.
- Characterization (`beam_characterization.py`, baseline from step 0):
  - Steps 1 and 2 reproduce the baseline exactly (step 2 re-run on the committed tree, through the
    current harness: all 28 bit-identical).
  - Steps 3 and 4 as committed: 23 of 28 cases pass the tolerance `max(1e-4, 1e-4*|old|)`.
    Five cases fail, each at one to three pixels, all at sharp edges:

    | Case | Values over tolerance | Largest difference |
    | --- | --- | --- |
    | set3-progressive-mip | 2 | 2.3e-4 |
    | set4-progressive-mip | 1 | 1.05e-4 |
    | set4-interlaced-mip | 2 | 2.5e-4 |
    | set4-interlaced-nomip | 1 | 1.7e-4 |
    | set6-interlaced-nomip | 3 | 5.5e-3 |

    All other cases pass. Exact matches are common, and the rest differ by small amounts.

### Diagnosis so far

- The drift is not bloom-only. Sets 4 and 6 fail without mipmapping too, so the final source
  coordinate changed even where no bloom is sampled. The table in "Cause of the drift" gives the
  per-pixel counts.
- Writing the bloom loop inline with the original expression gives identical output, so the helper
  structure of the bloom subprocedure is not the cause. Writing the pre-bloom coordinate inline gives
  identical output. Writing the whole post-geometry section inline, exactly as the original, also
  gives identical output. The remaining difference is in the remap arithmetic, not in the
  helper boundaries.
- The harness is not the cause: the committed step 2 code still reproduces the baseline exactly
  through the current harness.

### Cause of the drift

Traced per pixel with temporary debug outputs (removed; the working tree is the helper version
again):

| Captured value | Step 2 vs working tree |
| --- | --- |
| Geometry coordinate before bloom | Identical in every case |
| Pre-bloom source coordinate (bloom sample position) | Differs by one ulp (about 6e-8) in x on 354 pixels (mip) and 376 (no mip); y identical |
| Integrated bloom | Differs by one ulp (about 1e-10) on 31 pixels |
| Final source coordinate | Differs by one ulp on about 229 pixels |

The geometry is exact, and the only arithmetic difference is the remap from the geometry
coordinate to the source coordinate. That remap also produces the final coordinate when mipmapping
is off, which is why the no-mip cases fail too. Mipmapping adds the bloom samples, which are taken at
the shifted coordinate. In the working tree that remap is a call to
`beam_frame_to_source()` on `BeamSurface` fields. In step 2 the same formula is written inline
with local `frame_uv_scale` and `data_center`. The operations are the same. The values are not, so
the GPU compiler is evaluating the remap differently for the two code shapes. The x-only difference
suggests fused multiply-add contraction of `(g - 0.5 + center) * scale + offset`, but this is
inferred from the output, not confirmed in the compiled code.

A one-ulp shift in the sample coordinate matters because the bicubic taps snap to texel centers:
pixels near a texel boundary can switch texels. Sharp bright-block edges then change by about 1e-4,
which is the drift measured. Bloom amplifies it only by sampling at the shifted coordinate.

Tried and rejected:

- Inlining the bloom loop (identical output).
- Inlining the pre-bloom and post-bloom remap exactly as the original (identical output).
- Computing `frame_uv_scale` and `data_center` as locals in `beam_render` (worse: no-mip cases
  drift too, so the remap is sensitive to code shape).
- `precise` on the remap functions (worse: no-mip cases drift by up to 6e-3).

The code shape of the remap is therefore what decides the rounding, which the plan's
"no output change" rule cannot rely on.

### Deviation

The baseline was taken from the old code. It is not the reference for this arithmetic, and the
maintainer accepted the drift. The per-pixel differences are rounding-level changes in the
source coordinate that the bicubic taps amplify at sharp edges. The deviation is a property of
the simplified remap and its compiled rounding, not of the geometry, taps, filter or bloom
algorithm. The geometry coordinate is identical to the baseline in every case.

Rejected on the way: inlining the bloom loop and the remap as the original wrote them (same
output as the helper version), locals for the scale and offset (worse), and `precise` (worse).

### Review follow-up

- The diagnosis is corrected: the drift is not bloom-only. Sets 4 and 6 fail without mipmapping.
- The output-height accessor is no longer a contract function. The contract docs now say the
  fit is beam math (`beam_fitted_output_height`).
- `crt-beam.slang` now only collects the raw controls into `BeamControls`. The conversion to
  `BeamGeometry` happens inside `display_beam_resolve_and_render`, after the setup check, so an
  invalid setup resolves nothing else. The reorder gives bit-identical output (28 of 28 cases
  against the previous capture).

## Step 5: unit tests and doc comments

### Changes

- `tests/shadercases/unit/beam-pure.comp` (new): compute wrapper for the pure beam functions. Each
  24-word record holds a selector and up to 23 arguments; the result is written to its first four
  words.
- `tests/shader_tests/test_beam_pure_functions.py` (new, 30 tests): each pure function is checked
  against a Python oracle written from the documented formula. Covers pincushion and its
  non-linear blend, magnetic, trapezoid, corner, S and combined correction order and thresholds,
  geometry state and underscan, position, screen-to-frame (identity, widescreen fill, bypass,
  centre offset, flat), frame-to-source, kernel focus mapping, bloom term and bloom coordinate,
  row footprint, tap offsets and count, fitted output height, bicubic weights against the Mitchell
  kernel, and the setup record texels.
- `tests/shadercases/integration/beam-bloom-ramp-source.frag` (new): a 1024 x 512 horizontal ramp
  with constant alpha 0.5, for the stage tests.
- `tests/shader_tests/test_beam_stage.py` (new, 3 tests): runs the production crt-beam fragment
  through the fragment runner. It reuses `tests/experiments/harness/beam_characterization.py`.
  - Invalid setup gives the diagnostic colour (29.9, 0, 11.4) with the source alpha.
  - Bloom off samples the ramp at the unbloomed frame coordinate.
  - Bloom on matches a closed-form mip-chain integral. For a linear ramp, level `i` at source
    coordinate `u` is `u` clamped to the outermost texel centres, so the integral is evaluated
    per column. The test asserts a visible displacement as well.
- Doc comments: `geometry.inc` and `texture.inc` have Parameters and Returns blocks; the two
  `send-display-beam-*` shaders and `crt-beam.slang` describe their stages and push block; the
  beam includes state what each is for and what they include.

### Validation

| Check | Result |
| --- | --- |
| `scripts/lint_py.py` | 109 files, no issues |
| `scripts/lint_shaders.py --strict-structure` | 238 files, pass |
| `test_beam_pure_functions` | 30 tests, OK |
| `test_beam_stage` | 3 tests, OK |
| `test_beam_footprint`, `test_beam_level_zero` | OK |
| `test_display_beam_frame` (8), `test_timing_texture_setup` (16) | OK |
| `test_contract_fetch_api` (14), `test_consumer_presentation` (16) | OK |
| `build.py` | Build complete |

The characterization captures were not rerun for step 5. The only production edits are comments
and include-guard comments, which the build and the focused tests cover.

### Deviations

- The stage bloom test uses bloom control 100, not the production 0.7. At 0.7 the ramp moves by
  about 5e-4, which is below a meaningful shift check. The oracle is the same at either value, and
  the production value is still exercised by the characterization captures.
- The plan listed a pure-test case for `beam_bloom_term` at the last level and all levels. The
  test covers levels 0, 5 and 10 of 11.

## Step 6a: diagnostic alpha at level zero (F3)

### Change

The invalid-setup path read the source alpha with `texture(source, uv)`, which takes an implicit
derivative LOD. Inside the setup branch the derivatives are also not reliable. It now reads
`textureLod(source, uv, 0.0).a`, the same level the normal path reads.

### Validation

- `test_invalid_setup_alpha_is_level_zero` (new, in `test_beam_stage.py`) uses an alternating-alpha
  picture (`beam-alternating-alpha-source.frag`, alpha 0 and 1 per texel column) with full mips.
  Before the change every column read 0.5, the mip average at the implicit LOD of about 6. After
  the change each column matches the level-zero bilinear sample.
- `test_beam_stage` (4 tests) OK; `test_beam_level_zero` OK; `lint_shaders.py --strict-structure`
  passes.

### Deviation from the plan

The plan used the mip marker (`SCANLINE_VULKAN_MIP_MARKER`) with a constant writer alpha. The
runner's implicit LOD for an 11-column output is about 6, not level 1, so the marker never
reaches the sampled level and cannot separate the two reads. The alternating-alpha picture does.

## Step 6b: `BEAM_BYPASS` debug passthrough (D4)

### Change

- `BEAM_BYPASS` pragma parameter next to `GEOMETRY_BYPASS`, and a push member under
  `OPTION_DEBUG`, as with the other debug members.
- The first statement of the fragment main, debug only: when set, the pixel copies the source
  texel under its coordinate, `texelFetch(Source, clamp(floor(uv * SourceSize), 0, size - 1))`,
  and returns. It does not read the setup, build geometry or integrate bloom. Production builds
  compile none of it.
- `compile_beam_reader(rows, mip, debug=False)` in the characterization harness defines
  `OPTION_DEBUG` when asked. Production captures keep the default.

### Validation

New stage tests in `test_beam_stage.py` (debug reader):

- `test_bypass_copies_source_texels`: no valid setup; each pixel reports its own source texel.
  The picture encodes texel indices in red and green.
- `test_bypass_ignores_setup`: a valid setup gives the same output.
- `test_bypass_identical_across_filters`: filter types 0, 1 and 2 give the same output.
- `test_bypass_off_keeps_diagnostic`: with bypass off, a debug build still gives the diagnostic
  colour for invalid setup.

Stage suite: 8 tests OK. `test_beam_footprint`, `test_beam_level_zero`, `test_beam_pure_functions`,
`test_display_beam_frame`, `test_contract_fetch_api` OK. `lint_shaders.py --strict-structure` and
`lint_py.py` pass. `build.py` completes.

### Deviations from the plan

- The plan asked for exact output on the first and last rows and columns. The 11 output columns
  never reach the texture edges, so the test checks every pixel, and the edges are covered by the
  clamp in the shader rather than by a test.
- Texel positions that fall on a boundary can land on either side within float error, so the
  test accepts either neighbour within 1e-3 of the boundary. The row coordinates are exact.

## Step 7: compilation testing and final validation

### Python and build

| Check | Result |
| --- | --- |
| `test_build` | 10 tests, OK |
| `test_shader_compilation_presets` | 13 tests, OK |
| `test_generated_preset_sampler_bindings` | 7 tests, OK |
| `build.py --jobs 1 --lint-shaders --strict-structure` | Build complete, 81 presets, no errors |
| `build.py` with default jobs | Failed in PresetGen, see below; passed on retry after the other runs |

The default-jobs build failed twice in the same way: PresetGen's shader-copy lock raised
`PermissionError` on `out\shaders\.shader-copy.lock`, and the failing preset changed between runs.
PresetGen runs presets on a thread pool. Each worker creates the lock with `os.open(..., O_CREAT |
O_EXCL)` and retries only on `FileExistsError`. On Windows, an exclusive create can fail with
`PermissionError` while another worker is removing the lock file. That error is not caught, so the
build stops. The race is in the vendored PresetGen submodule. It is not caused by the beam changes,
and this step leaves the submodule unchanged, per AGENTS.md. The serial build avoids it. The fix
belongs upstream: treat `PermissionError` from the exclusive create as a retry, as for
`FileExistsError`.

### RetroArch single-shader compilation

Generated with `tests/harness/build-shader-presets.py --shader` for `crt-beam.slang`,
`send-display-beam-setup.slang` and `send-display-beam-vga-setup.slang`. Each was compiled with
`compile-retroarch.py --system sfc` on the matching portable config.

| Target | crt-beam | send setup | send VGA setup |
| --- | --- | --- | --- |
| stable Vulkan | PASS | PASS | PASS |
| nightly Vulkan | PASS | PASS | PASS |
| stable D3D12 | PASS | PASS | PASS |

Nightly D3D12 was not run; the plan asks for D3D12 and stable D3D12 covers it.

### RetroArch integration

One full preset on each route, from the shared `.vscode/retroarch.json`:

- Standard route: `arcade/jamma-19.slangp` on `jamma`.
- VGA route: `computer/pckd863g.slangp` on `pce`.

| Target | Standard | VGA |
| --- | --- | --- |
| stable Vulkan | PASS (on rerun) | PASS (on rerun) |
| nightly Vulkan | PASS (on rerun) | PASS |

The first round timed out on three of four cases, at the configured 120 seconds. The case logs
show the presets built their pass chain and ran frames, with no shader compile or link errors.
The one error was a WASAPI `AUDCLNT_E_DEVICE_IN_USE`, which suggests audio contention with another
RetroArch process on the machine, not started by this harness. The rerun passed all four. Nightly
D3D12 and the standard and VGA presets on D3D12 were not run.

### Result

Step 7 passes on the committed tree, with the PresetGen race above as the one open issue. It is
outside the beam work and needs an upstream change.
