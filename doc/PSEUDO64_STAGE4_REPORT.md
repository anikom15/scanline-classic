# Pseudo-FP64 Stage 4: Other Consumers

This is an in-progress inventory and evaluation for the
[evaluation plan](PSEUDO64_EVALUATION_PLAN.md). No production shader has been
migrated, and an entry below is not an acceptance claim.

## Evaluation scope boundary

Malformed descriptors and transport are out of scope; candidates and tests
assume valid generated descriptors. Numerical behavior on GPUs other than the
evaluation reference, NVIDIA RTX 4060 Ti, is also out of scope. Focused
RetroArch compilation remains part of compatibility evaluation, but does not
claim D3D12 numerical execution.

## Operation inventory

This groups the current explicit FP64 operations by calculation and lists
representative callers; included and generated code also reaches additional
passes. Bounds below describe the prototypes, not a guarantee that every
current production input is bounded that way.

| Operation and representative source | Callers and current disposition |
| --- | --- |
| Profile clock/ratio lookup, field phase, modular and rational arithmetic in [`contract.inc`](../shaders/include/contract.inc) and [`generate_timing_profiles.py`](../scripts/generate_timing_profiles.py) | Timing send, legacy YC and other contract consumers. Stage 1 has a bounded integer-limb phase candidate; supported clocks are integral, normalized endpoints are equivalent, and discrete-gate semantics remain open. |
| Working/output width, FP64 packing and three-component transport in [`contract.inc`](../shaders/include/contract.inc), [`frame-width-transport.inc`](../shaders/include/frame-width-transport.inc), and [`timing-send.inc`](../shaders/include/timing-send.inc) | Timing send, legacy passes, displays, beam, noise and filters. Stage 2 has a bounded limb producer and stage 3 a canonical transport decoder. Malformed transport and numerical behavior on other GPUs are out of scope. |
| Raster starts, ends, searches and positions in [`raster-mapping.inc`](../shaders/include/raster-mapping.inc) and generated timing procedures | Display, signal, clamp, noise, Famicom and beam consumers. Stage 3 covers profile-derived samples with integer clocks and boundaries below `2^24`; it does not establish all callers or all ranges. |
| Field lengths in `contract_data_length` and generated `timing_profile_storage_length` | RF, noise, YC and timing paths. The uniform `contract_data_length` plus display half-width path has the bounded candidate below; generated exceptional-field storage length and other paths remain to be integrated. |
| Display output width, length and allocation comparisons in [`display-output-width.inc`](../shaders/include/display-output-width.inc) and [`display-component-timing.inc`](../shaders/include/display-component-timing.inc) | YBR, RGB, YPbPr, VGA, legacy display and beam. Half-width precomputation is covered only by the uniform-field candidate below; nonuniform lengths, presentation fitting and exceptional lines remain open. |
| Per-fragment display and bandlimit input position, floor, fraction and nearest selection in [`display-ybr-filter.inc`](../shaders/include/display-ybr-filter.inc), [`display-rgb-filter.inc`](../shaders/include/display-rgb-filter.inc), and [`sys-bandlimit-filter.inc`](../shaders/include/sys-bandlimit-filter.inc) | Current and legacy display/bandlimit passes. The bounded RGB nearest-selection candidate below matches production sample reads on selected profiles; bandlimit and full filter sampling remain open. |
| Physical horizontal-sync deskew in [`contract-storage.inc`](../shaders/include/contract-storage.inc) | Display RGB/YBR filters; it uses the unrounded physical boundary, not the packed integer start. The bounded residual candidate and sampled-texture integration below match the tested cases; full filter sampling remains open. |
| Clamp window clock-to-sample conversions and range intersection in [`clamp-render.inc`](../shaders/include/clamp-render.inc) | Current and legacy clamp/display CV paths. The bounded nonnegative fractional-window candidate below matches sampled production calls; profile-driven sampled consumer coverage remains open. |
| Field-rate division, multiplication and binary32 result in `contract_subframe_field_rate` | Timing send, signal standard, legacy frame vertical timing and phosphor. Field-clock numerators/denominators are generated; subframe counts, invalid modes, legacy fallback and rounding need their own candidate and tests. |
| Carrier-per-clock division and phase-to-gate in [`famicom-special.slang`](../shaders/famicom-special.slang) | Famicom color/emphasis. Raster reuse does not replace this FP64 phase calculation. Stage 3 demonstrates that tiny phase differences and contraction can change a gate; required gate semantics and a candidate remain open. |
| Frame-width scaling, forwarding and casts in [`noise-frame.inc`](../shaders/include/noise-frame.inc), [`rf-frame.inc`](../shaders/include/rf-frame.inc), [`sys-yc-frame.inc`](../shaders/include/sys-yc-frame.inc), [`beam.slang`](../shaders/beam.slang) and their callers | Some are only transport or promotion, but IQ-rate scaling, lengths, raster and validation are real downstream operations. Trace each reachable branch before removing a type or accepting a candidate. |
| `contract_frame_width_at_sample_rate` | No current `shaders/` callers were found; it has different clamping semantics and is not covered by the stage 2 producer. Recheck reachability if call sites change. |

