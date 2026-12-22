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
| Field lengths in `contract_data_length` and generated `timing_profile_storage_length` | RF, noise, YC and timing paths. The uniform `contract_data_length` plus display half-width path has the bounded candidate below. A test-only generated exceptional-field storage-length limb is paired against the production function below; full caller integration remains open. |
| Display output width, length and allocation comparisons in [`display-output-width.inc`](../shaders/include/display-output-width.inc) and [`display-component-timing.inc`](../shaders/include/display-component-timing.inc) | YBR, RGB, YPbPr, VGA, legacy display and beam. Presentation fitting has sampled real-preset and filter integration below; complete output-width and nonuniform-length migration remain open. |
| Per-fragment display and bandlimit input position, floor, fraction and nearest selection in [`display-ybr-filter.inc`](../shaders/include/display-ybr-filter.inc), [`display-rgb-filter.inc`](../shaders/include/display-rgb-filter.inc), and [`sys-bandlimit-filter.inc`](../shaders/include/sys-bandlimit-filter.inc) | Current and legacy display/bandlimit passes. The bounded RGB nearest-selection candidate below matches production sample reads on selected profiles; bandlimit and full filter sampling remain open. |
| Physical horizontal-sync deskew in [`contract-storage.inc`](../shaders/include/contract-storage.inc) | Display RGB/YBR filters; it uses the unrounded physical boundary, not the packed integer start. The bounded residual candidate and sampled-texture integration below match the tested cases; full filter sampling remains open. |
| Clamp window clock-to-sample conversions and range intersection in [`clamp-render.inc`](../shaders/include/clamp-render.inc) | Current and legacy clamp/display CV paths. The bounded nonnegative fractional-window candidate below matches sampled production calls; profile-driven sampled consumer coverage remains open. |
| Field-rate division, multiplication and binary32 result in `contract_subframe_field_rate` | Timing send, signal standard, legacy frame vertical timing and phosphor. A bounded integer-limb candidate is now paired against the production function and covers generated/profile and realized-preset domains; invalid mode, legacy and subframe edge decisions remain explicitly gated. |
| Carrier-per-clock division and phase-to-gate in [`famicom-special.slang`](../shaders/famicom-special.slang) | Packaged Famicom waveform shader. An FP64-free SFC-profile phase candidate matches the sampled production phase indices below; complete shader integration remains open. |
| Frame-width scaling, forwarding and casts in [`noise-frame.inc`](../shaders/include/noise-frame.inc), [`rf-frame.inc`](../shaders/include/rf-frame.inc), [`sys-yc-frame.inc`](../shaders/include/sys-yc-frame.inc), [`beam.slang`](../shaders/beam.slang) and their callers | Some are only transport or promotion, but IQ-rate scaling, lengths, raster and validation are real downstream operations. Trace each reachable branch before removing a type or accepting a candidate. |
| `contract_frame_width_at_sample_rate` | No current `shaders/` callers were found. Remove the unused helper entirely as part of the production FP64 migration; it has not yet been removed. |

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
presentation fitting and texture sampling are not covered. A fragment
adaptation of this candidate passed the RetroArch compiler matrix below.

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

## Generated exceptional-field storage length candidate

The test-only [candidate](../tests/shadercases/integration/pseudo64-profile-storage.comp)
feeds the stage 2 width limbs through the existing bounded ceiling-ratio
operation. It receives the independently derived field clock sum and nominal
line width for the selected JSON profile/field; it does not receive a
precomputed width or storage result. The
[production reference](../tests/shadercases/integration/reference-profile-storage.comp)
calls `contract_working_frame_width` and
`timing_profile_storage_length` directly.

The paired Vulkan regression covers all generated profile modes at their
JSON-defined progressive/interlaced field heights, including valid half-line
heights, odd/even field parity and frame parity. The realized working-rate
domain for this regression is the 32 MHz SD working rate.
The candidate SPIR-V contains no FP64. It is bounded to the existing
`[1, 2^31]` width and below-`2^24` raster-result domain; invalid modes,
invalid heights and unrepresentable results return a sentinel. Legacy mode zero
retains its existing `ceil(legacy)` fallback. This covers the generated
storage-length arithmetic, but not field-rate arithmetic, presentation fitting,
texture transport or full preset allocation behavior.

