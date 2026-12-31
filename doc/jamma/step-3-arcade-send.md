# Step 3: Arcade Timing send

Plan section: [Step 3](../JAMMA_TIMING.md#step-3-arcade-timing-send).

## What landed

- `shaders/send-arcade-timing.slang`: the Arcade General send under the `Timing` name. It writes
  the same 1016 layout as the catalog send, and it is the one pass that reads `OriginalFPS`.
- `shaders/include/arcade-send.inc`: `arcade_send_derive()`, a pure composition of the Step 1
  functions in the plan's order. It applies the shared verdict, `timing_send_valid()`, to its result.
- `shaders/menus/parameters/mab-sys-arcade.inc`: `ARCADE_MONITOR` (0 SD, 1 medium, 2 high) and
  `ARCADE_INTERLACE` (0 never, 1 by source height).
- `shaders/AGENTS.md`: the `OriginalFPS` exception for this pass.
- `tests/shader_tests/test_arcade_timing_send.py`: 2 GPU tests. One compares records 0 to 10 with
  a Python reference for every accepted monitor and class pair, both scan types and both field
  parities. The other checks that each rejection writes zero and fails the cfetch check.
- `tests/shadercases/integration/arcade-producer.frag.in` and `timing-raw-reader.frag`, with
  `compile_arcade_producer()` and `compile_raw_reader()` in `tests/harness/timing_texture.py`.
  The producer compiles the real send fragment, so the harness and the shader cannot drift.

No pipeline uses the pass yet. The send is wired into presets in a later step.

## Later change: the field rate is modeled

The timing refinement ([plan](timing-refinement-plan.md)) changed what this pass publishes. The
pixel clock is now exactly `factor * dot`, and the field rate in record 10 is
`h_frequency / lines` from the refined values, not `OriginalFPS`. The field rate differs from
`OriginalFPS` by the rounding of the line count. The checks above describe the Step 3 state; the
refinement's tests replace the Step 3 reference.

## Choices and deviations

- **The mode rule moved out of the shared verdict.** `timing_send_valid()` no longer checks
  `mode > 0`. Arcade General is mode 0 by plan, so the shared check cannot reject it. The catalog
  send checks its own mode before it calls the verdict. The two `mode` rows of the verdict table
  came out, and the profile-0 rejection stays covered by `test_profile_zero_does_not_crash_producer`.
  That test now also checks that the validity flag is zero. This replaces the separate
  profile-0 texture test that Step 2 added to `test_timing_texture_setup.py`, because the
  split-baseline check requires every test in the package to map to a baseline ID.
- **The clock-factor search has a tie tolerance.** This changes the Step 1 function
  `arcade_clock_factor()`, which was committed in `bb7e1762`. Errors within `ARCADE_CLOCK_TIE` =
  1e-6 are ties, and the smaller factor wins. For 384x224 progressive at 59.637 Hz, every factor
  from 5 to 8 has the same error in exact arithmetic, because `clocks` is an exact multiple of
  505. Float rounding then picked factor 6 on the GPU and factor 5 in the reference. The plan's
  rule, smallest error and then smallest factor, is kept.
- **Porch end is sync plus back porch.** The catalog generator defines the clamp porch end the
  same way (`horizontal_sync_cycles + horizontal_clamp_back_porch_cycles`), so record 6 uses it.
- **Placement is centered, as `get_frameh_state()` does.** `left` is half the blanking and `top`
  is half of the lines left after the active lines. The vertical back porch is derived in Step 1
  but this send does not publish it, because the plan says record 3 follows `get_frameh_state()`.
- **Extra rejections.** The plan does not list these. `ARCADE_INTERLACE` values other than 0 and
  1, `ARCADE_MONITOR` values other than 0 to 2, and fractional `TIMING_MODE` values are
  rejected. `FIELD_ODD` is read as 1 above 0.5 and as 0 otherwise, with no rejection.
  `TotalSubFrames` of zero is rejected, and so is a subframe rate that overflows.
- **Record 0 publishes mode 0.** Consumers are not wired to Arcade General yet, so the texture
  passes the cfetch check but nothing reads it until a later step.

## Checks run

Commands from the repository root. `SCANLINE_VULKAN_TESTS=1` for the GPU runs.

| Check | Command | Result |
| --- | --- | --- |
| Shader lint | `python scripts/lint_shaders.py --strict-structure` | passed, 232 files |
| Python lint | `python scripts/lint_py.py` | no issues in 98 files |
| Build | `python build.py` | build complete |
| Arcade send | `python -m unittest discover -s tests -p "test_arcade_timing_send.py"` | 2 tests, OK |
| Step 1 derivation | `python -m unittest discover -s tests -p "test_arcade_timing_pure_functions.py"` | 23 tests, OK |
| Send verdict and transport | `test_timing_send_verdict.py`, `test_timing_texture_transport.py`, `test_timing_texture_setup.py` | 2, 16 and 16 tests, OK |
| Catalog and split baseline | `test_shader_compilation_presets.py`, `test_parallel_unittest_runner.py` | 11 and 12 tests, OK |
| Full suite, GPU on | `python -m unittest discover -s tests -p "test_*.py"` | 469 tests, OK |

## Open item: the board table does not match

The plan's "Check against known boards" table gives CPS1 384x224 at 59.637 Hz as 504.875 dots,
factor 8 and 4039 clocks. This derivation gives 504.938 dots. With the plan's own rule the exact
tie picks factor 5 and 2525 clocks, and factor 8 would give 4040. The difference in dots is about
0.0125 percent. The aspect, the fps and the line count all match the table, so the table's
figures may have come from another input or an earlier version of the formula. The test reference
and the GPU agree with each other, but neither has been checked against that table. The plan's
note says the board figures are not targets, so this does not block Step 3, but it should be
resolved before Step 7.