The timing interfaces in `timing-profiles.inc`, `timing-presentation.inc`,
and `timing-raster-position.inc` contain declarations; their implementations
and callers must be considered separately. Lexical inventory alone does not
prove the reachability or completeness of a full preset.

## Sampling and precomputation experiment

The [production-facing harness](../tests/harness/consumer_precision.py) extracts
the current shared display and bandlimit mapping statements and calls the real
`contract_hsync_sample_offset` and `contract_data_length` functions on Vulkan.
It checks each separately rounded binary64 operation against an independent
rational model. The [FP32 control](../tests/experiments/shadercases/integration/pseudo64-consumer-float.comp)
deliberately narrows widths and intermediates; its SPIR-V has no FP64. It is
a negative control, not a migration candidate.

On the NVIDIA RTX 4060 Ti, Vulkan API 1.4.357, **5,689 cases** covered all 24
mode IDs, including legacy, 1 kHz, 13.5, 32 and 54 MHz, several lines and
binary32 offsets, plus a seeded length boundary (seed 42031). There were 4,849
display and 840 bandlimit records. The production arithmetic matched the
independently rounded oracle for all five recorded values. Against production,
the FP32 control differed in 1,630 floors, 3,470 fractions, 122 nearest-sample
choices, 3,234 physical deskew offsets and one field length. These counts
overlap and characterize this input set, not a failure rate for real images.

For example, mode 5 at rate bits `0x4290480f` and height 313 produces length
717650 in the FP64 path but 717649 in the float control. In a separate
display case, mode 1 at 13.5 MHz, line 234, `start=100313`, `x=1` and
zero shift, the 2:1 widths give an ideal position of 200628, while the
separately rounded FP64 operations produce floor 200627 and a binary32
fraction of 1.0. Across 4,177 tested display records with an exact 2:1 width
ratio, the ideal doubled position had a different floor in 68 cases.
Zero shift is a synthetic input here and can also arise with debug deskew
bypass; the experiment does not assert that every offset/line combination
occurs in normal presentation.

The arithmetic harness executes extracted expressions, not full filter
functions or their texture fetches. Its separate FP32
operations are deliberately non-contracted; it does not establish behavior
under every compiler contraction policy. The 1 kHz input is a lower bound,
not frequency quantization.

The [sampled RGB regression](../tests/test_vulkan_pseudo64_consumers.py)
compares production `display_rgb_sample` in debug nearest-sample bypass with
an FP64-free profile-width and sample-position candidate. Eleven selected
profile modes/rates and first-line output positions perform actual RGBA32F
texture reads; sampled indices and color channels match bit-for-bit, with at
least six distinct selected indices. The bounded candidate preserves the
separate multiply/divide rounding and uses nominal integer output width. This
does not cover deskewed rows, all 24 modes, bandlimit, FIR tap placement, or
filtered output.

## Bounded uniform field-length candidate

The [candidate](../tests/experiments/shadercases/integration/pseudo64-consumer-length.comp)
feeds the stage 2 GPU profile-width producer directly into the stage 3 limb
boundary operation, halves the positive width with the production lower
bound of one, and computes the uniform `ceil(width * height)`. The paired
[reference](../tests/shadercases/integration/reference-consumer-length.comp)
executes the real width producer, display output-width and length functions.
The [regressions](../tests/test_vulkan_pseudo64_consumers.py) compare all 24
mode IDs, seven working-rate bit patterns including both zero signs and the
seeded boundary, and heights 1, 240, 262 and 313 against an independent
rational/binary64 oracle. Candidate SPIR-V contains no FP64; all 672 valid
cases matched on the tested GPU.

The candidate explicitly rejects invalid modes, nonzero rates below 1 kHz
including subnormal bit patterns, nonfinite rates, nonintegral or invalid
heights, and results at or above `2^24`. Zero retains the profile's nominal
width fallback. Rejection is an experimental unsupported result, not a claim
that production already has these invalid-input semantics. This is a
uniform-field calculation; alternating/exceptional clock lengths,
presentation fitting and texture sampling are not covered. No RetroArch
compiler probe has yet been run for this candidate.

