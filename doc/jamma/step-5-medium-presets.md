# Step 5: Medium presets

Status: done. The sampling core, the filter wiring, the presets and the captures are checked and
accepted. The captures are archived in `evidence/arcade/librashader-test-runs/`.

## Filter wiring

- `display_ratio_from_rates()` in `shaders/include/display-ratio.inc` reduces the working and
  output sample rates from Timing records 9 and 8 to 1, 4/3, 3/2 or 2. The quotient must match
  within a relative 1e-5. That tolerance is needed because the catalog SD output rate is an
  effective rate (`rounded width * clock / nominal`), not an exact 16 MHz. Other rates give no
  ratio.
- The non-VGA path of `display_rgb_sample()` uses `display_ratio_sample_position()` with that
  ratio. A rate pair with no allowed ratio renders the diagnostic. The VGA branches are unchanged,
  and the VGA 1:1 branch still calls `display_fixed_sample_position()`.
- `Delta` is `den / num` from the same ratio, so the 2:1 SD filter keeps exactly 0.5. It is passed
  to `display_rgb_filter_design()` as `nominal_delta`, which the VGA path does not use.
- `display_rgb_frame()` and `display_rgb_frame_from_timing()` return the ratio as `SampleRatioOut`,
  and `display_rgb_sample()` takes it as `sample_ratio`. The production filters and the test
  harness callers are updated.
- The legacy `display_rgb_frame()` path (test harness only) falls back to the width-derived Delta
  when its rates give no allowed ratio. It used to use 0.5 in every case, so this differs only
  for rates that are not 2:1, 4/3, 3/2 or 1:1.
