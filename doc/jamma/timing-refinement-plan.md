# Arcade timing refinement plan

Status: done. All three steps are complete. This work interrupted
[step 5](step-5-medium-presets.md) of [the JAMMA plan](../JAMMA_TIMING.md) and was done before the
rest of that step, so that the medium captures are taken once.

## Progress

Update this table and the step's checkboxes in the commit that completes the work. A step is
`Done` only when all of its exit criteria are met. Status values: `Not started`,
`In progress`, `Blocked` (say why below the table), `Done`. When all three are `Done`, also set
the refinement row in the progress table of [JAMMA_TIMING.md](../JAMMA_TIMING.md).

| Step | Work | Status | Commit |
| --- | --- | --- | --- |
| R1 | [Pure functions](#step-r1-pure-functions) | Done | `44c5c10e` |
| R2 | [Arcade send](#step-r2-arcade-send) | Done | `ccd3b891` |
| R3 | [Validation and documentation](#step-r3-validation-and-documentation) | Done | `2b5bc649` |

## Goal

Make the pixel clock exactly `factor * dot`, and derive a self-consistent line rate and field
rate from it, without much more arithmetic.

- `OriginalAspectRotated` is accurate and remains a source of truth.
- `OriginalFPS` is accurate to about 2 to 4 decimal places. The timing stays close to it but is
  not pinned to it.
- The pixel clock is kept exact because more of the pipeline depends on it.

Catalog timing profiles do not change.

## Design

The derivation in [JAMMA_TIMING.md](../JAMMA_TIMING.md#timing-derivation) is unchanged through
the clock-factor search. Call its results `lines0`, `dot`, `factor`, `dots` and `clocks`, and
let `h0 = lines0 * fps`. Then, once:

```text
pixel_clock = factor * dot
h_frequency = pixel_clock / clocks
lines       = snap(h_frequency / fps)
field_rate  = h_frequency / lines
```

`snap(n)` is the rounding and minimum already used for `lines0`, except that a progressive
field with an odd `clocks` takes a whole line count:

```text
progressive, clocks even: max(floor(2 * n + 0.5) / 2, ceil(1.04 * h))
progressive, clocks odd:  max(floor(n + 0.5),         ceil(1.04 * h))
interlaced:               max(floor(n) + 0.5,         ceil(1.04 * h - 0.5) + 0.5)
```

The odd-clock rule rounds `n` itself to the nearest whole line, not the half-line result.

- **Whole clocks per field.** Interlaced fields and half-line initial counts already have an
  even `clocks`, and an odd `clocks` takes a whole line count. There is no iteration and no new
  rejection.
- **Not recomputed:** `dot`, `factor`, `clocks` and `pixel_clock`. The factor bounds therefore hold
  exactly for the pixel clock.
- **Computed from the final values:** dots per line (`clocks / factor`), working and output
  widths, native and working field lengths, the texture fit, blanking, sync, porches and
  placement.
- **Published:** `pixel_clock` in record 7 as computed, not as `clocks * h_frequency`; the final
  `h_frequency` in record 9; `field_rate` and `field_rate * TotalSubFrames` in record 10.
  `OriginalFPS` is still the rate at which frames arrive. Double refresh does not apply to the
  JAMMA presets.
- **Blanking limit.** `dot` is limited by `h0`, so the active fraction can exceed 0.84 by the
  rounding of `clocks`. This is accepted.

## Test cases

High monitor (`ARCADE_MONITOR` 2), `ARCADE_INTERLACE` 0, `TIMING_MODE` 0, aspect 4:3. The values
are from a double-precision calculation; tests compute their own expected values in binary32.

| Case | `w`x`H`, fps | factor | `lines0`, `clocks` | Final `lines` | Pixel clock (Hz) | Field rate (Hz) |
| --- | --- | --- | --- | --- | --- | --- |
| Odd clocks, count already whole | 384x224, 59.637405 | 8 | 262, 4039 | 262 | 63,116,883 | 59.6445 |
| Odd clocks, whole snap | 984x876, 60 | 1 | 912, 1171 | 912 | 64,100,571 | 60.0220 |
| Line count moves | 1168x923, 56.955 | 1 | 960, 1390 | 960.5 | 76,026,789 | 56.9449 |
| Minimum holds the count | 1163x923, 56.955 | 1 | 960, 1385 | 960 | 75,701,331 | 56.9354 |

In the 984x876 case, the half-line grid would give 912.5 lines, which an odd clock count cannot
carry. A simulation found no reachable source where the odd-clock rule ends on a count other than
`lines0`, so its other branches are tested directly on the pure function with chosen arguments.

## Requirements for every step

The doc comment and unit test rules, and the closing checklist, are those of
[JAMMA_TIMING.md](../JAMMA_TIMING.md#requirements-for-every-step). They apply to every file a
step touches. In short:

- Every global has a doc comment in the form shown there; every parameter and return is
  described.
- Every pure function in a touched file has a direct unit test: GLSL through the Vulkan harness
  with `SCANLINE_VULKAN_TESTS=1`, Python through `unittest`. Expected values are computed
  independently of the code under test.
- Every step ends with `python scripts/lint_shaders.py --strict-structure`,
  `python scripts/lint_py.py` and `python build.py` passing, and reports checks not run.
- No existing tolerance is loosened. Expected arcade values that change because of this design
  are updated to independently computed ones. Catalog values and output do not change.

Record notes and departures from this plan in a section at the end of this file.

## Implementation steps

### Step R1: Pure functions

Work, in `shaders/include/arcade-timing.inc`:

- Extract `snap()` into a pure function, with an argument that selects the whole-line grid for
  progressive fields. Use it from `arcade_lines_per_field()`, whose results do not change.
- Add a pure function for the refinement block in [Design](#design). It takes the dot clock,
  factor, clocks, fps, field height and scan, and returns the pixel clock, line rate and lines.

Exit criteria:

- [x] `tests/shader_tests/test_arcade_timing_pure_functions.py` and its shader case cover both
      functions.
- [x] Tests cover: interlaced and progressive; even clocks with whole and half results; odd
      clocks with an estimate near a half line, both above and below it, above the minimum; and
      the minimum-height limit binding in both scans.
- [x] Every result gives a whole number of clocks per field.
- [x] Existing `arcade_lines_per_field()` expectations pass unchanged.

### Step R2: Arcade send

Work: in `shaders/include/arcade-send.inc`, apply the refinement after the clock-factor search
and before the sample geometry, so that everything listed under [Design](#design) uses the final
values. Keep the existing input checks and reject a modeled field rate, or field rate times
`TotalSubFrames`, that is not finite and positive. Update the doc comments there and the header
comment of `shaders/send-arcade-timing.slang`, which describe the field rate as `OriginalFPS`.

Exit criteria:

- [x] The reference in `tests/shader_tests/test_arcade_timing_send.py` implements the refinement
      independently, and every [test case](#test-cases) is an accepted case there.
- [x] Records 7, 8, 9 and 10 are consistent with each other and with the final clocks and lines:
      line rate times clocks equals the pixel clock, and field rate times lines equals the line
      rate, within binary32 rounding.
- [x] Progressive, interlaced, both field parities and subframes above 1 are covered.
- [x] A field-fit case at each texture limit still accepts or rejects as the reference does.
- [x] Every rejection still writes an all-zero texture, and `cfetch_timing_valid()` accepts
      every accepted payload.
- [x] No pass other than the arcade send changes.

### Step R3: Validation and documentation

Work: run the checks below, remove "not yet implemented" wording from
[JAMMA_TIMING.md](../JAMMA_TIMING.md), and add a short note to
[the step 3 notes](step-3-arcade-send.md) that the field rate is now modeled.

Exit criteria:

- [x] The full test suite passes with `SCANLINE_VULKAN_TESTS=1`.
- [x] `python build.py` and `python build-trim.py` succeed.
- [x] `arcade/jamma-sd` compiles on RetroArch with Vulkan and D3D12, and with librashader.
- [x] The `jamma-sd` captures are re-rendered. The diagnostic cells are unchanged and each drawn
      border is still within 1% of `OriginalAspectRotated`. A visual review is needed only if
      this fails.
- [x] A test or recorded search shows that catalog timing values are unchanged.
- [x] Both progress tables are updated.

## Decisions

- The pixel clock is exact; the field rate follows from it and is published.
- The line count is re-estimated once from the refined line rate, because real boards can have
  half lines.
- A progressive field with an odd `clocks` snaps to a whole line count. Moving `clocks` to an
  even neighbor was considered and rejected: in simulation it never kept a half line, and it left
  the field rate farther from `OriginalFPS`.
- Baselines need review only if the picture aspect changes by more than the existing 1%.

## Notes

- Step R1: `arcade_refine_timing()` returns the lines per field and writes the pixel clock and
  horizontal frequency through `out` parameters, rather than returning all three. The field rate
  is left to the caller, as Step R2 computes it from the final values.
- Step R1: the odd-clock rule is applied inside `arcade_refine_timing()` from the parity of
  `clocks`, and only to progressive fields. Interlaced callers pass an even `clocks`, as the clock
  search guarantees.
- Step R2: the native texture limit is not isolated. For the arcade clock bounds the pixel clock is
  at most twice the working rate, so a native field above 2^22 samples also exceeds the working
  texture's 2^21 samples. The native-limit cases therefore also overflow the working texture; the
  reference and the send agree on both. Each limit is still tested at its boundary.
- Step R2: the reference compares every record at subframe count 1. Subframe counts above 1 are
  checked by the record consistency test, which compares field rate times subframes.
- Step R2, review fix: the working field is `ceil(working_rate * lines / h_frequency)`, computed
  exactly by `arcade_ceil_ratio()`. A rounded width times lines dropped the last sample near a
  whole count. The send's count is exact for the published `h_frequency`. The reference takes the
  count from the published `h_frequency`, because the GPU's rounding of the pixel clock differs from
  the reference's by a few binary32 ulps. Counts and packed widths are compared exactly; the rate
  and geometry fields keep a relative tolerance.
- Step R3: RetroArch compiles `arcade/jamma-sd` on stable and nightly, with Vulkan and D3D12: 4
  of 4 cases pass. The `jamma` system in `.vscode/retroarch.local.json` uses the Neo Geo core and
  content, as step 4 did. The file is git-ignored.
- Step R3: the librashader CLI renders 18 of 18 cases with the shipped parameters, in
  `var/librashader-test-runs/run-cdr6dj02`.
- Step R3: the 1% border check uses the step 4 configuration: both sizes 35, and deflection,
  screen angles and magnetic correction 0. The drawn border is the bounding box of pixels above
  luminance 0.3. Every 4:3 fixture is within 0.34% of 4:3, in `var/librashader-test-runs/r3-border`.
  Under the shipped deflection the border curves and the box reaches the bezel, so that measure
  does not apply to the shipped renders in `var/librashader-test-runs/r3-shipped`. A visual check
  of one shipped capture showed no faults.
- Step R3, change: the JAMMA preset defaults are 53% for both sizes, from
  `disp/arcade-jamma-flat.json`. The user tuned the values after the first draft, which used 50%.
  The shared `arcade-flat` set stays at 54 for Neo Geo. R-Type overscans on a real CRT and needs
  more size trim, so the tuned TV defaults are the wrong start.
- Step R2: dots per line (`clocks / factor`) is not published. The send uses dots per line only for
  the clock-factor search, which runs before the refinement, so no output needs it.
