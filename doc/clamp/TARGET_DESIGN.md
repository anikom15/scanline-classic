# Clamp target design

Target layout and signatures for the [alignment
plan](../CLAMP_SIMPLIFICATION_PLAN.md). Finding numbers such as C2 refer to the
[architecture review](ARCHITECTURE_REVIEW.md). Nothing here has been compiled.

Apart from fixing the full bypass, rendered results must not change. No shader
or parameter is renamed. This design assumes [raster
exceptions](RASTER_EXCEPTIONS.md) are already passed by value: `ClampState`
holds `ivec2 exception`, and nothing writes a global.

## Files

| File | Layer | Contents |
| --- | --- | --- |
| `include/clamp-math.inc` (new) | Pure | `ClampState`, constants, window and tap arithmetic |
| `include/clamp-timing.inc` | Boundary | State construction, record unpacking, storage check, setup read |
| `include/clamp-render.inc` | Render | Texture subprocedures and the two renderers |
| `include/display-clamp.inc` (new) | Procedure | Shared image pass, one per domain |
| `include/display-clamp-setup.inc` | Producer | Record packer and shared send procedure |
| `include/cfetch-display-clamp-setup.inc` | Contract | Version 2; record 5 holds the exception pair |
| `include/clamp.inc` | — | Removed with `agc` |

### Include dependencies

| Include | Includes directly | For |
| --- | --- | --- |
| `clamp-math.inc` | `common.inc`, `raster-mapping.inc`, `random.inc`, `fp32x-scaling.inc` | Raster arithmetic and the walk |
| `clamp-timing.inc` | `clamp-math.inc` | `ClampState`, which it constructs and returns |
| | `dsp.inc` | `DSPStorage` |
| | `cfetch-timing.inc`, `contract-storage.inc` | `FrameHState`, texture fit |
| | `cfetch-display-clamp-setup.inc` | Setup records |
| `clamp-render.inc` | `clamp-math.inc`, `dsp.inc` | State, taps, texel fetch |
| `display-clamp.inc` | `clamp-timing.inc`, `clamp-render.inc` | Setup read, renderers |
| `display-clamp-setup.inc` | `clamp-timing.inc` | State from Timing |

`clamp-timing.inc` and `clamp-render.inc` do not include each other. Every
include lists its direct dependencies above its guard, so consumers need no
particular include order. The one ordering rule is that a shader defines
`FRAMEH_STATE_DATA_ONLY` before its first include.

## State and constants

```glsl
const vec4 CLAMP_DIAGNOSTIC = vec4(1.0, 0.0, 1.0, 1.0);
const vec4 CLAMP_MASK_RGBA = vec4(1.0);
const vec4 CLAMP_MASK_YBR = vec4(1.0, 1.0, 1.0, 0.0);
```

`ClampState` gains `int mode` (C6) and loses `valid` and `texture_fits` (V2): a
state that exists is valid. `clock_factor` stays, because the setup record
carries it. Storage is described by the existing `DSPStorage` from `dsp.inc`.

## Boundaries (`clamp-timing.inc`)

Each returns false, or validated values that are not checked again (R8). The setup
send is the boundary for the setup texture, so the image passes do not validate the
records.

| Function | Kind | Work |
| --- | --- | --- |
| `clamp_state_from_timing(..., out state)` | Pure | Validates everything the setup texture will hold and builds the state |
| `clamp_state_from_records(records[7])` | Pure | Unpacks the setup records (C4); no checks |
| `clamp_storage(state, source_size, output_size, out storage)` | Pure | Texture fit; replaces `clamp_state_set_texture_fit` |
| `clamp_read_setup(setup, setup_size, source_size, output_size, out state, out storage)` | Dependency resolution | Size and version check, seven fetches, unpack, storage check |

`clamp_storage` converts `data_length` and `packed_width` to integers once, with
the rounding `fetch_input_sample` uses now, so indices do not change. The record
order stays owned by `display_clamp_setup_record`; a round-trip test keeps the
packer and unpacker together.

## Pure functions (`clamp-math.inc`)

| Function | Change |
| --- | --- |
| `clamp_walk`, `clamp_choose_sample`, `clamp_sample_taps` | Moved unchanged |
| `clamp_horizontal_window` | Drops `sync_measurement` |
| `clamp_active_left(state, line)` | Drops `mode` and `source_width` (U2) |
| `clamp_in_vertical_sync(state, line)` | Drops `mode` |
| `clamp_sample_window(..., sample_range, out window) -> bool` | Takes the line's sample range instead of `pixel_domain`; applies the data-length and empty checks (V3) |
| `clamp_line_taps(state, line, sample_range, frame, count, out window, out taps) -> bool` | New: one line's validated window and taps (C2, C3) |
| `clamp_output_index(state, storage, pixel, out index) -> bool` | New: false outside the stored data (C5) |
| `clamp_horizontal_count(raw)` | New: rounds and bounds the debug value |
| `clamp_pixel_line_range(state, line)`, `clamp_working_line_range(state, line, out range)` | As built: replace the domain-flag function `clamp_sample_range`, so no renderer takes a flag |
| `clamp_previous_line(line)` | As built: line 0 uses line 1 |