## Realized VGA zero-working-rate domain

The zero-working-rate domain is covered only where shipped presets actually
reach it. The [Teradrive preset](../presetdata/input/computer/teradrive.json)
combines profile 4 (MD) with `sys/rgb-vga` and `crt-rgb-vga`, and defines a
30 MHz VGA output rate. The
[PC-KD863G preset](../presetdata/input/computer/pckd863g.json) combines profile
6 (PC Engine) with `crt-rgb-vga` and defines a 25 MHz VGA output rate.

In this domain, [display-rgb-vga-filter.slang](../shaders/display-rgb-vga-filter.slang)
passes zero as the working rate and a positive parameter as the output rate.
The [VGA beam](../shaders/beam-vga.slang) also uses the same zero-working,
positive-output split. `sys-bandlimit-vga.slang` uses zero directly for nominal
VGA geometry rather than the 32 MHz SD working rate.

The paired `pseudo64-profile-vga-storage` probe compares the real
`contract_working_frame_width(mode, 0.0)` input nominal width and
`contract_working_frame_width(mode, output_rate)` output width with the
stage-2 FP64-free width limbs. Profile IDs are not generated mode IDs:
Teradrive's profile 4 maps to modes 11-18, and PC-KD863G's profile 6 maps to
modes 22-23. The test derives those mode IDs and documented source sizes from
the timing JSON, and the rates from the presets. It tests both frame and field
parities. Candidate SPIR-V contains no FP64.

On the NVIDIA RTX 4060 Ti, 120 cases matched both the production storage lengths
and an independently rounded JSON-derived oracle. The previous test mistakenly
used generated modes 4 and 6, both SFC, while labeling them MD and PC Engine;
its VGA preset coverage claim was invalid. This does not establish full preset
allocation behavior.

## Field-rate and Famicom carrier probes

The [field-rate production reference](../tests/shadercases/integration/reference-profile-field-rate.comp)
calls `contract_subframe_field_rate` directly. The
[FP32 control](../tests/shadercases/integration/pseudo64-profile-field-rate.comp)
uses JSON-derived pixel clocks and field clocks, but it is a negative-control
narrowing rather than an accepted double-free candidate.

The FP32 narrowing control is retained as negative evidence: its SPIR-V has no
FP64, but it differed from the real `contract_subframe_field_rate` in 363 of
912 sampled field-rate results. It is not a candidate.

The integer-limb candidate reproduces the production binary64 division and
subframe multiplication with bounded uvec2/uvec3 arithmetic, then rounds the
result to binary32. It contains no FP64 SPIR-V. On the NVIDIA RTX 4060 Ti,
Vulkan matched the real FP64 contract in all 912 generated profile/height,
parity, frame and subframe-count cases tested (subframes 1-4).

The profile source-mode matrix covers SFC, PSX, canonical/generic, Mega Drive,
Neo Geo and PC Engine. It derives generated mode IDs and documented source
heights from the timing JSON rather than treating profile IDs as mode IDs.
All 976 profile/mode/height/parity/subframe cases matched the production
function and an independently rounded oracle on the RTX 4060 Ti; their
55 Hz PAL/NTSC classification decisions also matched. This passes selected
mode IDs directly and does not test the preset's mode-selection procedure or
complete FrameV/phosphor output. An earlier matrix mislabeled modes 2-6 as
profile IDs and did not establish the claimed preset coverage.
The candidate also rejects invalid/negative modes, zero or infinite heights,
zero subframes and invalid profile selections explicitly. Legacy mode 0 remains
outside the candidate and retains its documented fallback behavior; malformed
descriptors and transport are out of scope.
The [focused Slang probe](../tests/experiments/shadercases/integration/pseudo64-profile-field-rate.slang)
passed the RetroArch compiler matrix below. This does not claim D3D numerical
equivalence or full FrameV/phosphor integration.

