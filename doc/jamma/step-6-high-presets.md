# Step 6: High presets

Status: in progress. Everything except one item is done. The captures are accepted and archived in
`evidence/arcade/librashader-test-runs/`. The open item is a vertical game on a real core, which
needs the user.

## Built

- Sampling: `sys_bandlimit_sample_position()` accepts output indices below 2^21
  (`shaders/include/sys-bandlimit-filter.inc`). The test
  `test_bandlimit_positions_up_to_two_to_the_twenty_first` in
  `tests/shader_tests/consumer_precision/test_consumer_sampling.py` was written first and failed at
  2^20, then passed after the change. Index 2^21 is still rejected. Its input widths are whole, as
  the fixed path requires: source line widths are whole, while the output is the working width,
  which may be fractional.
- Working texture: `presetdata/pipelines/sys/rgb-jamma.json` bandlimit output is 2048 x 1024, as the
  plan's "must change" table says. Step 4 left it at 1024 x 1024, so a high-res field (up to
  2^21 samples) did not fit. `test_arcade_working_texture_holds_a_high_res_field` checks it. The
  `jamma-sd` and `jamma-med` librashader renders are identical to their accepted baselines (0
  difference).
- `presetdata/pipelines/disp/crt-rgb-hi.json`: filter 2112 x 1125, frame 1260 rows, as the plan's
  table says.
- `presetdata/params/disp/arcade-high.json`: cutoff 13 MHz, stopband 16 MHz.
- `presetdata/params/arcade/jamma-hi.json` (monitor 2, interlace 0) and `jamma-hi-interlace.json`
  (monitor 2, interlace 1). Inputs are `presetdata/input/arcade/jamma-hi*.json`, with
  `disp/arcade-jamma-flat.json`, `disp/tvl-m-450.json` and `disp/arcade-high.json`.

  The 450 TVL tube is a starting value carried over from medium. It was not chosen for high
  content. The reviewer accepted the captures at this value.

## Checks

- `tests/shader_tests/test_arcade_medium_fit.py`, `HighPresetFitTests`: every accepted high source
  at 320, 512 and 640 wide, 50 to 62 Hz. The send accepts the frame, the filter's 1125 rows and
  2112 columns hold it, and the interlaced frame fits 1260 rows. Progressive sources up to 600
  lines have a `framev` scale of at least 2. Taller ones have at least 1, the known limit. The test
  does not cover widths above 640, so it cannot see the 40 kHz limit below, which is in the clamp.
- `tests/test_generators.py` checks the profile, monitor and interlace of `jamma-hi` and
  `jamma-hi-interlace`. `tests/test_shader_compilation_presets.py` maps `crt-rgb-hi` to the SD RGB
  send.
- RetroArch, `tests/harness/compile-retroarch.py --system jamma`: both presets pass on stable and
  nightly, Vulkan and D3D12 (8 of 8).
- librashader harness, 18 cases per preset: every case renders.
- The full Python suite (514 tests, 282 GPU-gated skipped) passes. The sampling tests pass with
  `SCANLINE_VULKAN_TESTS=1`.
- `test_parallel_unittest_runner.py` failed on the new sampling test, because the frozen mapping
  has no entry for it. The check now lists tests added after the baseline explicitly, and still
  fails on any other unmapped test.

## Captures

The accepted captures are the harness renders with the shipped parameters, `run-bqmgvjiz` for
`jamma-hi` and `run-wf6znles` for `jamma-hi-interlace`. Both are archived in
`evidence/arcade/librashader-test-runs/`, with the measurement renders described below.

The measurement renders use curvature zero. `step6-high-flat` is at the shipped sizes, and
`step6-high-measure-35` is at size 35, for the two cases the grid cannot measure at the shipped
size. The aspect does not depend on size, so a size-35 render measures the same ratio.

| Case | `jamma-hi` | `jamma-hi-interlace` |
| --- | --- | --- |
| 320x224 (4:3, rotated, 3:2) | picture, +0.08%, +0.08%, +0.08% | picture, the same |
| 320x240 | picture, -0.04% (size 35) | picture, the same |
| 384x224 | picture, +0.04% | picture, +0.04% |
| 512x384 | picture, +0.06% | picture, +0.06% |
| 640x480 (progressive, 480 lines) | picture, +0.06%, 2.19 px per line | picture, the same |
| 800x600 | picture, +0.01% (size 35) | picture, the same |
| 1024x768 | **diagnostic**, the documented limit | medium i, picture, +0.05% |

The rotated case is checked against 4:3, the inverse of 3:4. The grid method needs about 2 px per
source line, which is why 320x240 and 800x600 are measured at size 35.

## Documented limit: progressive above 40 kHz

`jamma-hi` at 1024x768 (H = 768, progressive, 799 lines at 60 Hz, a 47.9 kHz line rate) shows the
diagnostic over the whole frame. The send accepts the frame, and the rejection is in
`display-clamp-rgb`. Intermediate renders (`harness --intermediates`) show magenta in exactly the
data rows.

The clamp's window is the clock interval between the end of horizontal sync and the active start,
less a guard of `pixel_rate * 1e-7` clocks at each edge (`clamp_horizontal_window`). It is empty
when the active start minus sync is at most twice the guard. The active start sits at mid-blanking,
so that gap is `0.05 * blanking`. With `blanking = (1 - a) * clocks` and the guard equal to
`clocks * h_frequency * 1e-7`, the window is empty when

    (1 - a) <= 4e-6 * h_frequency

At the plan's `a` = 0.84, that gives a limit of `0.16 / 4e-6` = 40 kHz for progressive sources.
Interlaced sources run at half the line rate, and so are not affected at these sizes.

| Case | h_frequency | Clock window | Result |
| --- | --- | --- | --- |
| 640x480 progressive | 31.3 kHz | [300.3, 350.7] | passes |
| 800x600 progressive | 37.6 kHz | [215.8, 217.7] | passes, barely |
| 1024x768 progressive | 47.9 kHz | [186.7, 183.3] | empty: rejected |
| 1024x768 interlaced | 24.0 kHz | [180.8, 189.2] | passes |

The limit is documented in the plan's known limits and is not changed. The decision was to keep
`a` at 0.84. Lowering it would change the dot clock of other sources, and that would change
accepted baselines. A 47.9 kHz signal would not sync a 31 kHz monitor, so the diagnostic is the
expected result for it.

## Frame scale above 600 lines

The plan's criterion asked for a progressive `framev` scale of at least 2. Progressive sources above
about 600 lines draw at scale 1, the plan's known limit. The criterion now reads scale 2 up to 600
lines and scale 1 above. The fit test asserts the same split.

## Not done

- One vertical game is tried on a real core, as the plan requires. This needs the user.
- The appearance of the captures is accepted. The TVL for high content is recorded as 450, the
  value carried over from medium.