- Not wired: `display-ybr-filter.inc`. The medium and high presets are RGB only.
- Behavior change: the 2:1 path used to accept any shift. It now accepts only [-1, 0], as the
  sampler does. The catalog raster range is measured in [Deskew offset range](#deskew-offset-range);
  the arcade path is checked by the capture below.

## Done

- `display_ratio_sample_position()` in `shaders/include/display-sampling.inc`. It maps output index
  `i` to `(i + shift) * num / den` for the ratios 1, 4/3, 3/2 and 2. The index part is integer
  arithmetic, and only the shift term is binary32. Unsupported ratios return no position.
- The existing `display_fixed_sample_position()` is unchanged. The 2:1 and 1:1 callers keep their
  results.
- Tests in `tests/shader_tests/test_display_ratio_position.py` compare the GPU result with exact
  rational arithmetic in Python, for every ratio, a range of indices and shifts, and three field
  lengths. They also check the split of index between line start and output x, the ratio-2 agreement
  with the 2:1 mapping, rejected ratios, and the field boundaries.

## Review findings and resolution

The four review points were reproduced on the GPU and resolved as follows.

- **Tie rounding (fixed).** The shift term is now computed by `fp32x_sample_position`, which the
  VGA path already uses. Index 2, ratio 4/3, shift -0.125000015 gives nearest 2, as the exact
  rational value does.
- **Large shifts (fixed by a domain limit).** The sampler accepts shifts in [-1, 0], the VGA
  domain. Shift -999.75 is rejected instead of mapped to 0.33325. Test: out-of-domain shifts return
  no position.
- **Index endpoint (fixed).** The index is checked as an integer before it is rounded to binary32.
  The index is at most 2^21 - 1, so it is exact.
- **Nearest index above 2^24 (fixed).** The cap keeps every source position below 2^22, so the
  nearest index is exact in binary32.

## Limits

- `shift` must be in [-1, 0]. The fixed filter path stays inside this range (see
  [Deskew offset range](#deskew-offset-range)), so its caller needs no index adjustment.
- The index and `output_length` are at most 2^21, the working texture size. Source positions stay
  below 2^22, the bound of `fp32x_sample_position`.
- The floor and nearest indices are exact. The fraction is exact or within 2^-24, as the FP32X
  sampler documents.
- Field boundaries: a shift can reach `-index` but never the upper bound, since shifts are at most 0
  and the upper bound is `length - index`. A field of length `index` has no samples at shift 0.
- Tests: 4,000 seeded random binary32 shifts in [-1, 0], across all ratios, indices and field lengths,
  match exact rational arithmetic, floor and nearest exactly.

## Deskew offset range

The filters build the shift from a row-carry term and an H-sync term. `LineCarryClocks` is 0 in
both frame functions, so only the H-sync term remains: the exact physical line start minus the
stored start.

Measured on the GPU with the filters' own functions, on 2026-12-31: all 23 catalog modes, output
rates from 13.5 to 64 MHz, 11 source heights, both frame and field parities, every line (2,591,532
lines for each line split). Nothing was rejected.

| Line split | Lines outside [-1, 0] | Minimum | Maximum |
| --- | --- | --- | --- |
| Raster (the fixed path) | 0 | -0.999996 | 0 |
| Uniform (the VGA path) | 156,858 | -156.45 | 12.03 |

- The values outside the range are all on `sfc` and `psx`, whose rasters have line exceptions that
  the uniform split does not follow. The shipped VGA presets use only `pcengine` and `md`. This
  concerns the existing VGA filter, not the new sampler, and was not changed. What it renders if one
  of those profiles is selected on a VGA preset was not tried.
- Arcade General (profile 0) has no catalog modes and was not measured. Its fixed path takes the
  stored start as the rounded-up exact start, so the same range is expected.

Checked against the plan:

- Sampling tests cover the four distinct ratios behind the six monitor and rate combinations,
  with shifts and field boundaries.
- Results at ratio 2 are unchanged: the 2:1 fixed sampler is untouched, and the full suite passes.

## Presets

- `presetdata/pipelines/disp/crt-rgb-med.json`: the SD display pipeline with the frame scale at 940
  rows. The filter stays 2048 x 512, as the plan's table says.
- `presetdata/params/disp/arcade-medium.json`: `DISPLAY_CUTOFF` 9.75 and `DISPLAY_STOPBAND` 12, the
  plan's starting values.
- `presetdata/params/arcade/jamma-med.json` and `jamma-med-interlace.json`: `ARCADE_MONITOR` 1, with
  `ARCADE_INTERLACE` 0 and 1.
- `presetdata/input/arcade/jamma-med.json` and `jamma-med-interlace.json`. Both share the system
  and the display pipeline, and take the same parameter sets as `jamma-sd`, except for the cutoffs
  and the tube: `disp/tvl-m-450.json` instead of `tvl-a-340.json`.

The first draft used `disp/tvl-a-600.json`, the plan's starting point. In review, 600 TVL was too
fine, and the user changed both presets to 450 TVL.

Deviation: the plan says to start from `disp/arcade-flat`. Both presets use
`disp/arcade-jamma-flat`, the 53% copy that `jamma-sd` uses, so the three JAMMA presets share their
size and shape. The shared `arcade-flat` set is unchanged.

## Checks

- `tests/shader_tests/test_arcade_medium_fit.py` (pure Python, no GPU): for every accepted medium
  source at 320, 512 and 640 wide, from 50 to 62 Hz in 0.5 Hz steps, the send accepts the frame,
  the filter's 512 rows hold the lines, and the output fits 2048 columns. The `framev` scale is at
  least 2 for progressive fields, and the full frame fits 940 rows for interlaced ones. It also
  checks that a progressive 480-line source is rejected on the medium monitor.
  The tightest case is 768 lines interlaced, 320 wide, at 50 Hz: 468.5 lines, a full frame of 937
  rows of 940.
- `tests/test_generators.py` checks that each built preset has the table's profile, monitor and
  interlace values. `tests/test_shader_compilation_presets.py` maps `crt-rgb-med` to the SD RGB
  send.
- The full Python suite without the GPU gate: 504 tests OK, 281 skipped. The sampler tests with
  `SCANLINE_VULKAN_TESTS=1`: 12 OK.
- RetroArch compile with `tests/harness/compile-retroarch.py --system jamma`: both presets pass on
  stable and nightly, with Vulkan and D3D12 (8 of 8).

## Captures

The baselines for review are the librashader harness renders, with the presets' parameters
unchanged: `compile-retroarch.py --system jamma --backend librashader --preset <preset>`. Each
preset has nine cases, the seven 4:3 fixtures and 320x224 rotated at 3:4 and at 3:2, on Vulkan and
D3D12 (18 of 18 pass for each). They are in `var/librashader-test-runs/run-yb30aeo0`
(`jamma-med`) and `run-huumowq7` (`jamma-med-interlace`). Accepted, and archived under
`evidence/arcade/librashader-test-runs/`.

All cases give the table's result: `jamma-med` shows the diagnostic for 640x480, 800x600 and
1024x768, and every other case shows the picture.

### Aspect

The first measurement set both sizes to 35 so that the border box could be measured. The review
rejected those captures because the active area was too small. The plan now measures the grid
pitch at the preset's sizes with `tools/measure_capture_aspect.py`, on renders that differ only in
deflection, screen angles and magnetic correction 0 (`var/librashader-test-runs/step5-medium-flat`,
Vulkan). All 15 picture cases are within 0.08% of the expected ratio.

| Source | Pixels per source line |
| --- | --- |
| 320x224, 320x240, 384x224 | 4.3 to 4.4 |
| 512x384, medium p | 2.86 |
| 640x480, 800x600, 1024x768, interlaced | 2.20, 1.83, 1.43 |

So the progressive cases, up to `H` = 384, have enough rows to resolve every line, and the plan's
rule stands.

### Review

The user's first review found the appearance correct, with thinner scanlines at medium res, and
600 TVL too fine. The presets now use 450 TVL. The user accepted the captures above for step 5.

At the default size of 53, low-res sources fill the screen, and 320x240 and the 384-line and
interlaced medium cases reach past its edges. The user reports that R-Type and Bonanza Bros. look
correct in RetroArch.

librashader matches RetroArch. `jamma-sd` 320x240 and `jamma-med` 320x240 and 512x384 were
screenshotted through RetroArch stable's image viewer (Vulkan, an isolated config, 16:9), and
rendered with librashader at the screenshot's size and 60 fps. The mean absolute difference is
0.48 to 0.62 of 255, and no pixel differs by more than 32. The images are in
`var/retroarch-compare/`.

## Not done

- `display-ybr-filter.inc` is not wired (see Filter wiring).