The candidate's worst-case loops are statically bounded: the width producer
uses at most 24 product, 53 normalization and 52 quotient iterations; the
boundary routine uses at most 24 product, 24 normalization, 52 denominator
normalization, 52 quotient and 52 fractional-bit iterations. These counts are
per field-length invocation, not per filter tap. The present FP64-dependent
code is not a performance bottleneck; compare operation frequency
and isolated timings where useful rather than treating these loop bounds as a
production-pass measurement.

## Bounded physical H-sync deskew candidate

The [FP64-free candidate](../tests/experiments/shadercases/integration/pseudo64-deskew.inc)
reconstructs the separately rounded binary64 physical start with integer
limbs and rounds its signed difference from the ceil-rounded stored start to
binary32, including ties-to-even. The helper assumes validated inputs. Its
standalone and profile wrappers reject unsupported inputs explicitly; they do
not define new production error semantics.

The supported output-width representation is `[1, 2^31]`, clock starts are
nonnegative integers below `2^24`, and nominal clocks are positive integers
below `2^24`. The stored start must equal the rounded-up physical start and
be below `2^24`. Zero and positive ratios below one are also supported.
The profile wrapper rejects invalid modes,
invalid heights or fields, nonfinite or nonzero sub-kHz rates, and
out-of-range widths and clock endpoints; zero rates retain nominal fallback.
Fractional-Hz rates above 1 kHz remain supported.
Characterizing deskew behavior outside this candidate's stated domain is out
of scope for the evaluation; this is not a claim about such inputs.

On the NVIDIA RTX 4060 Ti, Vulkan API 1.4.357, a standalone study used
16,449 accepted profile-derived and seeded synthetic cases, including
rounding ties and neighbors. Both the actual FP64 function and the candidate
matched the independent separately rounded rational oracle for every case;
five were below one and 606 endpoint-limit cases were excluded. A separate
seed-9207 regression covers more than 1,000 sub-unit cases, including
minimum-domain inputs and binary32 midpoint neighbors. The profile
integration test directly feeds GPU-generated widths and raster geometry to
the candidate: all 6,553 unique cases matched production and the oracle,
including 16 below one. This includes alternating
and exceptional lines and valid field parities; PC Engine interlace is not
required.

A real RGBA32F producer/consumer test also feeds transported production and
experimental widths and descriptors into a separate FP64-free fragment
consumer. Five selected legacy, SFC and PSX cases, including zero start,
match both the real `contract_hsync_sample_offset` and the independent
oracle. This is not a full display-filter texture-fetch or image comparison,
and malformed transport is excluded from this evaluation.
An additional PSX 1 kHz case injects a width generated by either the real
profile-width producer or the experimental producer into the timing texture;
the sampled physical start is `3412/3413`. This is a targeted width-record
override, not an unmodified end-to-end send at 1 kHz.

The shared scaled-width calculation uses bounded product, normalization and
quotient loops as for the field-length candidate above; the residual adds
bounded bit scans of at most 52 iterations and a 24-bit mantissa extraction.
The below-one path also rounds the subtraction to binary64 before converting
to binary32. This matters: for a physical start just below `3 * 2^-25`, the
binary64 subtraction rounds to a binary32 midpoint, producing `0xbf7ffffe`;
rounding the exact unrounded subtraction directly to binary32 would instead
produce `0xbf7fffff`. The below-one path runs the quotient loop rather than
the geometry-only boundary's early exit and adds at most 23 right shifts for
the subtraction under the stated bounds.
The profile and texture prototypes currently calculate the scaled ratio twice
per deskew invocation; these are feasibility costs, not measurements of a
production pass. The bounded residual cannot produce binary32 subnormals.

The [focused deskew compiler probe](../tests/experiments/shadercases/integration/pseudo64-profile-deskew.slang)
passed stable and nightly Vulkan and Windows D3D12. Logs under
`var/retroarch-test-logs` are `run-imtxeamb`, `run-ea588w3c`,
`run-3tqyb8ss` and `run-ud_as5rb` for the earlier candidate; the updated
below-one probe passed in `run-qpo2nhpy`, `run-g5x_fq6q`, `run-ofugeov_`
and `run-470wnv1f`, respectively. Nightly D3D12 used RSLC's
direct HLSL/tables path. These are compilation results, not D3D numerical
execution or evidence for untested GPUs.

## Bounded profile clamp-window candidate

The [FP64-free candidate](../tests/experiments/shadercases/integration/pseudo64-clamp.inc)
computes the actual profile width and raster boundaries, separately rounds
each clock-to-sample multiplication and division, rounds the binary64 sum,
then applies `ceil` and intersects the line's sample range. It supports
nonnegative binary32 clock endpoints equal to zero or at least `2^-20` and
below `2^24`; the minimum is an experimental arithmetic bound in clocks, not
a video-frequency increment. Widths are bounded to `[1, 2^31]`, cumulative
clock positions and calculated sample boundaries must be below `2^24`, and
the profile and rate validation follows the deskew candidate. Unsupported
inputs return an explicit failure, not a production error policy. Negative
endpoints, smaller nonzero endpoints, and larger results need separate
disposition before any complete clamp migration.

