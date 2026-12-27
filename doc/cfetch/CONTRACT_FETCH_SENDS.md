# Contract Fetch Send Inventory

## Current reconciliation

Reconciled at source revision `9a0eeb2dc72f575136673b6c7f9e4365022bfb00`.
Submodule revisions recorded at the same revision:

- PresetGen: `c6e69606f4f3eded603e4626a11d82868b3b6f59`
- Librashader: `b530857b45d1193c6d5bbfb90e50371cd280964f`

This is an inventory of the existing prototype, not a specification for the
Stage 2 contract.

Supporting the [handoff discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md)
and [migration plan](CONTRACT_FETCH_MIGRATION_PLAN.md).

## Existing sends and payload dependencies

- `send-timing.slang` precedes `frameh.slang` in the PCE send prototype and
  publishes the 11-texel RGBA32F timing snapshot described by the prototype
  implementation.
- `send-system-setup.slang` follows `sum-pce` and packages reusable system/DSP
  setup data for downstream PCE consumers.
- The send graph uses `FrameH` as the next pass and changes source ownership
  so the timing send becomes `Source` for its consumer.
- Existing payload implementation and consumers use
  `timing_send_valid()`, `timing_send_read_frameh()`, and
  `FrameHState`; exact layouts and version checks are Stage 2 contract work,
  not inferred here.
- `frameh.slang` also preserves real `Source`/`Original` image inputs and
  framebuffer-fit calculations. Consumer-side texture-fit checks must remain
  in consumers whose actual sizes are unavailable to the sender.

### Payload inventory

| Send | Producer | Allocation | Format | Version/validity | Current consumers |
| --- | --- | --- | --- | --- | --- |
| `Timing` | `send-timing.slang` | 11 x 1 | `R32G32B32A32_SFLOAT` | Header version 1015; `11 x 1` and exact header check | `frameh`, `sys-sync`, `noise-dac`, `noise-txrx-dsp`, `sys-ybr-yc3-pixel`, `sys-bandlimit-cv`, `send-system-setup`, `send-display-setup-yc`, `display-cv`, `display-clamp-yc`, `display-clamp-ybr`, `display-yc-demod`, `display-yc-sharpen-amp`, `display-ybr-filter`, `framev`, `phosphor-trichrome`, `beam` |
| `SystemSetup` | `send-system-setup.slang` | 3 x 1 | `R32G32B32A32_SFLOAT` | Producer requires valid `Timing`; consumers check both `Timing` and setup size/version 2 | `noise-txrx-dsp`, `sys-bandlimit-cv` |
| `DisplaySetupYC` | `send-display-setup-yc.slang` | 8 x 1 | `R32G32B32A32_SFLOAT` | Producer requires valid `Timing`; consumers check both `Timing` and setup size/version 4 | `display-cv`, `display-yc-demod`, `display-yc-sharpen-amp`, `display-ybr-filter` |

The prototype pipeline in `sys/pce-cv-send.json` and
`disp/crt-cv-sd-send.json` establishes this topology:

```text
Original -> Menu -> Timing -> FrameH -> system/DSP passes -> Sum
                          -> SystemSetup -> Bandlimit
                          -> DisplaySetupYC -> display passes
```

Aliasing is material: `send-system-setup` follows `Sum`, and
`noise-txrx-dsp` aliases its incoming pass as `InputSignal`. The
`SystemSetup` and `DisplaySetupYC` sends are small exact-texel render targets;
consumer code must not infer pass dimensions from a neighboring image.
`Source` is the immediately preceding pass, so inserting any of these sends
changes `SourceSize` and source-relative scaling for the next pass.

#### Timing texel record

The current `Timing` payload, defined jointly by `send-timing.slang`,
`timing-send.inc`, and `timing-send-read.inc`, is:

| Record | Public fields |
| --- | --- |
| 0 | 1015 version, selected mode, clocks-per-line, field height |
| 1 | interlace flag, field parity, clocks, clock factor |
| 2 | packed width, data length, texture-fit flag, full-frame height |
| 3 | active placement: left, top, active height, active-left line-track flag |
| 4 | raster pattern |
| 5 | raster exception span, horizontal sync, vertical sync |
| 6 | first actual raster exception pair, clamp porch end, beam active top |
| 7 | YC phase fraction, pixel clock/rate, subcarrier rate, PAL selection |
| 8 | working frame width, output frame width, output sample rate, reserved zero |
| 9 | storage length, packed width, working sample rate, horizontal frequency |
| 10 | field and subframe field rates, field-rate validity, subframe-rate validity |

Version 1015 is the only version currently accepted by `timing_send_valid()`. Older
payloads 1013/1014 and newer unrecognized versions are invalid. Invalid sends
currently produce a zero/magenta diagnostic or a texture-fit invalidation
according to the consumer. Preserve explicit failure behavior for supported
profiles rather than retrying as legacy. Profile 0 is unused and need not be
supported, but must not crash the shader.

The public accessors currently exposed are:

- `timing_send_valid`
- `timing_send_sync_dimensions`
- `timing_send_raster_exception`
- `timing_send_clamp_porch_end`
- `timing_send_beam_active_top`
- `timing_send_read_frameh`
- `timing_send_sample_geometry`
- `timing_send_working_width`
- `timing_send_output_width`
- `timing_send_output_sample_rate`
- `timing_send_field_rates`
- `timing_send_working_geometry`
- `timing_send_horizontal_frequency`
- `timing_send_yc_signal`

These accessors still expose or depend on direct texel layout in several
modern consumers. Migration Stage 2 must add focused accessors where needed
and keep consumers from indexing `Timing` or packing offsets themselves.

### Supported profile and mode domains

