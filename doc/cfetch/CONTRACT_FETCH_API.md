# Contract Fetch API

Supporting the [migration plan](CONTRACT_FETCH_MIGRATION_PLAN.md), [send
inventory](CONTRACT_FETCH_SENDS.md), and [handoff
discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md).

This is the completed Stage 2 API specification, not a Stage 3 consumer migration. The public
names use the `cfetch_` prefix.

The old timing transport readers were removed; use `cfetch-timing.inc` and the
`cfetch_timing_*` accessors. `timing-send.inc` remains only for the producer's
record packer, `timing_send_frameh_record()`.

## API ownership and implementation

| Send | Producer | Contract include | Public validation | Format | Allocation |
| --- | --- | --- | --- | --- | --- |
| `Timing` | `send-timing.slang` | `shaders/include/cfetch-timing.inc` | `cfetch_timing_valid()` | RGBA32F | Fixed capacity at least 11 + exception count |
| `SystemSetup` (combined) | `send-system-setup.slang` | `shaders/include/cfetch-system-setup.inc` | `cfetch_system_setup_valid()` | RGBA32F | 3 x 1 |
| `SystemSetup` (SD bandlimit only) | `send-system-bandlimit-setup.slang` | `shaders/include/cfetch-system-setup.inc` | `cfetch_system_setup_sd_bandlimit_valid()` | RGBA32F | 3 x 1 |
| `SystemSetup` (VGA bandlimit only) | `send-system-bandlimit-vga-setup.slang` | `shaders/include/cfetch-system-setup.inc` | `cfetch_system_setup_vga_bandlimit_valid()` | RGBA32F | 3 x 1 |
| `SystemComponentSetup` | `send-system-component-setup.slang` | `shaders/include/cfetch-system-component-setup.inc` | `cfetch_system_component_setup_valid()` | RGBA32F | 64 x 1 |
| `SystemYCFilterSetup` | `send-system-yc-filter-setup.slang` | `shaders/include/cfetch-system-yc-filter-setup.inc` | `cfetch_system_yc_filter_setup_valid()` | RGBA32F | 128 x 1 |
| `SystemRFTransmitSetup` | `send-system-rf-transmit-setup.slang` | `shaders/include/cfetch-system-rf-transmit-setup.inc` | `cfetch_system_rf_transmit_header()` version check | RGBA32F | 4 x 1 |
| `DisplaySetupYC` | `send-display-setup-yc.slang` | `shaders/include/cfetch-display-setup-yc.inc` | `cfetch_display_setup_yc_valid()` | RGBA32F | 512 x 1 |
| `DisplayBeamSetup` | `send-display-beam-setup.slang` | `shaders/include/cfetch-display-beam-setup.inc` | `cfetch_display_beam_setup_valid()` | RGBA32F | 3 x 1 |
| `DisplayClampSetup` (DSP/SD RGB/VGA RGB variants) | `send-display-clamp-setup.slang`, `send-display-rgb-vga-clamp-setup.slang` | `shaders/include/cfetch-display-clamp-setup.inc` | `cfetch_display_clamp_setup_valid()` | RGBA32F | 7 x 1 |
| `DisplayRGBFilterSetup` (SD/VGA variants) | `send-display-rgb-filter-setup.slang`, `send-display-rgb-vga-filter-setup.slang` | `shaders/include/cfetch-display-rgb-filter-setup.inc` | `cfetch_display_rgb_filter_setup_valid()` | RGBA32F | 256 x 1 |

The profile selector remains in `send-timing.slang`. No consumer fetch accessor
selects a profile. Contract functions remain appropriate for
vertex/local computations that do not require a texture read. Fetches belong
in fragments and must not call another contract fetch.

The API reads exact texels. The public accessors hide all offsets and packing
for consumers. Layout fields are implementation details of the producer include
and must not be duplicated by consumers.

## Timing contract

The canonical timing send has version `1016.0` and
`R32G32B32A32_SFLOAT` format. It is the only supported version. A payload has a fixed allocated
width at least `11 + exception_count` texels and is valid only when texel 5
declares a nonnegative integer count and exception offset `11`. The optional
Famicom record immediately follows the tail; later records are zero.

