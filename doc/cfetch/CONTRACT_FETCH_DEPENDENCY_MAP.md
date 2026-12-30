# Contract Fetch Dependency Map

> **Superseded by clamp simplification:** the combined `display-clamp-yc`,
> `display-clamp-ybr` row and the "DSP Y/C clamps" row now apply to
> `display-clamp-ybr` alone, without `ClampInput` on the Y/C routes;
> `display-yc-sharpen-amp` now takes post-demodulation YBR, writes
> `R16G16B16A16` and runs between `display-clamp-ybr` and `display-ybr-filter`;
> `sys-clamp` is removed. The current order is in
> `presetdata/pipelines/disp/`. The rows below are not rewritten.

Stage 2 is closed for the implementation mapping below. This specifies Stage 3
changes, not completed consumer migration. See the [API](CONTRACT_FETCH_API.md),
[source routes](CONTRACT_FETCH_INTEGRATION_MATRIX.md), and
[plan](CONTRACT_FETCH_MIGRATION_PLAN.md).

## Scope and data ownership

The source pipeline audit finds 53 distinct modern targets after replacing
legacy node names: 36 timing consumers, three send producers and 14
timing-independent passes. Included but unused functions are not dependencies.
Inactive `agc`, `display-ypbpr`, `famicom-special` and `sys-clamp` are excluded
from this migration gate; do not add pipelines to justify their migration.

Timing selects the profile once. Consumers do not reselect it or read generated
profile properties. Fetches remain independent, fragment-only and exact-texel;
pure helpers compose fetched values before dependent rendering. Parameter-only
design work, MVP, coordinates and allocation-independent setup stay in vertex
when practical. Keep discrete varyings flat; preserve existing FP32 arithmetic,
precision acceptance, bypasses and diagnostics.

Fetch-dependent state precedes rendering, though fast exits may precede
fetches. Trust stable-helper preconditions instead of repeatedly validating;
validate external state at its boundary. Split compact producers when graphs
need different precomputations, including clamp, beam and presentation state;
do not add sends solely for uniformity.

The following shorthand identifies public accessor results, not consumer-owned
texture offsets. Use `cfetch_timing_*` accessors; validate dimensions/version
once at the boundary before accessing records.

| Key | Accessor suffix / contents |
| --- | --- |
| H | `header`: version, mode, native width, field height |
| G | `frame_geometry`: interlace, parity, native clocks, clock factor |
| N | `frame_storage`: native packed width/length, validity, full height |
| A | `active_placement`: left/top/active height/line tracking |
| R | `raster_pattern`, `exception_layout`, `exception`: descriptor and selected tail |
| C | `sync_dimensions`, `clamp_porch_end`, `beam_active_top` |
| Y | `yc_signal`: initial phase, native rate, carrier, PAL |
| S | `sample_geometry`: 32 MHz width, 16 MHz width/effective rate |
| W | `working_geometry`: 32 MHz length/packed width/effective rate, horizontal frequency |
| F | `field_rates`: field/subframe rates and validity |

`cfetch_timing_frameh_state()` is a fetch-free aggregate of H/G/N/A/R.
Fetch a record once when several fields are used. Repeated fetches are preferable
to costly computation or branching introduced solely to avoid them.

## Per-consumer implementation map

Consumers fetch transport records and construct raster-dependent state in
fragment. Do not move a vertex-only or otherwise reusable precomputation into a
full-resolution fragment loop; produce it in a compact send texture instead.
A send may be single-consumer when it avoids expensive repeated work, but each
producer must compute only values consumed by that graph.

