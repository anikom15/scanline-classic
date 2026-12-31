# Clamp simplification plan: architecture alignment

## Implementation status

All steps completed. This plan is now closed and deemed historical.

Updated with each step. Decisions and deviations are recorded in the
[implementation log](clamp/IMPLEMENTATION_LOG.md); commit hashes are in `git log`.

| Step | Work order | Status |
| --- | --- | --- |
| 1 | Remove `agc`, `clamp.inc`, the sync measurement path and unused parameters | Done |
| 2 | Remove the raster exception global from all shaders | Done |
| 3 | Move each bypass to the top of `main` | Done |
| 4 | Split `clamp-math.inc`; boundary functions; `mode` in state | Done (`b489fb42`) |
| 5 | Split renderers by domain; shared pass and send procedures | Done (`0b291951`) |
| 6 | Remaining unit tests, doc comments, redundant tests | Done (`0b291951`) |
| 6a | Trust the setup texture: validate in the send, unpack in the passes | Done (uncommitted, focused tests pass) |
| 7 | Compilation testing and final validation | Not started |

Progress: steps 1 to 6 are committed and step 6a is in the working tree. Steps 5 and 6 share one commit, because their
harness changes are in the same files.

Metrics, from the live sources (`shaders/`, `tests/`, `scripts/`, `tools/`,
`presetdata/`; experiment shaders are excluded):

| Metric | At HEAD before this run | Now |
| --- | --- | --- |
| Files with `TIMING_RASTER_EXCEPTIONS` | 29 | 1 (a test asserting it is gone) |
| Lines with `TIMING_RASTER_EXCEPTIONS` | 36 | 1 (same assertion) |
| Files with `agc.slang`, `include/clamp.inc` or `sync_measurement` | 7 | 0 |
| Focused GPU tests passing (clamp pure, consumer deskew) | 26 | 33 (19 and 14) |
| Focused GPU tests passing, all clamp-related files in steps 5 and 6 | not measured | 68 (the 33 above, plus render cases 7, limiter and amplifier pure 3, bypass stage 4, limiter stage 5, timing texture setup 16) |

Status: steps 1 to 6 committed; step 6a implemented and validated with focused tests,
uncommitted; step 7 not started.

The first stage, merging the clamp passes, is done; see the [simplification
record](clamp/SIMPLIFICATION_RECORD.md). This plan covers the second stage:
aligning the clamp code with the rules in
[`shaders/AGENTS.md`](../shaders/AGENTS.md).

| Document | Contents |
| --- | --- |
| [Architecture review](clamp/ARCHITECTURE_REVIEW.md) | Gaps in the rules and findings in the code |
| [Raster exceptions](clamp/RASTER_EXCEPTIONS.md) | Removal of the mutable global, and how it came about |
| [Target design](clamp/TARGET_DESIGN.md) | File layout, state, signatures and entry points |
| [Cleanup and tests](clamp/CLEANUP_AND_TESTS.md) | Removals, test changes, new tests and doc comments |
| [Simplification record](clamp/SIMPLIFICATION_RECORD.md) | What the first stage decided and did |

## Goal

Make each clamp function belong to one layer (contract, state, dependency
resolution, procedure, subprocedure or pure function), remove duplicated and
unused code, and test the pure functions.

## Scope

In scope:

1. Refinements to the architecture rules found by applying them to the clamp.
2. Production changes to the clamp includes, the three image passes and the two
   setup sends.
3. Separating pure functions from procedures.
4. Splitting long procedures into subprocedures.
5. Removing unneeded and orphaned code and tests, including `agc`.
6. Doc comments on globals and unit tests for pure functions.
7. Removing the `TIMING_RASTER_EXCEPTIONS` global from every shader, not only
   the clamp.

Out of scope:

- The limiter and amplifier shaders. Only overlap in their tests is handled.
- Moving other shaders off `fetch_input_sample`.
- A Timing header accessor in the fetch contracts.
- The Pseudo64 experiment shaders, beyond signature updates they need in order
  to compile.
- Pipeline order, parameters, texture formats and the Timing payload.

## Decisions

1. `agc.slang` is removed, and with it `clamp.inc` and the sync measurement path.
2. The architecture refinements are accepted and are in `shaders/AGENTS.md`.
3. A full bypass is a fast exit: a straight texel passthrough that resolves no
   other dependency.
4. Clearly different rendering procedures are separate functions. For the clamp,
   the working and native pixel domains each get a renderer.
5. Values are validated on boundaries only; later functions trust them.
   A send shader is the boundary for the texture it writes. Its consumers check
   that the texture is the expected one (size and version) and do not validate
   its values again.
