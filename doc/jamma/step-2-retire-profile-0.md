# Step 2: retire old profile 0

Plan section: [Step 2](../JAMMA_TIMING.md#step-2-retire-old-profile-0).

## What landed

- Generator (`scripts/generate_timing_profiles.py`): the mode 0 "unprofiled" cases are gone from
  the direct properties, the accessors (their fallback is now `fallback_value`), the raster
  descriptor, the line ranges, the numerators and denominators, the pixel-clock and subcarrier
  sentinels, and `TIMING_PIXEL_RATIO_LEGACY`. `timing_profile_select()` returns 0 for profile 0
  when `TIMING_MODE` is an integer from 0 to 3, and -1 otherwise.
- Shared shaders: the mode 0 branches are removed from `clamp-math.inc`, `clamp-timing.inc`,
  `frameh-state.inc`, `famicom-raster.inc`, `phase.inc`, `sys-sync-render.inc` and `p64-phase.inc`.
  `timing-send.inc` rejects mode 0 in `timing_send_valid`, so the send writes zero for it.
- Menu: the `TIMING_PROFILE` label now reads "0 Arcade General, pending". The default stays 0,
  because the plan says that default means Arcade General.
- Docs: `TIMING_PROFILES_PLAN.md`, `PARAMETERS.md` and `cfetch/CONTRACT_FETCH_API.md` describe
  profile 0 as reserved for Arcade General and writing no timing until it is sent.
- Tests: consumer and Pseudo64 loops over catalog modes start at 1. The "packaged mode zero"
  cases and the mode 0 expectations are removed or made invalid. Two Pseudo64 experiment
  candidates no longer accept mode 0 (`pseudo64-profile-integers.comp` and the width include).
  The phase reference oracle (`reference-phase.inc`) has no mode 0 branch.

## Checks run

Commands from the repository root. `SCANLINE_VULKAN_TESTS=1` for the GPU runs.

| Check | Command | Result |
| --- | --- | --- |
| Shader lint | `python scripts/lint_shaders.py --strict-structure` | passed, 229 files |
| Python lint | `python scripts/lint_py.py` | no issues in 97 files |
| Build | `python build.py` | build complete (run after the shader edits) |
| Generator and preset tests | `python -m unittest discover -s tests -p "test_generators.py"` | 21 tests, OK |
| Send verdict | `python -m unittest discover -s tests -p "test_timing_send_verdict.py"` | 2 tests, OK |
| Profile 0 through the real send and reader | `python -m unittest discover -s tests -p "test_timing_texture_setup.py"` | 17 tests, OK |
| Full suite, GPU on | `python -m unittest discover -s tests -p "test_*.py"` | 467 tests, OK, 1 skipped |

The full suite ran before the last test edit. The profile 0 texture test was added after that run
and passed when run on its own. It renders through the real send shader and checks the reader's
validity flag: the texture for mode 0 is rejected and the texture for mode 1 is accepted. It does
not read the raw send texels, so "the send writes zero" is checked through the reader. The build also ran before the test-only edits.

## Deviations from the plan's wording

- The plan says `send-timing.slang` rejects mode 0. The rejection is in `timing_send_valid`,
  which `send-timing.slang` calls. The function is tested directly, so the rule is checked without
  the caller. The send shader is unchanged from its committed form.
- The plan's Step 2 text says the menu default of 0 "now means Arcade General". Profile 0 is
  reserved but not sent until Step 3, so the menu label says "pending". Nothing is sent for
  profile 0 in the meantime.
- `timing_profile_line_standard` keeps its case 0 value of 525 and `timing_profile_reference_clock_hz`
  keeps 0.0. Both are Arcade General values in the plan's table, not mode 0 special cases.
- `sys-sync-render.inc` had a mode 0 phase offset and an approximate blanking window. The plan
  lists sync among the paths to remove, so both are removed. Sync now comes only from the
  declared sync dimensions.
- The Pseudo64 experiments were changed only as far as needed: the width include skips profile
  0 and the profile-integer candidate drops its legacy mode 0 block.

## Open

- Dead `if (mode == 0)` branches remain in `tests/shader_tests/consumer_precision/test_consumer_deskew_clamp.py`
  (around lines 215 and 298). The tests never reach them, and they were not removed in this step.
- Historical records keep the old wording: `doc/cfetch/CONTRACT_FETCH_LEGACY_REMOVAL_INVENTORY.md`
  and `doc/clamp/IMPLEMENTATION_LOG.md`. They are not updated.
- The `NEWS` entry for the profile 0 break belongs to Step 7, as the plan states.

## Correction made in Step 4

Three mode 0 paths were missed here, although the exit criterion was ticked. Arcade General
showed them as a broken picture:

- `display-beam-frame.inc` used a source width of 1 and no centering unless the mode was above 0.
- `framev.slang` took the field from `FrameCount` in mode 0.
- `frameh-fetch.slang` carried the dot phase from line to line in mode 0.

All three are removed. See [the Step 4 notes](step-4-sd-presets.md).