| Consumer(s) | Fetch inputs | Procedure replacement / retained behavior |
| --- | --- | --- |
| `frameh` | H/G/N/A/R | Keep `frameh_read_state` and native image mapping; remove migrated-path property lookup using the active-left rule below. Original remains the image; Timing is not an image allocation. |
| `sys-sync`, `noise-dac` | H/G/N/A/R, C for sync | Feed `sync_state_from_timing` / `noise_dac_state_from_timing`; retain `sync-render` / `noise-render`, actual source/output fit and alpha. |
| `sys-ybr-yc3-pixel` | H/G/N/A/R, Y | Feed existing pixel conversion with transported phase/PAL/native rate; retain `sys-yc3-pixel-render`. |
| `noise-txrx-dsp` | H/R, S/W/Y, SystemSetup noise LOD when shared | Feed `noise_txrx_frame_from_timing` and `noise-render`; carrier absent is distinct from malformed carrier. Preserve frontend frame/subframe noise inputs. |
| `sys-bandlimit-cv` | H/N, S/W, SystemSetup SD design | Keep `sys_bandlimit_sample`, using the immediately preceding Sum pass as `Source` and DSP output. Fetch the precomputed design; do not run `sys_bandlimit_design` per output texel. |
| `sys-bandlimit` | H/N, S/W/Y, SystemSetup SD design | Native input -> 32 MHz output; fetch the SD design. Read the immediately preceding `noise-trace` image through `Source`; preserve both packed allocations. |
| `sys-bandlimit-vga` | H/N/Y, SystemSetup VGA design | Native input and output, native rate; fetch the native-domain VGA design. Read the immediately preceding `noise-trace` image through `Source`; preserve source-sized allocation. |
| `sys-ybr` | S/W, `SystemComponentSetup` | Fetch the selected component filter design, coefficients and taps; retain W-based storage checks and color conversion. |
| `sys-yc-luma-filter`, `sys-yc-chroma-filter` | S/W, Y for chroma, `SystemYCFilterSetup` | Fetch the selected-rate designs, tap weights, and trap sums; keep signal sampling and use Y.z for carrier presence. |
| `sys-ybr-yc`, `sys-yc` | H/R, S/W/Y | Replace `sys_yc_frame` and descriptor/PAL queries with width S.x, length W.x, phase Y.x, rate W.z, carrier Y.z, PAL Y.w. Keep modulation and UI imbalance/leakage work. |
| `sys-yc-amp` | Y | Replace carrier lookup with Y.z; keep `region_color_lock`, frontend region/FPS inputs, amplitude and bias. |
| `noise-trace`, `noise-txrx-pixel` | H/N/R; Y for trace | Replace `noise_frame` with native width/length/packed width. Derive `dyadic_max_lod` from that length and sample count; retain native phase/carrier for trace. |
| `noise-txrx-iq` | R, S/W | IQ raster width `S.x * 0.5`; derive IQ length and packed storage width from `W.x` with `rf_frame_from_cv_length`. Keep IQ noise rendering and its lack of carrier gating. |
| `sys-cv-rf-iq`, `display-cv-rf-iq` | W | `rf_frame_from_cv_length(W.x,...)`, respectively CV->IQ and IQ->CV; preserve modulation/interpolation and domain-specific fits. |
| `sys-iq-filter`, `display-iq-filter` | W; `SystemRFTransmitSetup` for transmit | Use the same IQ->IQ geometry helper and actual image sizes for fit. The receiver designs its filter in vertex. The RF transmit send designs its filter and aligns Chebyshev weights using `0.5 * W.z` and Y.z. |
| `display-cv` | H/R, S/W, DisplaySetupYC CV filter/receiver | Fetch fixed CV weights and notch sums; keep InputSignal sampling, comb processing, and source/output DSP fits. |
| `display-yc-demod` | H/R, S/W, DisplaySetupYC receiver/decoder | Retain raster remap, decoder, PAL decisions, source/output fit and bypass. |
| `display-yc-sharpen-amp` | W, DisplaySetupYC receiver/sharpen filters/parameters | Use setup texture weights and color lock, with vertex-computed dB gains and actual source fit. |
| `display-ybr-filter` | H/G/R, S/W/Y, DisplaySetupYC Y/C filter designs and Kaiser window weights | Retain `display_raster_output_length`, `display_raster_presentation_fits`, `display_ycc_sample`; input is DSP-packed, output is presentation rows. |
| `display-rgb-filter`, `display-rgb-vga-filter` | H/G/R, S/W/Y, matching DisplayRGBFilterSetup | Fetch the Kaiser design and window weights; compute the fractional sinc term using the actual sample position and retain Timing-based raster state, image fits and sampling. SD input/output widths S.x/S.y; VGA input uses native pixel-domain header width/storage and native pixel rate, while requested output width/rate uses `sample_geometry_from_values`. |
| `display-clamp-yc`, `display-clamp-ybr` | `DisplayClampSetup` | Fetch the shared DSP-domain clamp state, then recheck each actual source/output fit before the existing clamp renderer. |
| `display-clamp-rgb`, `display-clamp-rgb-vga` | `DisplayClampSetup` | Fetch native-domain state from the RGB setup variant; keep the eight-clock guard and recompute actual native allocation fits. |
| `famicom-rgb` | H/G/N/A/R | Build raster state from Timing records; retain palette conversion and active-pixel test, native source/output fits and interlace-aware active height. For tracked lines use `A.x + (line_width - H.z)` without profile lookups. No exact gate record is needed by this active consumer. |
| `framev` | H/G/N/F | Feed `framev_state`; preserve current-subframe field choice, Source and CRTLinearFeedback sampling. |
| `phosphor-trichrome` | F | Keep fast bypass, source alpha, persistence and Phosphor3Feedback; respect rate validity. |
| `beam`, `beam-vga` | H/G/N/A/C, S/W/Y for VGA rate, `DisplayBeamSetup` | Produce size-independent frame geometry in a pre-FrameH send pipeline; VGA uses requested width/rate from pure sample geometry. The beam fetches the named setup and reads the preceding image through `Source`/`SourceSize`. Compute output-height fit from the consumer's actual `SourceSize`; do not query a future pass's size from the send. Keep beam geometry and image sampling in the consumer. |

