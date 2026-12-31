# Timing trust plan: the Timing send is the boundary

Status: complete. Steps 1 to 6 are done. The full compilation suite is deferred by decision;
see the validation section.

This extends the rule in [`shaders/AGENTS.md`](../shaders/AGENTS.md), "a send shader is
the boundary for the texture it writes", to the Timing texture. Clamp step 6a applied it
to the clamp setup texture ([clamp plan](CLAMP_SIMPLIFICATION_PLAN.md)).

## Today

`send-timing.slang` rejects one thing: a working or output width that is not finite and
positive, by writing version 0. Consumers make their own checks on Timing values, mostly
in the fragment stage, and the sets differ from pass to pass.

## Target

- The Timing send validates every value it publishes, once. On failure all of its texels
  are zero, so the version check fails.
- Consumers check size, version and exception layout with `cfetch_timing_valid`, and
  nothing else about Timing values.

Consumers keep:

- `cfetch_timing_valid`.
- Flags the send publishes as data: texture fit and the two field-rate validity flags.
- Checks on things that are not Timing values: texture sizes against the data length,
  menu parameters, host inputs, other setup textures, and per-texel index and raster
  bounds.

## What the send must guarantee

The union of the consumer checks. Step 1 confirms it by reading each consumer in full.

| Value | Requirement |
| --- | --- |
| mode | Whole, 0 or more |
| width | Whole, 1 to below 2^31 |
| height, full height | Positive, height below 2^31 |
| interlaced, field | 0 or 1 |
| clocks | Finite and positive |
| clock factor | Whole, 1 or more |
| data lengths, packed widths (record 2 and record 9) | Whole, 1 or more, below 2^31 |
| placement, raster pattern, sync dimensions, porch end, active top | Finite |
| exception | Not in the verdict. Published as data; see the correction below |
| working width | Positive, below 2^31; may be fractional |
| output width, output rate, working rate, horizontal frequency | Positive |
| pixel rate | Finite and positive |
| subcarrier rate | Finite, 0 or more |
| phase fraction, PAL flag | Finite |

## Design

The verdict must be the same for every texel of the send, so it is computed in the vertex
stage and passed flat. It needs no texture read. The values that records 7 to 9 now
compute in the fragment stage move to the vertex stage with it, so they are computed once.

## Correction: the raster exception is not in the verdict

The first draft of the table required the exception to be (0, 0) or a line with its
delta. That is wrong. The send publishes (-2, 0) when a frame has more than one raster
exception, and passes that do not use the exception must still render. A pass that uses
the exception checks `exception.x < -1` itself. The verdict therefore leaves the exception
out, and so do the layout checks in `cfetch_timing_valid`.

## One behaviour change

One verdict covers the whole texture. Today a bad value turns only the passes that check
it diagnostic. Afterwards it turns every Timing consumer diagnostic. For example, a
negative subcarrier rate now affects the YC passes and would also affect the RGB path.
These values come from profile data and host sizes, so a failure means a broken profile
or an unsupported input.

The alternative is a validity flag for each group of values. It keeps today's isolation,
but every consumer then has to read and test a flag. This plan proposes the single
verdict.

## Files with value checks to remove

Found by searching the code after each `cfetch_timing_valid` call:

- Includes: `clamp-timing.inc` and `display-clamp-setup.inc`, `display-beam-frame.inc`,
  `display-rgb-filter.inc`.
- Sends: `send-display-setup-yc`, `send-system-component-setup`, `send-system-setup`,
  `send-system-yc-filter-setup`.
- Passes: `display-cv`, `display-ybr-filter`, `display-yc-demod`, `display-yc-sharpen-amp`,
  `framev`, `phosphor-trichrome`, `noise-txrx-dsp`, `sys-bandlimit-cv`,
  `sys-bandlimit-vga`, `sys-ybr`, `sys-ybr-yc`, `sys-ybr-yc3-pixel`, `sys-yc`,
  `sys-yc-amp`, `sys-yc-chroma-filter`, `sys-yc-luma-filter`.

Other Timing consumers only make the contract check. Experiment shaders are out of scope.

For the clamp setup sends, `clamp_state_from_timing` keeps only the checks on values it
derives itself.

## As built

- **Step 2, the send.** `timing_send_valid` in `include/timing-send.inc` is the one
  verdict. `send-timing.slang` computes records 7 to 9 and the record 6 extras for each
  texel, because the verdict needs them, and writes zero to every texel when the verdict
  fails. The send is 11 texels, so the repeated work per texel is small. The shared
  harness includes the fragment body, so it needed no change. The verdict is evaluated
  in the fragment stage, not the vertex stage as the design sketched. That avoids six new
  flat outputs that the harness would have to mirror.