| Record | Public data |
| --- | --- |
| 0 | version, selected mode, clock width, field height |
| 1 | interlace, field parity, clocks per line, clock factor |
| 2 | packed width, storage length, texture-fit flag, full-frame height |
| 3 | active placement: left, top, active height, active-left line tracking |
| 4 | raster descriptor/pattern |
| 5 | exception count, exception offset, horizontal/vertical sync dimensions |
| 6 | exception pair (x = one-based line, y = clock delta; zero when absent), clamp porch end (z), beam active top (w) |
| 7 | YC phase fraction, pixel rate, subcarrier rate, PAL selection |
| 8 | working width, output width, output sample rate, reserved zero |
| 9 | data length, packed width, working sample rate, horizontal frequency |
| 10 | field/subframe rates and validity flags |
| 11+ | the single exception pair (x/y) when the count is 1, then zeros |
| 11 + exception count | optional Famicom carrier numerator/denominator and even/odd field clocks |

Focused accessors:

- `cfetch_timing_valid` (caller-supplied size, version and exception header)
- `cfetch_timing_version`
- `cfetch_timing_header`
- `cfetch_timing_frame_geometry`
- `cfetch_timing_frame_storage`
- `cfetch_timing_active_placement`
- `cfetch_timing_raster_pattern`
- `cfetch_timing_exception_layout`
- `cfetch_timing_sync_dimensions`
- `cfetch_timing_raster_record`
- `cfetch_timing_exception_count`
- `cfetch_timing_exception_offset`
- `cfetch_timing_famicom_available`
- `cfetch_timing_famicom_state`
- `cfetch_timing_clamp_porch_end`
- `cfetch_timing_beam_active_top`
- `cfetch_timing_yc_signal`
- `cfetch_timing_sample_geometry`
- `cfetch_timing_working_width`
- `cfetch_timing_output_width`
- `cfetch_timing_output_sample_rate`
- `cfetch_timing_working_geometry`
- `cfetch_timing_horizontal_frequency`
- `cfetch_timing_field_rates`

`cfetch_timing_frameh_state()` is fetch-free: callers fetch the fixed records
and pass them as values, including record 6 for the exception pair. It does not call `texelFetch` or another cfetch
function. Migrated code should prefer focused accessors unless it genuinely
consumes the complete state.

### Timing coordinate and validation boundary

Coordinates are exact texel coordinates: record `n` is
`ivec2(n, 0)`. `x` and `y` return values are not normalized UV coordinates.
Consumers validate with `textureSize()` or the actual `*Size` semantic at the
allocation boundary. Before reading any records, reject widths below 11 or
heights other than 1. Then read version from record 0 and the actual exception
header from record 5; pass dimensions, version and header to
`cfetch_timing_valid(size, version, exception_header)`. Accessors require a
validated 1016 timing texture.
`cfetch_timing_raster_record()` returns record 6 as stored. Use its pair only when
record 5 declares count 1: `cfetch_timing_frameh_state()` gates it on that count, giving
`(0, 0)` when absent and `(-2, 0)` when the count is above one.
The sender does not validate the consumer's `SourceSize`, `OutputSize`,
framebuffer allocation or aliasing.

Famicom gate consumers additionally require 1016 with at least
`12 + exception_count` texels. After validating Timing, call
`cfetch_timing_famicom_available(size, version, count)` before reading the
optional record. This checks capacity only: reject zero carrier numerator or
denominator as unavailable, rather than falling back to rounded rates. Older
1016 textures may have zero in that slot. Producers
write zero for non-Famicom or unsupported state. The four values are exact
binary32 integers no larger than 2^24, for the selected scan type. Current
field parity is in `cfetch_timing_frame_geometry().y`; recover first-field
parity by XOR with `FrameCount & 1`. Famicom consumers must validate their
state before use. The current 64-texel producer accommodates the existing
catalog; any new allocation must reserve the extra record.

For VGA, `sample_geometry_from_values()` combines the uniform requested rate
with the native clock and width from Timing and the precomputed SD geometry;
no separate VGA send is required for these values. For IQ,
`rf_frame_from_cv_length()` derives packed lengths and checks the actual
source/output allocations from Timing's CV working-domain length. These are
pure helpers, not fetch accessors; consumers fetch their inputs in fragments.

Version `1016.0` is exact float data. Every other version
fails validation. Invalid profile or scalar profile inputs must not
produce a valid timing texture. Profile 0 is Arcade General. The catalog
`send-timing.slang` writes no valid timing texture for it and must not crash;
`send-arcade-timing.slang` writes the valid `Timing` layout for it, and rejects
any other `TIMING_PROFILE`. No legacy fallback is permitted in a migrated
consumer.

## Setup contracts

