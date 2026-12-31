# Removing the raster exception global

Part of the [alignment plan](../CLAMP_SIMPLIFICATION_PLAN.md), and its first
code change. It reaches well beyond the clamp: every pass that reads raster
geometry from the Timing send writes a global so that the raster functions can
read it back. The design is poor enough that the clamp is not aligned around it.

## What it does today

A raster exception is one line whose clock count differs from the rest, held as
`(line, delta)`. The raster functions do not take that pair. They take a span
`(start, count)` and look the pair up in `TIMING_RASTER_EXCEPTIONS`, a mutable
global generated from the profile data.

1. The build writes the catalog into the array. It has two entries,
   `(259, -4)` and `(18, 4)`, used by four SFC modes.
2. `send-timing` looks up the selected pair and stores it in the Timing texture.
3. A consumer fetches the pair, overwrites slot 0 of the catalog with it and
   passes the span `(0, 1)`.
4. The raster function reads slot 0.

The value goes from table to texture to table. The signatures hide that step 3
must run before step 4. In the wrong order, the function silently reads whatever
slot 0 holds, which in the generated include is the SFC NTSC exception.

## How it came about

Reconstructed from the git history. The commit messages record no reason for
any step, so the motives below are inferred.

| Date | Commit | State |
| --- | --- | --- |
| 2026-11-28 | `04aaf61e` | A `const` catalog indexed by a span. Every pass derived its descriptor from the compiled-in profile data, so this was a sound design. |
| 2026-12-09 | `97259337` | Send shaders began carrying the pair in a texture. The raster functions still took a span, so consumers declared a one-slot array of the same name, `TIMING_RASTER_EXCEPTIONS[1]`, and wrote the pair into it. |
| 2026-12-22 | `748e2de1` | `const` was removed from the catalog so consumers could overwrite slot 0 of the real table. A generator test was added that requires it to stay writable. |
| 2026-12-27 | `18100783` | `cfetch_timing_frameh_state` began returning the span `(0, count)`, leaving the `exceptions.x = 0` rebasing with nothing to do. It is still there. |

The mistake was in step two: the transport changed and the interface did not.
Each later step preserved the shim, the last by making it a tested requirement.

The first version of this plan repeated the error by proposing the global as a
sanctioned exception in `shaders/AGENTS.md`. That rule has been withdrawn.

## Target

Pass the exception by value:

| `ivec2 exception` | Meaning |
| --- | --- |
| `(line, delta)`, line ≥ 1 | One exception line |
| `(0, 0)` | No exception |
| `(-1, 0)` | Uniform geometry, as now |
| `(-2, 0)` | Invalid descriptor, as now |

- `TIMING_RASTER_EXCEPTIONS`, every write to it and every span rebasing go.
- Raster functions replace their loops with one test of `exception`, and become
  pure.
- `timing_profile_raster_descriptor` returns the pair directly.
- `FrameHState`, `ClampState` and the other state structures hold `exception`.
- `cfetch_timing_frameh_state` also takes record 6, which already holds the
  pair, and rejects a count above one. Consumers then need no second fetch.
- `cfetch_timing_raster_exception` and `cfetch_timing_exception` are removed
  once nothing calls them.

The Timing payload and its version do not change. Removing its unused exception
tail is separate work.

### One exception per field

Consumers already reject more than one, but the generator accepts any number of
line overrides. The generator must reject a second override for the same mode,
scan and field, so that the limit is checked at build time. A future raster that
needs two lines means revisiting this design.

## Affected code

| Area | Files |
| --- | --- |
| Writers (16) | `display-cv`, `display-rgb-filter`, `display-rgb-vga-filter`, `display-ybr-filter`, `display-yc-demod`, `frameh-fetch`, `noise-dac`, `noise-trace`, `noise-txrx-dsp`, `noise-txrx-iq`, `noise-txrx-pixel`, `sys-sync`, `sys-ybr-yc`, `sys-ybr-yc3-pixel`, `sys-yc`, `include/clamp-timing.inc` |
| Raster functions | `raster-mapping.inc`, `p64-raster.inc`, `display-raster-timing.inc`, `timing-raster.inc` |
| State and transport | `cfetch-timing.inc`, `frameh-state.inc`, `famicom-raster.inc`, `display-ycc-frame.inc`, `timing-send.inc`, `send-timing`, `display-clamp-setup.inc` |
| Pass-through | `clamp-render.inc`, `display-rgb-filter.inc`, `display-ybr-filter.inc`, `noise-dac-render.inc`, `noise-render.inc`, `sys-sync-render.inc`, `sys-yc3-pixel-render.inc`, `famicom-rgb`, `famicom-special` |
| Generator and lint | `scripts/generate_timing_profiles.py`, `scripts/lint/rules.py` if include names change |
| Tests | `test_generators.py`, `test_contract_fetch_api.py`, the harnesses in `tests/harness/`, wrappers in `tests/shadercases/`, and experiment shaders that include production raster code |

Search again before starting; this list comes from a name search.

### A latent bug this fixes

`famicom-rgb` passes the fetched pair where a span is expected. With the current
profiles its modes have no exception, so the pair is `(0, 0)` and nothing shows.
With a real pair, the count would be the clock delta. Passing by value makes the
call correct. This comes from reading the code; it has not been reproduced.

## Order

1. Add the generator limit and its test.
2. Change the descriptor, raster functions, state structures and all callers
   together. The interface cannot change in part.
3. Invert the generator assertion: the include must declare no mutable global.
4. Remove the unused fetch accessors and update `CONTRACT_FETCH_API.md`.

## Validation

This is one step of the plan. Run the raster, Timing and consumer GPU tests with
the change. Because nearly every pass is touched, the builds and the compilation
suite in the plan's final step are what confirm the rest.

- Raster results are unchanged, including the four SFC modes on the exception
  line, the lines beside it and both fields.
- No occurrence of `TIMING_RASTER_EXCEPTIONS` remains outside historical
  documents.