## Pure-helper rules needed during Stage 3

- **Active left:** when A.w enables line tracking, use
  `A.x + (line_width - H.z)`, as `clamp_active_left` already does. The generator
  enables this only for front-porch modes without alternating line clocks;
  otherwise keep A.x. Do not rediscover profile properties in FrameH/Famicom.
- **VGA geometry:** pass Y.y/H.z and `vec4(S.x,W.z,S.y,S.z)` to
  `sample_geometry_from_values` with `VGA_OUTPUT_FS`. Zero selects native
  geometry. This does not change the preceding SD RGB input domain.
- **Output storage:** use the existing descriptor-based
  shared raster output-length / presentation-fit procedures for display rows,
  retaining fractional field height. Do not infer lengths from framebuffer
  size or a rounded sample rate. Native and 32 MHz lengths are already N/W.
- **Pixel clamp:** populate width/length/packed width from H/N, sync/porch from
  C, placement from A, raster from R and porch maximum from Y.y; preserve the
  native guard of 8 clocks. DSP clamps retain Y.y * 0.1 microseconds.
- **Exception state:** build local selected state once before raster helpers.
  Current valid catalog descriptors have zero or one exception; retain that
  fast path. Transport tests cover multiple entries, but extending every
  renderer to hypothetical future descriptors is not a Stage 2/3 requirement.
- **Famicom optional gate:** retain the existing API/operand proof; its source
  consumer is inactive and is not a migration prerequisite.

## Producer, alias and allocation map

The [source-route matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md) identifies every
affected pipeline. Apply these rules at its existing nodes, not by guessed
shader name or by rebuilding unrelated stages.

| Topology | Stage 3 graph instruction |
| --- | --- |
| Every system graph, including TTL/Famicom/VGA/IQ | List Timing in the pre-FrameH send phase, RGBA32F 64 x 1; preserve FrameH RGBA16F 2048 x 2048 and its `Original` image binding. Send-based routes select the separate `frameh-fetch.slang`, which reads `Timing`/`TimingSize`; routes not yet migrated retain `frameh.slang`. |
| PCE composite prototype | List `send/sys/timing.json`, `send/sys/rgb.json`, and `send/disp/cv-sd.json` before the system pipeline. `sys-bandlimit-cv` reads the named SystemSetup and its preceding Sum image through `Source`. Keep the image sequence `Sum -> bandlimit`, output 1024 x 1024 R16F, and terminal noise output aliased InputSignal. |
| PCE RF prototype | List `send/sys/timing.json`, `send/sys/rgb-bandlimit.json`, and `send/disp/cv-sd.json` before the system pipeline. The migrated PCE IQ graph uses the bandlimit-only setup because its noise stage is IQ-domain, and aliases the final CV output as InputSignal for the CV display. |
| SD system graphs using DSP noise | Put the combined SystemSetup in a pre-FrameH system send pipeline. Bandlimit and DSP noise fetch its transported values by name; keep the image pipeline and its input signal unchanged. |
| SD bandlimit graphs using only IQ noise | Put the SD bandlimit-only setup in a pre-FrameH system send pipeline; do not calculate the unused DSP noise LOD. If DSP noise also appears in the graph, select the combined setup. |
| VGA bandlimit | Insert the native-domain VGA bandlimit-only setup; do not calculate the unused DSP noise LOD or SD design. Preserve native rate/geometry and source-sized allocation. |
| Graphs with `sys-ybr` | Produce `SystemComponentSetup` (RGBA32F 64 x 1) in a pre-FrameH system send pipeline; it reads Timing and carries the selected-rate component filter design, normalization and tap weights. Do not add it to graphs without `sys-ybr`. |
| Graphs with both system YC filter passes | Produce `SystemYCFilterSetup` (RGBA32F 128 x 1) in the pre-FrameH send phase, ordered after Timing; it transports both filter designs, their weights and the trap sums. Do not add it to other graphs. |
| TTL and other routes without bandlimit or DSP-noise setup consumers | Do not add SystemSetup. |
| CV display | Produce DisplaySetupYC RGBA32F 512 x 1 in a pre-FrameH display send pipeline. The later `display-cv` consumes it by name, reads terminal system image InputSignal as its image and outputs 1024 x 1024 RG16F. |
| YC display | Produce DisplaySetupYC in the pre-FrameH display send phase; keep the terminal system image as InputSignal and preserve the original source-sized `display-input-yc` allocation. |
| DSP Y/C clamps | Produce DisplayClampSetup RGBA32F 7 x 1 in the pre-FrameH display send phase and share it with the later YBR clamp. Keep the actual clamp input on the image path under ClampInput; the compact send does not define the clamp image allocation. |
| RGB SD/VGA clamps | Produce native RGB DisplayClampSetup RGBA32F 7 x 1 in the pre-FrameH display send phase. Keep the actual image input under ClampInput. |
| RGB SD/VGA display | No DisplaySetupYC is needed by RGB-only filter/clamp. Preserve display input Source; keep filter RGBA16F 2048 x 512, native clamp domain, and DSP input/requested output filter domains. |
| RGB SD/VGA filter setup | Produce the matching DisplayRGBFilterSetup variant in the pre-FrameH display send phase. The later filter fetches it by name while reading the clamp image as RGBFilterInput with its actual size semantic. The 256 x 1 RGBA32F setup supplies the design and fixed window weights. The image filter uses its 2048 x 512 output allocation. |
| CV/IQ subsequences | Keep CV->IQ->filters/noise->CV order and existing source-sized allocations/formats. Each consumer uses actual image SourceSize/OutputSize and CV/IQ length/packed width from `rf_frame_from_cv_length`; no setup texture stands in for CV or IQ. Alias final CV as InputSignal when followed by CV display. |
| Presentation/post | Retain CRTLinearFeedback and Phosphor3Feedback bindings by shader names and frame lifetime. FrameV remains source-width x 626; beam remains viewport-scaled with linear/mipmap input. Preserve all later Source images. |
| Beam frame setup | Produce the rate-specific, size-independent `DisplayBeamSetup` (RGBA32F 3 x 1) in the pre-FrameH display send phase. The beam consumer reads the preceding image through `Source`/`SourceSize` and computes the final output-height fit. Do not query the future allocation from the send or infer it from the neighboring send pass. |