All send pipelines are listed before the `FrameH` pipeline in each preset.
They may be split by domain under `presetdata/pipelines/send/` (for example
system and display sends); order them by data dependencies, with `Timing`
available before any consumer send. Their named outputs are sideband data for
later consumers and are not substitutes for the image `Source`. `FrameH` reads
the original image from `Original`.

`SystemSetup` requires valid `Timing` and exact dimensions `3 x 1`. The
producer is selected for the work consumed by its graph:

- version `3.0`, `send-system-setup`: record 0 carries the filter type; record
  1 carries the SD bandlimit design; record 2 carries the DSP noise maximum LOD
- version `4.0`, `send-system-bandlimit-setup`: record 0 carries the filter
  type; record 1 carries the SD bandlimit design; no noise LOD is produced
- version `5.0`, `send-system-bandlimit-vga-setup`: record 0 carries the filter
  type; record 1 carries the native-domain VGA bandlimit design; no noise LOD
  is produced
- version `2.0` remains accepted for existing combined setup textures; its
  filter type defaults to Gaussian

Use `cfetch_system_setup_noise_valid` before reading record 2 as a noise LOD.
Bandlimit consumers validate the corresponding SD or VGA design variant.

`SystemComponentSetup` requires valid `Timing` and exact dimensions `64 x 1`,
version `2.0`. Select it for graphs containing `sys-ybr`. Records 0 and 1 carry
the filter type, the three sample-domain parameters, and the tap count.
Record 2 carries the Gaussian gains or the Butterworth centering offsets.
Record 3 carries the convolution normalization in either mode. Starting at
record 4, each texel carries the three component weights in accumulation order.

`SystemYCFilterSetup` requires valid `Timing` and exact dimensions `128 x 1`,
version `2.0`. Select it only for graphs containing both system YC filter
passes. Record 0 carries the filter type; record 1 carries the luma filter
parameter, taps, gain and delay; records 2 and 3 carry the chroma filter
parameter, gain, carrier frequencies, taps, delay and optional trap design.
Record 4 carries the trap window, carrier and squared-carrier sums. Starting
at record 5, each texel carries the luma, chroma, trap carrier and trap DC
weights for one tap index. Each filter uses its own tap count. Disabled trap
and carrierless chroma fields are zero.

`SystemRFTransmitSetup` requires valid `Timing` and exact dimensions
`4 x 1`. Record 0 carries version `1.0` and the whole-sample Chebyshev
advance. Record 1 carries the transmitter filter design. Records 2 and 3
carry the two groups of Chebyshev interpolation weights. The producer uses
the selected carrier and half the selected working sample rate for alignment.
Invalid producer inputs give a zero version. The header accessor also returns
zero for incompatible dimensions. `sys-iq-filter` checks the version, reads
the needed records, and computes IQ storage fit from its actual image sizes.

`DisplaySetupYC` requires valid `Timing` and exact dimensions `512 x 1`, version
`6.0`, with:

- record 1: CV prefilter design
- record 2: CV receiver state
- records 3/4: Y/C sharpen filters and parameters
- record 5: decoder phase, receiver state, PAL selection, decoder setup
- records 6/7: Y and C display-filter designs
- record 8: CV notch window, carrier and squared-carrier sums
- from record 9 upward: two CV carrier weights and the CV DC weight per tap
- from record 256 upward: fixed Y and C Kaiser window weights in convolution order
- from record 511 downward: two symmetric sharpening weights per distance from the center

`DisplayBeamSetup` requires valid `Timing` and exact dimensions `3 x 1`,
version `4.0`. Place its producer in the pre-`FrameH` display send pipeline.
The standard producer transports 16 MHz output geometry; the VGA producer uses
the requested VGA sample rate and native pixel-clock geometry when that rate is
zero. The payload is three texels:

- texel 0: version, mask aspect, output width, presentation height
- texel 1: reference fill scale (x, y), field height, unused
- texel 2: active-center offset (x, y), unused

The field height is the number of lines in one source field. It is the frame
height when progressive and half the full frame height when interlaced, so it
can be fractional. Do not read it as the full frame height: the presentation
height in texel 0 is the full frame height when interlaced. Bloom uses the
field height to normalize the mip levels.

The reference fill scale fills a 4:3 raster on one axis. It replaces the version 3
pixel aspect, which is no longer published. Presentation height is
source-independent. The beam consumer fetches this setup through
`cfetch_display_beam_setup()` while binding the actual image through `Source`;
The output height is not a contract accessor. `beam_fitted_output_height()` in
`beam-math.inc` combines the presentation height from texel 0 with the consumer's
actual `SourceSize.y`, and the consumer calls it after `cfetch_display_beam_setup()`. Do not query a future pass's size
from the send producer, use the setup texture as an image, or infer image fit
from the setup's allocation.

