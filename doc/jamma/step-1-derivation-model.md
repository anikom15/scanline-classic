# Step 1: derivation model

Plan section: [Step 1](../JAMMA_TIMING.md#step-1-derivation-model).

## What landed

- `shaders/include/arcade-timing.inc`: the pure derivation. It takes explicit arguments and reads
  no texture or push constant. It has 26 functions and the constants from the plan's Constants
  table.
- `tests/shadercases/integration/arcade-timing-pure-functions.frag.in`: the harness. Each output
  texel evaluates one record: an operation code and up to 15 arguments.
- `tests/harness/presentation_filter.py`: `compile_arcade_timing_pure_functions()`, which compiles
  the harness the same way as the other pure-function harnesses.
- `tests/shader_tests/test_arcade_timing_pure_functions.py`: 23 tests.

No preset or pass uses the include yet, so rendered output of existing presets is unchanged.

## Checks run

Commands, from the repository root, with `SCANLINE_VULKAN_TESTS=1` set:

| Check | Command | Result |
| --- | --- | --- |
| Focused GPU tests | `python -m unittest discover -s tests -p "test_arcade_timing_pure_functions.py"` | 23 tests, OK |
| Shader lint | `python scripts/lint_shaders.py --strict-structure` | passed, 229 files |
| Python lint | `python scripts/lint_py.py` | no issues in 96 files |
| Build | `python build.py` | build complete |

Not run: the full test suite and `build-trim.py`. Step 1 changes no shared contract, generator or
pipeline wiring, so the plan's broader gates belong to Step 7.

## Coverage against the exit criteria

- Every function in the include has at least one direct test. The composed tests also exercise
  the functions in the order the send will use them.
- The 12 board sources give the listed lines, clock factor and clocks per line. The dots per
  line agree within 0.1; see deviation 2.
- The half-line case is tested directly: with the nearest whole count odd (401 and 400.5), the
  even count is chosen; with it even (402), that count is kept.
- Odd interlaced heights (5 and 6 lines) give the field heights and active lines of both parities.
- The field-fit tests cover the working counts 2^20, 2^20+1, 2^21 and 2^21+1, and the native counts
  2^22 and 2^22+1, with packed width, rows and result. The row boundary is tested at packed width 128.
- Every cell of the preset boundary table is a test case, including rows 431 to 1057 that the
  plan lists only in its acceptance criteria.
- Every rejection the math can detect has a test: source height above 1056, class above monitor,
  SD field above 300, TIMING_MODE above 3, no clock factor, and field fit.

## Deviations and decisions

1. **Clock-factor error form.** The plan writes `error = |clocks / exact - 1|`. The shader computes
   `abs(whole - exact) / exact`. In exact arithmetic these are equal. On the GPU they are not: a
   divide is not correctly rounded, so an exact count such as 400 / 400 can come out a few ulps
   from 1. The first version of the shader picked factor 7 for a dot clock where factors 4 to 8 all
   have zero error. Taking the deviation before the division gives an exact zero for every exact
   count. The Python reference in later steps must use the same form, or factor ties will differ.

2. **Board dots differ slightly.** The plan's dots column differs from the derived values by up to
   0.06 (Midway T-unit: 476.19 against 476.25). The plan rounds its fps values; the tests use the
   fps from the visual baseline table where it gives one, for example 59.637405 for CPS1. Lines,
   clock factors and clocks per line match the plan exactly, and those are the values the send
   depends on. The dot tolerance is 0.1.

3. **Test form.** The plan's test file is a Python `unittest` module, but the functions are GLSL,
   so the file runs them through the Vulkan harness, as `test_clamp_pure_functions.py` and
   `test_limiter_amp_pure_functions.py` do. Without `SCANLINE_VULKAN_TESTS=1` the tests skip. The
   expected values are hand derivations stated in each test, or rows of the plan's tables.

4. **Rejection values for invalid inputs.** The plan does not say what the functions return for
   invalid arguments, so the choices are: content class -1 (for a height outside 0 to 1056 or a
   timing mode outside 0 to 3); monitor acceptance false for a monitor outside 0 to 2; scan
   interlacing false for the same; clock factor 0 with 0 clocks when no factor fits; packed width 0
   when no width fits; field fit false in that case. The send in Step 3 writes the all-zero
   texture for any of these.

5. **Factor search bound.** The clock-factor search stops at factor 256 (`ARCADE_MAX_CLOCK_FACTOR`)
   or at the first factor above twice the working rate. Arcade dot clocks give factors of about 2 to
   16, so the bound is not reached for any realistic source. A dot clock below about 1 MHz would
   need a larger bound and is reported as no factor.

6. **Vertical back porch can go negative.** `floor(min(15, 0.6 * (lines - h - 3)))` is negative when
   `lines - h - 3 < 0`. Lines are at least `1.04 h`, so this needs `h` below about 75 lines, which no
   arcade source reaches. The function does not clamp it, so it matches the plan's formula. Step 3
   should decide whether the send rejects such a field.

7. **Binary32 constants.** `1.04` is stored as 1.03999996 in binary32. For field heights up to 1056,
   the rounded product `1.04 * h` never lands within binary32 error of a whole number that it does
   not already match in decimal, because `1.04 h` has two decimal places. The ceiling therefore
   agrees with decimal arithmetic at every field height the derivation accepts.

8. **Test input precision.** A binary32 value cannot hold 2^30 + 1 (the spacing above 2^30 is 128).
   The packed-width test uses 2^30 + 128, the next representable value, for the rejected case.

## For Step 3

- The send should compute the clock factor and field values from these functions, and write the
  all-zero texture for each rejection listed in the plan's Send contract.
- Decide whether a field below about 75 lines should be rejected (deviation 6).
- The Python reference, if one is added for factor ties, must use the error form in deviation 1.