Setup producers read Timing and explicit sideband inputs, not image pixels from
Sum or InputSignal. Select producer variants from the precomputations consumed
by the graph; never compute unused filter designs or noise LODs. Order them in
the pre-FrameH send phase by their actual data dependencies. Preserve
shader `#pragma name` aliases (Timing, Sum, SystemSetup, CRTLinear, Phosphor3)
and explicit overrides (InputSignal, DisplaySetupYC). When an image pass
immediately precedes its consumer, use the built-in Source/SourceSize binding;
do not preserve an alias solely for a setup send that has moved before FrameH.

`SystemComponentSetup` is separate from the bandlimit/noise setup because those
graphs do not consume the component filter design. The producer reuses the
component filter procedure from `sys-component-filter.inc` and publishes the
weights and normalization in its 64 x 1 texture.

`SystemYCFilterSetup` is selected only by the three routes containing both
system YC filters. Its 128 x 1 producer publishes the selected working-rate
designs, weights and trap sums for sample-domain convolution.

`SystemRFTransmitSetup` is a separate 4 x 1 send for routes containing
`sys-iq-filter`. It runs after Timing and before FrameH. The producer keeps
the existing RF channel and tracking controls and transports the filter design
and timing-dependent alignment. The transmit image pass reads the adjacent
CV-to-IQ output through `Source` and uses its real size for the packed IQ fit.

Actual allocation checks remain in consumers: packed lengths never come from
send dimensions. The first image consumer after a setup must restore both its
sampler and source-relative scaling; restoring only the sampler is insufficient.
For nonstandard topology sizes, preserve the pre-insertion image allocation,
not a blanket 1024 default.

## Exclusions and exit

Keep these 14 timing-independent nodes unchanged: color, bezel, crt-linear,
crt-curve, mask, display-input-rgb, display-input-yc, display-rgb-amp,
limiter-rgb, limiter-yc, special-pce, sum-pce, sys-cv-amp and sys-rgb-amp.
Only their image bindings/scaling need adjustment if an upstream send displaces
Source. Region-only color processing is not timing profile transport.

All 36 active consumer targets have data, stage, image and allocation ownership
above. No additional payload layout is required for them. Implement the pure
state adaptations and graph changes in Stage 3. Pass established tests, all
RetroArch and librashader compilation tests on both backends, and contract
fetch API unit coverage. Matched legacy PNG comparisons on both backends are
the graph integration tests; the plan also requires one targeted source graph
test for sampler bindings, but no other graph-regression suite.