The existing texture-backed Famicom gate probe exercises injected phases
and contraction-sensitive gate boundaries, but its reader uses a fixed
`1/12` carrier ratio; it does not establish SFC profile carrier coverage.
No double-free migration is accepted from that probe.

A prior profile-1 probe compared 33,152 sample/color/emphasis cases with a
hand-written FP64 calculation that omitted the shader's initial phase and
system offset. It did **not** execute the production phase function and cannot
establish production gate equivalence.

The new [production reference](../tests/shadercases/integration/reference-famicom-phase.comp)
calls the actual contract initial-phase and signal-standard functions and
extracts `famicom_phase_cycles` from the packaged shader. The
[experimental candidate](../tests/experiments/shadercases/integration/pseudo64-famicom-phase.inc)
uses the stage 1 profile-phase candidate and integer limbs to reproduce the
separately rounded binary64 carrier product, initial-phase addition and
system-offset subtraction before converting the fractional phase to binary32.
It handles the four SFC modes only; SFC is a
[documented Famicom timing estimate](theory/famicom.md), not a dedicated
Famicom hardware profile. Active-video sample indices are bounded to
`[24, 2^24)`; actual SFC active samples start above that lower bound.
Candidate SPIR-V contains no FP64.

On the RTX 4060 Ti, 259,680 sampled cases covered all four SFC standards,
documented 224-line and 448-line source heights, both field orders, frame
counts 0-3, 7 and `2^32-1`, selected active lines and complete 24-clock
residue periods, including debug-forced PAL on NTSC. All integer UI phase
offsets from -180 to 180 degrees were tested for one frame and field order;
five offsets were tested across the broader matrix. The revised candidate's
largest circular phase error was zero against the FP64 reference and
`6.391e-8` cycles against the independent rational oracle; all 12-step phase
indices matched.

The previous FP32-residue candidate was not adequate at gate boundaries:
10,408 of 309,120 adversarial fractional-offset cases changed the phase index.
The revised candidate matched the production index in a separate **80,864**
case regression: 59,136 adjacent-float threshold cases, 20,000 seeded
fractional offsets (seed 93814), and 1,728 zero/subnormal-transition cases.
On this GPU the production expression matched explicit fused multiply-add in
all those cases; explicitly preventing contraction changed **628** indices.
The candidate therefore specifies `fma` for this gate. This selects the
observed Vulkan reference semantics; it does not assert that every production
compiler currently contracts the implicit expression, or establish D3D12
numerical equivalence.

The [fragment harness](../tests/harness/famicom_waveform.py) extracts the
packaged waveform fragment and compares its real raster and phase procedures
with the FP64-free SFC candidate on actual Vulkan images. A 1024-by-512
RGBA32F producer is read at the shader's real packed coordinates; 29,590
fragment records matched production output bits and an independently
constructed voltage/gate oracle. They cover every one of the 512
color/level/emphasis combinations at all 12 phase indices and both 256- and
512-pixel source widths, plus four SFC standards, both source heights and
field orders, selected exceptional/active/blanking boundaries, texture-fit
failure and out-of-range samples. The output comparison is RGBA32F before
the production R16 output conversion. The harness supplies vertex-derived
state per fragment, rather than executing the production vertex stage; it is
not a full preset rendering. The oracle models this GPU's binary32 reciprocal
lowering for the voltage division, while candidate-versus-production output
comparison is bit-exact.

Both updated Famicom probes passed the RetroArch compiler matrix below.
Famicom timing is restricted to SFC modes; zero carrier and unrelated timing
modes are outside its scope. These are sampled results, not a proof over all
frames, offsets or pixels. The packaged shader still contains FP64 and no
production migration is claimed. In particular, migration must preserve the
chosen gate semantics and resolve backend behavior before making a broader
cross-backend equivalence claim.

