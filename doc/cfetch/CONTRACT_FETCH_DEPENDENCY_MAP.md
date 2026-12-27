# Contract Fetch Dependency Map

Supporting the [migration plan](CONTRACT_FETCH_MIGRATION_PLAN.md), [API
draft](CONTRACT_FETCH_API.md), [send inventory](CONTRACT_FETCH_SENDS.md), and
[handoff discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md).

This document maps the current send-aware consumers and helpers only. It does
not migrate consumers or declare a send implementation complete.

## Scope and bounds

Implementation checks for this API are bounded to:

- UI parameter domains:
  `TIMING_PROFILE` 1 through 6, `TIMING_MODE` 0 through 8,
  `REGION_SELECT_525` 0 through 3, `REGION_SELECT_625` 0 through 6,
  `PHASE_ZERO` -180 through 180 degrees in 1-degree UI steps, and
  `FIELD_ODD` 0 or 1.
- valid values obtained from the source catalog and real production preset
  inputs;
- frontend fields used by real presets: `OriginalSize`, `OriginalFPS`,
  `FrameCount`, `CurrentSubFrame`, `TotalSubFrames`, and `FIELD_ODD`;
- profile 0 behavior that does not crash; profile 0 has no migration precision
  acceptance and is not a required payload case;
- manually configured parameter values finer than the UI step or outside the
  enumerated UI ranges are not in scope;
- current raster catalog behavior and full-catalog exception-tail construction;
- 1015 compatibility and canonical 1016 payloads.

The current source catalog has 23 named modes. The current exception catalog
contains four SFC descriptor cases with one override each: SFC NTSC/PALM
progressive odd line 259 and SFC PAL/PALN interlaced odd line 18. 1016 must
also be testable with synthetic multiple-exception tails because the API
requires more than one exception to be representable even if no current
production profile uses that case.

## Fetch graph

The current send graph is acyclic:

```text
Timing producer
  -> FrameH
  -> system/DSP consumers
  -> SystemSetup producer
       -> system/DSP consumers
  -> DisplaySetupYC producer
       -> display consumers
  -> presentation consumers
```

`Timing` is selected once by `send-timing.slang`. Its producer owns profile
selection and snapshot construction. `SystemSetup` follows `Sum` and consumes
`Timing`. `DisplaySetupYC` consumes `Timing` and publishes display filter/
decoder setup. Both setup sends become `Source` for their immediately following
consumers according to the actual generated graph.

## Producer lifetime and texel ownership

### Timing

1. `send-timing.slang` validates its frontend/profile inputs and snapshot state.
2. It allocates one 64 x 1 RGBA32F texture in the PCE send graph.
3. It publishes fixed records 0-10, then the complete selected exception tail
   beginning at texel 11.
4. `frameh.slang` consumes that texture while `TIMING_SEND_ENABLE` selects the
   send path. The timing texture is also available to system, display and
   presentation consumers through the graph's pass bindings.
5. Once inserted, the timing texture becomes `Source` for the pass that follows
   it. Its 64 x 1 `SourceSize` must not be assumed to describe original or
   feedback image dimensions.

The Timing producer does not own consumer framebuffer allocations. Each
consumer validates its actual `SourceSize`, `OutputSize`, packed storage and
display fit. The producer never substitutes a timing texture's width for an
image allocation.

### SystemSetup

1. `send-system-setup.slang` follows `Sum` in the PCE send graph.
2. It validates the 1015/1016 Timing texture and allocates an exact 3 x 1
   RGBA32F send.
3. Record 0 contains setup version 2. Records 1-2 contain bandlimit and noise
   data.
4. The setup send becomes `Source` only for consumers that the generated graph
   binds as the immediately following pass. Its 3 x 1 size is setup state, not
   `SumSize`, `SourceSize` or `OutputSize`.

`noise-txrx-dsp.slang` and `sys-bandlimit-cv.slang` validate both Timing and
SystemSetup. Invalid setup data is a consumer-owned diagnostic, not a legacy
retry or producer fallback.

### DisplaySetupYC

1. `send-display-setup-yc.slang` validates Timing and allocates an exact 8 x 1
   RGBA32F send.
2. Record 0 contains setup version 4. Records 1-7 contain receiver, decoder,
   sharpening and Y/C filter state.
3. The send is aliased `DisplaySetupYC` and becomes the Source seen by the
   following display graph pass.
