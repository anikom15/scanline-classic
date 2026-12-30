# Contract Fetch Send Inventory

## Historical scope

This is the **Stage 1 prototype snapshot**, reconciled at
`9a0eeb2dc72f575136673b6c7f9e4365022bfb00`, not the current specification.
Use the [API](CONTRACT_FETCH_API.md) for 1016 transport and validation,
the [dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md) for Stage 3 graph changes,
and the [handoff](CONTRACT_FETCH_MIGRATION_DISCUSSION.md) for resolved blockers.
The [baseline](CONTRACT_FETCH_BASELINE.md) owns environment/submodule provenance.
Timing version and layout statements were updated on 2026-12-29: 1016 is the
only supported timing version.
The inline send positions and `Source` transitions recorded below are historical
prototype behavior, not the target layout. The current contract places all
domain send pipelines before `FrameH`; see the
[migration plan](CONTRACT_FETCH_MIGRATION_PLAN.md#send-pipeline-placement-contract).

## Prototype payloads and consumers

| Send | Producer | RGBA32F allocation | Version | Consumers in the snapshot |
| --- | --- | --- | --- | --- |
| Timing | `send-timing.slang` | at least 11 + exception count x 1 | 1016 | FrameH, sync/DAC/DSP noise, pixel YC3/bandlimit, setup producers, CV/YC display/clamp/filter, FrameV/phosphor/beam |
| SystemSetup (combined) | `send-system-setup.slang` | 3 x 1 | 3 | Bandlimit and DSP noise routes that share both precomputations |
| SystemSetup (SD bandlimit only) | `send-system-bandlimit-setup.slang` | 3 x 1 | 4 | `sys-bandlimit` with IQ noise |
| SystemSetup (VGA bandlimit only) | `send-system-bandlimit-vga-setup.slang` | 3 x 1 | 5 | `sys-bandlimit-vga` |
| SystemComponentSetup | `send-system-component-setup.slang` | 3 x 1 | 1 | `sys-ybr` component filter design |
| DisplaySetupYC | `send-display-setup-yc.slang` | 8 x 1 | 4 | `display-cv`, `display-yc-demod`, `display-yc-sharpen-amp`, `display-ybr-filter` |

All setup producers require valid Timing; consumers validate setup size/version
and Timing where needed. Select a producer based on the exact precomputations
used by its graph. `SystemComponentSetup` is selected only by graphs with
`sys-ybr`; its design is not bundled into SystemSetup paths that do not consume it.

The PCE routes are `sys/pce-cv-send.json` and `disp/crt-cv-sd.json`. The
graph below is the historical prototype order:

```text
Original -> Menu -> Timing -> FrameH -> system passes -> Sum
         -> SystemSetup -> Bandlimit -> remaining system passes
         -> DisplaySetupYC -> display passes
```

In the PCE prototype, SystemSetup follows Sum; terminal noise output is aliased
InputSignal. Other system graphs place their selected setup immediately before
bandlimit and preserve the displaced system image with the `SystemInput` alias.
A send becomes the next pass's Source, changing SourceSize and source-relative
scaling. Real image/Original bindings and allocation-fit checks remain
consumer-owned; setup dimensions never substitute for image dimensions.

## Timing records

Version 1016 is the only supported timing version. The record layout,
validation and accessors are defined in the
[API](CONTRACT_FETCH_API.md#timing-contract). The
[prototype record](../PCE_TIMING_SEND_PROTOTYPE_PLAN.md) is historical.

## Profile and frontend domains

The catalog has six profiles and 23 named modes:

| Profile | Modes |
| --- | --- |
| 1 SFC | NTSC, PAL, PALM, PALN |
| 2 PSX | NTSC, PAL |
| 3 Canonical | NTSC, PAL, PALM, PALN |
| 4 Mega Drive | NTSC/PAL/PALM/PALN x 256/320 |
| 5 Neo Geo | MVS, AES, AES-PAL |
| 6 PCE | line262, line263 |

Menu domains: TIMING_PROFILE 0..6 (default 0), TIMING_MODE 0..8 (0 automatic),
REGION_SELECT_525 0..3, REGION_SELECT_625 0..6 (0 automatic), PHASE_ZERO
-180..180 degrees, FIELD_ODD 0/1. OriginalFPS, FrameCount, CurrentSubFrame,
TotalSubFrames and OriginalSize are frontend/image inputs.

Explicit mode selection precedes automatic FPS/size/region rules. Invalid
nonzero profile/dimensions/FPS/region/mode resolves to mode -1. Profile 0 is
checked first: automatic mode resolves to 0, explicit nonzero mode to -1.
It is unused, outside migration scope, and must not crash.
The [matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md) owns valid scan combinations;
Neo Geo/PCE interlacing is not supported.

## Prototype gaps and current disposition

| Historical gap | Stage 2 disposition / later owner |
| --- | --- |
| Only one exception pair was transported | 1016 transports the full tail; current renderers retain the zero/one fast path and reject excess capacity. |
| Direct texel offsets/composed fetches | Independent public `cfetch_` accessors and fetch-free state builders specified; consumers migrate in Stage 3. |
| Nonuniform invalid-state presentation | API defines boundary ownership; preserve each consumer's explicit diagnostic, never legacy retry. |
| Incomplete parameter/catalog evidence | 28 texture tests include all 41 valid mode/scan pairs; audit and complete unit coverage of the entire fetch API. |
| Actual image allocations/aliases/feedback | Completed dependency map assigns graph changes and consumer fit checks. |
| Setup reuse outside PCE | Select combined, SD-only, or VGA-only producers according to consumed precomputations; avoid unused noise LODs and filter designs. |
| Package indirect references | Stage 5 checks actual full/trimmed products. |

SFC exceptions are NTSC/PALM progressive odd line 259 and PAL/PALN
interlaced odd line 18; PCE has none.
The removed pre-migration FrameH's mode-0 and missing-send sentinel were
comparison behavior, not a migrated fallback requirement.

Historical evidence command:

```powershell
$env:SCANLINE_VULKAN_TESTS='1'
python -m unittest discover -s tests -p 'test_timing_texture_*.py' -v
```

**12 passed in 13.729 seconds** at the reconciled revision. This invoked the
producer fragment with test-provided vertex inputs and selected transport/
phase/raster/deskew/Famicom references, not full native passes or D3D12 behavior.
Current evidence and its accepted limits are in the handoff.
