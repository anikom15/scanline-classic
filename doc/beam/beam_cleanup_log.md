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
  (reference scale x, y, original height, 0), texel 2 is (active center x, y, 0, 0).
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