The [production reference](../tests/shadercases/integration/reference-profile-clamp.comp)
calls the real `clamp_sample_window`. The
[regression](../tests/test_vulkan_pseudo64_consumers.py) compares 45,871
profile-derived records against it and an independently rounded rational
oracle on the NVIDIA RTX 4060 Ti, Vulkan API 1.4.357. All matched, including
fractional clocks, empty and reversed windows, intersected endpoints,
alternating and exceptional lines, both field parities, legacy mode, zero
fallback, 1 kHz and fractional-Hz rates. The seven input windows per case are
synthetic: they do not prove all windows generated by
`clamp_horizontal_window` are covered.

The paired [window-generation comparison](../tests/shadercases/integration/reference-profile-clamp-reference.comp)
exercises the production `clamp_active_left`, `clamp_in_vertical_sync`,
`clamp_horizontal_window`, `raster_line_range`, and `clamp_sample_window`
helpers for both the selected line and its predecessor. Its experiment-only
candidate derives profile line clocks, constructs both horizontal windows,
clips each sample window to `data_length`, and applies the same pre-sample
validity predicate as `clamp_reference`. Across **52,424** records (8
clock-window/data-length variants for 6,553 unique profile/line cases), all
nine outputs matched production on the tested GPU. Cases include line
tracking on/off, both sync-measurement branches, and data lengths that clip
at the current line start. This covers clock-window generation and
pre-sample validity decisions, not subsequent random sample choice, tap
selection, texture reads, or output correction.

The [sampled consumer regression](../tests/test_vulkan_pseudo64_consumers.py)
calls production `clamp_sample_components` on an RGBA32F image. Its FP64-free
candidate recreates two uniform four-sample line windows, deterministic
random selection, centered tap placement and texture reads; both paths apply
full, luma-only and chroma-only correction masks, and cover bypass and
invalid-state results. Eleven seeded records span indices, frame hashes and
tap counts 1, 2, 3, 4 and 8. All output channels matched bit-for-bit on the
tested Vulkan GPU. The image is 11 texels wide and the state is synthetic and
uniform. Profile-driven exceptional rasters and timing-texture input remain
open.

The separate arithmetic is observable. For legacy mode at 32 MHz, line 1,
nominal width 858 and window endpoint `0.09375`, the working width is
approximately 2033.7777777777778. The production calculation gives boundary
2035; combining the clock terms before multiplication and division gives
2034. This is a synthetic empty-window example, not an asserted normal
presentation artifact.

Experiment-only tests exercise bounded limb addition with ties, neighbors and
16,384 seeded random pairs, and clock scaling over 16,384 seeded draws and
edge cases. They compare with separately rounded rational arithmetic. The
candidate SPIR-V has no FP64. Each window can invoke up to five bounded
scaled-width operations and two additions with at most 56 alignment shifts
each; the current clamp procedure requests two windows. These are operation
bounds, not production-pass performance measurements. The candidate gates
binary32 subnormal endpoints and does not require subnormal arithmetic in the
documented range.

The [isolated compiler probe](../tests/experiments/shadercases/integration/pseudo64-profile-clamp.slang)
passed stable and nightly Vulkan and Windows D3D12 in
`var/retroarch-test-logs/run-mdh87hm3`, `run-txe8o5d0`, `run-2n24unog`
and `run-_o95qkdj`, respectively. Nightly D3D12 used RSLC's direct
HLSL/tables path. Compilation does not establish D3D numerical execution.
Profile-driven sample selection and taps, `clamp_sample_components` over
profile-derived state, timing-texture transport, and the full preset have not
been validated by these results. Malformed descriptors and numerical
behavior on other GPUs are out of scope, not open validation tasks.

## Remaining work

Extend precision-preserving display sampling beyond first-line nearest
selection and broaden clamp testing to profile-driven exceptional rasters,
timing-texture transport and output correction, then evaluate full filter
output comparisons. Cover generated
exceptional storage length, field-rate arithmetic, Famicom carrier and gate
decisions, and the remaining beam/noise/legacy call paths. Expand rate,
rounding and valid generated-descriptor domain coverage, then use focused
stable/nightly Vulkan and Windows D3D12 compilation probes for each candidate.
Stage 4 is not complete until the operation inventory has dispositions backed
by the evidence required by the evaluation exit criteria.