4. Every display consumer validates setup size/version, actual Timing state and
   its own source/output/storage allocations.

The producer must not infer framebuffer fit from setup width or the preceding
Timing send.

## Exact texel reads

Timing fixed and variable records are documented in
[CONTRACT_FETCH_API.md](CONTRACT_FETCH_API.md). Consumers do not read private
payload offsets outside public accessors except where a producer itself writes
the fixed records.

Setup exact texel reads:

| Send | Record | Public accessor |
| --- | --- | --- |
| `SystemSetup` | 0 | `cfetch_system_setup_valid()` |
| `SystemSetup` | 1 | `cfetch_system_setup_bandlimit()` |
| `SystemSetup` | 2 | `cfetch_system_setup_noise_max_lod()` |
| `DisplaySetupYC` | 0 | `cfetch_display_setup_yc_valid()` |
| `DisplaySetupYC` | 1 | `cfetch_display_setup_yc_cv_filter()` |
| `DisplaySetupYC` | 2 | `cfetch_display_setup_yc_cv_receiver()` |
| `DisplaySetupYC` | 3 | `cfetch_display_setup_yc_sharpen_filters()` |
| `DisplaySetupYC` | 4 | `cfetch_display_setup_yc_sharpen_params()` |
| `DisplaySetupYC` | 5 | `cfetch_display_setup_yc_decoder()` |
| `DisplaySetupYC` | 6 | `cfetch_display_setup_yc_y_filter()` |
| `DisplaySetupYC` | 7 | `cfetch_display_setup_yc_c_filter()` |

## Invalid data behavior

`cfetch_timing_valid()` rejects wrong height, unknown versions, invalid 1015
width, and malformed 1016 count/offset/width. Setup validators reject wrong
height/width or header version.

The contract returns no uniform presentation for a failed consumer. Consumers
may use a bypass or a magenta/NaN diagnostic, but they must fail explicitly
and must not retry a legacy profile calculation. The timing producer must not
crash for profile 0 or invalid scalar profile inputs. Invalid payload data
that is rejected by a consumer must not be interpreted as legacy data.