The source-of-truth catalog is `presetdata/timing-profiles.json`. It currently
contains 6 profiles and 23 named modes:

| Profile ID/name | Modes |
| --- | --- |
| 1 `sfc` | NTSC, PAL, PALM, PALN |
| 2 `psx` | NTSC, PAL |
| 3 `canonical` | NTSC, PAL, PALM, PALN |
| 4 `md` | NTSC/PAL/PALM/PALN x 256/320 |
| 5 `neogeo` | MVS, AES, AES-PAL |
| 6 `pcengine` | line262, line263 |

Profile and mode menu domains are:

- `TIMING_PROFILE`: 0 through 6, default 0
- `TIMING_MODE`: 0 through 8, with 0 selecting automatic/default mode
- `REGION_SELECT_525`: 0 through 3, where 0 is automatic
- `REGION_SELECT_625`: 0 through 6, where 0 is automatic
- `PHASE_ZERO`: -180 through 180 degrees
- `FIELD_ODD`: 0 or 1
- `OriginalFPS`, `FrameCount`, `CurrentSubFrame`, `TotalSubFrames`, and
  `OriginalSize` are frontend/image inputs rather than menu parameters.
  `FIELD_ODD` is a menu parameter.

The profile selector resolves explicit `TIMING_MODE` before automatic
selection. Automatic profile behavior uses `OriginalFPS`, source size, region
controls and profile rules/remaps. For nonzero profiles, invalid dimensions,
FPS, region values, profile IDs, or explicit modes resolve to mode -1.
Profile 0 is checked first and resolves to mode 0 for zero `TIMING_MODE`,
even before those validations; a nonzero `TIMING_MODE` resolves to mode -1.

### Raster exceptions and profile-0 behavior

The generated catalog currently derives exception entries from
`line_overrides`. The source catalog includes explicit overrides for SFC
NTSC/PALM progressive odd line 259 and SFC PAL/PALN interlaced odd line 18.
No exception entries are present in the current PCE line262/line263 modes.

The generated exception array is indexed as `(start, count)` per raster
descriptor. Version 1015 carries the descriptor span in texel 5 and only one
actual `ivec2(line, delta)` pair in texel 6. This is a prototype limitation,
not a supported production limit: the contract currently cannot represent
spans larger than one without narrowing or misinterpreting the catalog.
Consumers must reject larger spans explicitly. Any span with count greater than
1 must remain an unsupported configuration until the final payload and tests
cover it.

Profile 0 is retained by the legacy FrameH state path:

- `frameh_legacy_state()` records mode 0 and returns legacy-derived geometry
  for that mode; it does not belong to P64 migration scope
- `frameh_legacy_state(-1)` initializes an invalid sentinel for a missing
  timing send
- `send-timing.slang` can receive mode 0, but profile 0 is not a valid catalog
  profile for normal production sends
- profile 0 is not intended for use and may be ignored; its use must not crash
  the shader. No additional diagnostic or fallback is mandated.

Profile 0 behavior is not evidence that legacy binary64 behavior is supported
by the send contract. P64 migration scope excludes it unless later testing
adds a separate accepted legacy compatibility case.

### Missing data and consumer gaps

Still missing or unresolved in the source inventory:

- A machine-readable exception span for multiple entries is not carried in
  version 1015; only one exception pair is packed
- Exact invalid values and diagnostics are not uniform across legacy,
  `FrameH`, presentation, and setup-send consumers
- The profile catalog's supported parameter extremes, including region,
  interlace, subframe and profile/mode combinations, are not all represented
  by the focused send tests
- Actual image allocation checks differ between send producers and consumers;
  sender dimensions cannot replace consumer `SourceSize`/`OutputSize` checks
- `send-system-setup` currently transports filter design and LOD/Dyadic
  quantities, but its public record layout is more narrowly scoped than
  Stage 2's final system setup contract
- `send-display-setup-yc` is already production-like setup state, but its
  consumer usage and aliases must be included when generalizing setup sends
- Presentation consumers (`framev`, `phosphor-trichrome`, `beam`) consume field
  rates and FrameH data from `Timing`; their dimensions and feedback aliases
  remain graph-specific
- The source and package graphs were reconciled at the revision above; final
  production package contents and indirect references remain Stage 5 checks

### Evidence recorded for this inventory checkbox

The current send inventory was checked against source consumers and a live
Vulkan texture-backed suite:

```powershell
$env:SCANLINE_VULKAN_TESTS='1'
python -m unittest discover -s tests -p 'test_vulkan_timing_texture.py' -v
```

Result at source revision `9a0eeb2dc72f575136673b6c7f9e4365022bfb00`: 12 tests
passed in 13.729 seconds. The suite exercised the production timing producer's
fragment with test-provided vertex inputs, legacy
and generated-profile phase references, transport size/version validation,
invalid scalar profile input, display setup transport, phase endpoints, PAL
line parity, width/descriptor feed, deskew and Famicom discrete gating.

Scope limitation: this evidence validates the current prototype texture
payload and selected consumers on Vulkan. It is not a D3D12 result, does not
execute the full production producer pass or prove the full graph, and does
not change the prototype's one exception-pair limitation into a supported
production contract.

## Timing-independent passes

No fetch is justified solely to make pipeline structure uniform. The following
pass types should remain timing-independent unless their own implementation
proves a timing dependency:

- `misc/post.json`: `color`, `bezel`
- The final `mask`, `crt-linear`, `crt-curve`, and post output stages unless
  they consume timing state for a specific effect
- Generic interpolation, color-only and presentation geometry work whose source
  data is already a valid image state

Every timing-independent pass remains a separate migration decision and must
not gain a send as pipeline decoration.

