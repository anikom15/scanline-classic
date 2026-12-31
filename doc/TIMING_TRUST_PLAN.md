# Timing trust plan: the Timing send is the boundary

Status: proposed, not started.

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
| width, height, full height | Finite and positive |
| interlaced, field | 0 or 1 |
| clocks, clock factor | Finite and positive; factor whole |
| data lengths, packed widths | Whole, 1 or more, below 2^31 |
| placement, raster pattern, sync dimensions, porch end, active top | Finite |
| exception | (0, 0), or a line of 1 or more with its clock delta |
| working width, output width, sample rates, horizontal frequency | Finite and positive |
| pixel rate | Finite and positive |
| subcarrier rate | Finite, 0 or more |
| phase fraction, PAL flag | Finite |

## Design

The verdict must be the same for every texel of the send, so it is computed in the vertex
stage and passed flat. It needs no texture read. The values that records 7 to 9 now
compute in the fragment stage move to the vertex stage with it, so they are computed once.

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

## Order of work

Each step is its own commit and passes its focused tests.

1. Read every consumer, and confirm or extend the guarantee table.
2. Make the Timing send validate, with tests that feed it each bad input. Consumers are
   unchanged, so this step can be reviewed by itself.
3. Remove consumer checks in the sends and includes.
4. Remove consumer checks in the system passes.
5. Remove consumer checks in the display, noise and phosphor passes.
6. Full test suite with `SCANLINE_VULKAN_TESTS=1`, `build.py`, `build-trim.py` and preset
   compilation.

Tests that feed a consumer a bad Timing value move to the send, as in clamp step 6a.

## Constraints

- Rendered results do not change for valid Timing.
- The Timing payload layout and version 1016 do not change.