With the exception passed by value, the raster functions they call are pure too.

Setup record 5 changes from the span and pair to `(line, delta, 0, 0)`. Its
meaning changes, so the setup version becomes 2; the size stays 7 x 1.

## Rendering (`clamp-render.inc`)

Indices and taps arriving here are validated, so every read uses
`fetch_input_sample_new` (V1).

| Function | Work |
| --- | --- |
| `clamp_read_samples(source, storage, taps)` | Average of the tapped samples; takes `DSPStorage` |
| `clamp_render_working(source, storage, state, index, frame, count, mask)` | Working-domain position and line ranges, then subtract |
| `clamp_render_pixel(...)` | The same for the native pixel domain |
| `clamp_line_pair_reference(source, storage, state, line, range, previous_line, previous_range, frame, count, out reference)` | As built: the subprocedure both renderers call. Calls `clamp_line_taps` for both lines and reads only when both are accepted |

As built, each renderer finds its position and line ranges, calls
`clamp_line_pair_reference`, then subtracts the masked reference from
`fetch_input_sample_new`. Neither takes a domain flag.

The two renderers differ only in how they find the line and its sample ranges
(S1). Each does that, then calls `clamp_line_taps` for the current and previous
lines, and only when both succeed calls `clamp_read_samples` twice. No texel is
read for a rejected pair, as now. There is no `pixel_domain` or `bypass`
argument, and `clamp_sample`, `clamp_ybr_sample` and `clamp_sample_components`
go (U3).

### Rejection results

The previous line of line 0 is line 1.

| Case | Result for that output texel |
| --- | --- |
| Line position or either line range cannot be computed | `CLAMP_DIAGNOSTIC` |
| Current line window rejected | `CLAMP_DIAGNOSTIC` |
| Previous line window rejected | `CLAMP_DIAGNOSTIC` |
| Both rejected | `CLAMP_DIAGNOSTIC` |
| Both accepted | Sample minus the masked mean of the two lines |

The diagnostic colour replaces all four channels, whatever the mask. There is no
fallback to one line or to the uncorrected sample. A rejection affects only the
texels that use that line. This is what the current code does.

## Image pass (`display-clamp.inc`)

```glsl
vec4 display_clamp_working(sampler2D source, vec2 source_size,
    sampler2D setup, vec2 setup_size, vec2 output_size, vec2 pixel,
    uint frame, float count, vec4 mask);
vec4 display_clamp_pixel(...);  // same arguments
```

Each resolves, in order: setup and storage (diagnostic colour on failure), the
output index (zero outside the data), then renders.

## Shader entry points

`main` takes the fast exit first (B1, B2, R6):

```glsl
#ifdef OPTION_DEBUG
    if (config.CLAMP_YBR_BYPASS > 0.5) {
        FragColor = texelFetch(Source, ivec2(vTexCoord * config.SourceSize.xy), 0);
        return;
    }
#endif
```

It reads no setup and checks nothing. Compared with today, bypass no longer
shows magenta for a bad setup and passes texels outside the data through.

The coordinate is in source texels, using the size of the texture being read
(`ClampInputSize` in the RGB passes). The shipped pipelines give the clamp
passes no scale options, so output and source sizes are equal and each output
texel is the source texel at the same position. If the sizes ever differ, this
takes the source texel under the output pixel centre and stays inside the
texture.

| Shader | Procedure | Mask | Other changes |
| --- | --- | --- | --- |
| `display-clamp-ybr` | `display_clamp_working` | `CLAMP_MASK_YBR` | — |
| `display-clamp-rgb` | `display_clamp_working` | `CLAMP_MASK_RGBA` | Drops `clamp.inc` and `OriginalSize`; uses `mvp-ubo.inc` (U1, U2, K1) |
| `display-clamp-rgb-vga` | `display_clamp_pixel` | `CLAMP_MASK_RGBA` | Same as `display-clamp-rgb` |

The RGB passes then define `FRAMEH_STATE_DATA_ONLY` as the YBR pass does. The
two RGB shaders stay separate files, since PresetGen selects them by name.

## Setup sends

Both sends call one procedure in `display-clamp-setup.inc` (D3):

```glsl
vec4 display_clamp_setup_render(sampler2D timing_texture, vec2 timing_size,
    bool native_pixel_domain, float u);
```

It returns zero when the state cannot be built, else record
`int(u * CFETCH_DISPLAY_CLAMP_SETUP_WIDTH)`. The domain flag here only selects
which Timing values feed one procedure, so it stays. The test harness splices
the body of `main` into a wrapper, so the wrapper must still provide `Timing`,
`config.TimingSize`, `vTexCoord` and `FragColor`.