The fragment experiment currently recalculates profile phase and geometry per
fragment. The scaled-product helper has bounded 24-bit product and
normalization loops and up to 52 quotient iterations; the new subtraction
adds at most 56 alignment and 56 normalization shifts, and the fractional
conversion adds at most 53 normalization and 23 mantissa steps. These bounds
exclude the stage 1 phase and geometry-search work and are not real-pass
timings; moving shared work out of fragments is a migration/performance task.

## Remaining-operation disposition

| Operation family | Realized disposition |
| --- | --- |
| Contract frame width at sample rate | No `shaders/` caller was found. The mapped change is to remove this unused helper entirely; the removal is not yet implemented. |
| Noise/RF/Sys-YC frame allocation | Reachable, but these pass through the already covered working width and `timing_profile_storage_length` operations; IQ scaling is the additional downstream factor and needs a focused sampled integration before acceptance. |
| Beam frame output width | Uses `contract_output_frame_width` for VGA and SD paths. VGA and 32 MHz SD domains are covered by the width/storage probes; affected beam output behavior still needs targeted evidence or a justified equivalence argument. |
| FrameV field rate and PAL gate | Uses the accepted field-rate result for `effective_double_refresh` and PAL/NTSC decisions. The integer-limb field-rate candidate is covered numerically; affected caller decisions and sampling still need targeted evidence or a justified equivalence argument. |
| Legacy phosphor field rate | Multiplies phosphor decay by `contract_subframe_field_rate`. Numeric field-rate candidate coverage applies; affected decay and feedback behavior still needs targeted evidence or a justified equivalence argument. |
| Famicom carrier and gate | SFC phase, sampled full-waveform fragment and fused-gate evidence passes on the RTX 4060 Ti; production migration and backend numerical equivalence remain open. |
| Profile and timing-send presentation fitting | FP64-free candidates match sampled real-preset fit decisions and full filter procedures on the reference GPU, including configurable VGA non-fit outcomes; complete shader migration and whole-preset rendering remain open. |
| Remaining legacy/beam/noise call paths | No new arithmetic family is identified beyond covered width, storage, field-rate, raster and transport operations; downstream caller coverage is still incomplete. |

The following texture-backed areas are now covered rather than remaining work:

- Profile-derived RGB nearest-sample selection and real RGBA32F texture reads.
- Uniform/current and previous clamp tap selection and real texture reads.
- Timing-send descriptor/legacy and phase transport.
- Famicom discrete gate edge cases at the texture boundary.

## Realized presentation fitting

The [production reference](../tests/shadercases/integration/reference-profile-presentation.comp)
calls `timing_profile_presentation_fits` with the real output width, the
profile-derived field height and the preset filter dimensions. The
[FP64-free candidate](../tests/shadercases/integration/pseudo64-profile-presentation.comp)
feeds the stage 2 output width through the stage 3 profile raster limbs and
compares each separately rounded line width against the texture width. The
earlier candidate incorrectly used differences of rounded cumulative sample
boundaries; an out-of-scope boundary probe exposed that arithmetic error, but
did not establish an observed failure at a shipped preset's filter dimensions.

The original RTX 4060 Ti regression covered 556 frame/field cases for
selected SD and VGA RGB presets; all fit and matched production and an
independently rounded oracle. That test supplies mode IDs directly. An earlier
matrix mislabeled modes 2-6 as profile IDs and used source height in place of
production field height; its broader coverage claim was invalid.

The expanded [preset regression](../tests/test_vulkan_pseudo64_consumers.py)
derives all 41 shipped presets, filter dimensions, parameters and documented
source modes from JSON. It runs the actual GPU `timing_profile_select` and
checks 1,676 automatic, regional-remap and documented manual mode selections
against the JSON rules. The mode-specific fit comparison covers 8,816
frame/field records: 7,040 fit and 1,776 do not. Defaults for the shipped
presets fit; the non-fit cases use valid `VGA_OUTPUT_FS` settings on the two
shipped VGA presets, including zero/pixel-clock fallback, the 300 MHz limit,
and neighboring 0.1 MHz UI steps around each sampled transition. The FP64
reference, candidate and independent separately rounded oracle agree in every
record. These are valid settings of real pipelines, not hypothetical pipeline
combinations.