`DisplayClampSetup` requires valid `Timing` and exact dimensions `7 x 1`,
version `2.0`. Its producer variant transports either DSP-domain Y/C clamp
state (including the DSP porch guard) or native-domain RGB clamp state
(including the eight-clock guard), with limits, raster descriptor, selected
exception and horizontal phase. Select only the matching producer in a graph.
Each consumer must recompute its source/output allocation fit using its actual
image sizes; the send allocation is not an image-fit input.

`DisplayRGBFilterSetup` requires valid `Timing` and exact dimensions `256 x 1`.
The SD producer writes version `3.0`; the VGA producer writes version `4.0`.
Record 1 transports the normalized cutoff, tap count, Kaiser beta and gain.
Record 2 transports the input/output sample-width ratio.
Starting at record 3, each texel carries a fixed Kaiser window weight in
convolution order. The producer uses the
selected Timing working rate and, for VGA, the requested output rate and native
geometry. Select only the matching producer. The full-resolution filter
consumer fetches and validates this setup, retains its actual RGB image through
the `RGBFilterInput` alias and size semantic, and performs raster-dependent
sampling/convolution; it does not redesign the filter per output pixel.

Setup sends use exact texels and `R32G32B32A32_SFLOAT`. Setup producers may
read `Timing` in a fragment and must validate it before transport. Declare and
use the frontend-provided `TimingSize` semantic for sampler dimensions; do not
query sampler dimensions with `textureSize`. Setup
consumers validate both their setup texture and `Timing` when their computation
requires a timing dependency.

## Failure and diagnostic behavior

Invalid dimensions or versions are explicit consumer failures. A consumer
must use a consumer-owned invalid-state, NaN or bypass diagnostic rather than
silently retrying legacy profile data. The contract does not prescribe one
consumer-wide failure presentation. The current prototype's exact behavior
is not uniform; migration must preserve the intended invalid-state behavior
recorded by the specific consumer and package test.

Supported invalid data also includes out-of-domain profile/mode, invalid
storage geometry, nonpositive or infinite rates where the contract requires
finite positive values, inconsistent exception counts/offsets, and malformed
raster records. The timing validator checks dimensions, version, and exception
count/offset/capacity, not every semantic value in the payload; producers and
consumers own the remaining checks. The payload carries the complete selected
exception catalog at a documented offset.

## Precision

Packing is RGBA32F. Field/subframe rates, YC carrier and phase, working/output
rates, storage widths and horizontal frequency retain the precision and
acceptance limits documented for P64 migration. Vertex state is limited to
values that do not require fragment-only texture state; flat varying fields
must preserve exact integer/raster decisions and avoid lossy quantization.

The contract does not claim FP64 equivalence. Vulkan evidence is not evidence
of D3D12 numerical behavior.

## Producer ownership and lifetime

The producer selects the profile and writes the send; consumers do not reselect
it. In a graph, a send must precede every pass that fetches it and becomes
that pass's `Source`. Inserting a send changes `SourceSize`, source-relative
scaling and source aliasing for the next pass. Producers and consumers must
preserve real image inputs, aliases, sizes, output scales and feedback:

- timing-send setup and frame state must not replace consumer `Source`,
  `Original`, framebuffer size or feedback aliases
- setup-send producers must not infer pass allocations from adjacent sends
- consumers perform actual allocation and framebuffer-fit checks that cannot
  be known by the sender
- pass ordering and lifetime use the actual generated graph, not filename
  inclusion alone

## Stage 2 status

Stage 2 is complete for the agreed migration scope. The
[dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md) assigns all active consumer
requirements to existing payloads and pure helpers. Stage 3 may add a
versioned compact setup when computation placement requires shared
precomputation; the RGB SD/VGA filter design setup is such a refinement.
Existing Vulkan tests establish bounded payload/accessor evidence. Implement
the mapped state adaptations and graph changes in Stage 3. Audit and complete
passing unit test coverage of the entire contract fetch API; existing bounded
evidence does not establish that coverage. Pass established tests and full
RetroArch and librashader compilation tests on both backends. Matched legacy
spot comparisons on D3D12 and Vulkan are the graph integration tests. A custom
real-pass runner and inactive source consumers are excluded. This is not a
production-cutover claim.
