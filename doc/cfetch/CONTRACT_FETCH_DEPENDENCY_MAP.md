# Contract Fetch Dependency Map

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

All data in this table is constructed in fragment before rendering. The
existing parameter-only parts of the named procedures remain local; a new
setup send is not required for a single-use filter or RF design.

| Consumer(s) | Fetch inputs | Procedure replacement / retained behavior |
| --- | --- | --- |
| `frameh` | H/G/N/A/R | Keep `frameh_read_state` and native image mapping; remove migrated-path property lookup using the active-left rule below. Original remains the image; Timing is not an image allocation. |
| `sys-sync`, `noise-dac` | H/G/N/A/R, C for sync | Feed `sync_state_from_timing` / `noise_dac_state_from_timing`; retain `sync-render` / `noise-render`, actual source/output fit and alpha. |
| `sys-ybr-yc3-pixel` | H/G/N/A/R, Y | Feed existing pixel conversion with transported phase/PAL/native rate; retain `sys-yc3-pixel-render`. |
| `noise-txrx-dsp` | H/R, S/W/Y, SystemSetup noise LOD when shared | Feed `noise_txrx_frame_from_timing` and `noise-render`; carrier absent is distinct from malformed carrier. Preserve frontend frame/subframe noise inputs. |
| `sys-bandlimit-cv` | H/N, S/W, SystemSetup bandlimit when shared | Keep `sys_bandlimit_sample`, using native Sum input and DSP output. Otherwise compute the same `sys_bandlimit_design` locally from Y.y/W.z and UI parameters. |
| `sys-bandlimit` | H/N, S/W/Y | Native input -> 32 MHz output; reuse shared SystemSetup design when available, otherwise `sys_bandlimit_design(Y.y,W.z,...)`. Preserve both packed allocations. |
| `sys-bandlimit-vga` | H/N/Y | Native input and output, native rate; design locally with `sys_bandlimit_design(Y.y,Y.y,...)`. Do not use the SD setup design or SD width. |
| `sys-ybr` | S/W | Replace profile-derived length/rate with W; retain component filter design, coefficients, taps and color conversion. |
| `sys-yc-luma-filter`, `sys-yc-chroma-filter` | S/W, Y for chroma | Retain Gaussian/Butterworth design and rendering; normalize by W.z and use Y.z for carrier. |
| `sys-ybr-yc`, `sys-yc` | H/R, S/W/Y | Replace `sys_yc_frame` and descriptor/PAL queries with width S.x, length W.x, phase Y.x, rate W.z, carrier Y.z, PAL Y.w. Keep modulation and UI imbalance/leakage work. |
| `sys-yc-amp` | Y | Replace carrier lookup with Y.z; keep `region_color_lock`, frontend region/FPS inputs, amplitude and bias. |
| `noise-trace`, `noise-txrx-pixel` | H/N/R; Y for trace | Replace `noise_frame` with native width/length/packed width. Derive `dyadic_max_lod` from that length and sample count; retain native phase/carrier for trace. |
| `noise-txrx-iq` | R, S/W | IQ length `ceil(W.x * 0.5)`, width `S.x * 0.5`; repack and recompute IQ LOD. Keep IQ noise rendering and its lack of carrier gating. |
| `sys-cv-rf-iq`, `display-cv-rf-iq` | W | `rf_frame_from_cv_length(W.x,...)`, respectively CV->IQ and IQ->CV; preserve modulation/interpolation and domain-specific fits. |
| `sys-iq-filter`, `display-iq-filter` | W; Y for transmit alignment | Same helper with IQ->IQ. Keep region/tracking/filter design local; transmit Chebyshev alignment uses `0.5 * W.z` and Y.z, not nominal 16 MHz. |
| `display-cv` | H/R, S/W, DisplaySetupYC CV filter/receiver | Retain InputSignal sampling, prefilter/receiver work and source/output DSP fits. |
| `display-yc-demod` | H/R, S/W, DisplaySetupYC receiver/decoder | Retain raster remap, decoder, PAL decisions, source/output fit and bypass. |
| `display-yc-sharpen-amp` | W, DisplaySetupYC receiver/sharpen filters/parameters | Retain color lock, sharpening and amplification, with actual source fit. |
| `display-ybr-filter` | H/G/R, S/W/Y, DisplaySetupYC Y/C filter designs | Retain `display_ybr_output_length`, `display_ybr_presentation_fits`, `display_ycc_sample`; input is DSP-packed, output is presentation rows. |
| `display-rgb-filter`, `display-rgb-vga-filter` | H/G/R, S/W/Y | Replace profile part of `display_rgb_frame`; keep Kaiser design and sampling. SD input/output widths S.x/S.y; VGA input remains S.x but requested output width/rate uses `sample_geometry_from_values`. |
| `display-clamp-yc`, `display-clamp-ybr` | H/G/N/A/R/C, S/W/Y | Replace composed `clamp_read_timing` fetches; feed `clamp_state_from_timing` and existing clamp renderer in DSP domain. |
| `display-clamp-rgb`, `display-clamp-rgb-vga` | H/G/N/A/R/C, Y | Replace `clamp_state` profile work with native-domain state; keep eight-clock guard and actual native allocation fits, not the DSP guard. |
| `famicom-rgb` | H/G/N/A/R | Replace `famicom_raster_state`; retain palette conversion and active-pixel test, native source/output fits and interlace-aware active height. No exact gate record is needed by this active consumer. |
| `framev` | H/G/N/F | Feed `framev_state`; preserve current-subframe field choice, Source and CRTLinearFeedback sampling. |
| `phosphor-trichrome` | F | Keep fast bypass, source alpha, persistence and Phosphor3Feedback; respect rate validity. |
| `beam`, `beam-vga` | H/G/N/A/C, S/W/Y for VGA rate | Use `beam_frame_from_timing`; VGA uses requested width/rate from pure sample geometry. Keep beam geometry, active-center calculation, aspect, source scaling and image sampling. |