The [filter integration harness](../tests/harness/presentation_filter.py)
executes the real RGB and legacy YBR frame and full FIR sample procedures with
only the fit decision replaced by the candidate. It uses actual preset filter
parameters and input/output dimensions, including 2048-by-2048 VGA inputs and
1024-by-1024 SD inputs. Across all 39 non-send presets, 2,724 requested
fragment records cover the first and last documented source cases per selected
mode, both fit and non-fit VGA settings, active and out-of-frame positions,
deskew and real sampled RGBA32F images. Production and candidate outputs
matched bit-for-bit; records are padded to the harness's 11-pixel row size.

The two shipped PC Engine timing-send presets use a different
`display_component_presentation_fits` path. A separate
[FP64-free descriptor candidate](../tests/experiments/shadercases/integration/pseudo64-send-presentation.inc)
uses the transported width components, exact half-width scaling and maximum
line clocks. Its supported valid-descriptor domain has positive integral
clocks and `ceil(height) * maximum <= 2^24`; the tested send presets satisfy
it. All 144 documented send-mode/frame/field fit cases matched the actual
descriptor function and a separately rounded oracle. For 792 requested
fragment records, the actual send-based YBR fragment also matched with the
candidate substituted. The timing texels come from the production GPU send
fragment and are read through a sampled image; the test places them in the
first row of the same image as the synthetic filter input and supplies their
logical 11-by-1 size. It does not exercise two separate sampled resources.

These are sampled filter integrations, not complete preset renders: the
non-send frame procedures and send vertex-derived filter designs are evaluated
per fragment, the input colors are synthetic, and output is compared as
RGBA32F before the production R16 conversion. Other FP64 operations in the
hybrid filter remain production code. The fitting candidates and their isolated
RetroArch fragment probes are FP64-free; both candidates passed the compiler
matrix below. No production migration or D3D12 numerical equivalence is claimed.
The profile candidate computes one bounded scaled boundary per field line and
is used in frame setup; the current test adaptation repeats setup per fragment.
The send candidate computes the maximum clock count and one boundary per
fragment. Each boundary can require the 24-bit product and normalization and
up to 52 quotient and 52 fractional-bit iterations described above; these are
operation bounds, not production-pass timings.

## Bezel reflection and include isolation

The post-pipeline `BORDER` texture is explicitly declared and maps to valid
PNG assets under `share/`; it is not missing from the preset. An include-only
audit containing `common.inc`, `decibel.inc`, `color.inc`, `digital.inc`,
`gamma.inc`, `random.inc`, and `subframe.inc` passed both actual RetroArch
stable and nightly Vulkan binaries.

A reduced bezel-shell probe passed both binaries when it contained only
`MVP`, `OutputSize`, and a compile-time HDR constant. A single push-member
probe containing only `EnableHDR` failed on stable Vulkan with
`Unknown semantic found`, while the same probe passed nightly Vulkan.
This isolates the stable-compatible blocker to the unavailable
`EnableHDR` reflection semantic, not to include resolution or `#ifndef`
preprocessing.

The `#ifndef OPTION_STABLE_HDR` sanity probes also passed:

- a compile-time `OPTION_STABLE_HDR` variant passed stable and nightly;
- the runtime `EnableHDR` branch passed nightly;
- the runtime branch failed stable with `Unknown semantic found`.

The standalone shader harness now separates stable and nightly variants:
stable output uses `config/options.cfg` with `#define OPTION_STABLE_HDR 0`,
while nightly output omits `options.cfg`. Stable/nightly portable configs point
to separate `var/shader-compilation/stable/presets` and
`var/shader-compilation/nightly/presets` directories. Isolated stable and
nightly bezel presets passed their matching actual RetroArch binaries with the
matching configuration.

## Candidate compiler matrix

Seventeen isolated candidate probes passed the actual stable and nightly
RetroArch binaries on Vulkan and Windows D3D12 with the NVIDIA RTX 4060 Ti:
68 individual runs, with no failures. Each run used one preset and driver.
Nightly Vulkan reported RSLC and compiler-table reflection; nightly D3D12
reported RSLC and direct compiler HLSL/tables. Logs under
`var/retroarch-test-logs` contain all four releases/drivers per directory:

| Probe | Log directory |
| --- | --- |
| Field rate | `run-y_yws4po` |
| Generated-profile phase | `run-1qy5m79_` |
| Profile width | `run-bk1fwcp4` |
| Profile geometry | `run-p865w3_i` |
| Timing-texture consumer | `run-0o2z3_ap` |
| Profile deskew | `run-5rz4azbo` |
| Profile clamp | `run-me61s9hn` |
| Uniform field length | `run-rk0dbxdo` |
| Exceptional-field storage | `run-yg26ilqn` |
| VGA storage | `run-wnyiv6h5` |
| Presentation fitting | `run-oq_xl6xf` |
| Timing-send presentation fitting | `run-pas36for` |
| Famicom phase and index | `run-t18ni34o` |
| Famicom full waveform | `run-qxvcpj9k` |
| RGB nearest texture sampling | `run-klr3d3et` |
| Clamp window generation | `run-s1fl5z0f` |
| Clamp texture sampling | `run-_3k2_zpx` |

The [field-rate staging helper](../tests/experiments/harness/pseudo64_field_rate_experiment.py)
shares its JSON-derived profile data with the GPU regressions.
The [consumer staging helper](../tests/experiments/harness/pseudo64_consumer_compilation.py)
adapts the existing compute or sampled-fragment candidates to standalone
Slang fragments, preserving their arithmetic while replacing buffer transport
with sampled inputs. Generated sources and presets are content-addressed under
`var/`. Separately compiled Vulkan fragment SPIR-V for all 17 probes has no
FP64. These probes do not include the bezel options file; the stable/nightly
options distinction for actual package shaders is tested separately above.

These are compilation smoke tests, not numerical comparisons on D3D12,
complete production shader integration, or a claim that the Famicom and
presentation candidates are ready for migration. Future candidates or
changed implementations require their own compilation checks.

## Remaining work

The remaining work separates mapping coverage from candidate acceptance:

- Complete the code-change map described below for every FP64 occurrence in
  production shader code, including generated code, declarations and unused
  helpers. Investigate caller behavior where needed to identify a viable change;
  mapped changes may remain provisional until their acceptance evidence exists.
- Validate affected noise, RF, Sys-YC, FrameV, beam and legacy phosphor caller
  behavior where existing evidence does not establish equivalence. Targeted
  GPU comparisons or justified equivalence arguments may replace full-frame or
  full-filter comparisons when they cover the affected decisions and outputs.
- Cover materially different real-preset texture and filter states with
  representative comparisons or justified equivalence arguments. Whole-preset
  renders are not required for every preset; visual comparisons do not replace
  the plan's exact numerical requirements for discrete or non-phase results.

The evaluation plan's GPU numerical, compatibility and performance criteria
still apply to candidate acceptance. A complete map alone is not an accepted
candidate or a positive feasibility decision; unresolved evidence must remain
visible in a conditional or negative evaluation.

The following work is complete:

- Extend presentation fitting to the shipped presets and verify sampled
  automatic/manual mode selection and full-filter integration, as above.
- Validate the Famicom candidate's fragment path, contraction semantics and
  full waveform on the stated sampled SFC/reference-GPU domain, as above.
- Live-compile the field-rate candidate and current accepted candidates on
  stable/nightly Vulkan and Windows D3D12 through RetroArch, as detailed above.
- Profile-derived RGB nearest selection with real RGBA32F texture reads.
- Clamp random selection and tap reads with real RGBA32F texture reads.
- Timing-send and legacy transport coverage.
- Texture-backed Famicom discrete-gate edge evidence.
- Integer-limb field-rate Vulkan equivalence for the 912 generated cases and
  the 976 documented profile source-mode/subframe cases.
- Selected SD/VGA RGB presentation-fit arithmetic at actual filter dimensions.

## Stage 4.5: real code-change priority mapping