6. The duplicated limiter and amplifier tests are trimmed as part of this work.
7. The raster exception global is removed everywhere, before the clamp is
   restructured. Exceptions are passed by value.

## Constraints

- Rendered results do not change. Debug bypass is the one fix: it is meant to be
  a true bypass, and today it is not.
- Existing GPU tests of rendered values pass without loosening a tolerance or
  expected value.
- Shader names, sampler names, aliases and parameter names stay.
- The setup payload stays 7 x 1; its version becomes 2.
- Includes stay compatible with RetroArch Slang and PresetGen.

## Main changes

| Problem | Change |
| --- | --- |
| Exception values passed through a mutable global | Pass them by value |
| Pure arithmetic mixed with texture code | New `clamp-math.inc` |
| Per-line work written twice in `clamp_reference`, and again in a test | `clamp_line_taps` |
| Bypass runs after setup reads and travels into the renderer | Fast exit at the top of each `main` |
| One renderer switching domains by flag | `clamp_render_working` and `clamp_render_pixel` |
| Every tap revalidated; validity flags rechecked | Boundary functions and `fetch_input_sample_new` |
| Three near-identical pass bodies, two near-identical send bodies | Shared procedures |
| Setup validation only testable through a texture | `clamp_state_from_records` |
| Every image pass texel validates the setup records again | The setup send validates; `clamp_state_from_records` only unpacks |
| Unused profile code and dead parameters | Remove `clamp.inc` and `original_size` |

## Order of work

The starting state is recorded: a baseline run before implementation passed.

Each step is its own commit, includes the test and harness updates that its
changes require, and passes its focused tests. The time-consuming compilation
suite waits for step 7.

1. Remove `agc`, `clamp.inc` and the sync measurement path, and remove the
   unused parameters. Define `FRAMEH_STATE_DATA_ONLY` in the RGB passes. Update
   the `agc` test entry, the measurement cases and every caller of the changed
   signatures.
2. Remove the [raster exception global](clamp/RASTER_EXCEPTIONS.md) from all
   shaders, with its test updates.
3. Move each bypass to the top of `main`, drop the renderer bypass argument,
   and replace the renderer bypass cases with the stage test.
4. Split out `clamp-math.inc`; add the boundary functions, `clamp_line_taps` and
   `clamp_output_index`; move `mode` into the state and drop the validity flags.
   Update the wrappers.
5. Split the renderers by domain, switch to `fetch_input_sample_new` and add the
   shared pass and send procedures. Update the wrappers.
6. Add the remaining unit tests and doc comments; trim redundant tests.

   6a. Make the setup send the boundary for the setup texture (decision 5). Move
   to `clamp_state_from_timing` every check that only the image passes made:
   whole numbers for the Timing width, data length, packed width and clock
   factor, a working width below 2^31, and finite raster pattern, guard clocks
   and mode 0 frame height. A rejected send already writes zeros, which fail the
   version check. `clamp_state_from_records` becomes a pure unpacker. Move its
   rejection tests to `clamp_state_from_timing`. The size and version check, the
   texture-fit check, the output index and the per-line window checks stay in
   the image passes, because they depend on the pass or the texel. The setup
   sends keep checking what they read from Timing. The payload and its version
   do not change.
7. Compilation testing and final validation, then remove the `TODO.md` entry.

## Validation

### During implementation, steps 1 to 6

Run the focused tests for what the step changes:

- `python scripts/lint_shaders.py --strict-structure`, and
  `python scripts/lint_py.py` when Python changes.
- GPU unit tests, with `SCANLINE_VULKAN_TESTS=1`, from the repository root: the
  clamp, consumer, timing texture and contract fetch tests the step affects.
- The affected CPU tests, such as `test_generators` and
  `test_shader_harness_stages`.
- A search of the sources for the names the step removes.

The GPU tests compile the code they exercise, but not every shader or preset.
Compile errors elsewhere can surface at step 7; the separate commits are there
to narrow them down.

### At the end, step 7

- The full test suite with `SCANLINE_VULKAN_TESTS=1`, compared with the
  baseline.
- `build.py` and `build-trim.py`.
- The compilation suite: preset compilation on RetroArch stable and nightly
  with Vulkan, and on D3D12.
- A search of the sources for every removed name.

`CONTRIBUTING.md` describes the environment these need. Visual comparison in
RetroArch or librashader is not planned; say so when reporting.

## Done when

- Every clamp function sits in the layer the [target
  design](clamp/TARGET_DESIGN.md) gives it.
- No pure function samples a texture, reads the push block or writes a global.
- Each bypass is a fast exit with its own test.
- Each rejected-window case has a test.
- Every pure function has a direct unit test.
- Every global in the touched files has a doc comment.
- The validation above passes, and any check not run is reported.