## Pure-helper rules needed during Stage 3

- **Active left:** when A.w enables line tracking, use
  `A.x + (line_width - H.z)`, as `clamp_active_left` already does. The generator
  enables this only for front-porch modes without alternating line clocks;
  otherwise keep A.x. Do not rediscover profile properties in FrameH/Famicom.
- **VGA geometry:** pass Y.y/H.z and `vec4(S.x,W.z,S.y,S.z)` to
  `sample_geometry_from_values` with `VGA_OUTPUT_FS`. Zero selects native
  geometry. This does not change the preceding SD RGB input domain.
- **Output storage:** use the existing descriptor-based
  `display_ybr_output_length` / presentation-fit procedures for display rows,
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
| Every system graph, including TTL/Famicom/VGA/IQ | Insert Timing before FrameH, RGBA32F 64 x 1; preserve FrameH RGBA16F 2048 x 2048 and its Original image binding. Enable the send path. Retain Timing for every downstream fetch. |
| PCE composite prototype | Keep `Sum -> SystemSetup -> bandlimit`: RGBA32F 3 x 1 setup; `sys-bandlimit-cv` reads Sum, not setup Source; output remains 1024 x 1024 R16F. Keep the terminal noise output aliased InputSignal. |
| Other SD system graphs sharing bandlimit/noise setup | Insert SystemSetup immediately before bandlimit; alias the displaced image `SystemInput` and bind it explicitly in the bandlimit consumer. Keep 1024 x 1024 output and original format. Noise uses retained SystemSetup and its unchanged real Source later. |
| Single-use setup / VGA / TTL | Do not add SystemSetup solely for uniformity. Use pure local design/LOD with fetched inputs. In particular VGA bandlimit retains native rate/geometry and its source-sized allocation. |
| CV display | Alias terminal system image InputSignal, then insert DisplaySetupYC RGBA32F 8 x 1 before prefilter. `display-cv` reads InputSignal, not setup Source, and outputs 1024 x 1024 RG16F. |
| YC display | Insert DisplaySetupYC before display input; retain terminal system image as InputSignal. Rebind the immediately following `display-input-yc` image and its allocation to that image, not the 8 x 1 setup. Preserve its previous source-sized dimensions (1024 x 1024 for the SD paths). |
| RGB SD/VGA display | No DisplaySetupYC is needed by RGB-only filter/clamp. Preserve display input Source; keep filter RGBA16F 2048 x 512, native clamp domain, and DSP input/requested output filter domains. |
| CV/IQ subsequences | Keep CV->IQ->filters/noise->CV order and existing source-sized allocations/formats. Each consumer uses actual image SourceSize/OutputSize and CV/IQ length/packed width from `rf_frame_from_cv_length`; no setup texture stands in for CV or IQ. Alias final CV as InputSignal when followed by CV display. |
| Presentation/post | Retain CRTLinearFeedback and Phosphor3Feedback bindings by shader names and frame lifetime. FrameV remains source-width x 626; beam remains viewport-scaled with linear/mipmap input. Preserve all later Source images. |

Setup producers read Timing only, not Sum or InputSignal pixels. Their position
is a graph/lifetime decision, not a data dependency on those images. Preserve
shader `#pragma name` aliases (Timing, Sum, SystemSetup, CRTLinear, Phosphor3)
and explicit overrides (InputSignal, DisplaySetupYC). New SystemInput is a
planned alias, not claimed to exist in current source.

Actual allocation checks remain in consumers: packed lengths never come from
send dimensions. The first image consumer after a setup must restore both its
sampler and source-relative scaling; restoring only the sampler is insufficient.
For nonstandard topology sizes, preserve the pre-insertion image allocation,
not a blanket 1024 default. Check each generated graph during Stage 3.

## Exclusions and exit

Keep these 14 timing-independent nodes unchanged: color, bezel, crt-linear,
crt-curve, mask, display-input-rgb, display-input-yc, display-rgb-amp,
limiter-rgb, limiter-yc, special-pce, sum-pce, sys-cv-amp and sys-rgb-amp.
Only their image bindings/scaling need adjustment if an upstream send displaces
Source. Region-only color processing is not timing profile transport.

All 36 active consumer targets have data, stage, image and allocation ownership
above. No additional payload layout is required for them. Implement the pure
state adaptations and graph changes in Stage 3; add focused regressions for
changed procedures there. Existing Vulkan texture/procedure evidence is the
Stage 2 gate. Librashader production-graph compilation and matched PNG checks
are post-migration work, not custom-runner prerequisites.