The map is complete when it identifies concrete proposed changes that would
eliminate every FP64 occurrence from production shader code, including generated
shader implementations and declarations, packaged shaders without a current
preset, and unused helpers. This is a mapping requirement, not a requirement
to perform the production migration during evaluation. Test-only FP64
references and host-side oracle arithmetic are not production shader code.
Real preset and packaged-shader scope still applies; arbitrary hypothetical
pipeline combinations do not need mapping or validation.

Each entry must identify the operation or declaration, its proposed removal or
replacement and affected callers, with bounds, priority and evidence or
remaining uncertainty as applicable. A provisional mapping can be complete
without completing every caller or whole-preset comparison; acceptance of its
proposed candidate still requires the evaluation plan's evidence.

| Real shader operation/change | Priority | Technique | Status |
| --- | ---: | --- | --- |
| [contract_working_frame_width / contract_output_frame_width](../shaders/include/contract.inc) and three-component packing | 6 | Bounded integer-limb emulation | Accepted sampled implementation; width/raster transport remains bounded |
| [raster-mapping.inc](../shaders/include/raster-mapping.inc) starts and sample positions | 6 | Integer limbs plus exact discrete ceiling | Accepted in the established below-`2^24` domain |
| [contract_subframe_field_rate](../shaders/include/contract.inc) | 6 | Integer-limb binary64 division/multiplication and binary32 rounding | Numerically matched 912 generated and 976 documented source-mode cases; compatibility and caller outputs remain |
| [timing_profile_storage_length](../scripts/generate_timing_profiles.py) | 6 | Integer-limb scaled ceiling over field-clock sums | Covered for 32 MHz SD and realized VGA domains |
| [contract_hsync_sample_offset](../shaders/include/contract-storage.inc) | 6 | Integer-limb physical start/residual rounding | Accepted sampled and texture-backed deskew domain |
| [clamp_sample_window / clamp-active windows](../shaders/include/clamp-render.inc) | 6 | Integer-limb scaling, addition and range intersection | Accepted bounded and real texture sampling in sampled domains |
| [display_output_width / display half-width](../shaders/include/display-output-width.inc) | 1 | Algebraic exact 0.5 scaling after width transport | Candidate requires evidence for affected output/filter behavior |
| [display nearest/floor/fraction mapping](../shaders/include/display-ybr-filter.inc) | 5/6 | Bounded integer indices plus limb width/position arithmetic | Real texture nearest-sample coverage passes; full FIR/taps remain |
| [timing_profile_presentation_fits](../scripts/generate_timing_profiles.py) and [display_component_presentation_fits](../shaders/include/display-component-timing.inc) | 5/6 | Integer line clocks plus exact bounded ceiling/texture comparisons | All preset families have sampled automatic/manual mode and full-filter evidence, including VGA non-fit; whole-preset rendering and migration remain |
| [timing_initial_subcarrier_phase_frac / profile phase](../shaders/include/contract.inc) | 5 | Integer modular/rational arithmetic | Stage 1 candidate; gate semantics remain separate |
| [famicom_phase_cycles / carrier_per_clock](../shaders/famicom-special.slang) | 5/6 | Profile phase plus separately rounded bounded limbs and explicit fused gate | Sampled SFC phase, full waveform and compiler matrix pass; production migration and D3D numerical behavior remain |
| Noise/RF/Sys-YC frame allocation | 3/6 | Width parts/transport plus limb storage length and exact scaling | Components covered separately; affected caller behavior needs targeted evidence or justified equivalence |
| Legacy phosphor/FrameV field-rate use | 5/6 | Integer-limb field-rate result plus existing discrete caller logic | Field-rate accepted; affected caller behavior needs targeted evidence or justified equivalence |
| Beam SD/VGA output width | 3/6 | Transported width plus existing limb width/raster methods | Width domain covered; affected beam behavior needs targeted evidence or justified equivalence |
| `contract_frame_width_at_sample_rate` | n/a | Remove the unused helper entirely | No current `shaders/` caller; removal is mapped but not implemented |
