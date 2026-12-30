# Clamp architecture review

Review of the architecture rules in
[`shaders/AGENTS.md`](../../shaders/AGENTS.md) and of the clamp code against
them. It supports the [alignment plan](../CLAMP_SIMPLIFICATION_PLAN.md).
Findings come from reading the source at `6a557bee`; nothing was run.

## Scope of the code reviewed

| File | Role |
| --- | --- |
| `include/clamp-render.inc` | `ClampState`, window arithmetic, texture reads, renderer |
| `include/clamp-timing.inc` | State from Timing values; state from the setup send |
| `include/clamp.inc` | State from profile contract functions |
| `include/display-clamp-setup.inc` | Setup send producer and record packer |
| `include/cfetch-display-clamp-setup.inc` | Setup send fetch contracts |
| `send-display-clamp-setup.slang`, `send-display-rgb-vga-clamp-setup.slang` | Setup sends |
| `display-clamp-rgb.slang`, `-rgb-vga.slang`, `-ybr.slang` | Image passes |
| `agc.slang` | In no pipeline; to be removed |

The limiter and amplifier were changed by the simplification but are not clamp
code. They are out of scope except where their tests overlap clamp tests.

## Part 1: the rules

The hierarchy (contracts → state → procedures → subprocedures → pure functions)
fit the clamp, but had the gaps below. The refinements were accepted and are now
in `shaders/AGENTS.md`, which holds the authoritative wording.

| # | Gap | Rule added |
| --- | --- | --- |
| R1 | Dependency resolution was listed in `TODO.md` but not in the rules. | Dependency resolution step |
| R2 | "Procedure" and "pure function" had no testable definition. | Purity |
| R3 | "No ambient globals" did not forbid passing values through a mutable global, which 16 files do with `TIMING_RASTER_EXCEPTIONS`. | No mutable globals |
| R4 | Nothing said who may read the push block. | Push constants |
| R5 | Renderer failure output was unspecified. | Diagnostics |
| R6 | A full bypass could depend on setup and validity checks. | Fast exits |
| R7 | Different renderers could be merged behind flags. | Separate procedures |
| R8 | Values were validated again in every function they passed through. | Validate on boundaries |

R3 was first proposed as a rule permitting the global. That accepted a
workaround as design. The global is instead removed across the repository; see
[raster exceptions](RASTER_EXCEPTIONS.md).

## Part 2: findings in the clamp code

### Structure

| # | Finding |
| --- | --- |
| C1 | `clamp-render.inc` mixes the state struct, pure arithmetic, texture subprocedures and the renderer. |
| C2 | `clamp_reference` does line lookup, window calculation, validation, tap selection and texture reads in one body, with every step written twice (current and previous line). |
| C3 | `send-clamp-safety.frag` re-implements the per-line steps of `clamp_reference`, because no function returns a line's window and taps. |
| C4 | `clamp_read_setup` fetches, validates, unpacks, writes the exception global and checks texture fit. The validation and unpacking cannot be tested without a texture. |
| C5 | `clamp_sample_components` takes 11 arguments and mixes validity, bounds and bypass with rendering. |
| C6 | `mode` travels beside `ClampState` although the setup record stores both together. |

### Bypass, separation and validation

| # | Finding | Rule |
| --- | --- | --- |
| B1 | Bug: debug bypass is meant to be a true bypass, but it reads the setup first, so it shows magenta on a bad setup and zeroes texels outside the data. | R6 |
| B2 | The bypass flag travels into the renderer, which picks a validity field by it. | R6 |
| S1 | `pixel_domain` switches two different position and line-range calculations inside one renderer. | R7 |
| S2 | `sync_measurement` switches the reference to a different window. Only `agc` uses it. | R7 |
| V1 | Every tap goes through `fetch_input_sample`, which converts the stride and limit and clamps the index and texel again. | R8 |
| V2 | `ClampState` carries `valid` and `texture_fits` flags that later functions test again. | R8 |
| V3 | `clamp_sample_window` returns a NaN pair for failure, which the caller detects with `isnan` before further window checks. | R8 |

The boundaries for the clamp are: reading Timing, reading the setup send,
checking texture fit, computing a line's sample window and computing the output
index. The send and its consumer are separate boundaries, so both validate.

### Duplication

| # | Finding |
| --- | --- |
| D1 | `display-clamp-rgb` and `-rgb-vga` differ only in the name, one input comment and `pixel_domain`. |
| D2 | All three image passes repeat the debug option handling, setup read and magenta fallback. |
| D3 | The two setup sends differ only in the `native_pixel_domain` argument. |
| D4 | `clamp_state` (`clamp.inc`) and `clamp_state_from_timing` build the same state two ways. |

### Unused or misplaced dependencies

| # | Finding |
| --- | --- |
| U1 | The RGB passes include `clamp.inc` and call nothing in it. This pulls profile, carrier and phase contracts into two shaders that read a send. |
| U2 | `clamp_active_left` ignores `source_width`. That keeps `original_size` alive through three function signatures and the `OriginalSize` push constant of both RGB passes. The YBR pass passes `vec2(0.0)`. |
| U3 | The wrappers `clamp_sample` and `clamp_ybr_sample` only supply a channel mask. |
| U4 | With U1 fixed, `agc` is the only user of `clamp.inc`, `clamp_state` and the `sync_measurement` path. |
| U5 | `ClampState.clock_factor` is not read by the renderer. It is setup-record data only. |

`agc` is marked experimental, is in no pipeline, selects its timing mode from
`OriginalFPS` (which the invariants forbid) and builds clamp state its own way.
It is to be removed, which also resolves D4, S2 and U4.

### Consistency and documentation

| # | Finding |
| --- | --- |
| K1 | The RGB passes declare their own UBO; the YBR pass and sends use `mvp-ubo.inc`, which also provides the non-compatible UBO path. |
| K2 | No doc comments: `clamp-timing.inc`, `display-clamp-setup.inc` and the globals of both setup sends. |
| K3 | No direct unit test: `clamp_state_from_timing`, `clamp_state_set_texture_fit`, and the setup record pack and unpack. |

## What already conforms

- The setup values come from a send and are read through fetch contracts.
- `ClampState` is passed explicitly to the renderer.
- The window helpers are already free of texture reads.
- Stage entry points are in `.slang` files and reusable code in `.inc` files.

## Noted, not changed

- `display_clamp_setup_from_timing` reads the Timing header and layout with raw
  `texelFetch` calls, as several consumers do. A header accessor belongs to the
  timing contract work.
- The amplifier's `apply_display_yc_amp` reads `config` directly, and its
  sharpener bypass shares a `main` with the sharpening path.
- `fetch_input_sample` has users in about 20 other files. Moving them to the
  validated form is separate work.