- **Steps 3 to 5, the consumers.** Removed the clauses the verdict now covers from:
  `framev`, `display-cv`, `display-yc-demod`, `display-yc-sharpen-amp`, `display-ybr-filter`,
  `noise-txrx-dsp`, `sys-bandlimit-cv`, `sys-bandlimit-vga`, `sys-yc-amp`,
  `sys-yc-luma-filter`, `sys-ybr`, `sys-yc-chroma-filter`, `send-display-setup-yc`,
  `send-system-component-setup`, `send-system-yc-filter-setup`, `send-system-setup`,
  `include/display-beam-frame.inc` and `include/display-rgb-filter.inc`.
- **Feedback, second pass.** The verdict now requires a positive horizontal frequency,
  whole counts for the clock factor, data length and packed widths, and a width below 2^31.
  The subframe-rate value check in `phosphor-trichrome` is gone, and the field-rate value
  check in `framev` is gone too, since the same validity flag covers both. A send that
  publishes a flag set to 1 publishes a positive rate, so a consumer does not repeat the
  check.
- **Clamp trimmed.** `clamp_state_from_timing` now checks only the raster exception. Its
  whole-number, finite and mode checks moved to the verdict, and the mode check in
  `display-clamp-setup.inc` is gone. `clamp_whole_at_least` has no other use and is removed.
- **Third pass.** The verdict requires the base width to be a whole number from 1 to
  below 2^31, as the old clamp check did, and the working width to be below 2^31. The
  working width may be fractional: the clamp comment says so, and the test checks it. The
  verdict test now lives in `tests/shader_tests/`, not in the `timing_texture` package,
  because the runner's ID inventory covers that package and this test is not in it. The
  amplifier harness expects two Timing fetches, not three, since the mode check was
  removed from `display-yc-sharpen-amp.slang`.
- **Verdict test.** `test_timing_send_verdict.py` feeds `timing_send_valid` a valid payload
  and one bad value for each rule, through `timing-send-verdict.frag`. The rejection
  cases that used to test `clamp_state_from_timing` are now in this test.
- **Kept on purpose:**
  - Checks on values derived from Timing inside a consumer, such as the `sys_yc_frame_from_timing`
    results in `sys-yc` and `sys-ybr-yc`, and the output-length checks in `display-ybr-filter`.
  - Checks on setup textures, host sizes, parameters and relations between values.
  - Checks stricter than the verdict, such as `geometry.z > EPS` in `send-display-setup-yc`.
  - The raster exception, as above.
  - The raster exception rules in `clamp_state_from_timing`. The clamp setup reads the
    exception as data, like every other consumer.
- **Tests.** `test_invalid_profile_invalidates_scalar_send` asserted on the reader's
  texel 5, which is the reader's own FrameH value rather than a send record. It now asserts
  texels 0, 8 and 10, which come from the texture.

## Order of work


Each step is its own commit and passes its focused tests.

1. Read every consumer, and confirm or extend the guarantee table.
2. Make the Timing send validate, with tests that feed it each bad input. Consumers are
   unchanged, so this step can be reviewed by itself.
3. Remove consumer checks in the sends and includes.
4. Remove consumer checks in the system passes.
5. Remove consumer checks in the display, noise and phosphor passes.
6. Focused tests, lint and preset compilation. Done. The full suite, `build.py`,
   `build-trim.py` and the RetroArch and D3D12 compilation suite are deferred by decision.

Tests that feed a consumer a bad Timing value move to the send, as in clamp step 6a.

## Validation

Run with `SCANLINE_VULKAN_TESTS=1` through `scripts/run_unittests.py -j 1 -p`, once after
all edits. The commits were split afterwards, so each intermediate commit was not run on
its own.

| Check | Result |
| --- | --- |
| `scripts/lint_shaders.py --strict-structure` | Passed, 228 files |
| `test_timing_texture_transport.py` | 16 passed |
| `test_timing_texture_setup.py` | 16 passed |
| `test_consumer_presentation.py` | 16 passed |
| `test_consumer_storage_raster.py` | 26 passed |
| `test_consumer_famicom.py` | 8 passed |
| `test_consumer_field_rate.py` | 7 passed |
| `test_consumer_sampling.py` | 8 passed |
| `test_consumer_deskew_clamp.py` | 14 passed |
| `test_shader_compilation_presets.py` | 11 passed |
| `test_shader_harness_stages.py` | 2 passed |
| `test_timing_send_verdict.py` (new) | 2 passed |
| `test_clamp_pure_functions.py` | 18 passed |
| `test_clamp_render_cases.py` | 7 passed |
| `test_clamp_bypass_stage.py` | 4 passed |

Deferred by decision, not run: the full suite, `build.py` and `build-trim.py`, and the
RetroArch and D3D12 compilation suite. Also not run: `test_generators.py` and
`test_contract_fetch_api.py`. No GPU timing was measured, so the gain is not measured.
These are the remaining checks for the next full validation run. Each changed pass was compiled only through
the tests above, not through a separate stage check.

## Constraints

- Rendered results do not change for valid Timing.
- The Timing payload layout and version 1016 do not change.