No contract fetch may call another contract fetch. The current timing
accessors include such call chains, including `cfetch_timing_exception()`;
they must be corrected and audited as described in the
[Stage 2 review blockers](CONTRACT_FETCH_MIGRATION_DISCUSSION.md#stage-2-review-blockers).
State structures may compose focused fetch results outside the fetch include.

## Timing fetch dependencies

| Consumer or helper | Fetches and direct state | Stage | Fetch-independent work |
| --- | --- | --- | --- |
| `frameh.slang` | complete FrameH state; exact timing size; 1015/1016 compatibility | fragment | legacy fallback and legacy profile selection in vertex; consumer texture-fit check |
| `sys-sync.slang` | FrameH state, sync dimensions, raster pattern/exceptions | fragment | source/output texture-fit and sync state construction |
| `noise-dac.slang` | FrameH state, raster pattern/exceptions | fragment | source/output texture-fit and DAC noise state |
| `noise-txrx-dsp.slang` | FrameH state, working/storage geometry, working width, YC subcarrier, raster exceptions; `SystemSetup` | fragment | storage/texture-fit, carrier and setup state |
| `sys-ybr-yc3-pixel.slang` | FrameH state, YC signal, raster exceptions | fragment | output state, raster remapping and pixel conversion |
| `sys-bandlimit-cv.slang` | FrameH state, working/storage geometry, working width; `SystemSetup` | fragment | output texture-fit and Gaussian filter state |
| `display-cv.slang` | working width, working/storage geometry, FrameH state, raster exceptions; `DisplaySetupYC` | fragment | output source fit, receiver/filter state and raster remapping |
| `display-clamp-yc.slang` | timing validity, FrameH state, working width/geometry, sync/clamp porch, YC pixel rate | fragment | clamp state and actual source/output fit |
| `display-clamp-ybr.slang` | same timing/clamp dependencies as YC clamp | fragment | YB/R clamp state and actual source/output fit |
| `display-yc-demod.slang` | working/storage geometry, working width, FrameH state, raster exceptions, decoder setup | fragment | storage fit, bypass, demodulation state |
| `display-yc-sharpen-amp.slang` | working/storage geometry, YC setup records | fragment | source fit, color lock and sharpen/amplification state |
| `display-ybr-filter.slang` | FrameH state, working/output widths, storage geometry, pixel/output rates, raster exceptions; Y/C setup | fragment | texture-fit and Y/B/R filter state |
| `framev.slang` | header, frame geometry, field/subframe rates | fragment | presentation interlace/refresh/subframe state |
| `phosphor-trichrome.slang` | valid timing, field/subframe rates | fragment | bypasses, feedback, persistence and luma state |
| `beam.slang` | header/geometry/placement, output geometry, active beam top, working sample rate | fragment | beam geometry and presentation; no profile lookup |

The table is deliberately producer-oriented. A consumer may add allocation,
bypass or scale validation that cannot be known by `send-timing.slang`.

## Setup fetch dependencies

### SystemSetup

`send-system-setup.slang` validates `Timing` in the fragment, derives bandlimit
filter data and noise maximum LOD, and publishes:

- a 3 x 1 RGBA32F texture;
- record 0: version 2;
- record 1: Gaussian filter state;
- record 2: maximum dyadic noise LOD.

Consumers:

| Consumer | Timing dependencies | Setup dependencies | Stage |
| --- | --- | --- | --- |
| `noise-txrx-dsp.slang` | FrameH, storage/working geometry, working width, YC subcarrier and raster exceptions | exact setup size/version, bandlimit-independent noise LOD | fragment |
| `sys-bandlimit-cv.slang` | FrameH, working/storage geometry and working width | exact setup size/version and bandlimit design | fragment |

No setup consumer should infer setup or source size from a neighboring pass.

### DisplaySetupYC

`send-display-setup-yc.slang` validates `Timing`, derives receiver/decoder,
sharpening and Y/C filter state, and publishes an 8 x 1 RGBA32F texture.

Consumers:

| Consumer | Timing dependencies | Setup dependencies | Stage |
| --- | --- | --- | --- |
| `display-cv.slang` | FrameH, working widths/geometry, raster | CV filter/receiver records | fragment |
| `display-yc-demod.slang` | storage/working geometry, FrameH/raster, working width | receiver and decoder records | fragment |
| `display-yc-sharpen-amp.slang` | working/storage geometry | CV receiver, sharpening filter/parameter records | fragment |
| `display-ybr-filter.slang` | FrameH, widths/geometry/rates and raster | Y and C filter records | fragment |

## Composed helpers

The following composed reads are the migration surfaces that must be replaced
or intentionally retained:

- `timing_send_read_frameh()` repeatedly performs validation, reads the fixed
  header records and reconstructs `FrameHState`. It is a compatibility
  aggregate, not an independent fetch chain.
- `timing_send_sample_geometry()` composes a direct record fetch and is called
  by the working/output width accessors. Migrated consumers should call one
  focused accessor or fetch the record once and reuse it.
- `timing_send_working_geometry()` and `timing_send_working_width()` expose
  separate fields from one coherent record. Consumers should cache the record
  or use the focused scalar only when no other field is needed.
- `timing_send_sync_dimensions()`, clamp porch and beam active top are direct
  fields and have no profile lookup in the consumer.
- setup accessors compose no other fetches. Their public API may remain small
  direct texel accessors.
- `TIMING_RASTER_EXCEPTIONS` is the only exception array currently available
  to rendering helpers. A 1016 consumer must build a local exception state from
  the count and offset, then provide that state to subsequent raster/deskew
  helpers. It must not index `cfetch` exception texture records more than once
  when a local state can be reused.

## Stage placement

### Vertex stage

Vertex stages may compute contract values that need neither texture reads nor
raster/fragments:

- `FrameH` legacy fallback state and profile selection while legacy presets
  remain comparison paths;
- MVP and normalized coordinate/state shared by all fragments;
- selected profile mode or flat field state only when already supplied by a
  producer contract, never by direct profile lookup in a migrated consumer;
- fetch-independent size and texture-fit setup.

Vertex stages must not call contract fetches. Send-derived 1016 exception tails
and setup texture contents belong only in fragments.

### Fragment stage

Fragments own:

- Timing, SystemSetup and DisplaySetupYC validation;
- direct texel fetches;
- exception-state construction;
- setup state construction;
- consumer-specific texture-fit and allocation checks;
- fast exits and bypasses.

For each consumer, validation and fast exits precede expensive rendering.
Fetch-independent state should be built by the vertex stage or pure state
helpers before the fragment fetch when that preserves required precision.

Flat varyings preserve exact integer mode, parity, raster decisions and
selection flags. Float varyings preserve existing P64/binary32 precision
requirements and must not round a discrete decision where exact integers are
required. Interpolation is not used for exact exception, mode or parity fields.

## Independent-fetch rule

Fetches are independent of call order. The following are forbidden:

- a contract fetch calling another contract fetch;
- a helper-hidden fetch chain in a public accessor;
- a consumer depending on private texel offsets or packing;
- vertex-stage fetches;
- direct consumer profile lookup in place of a migrated send.

Allowed composition:

- fetch a data record once;
- build a state structure from the focused fetch results;
- pass that state to rendering procedures;
- reuse that state for all dependent raster and sampling decisions.

## Raster exception state

Version 1015 compatibility:

- `cfetch_timing_exception_count()` and `cfetch_timing_exception_offset()`
  describe the compatibility pair;
- consumers may continue to set local entry zero while retaining 1015 support;
- full-catalog consumers must not silently treat 1015 as 1016.

Canonical 1016:

- texel 5 declares exception count and offset;
- texel 11 onward contains `(line, delta)` records;
- the consumer builds the exception array/state once in the fragment;
- every exception index is bounds-checked before it is passed to raster
  helpers;
- no exception is inferred from generated profile arrays in the consumer.

## Direct profile lookup surfaces

The following profile-reading consumers are in the broader migration surface
but do not automatically justify sends or existing fetch contracts:

- timing-independent or mixed-purpose VGA/presentation paths:
  `beam-vga.slang`, `agc.slang`, `framev`, `phosphor-trichrome`, `beam`;
- system/DSP:
  `sys-ybr.slang`, `sys-ybr-yc.slang`, `sys-yc.slang`,
  `sys-yc-luma-filter.slang`, `sys-yc-chroma-filter.slang`,
  `sys-bandlimit.slang`, `sys-bandlimit-vga.slang`, `sys-iq-filter.slang`,
  `noise-trace.slang`, `noise-txrx-pixel.slang`, `noise-txrx-iq.slang`;
- display:
  `display-rgb-filter.slang`, `display-rgb-vga-filter.slang`,
  `display-iq-filter.slang`, `display-ypbpr.slang`,
  `display-cv-rf-iq.slang`, `display-clamp-rgb-vga.slang`,
  `display-clamp-rgb.slang`;
- family-specific:
  `famicom-rgb.slang`, `famicom-special.slang`.

Each remains a Stage 3 migration decision. A pass that is timing-independent
must not gain a send merely to normalize the graph. Where no shared send value
is needed, the existing contract function or pure local computation remains
appropriate.

## Validation matrix

Vulkan implementation checks are bounded to:

- both 1015 and 1016 dimension/version validation;
- exact texel 0 through 10 fixed records and fixed 1016 allocation capacity;
- zero, one and synthetic multiple-exception tails;
- all four current exceptional descriptor cases;
- profile/mode combinations and real source sizes used by production presets;
- 525/625 region UI values and 0/1 field parity;
- `PHASE_ZERO` -180 through 180 degrees;
- progressive/interlaced parity and subframe fields;
- setup 1015/1016 predecessor dependencies and setup version/size checks;
- consumer actual `SourceSize`, `OutputSize`, packed width, storage and feedback
  allocations;
- invalid profile/mode, NaN/infinite scalar, malformed exception count/offset,
  and unsupported 1015 full-catalog reads.

Focused Stage 2 additions already implemented (not complete proof):

- one public-API exception-tail test for the two SFC exceptional profiles and
  one non-exception PCE profile;
- one real `send-system-setup` texture producer test for valid 1016 Timing and
  an old 1014 Timing rejection;
- the existing real `send-display-setup-yc` working-rate and old-Timing tests
  remain the setup-send display coverage.

The review blockers require additional multi-exception and 1015 coverage,
short-texture validation, FrameH raster verification and repaired existing PCE
GPU regressions. See the [resolution steps](CONTRACT_FETCH_MIGRATION_DISCUSSION.md#stage-2-review-blockers).

Checks should use independent profile/catalog references rather than copying
generated arrays used by the producer. D3D12 numerical equivalence is not
claimed by Vulkan evidence.
