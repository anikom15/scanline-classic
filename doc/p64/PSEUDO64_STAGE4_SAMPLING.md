# Pseudo-FP64 Stage 4: Sampling, Uniform Length and Deskew

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).

## Current production implementation

`shaders/include/p64-sampling.inc` now provides `p64_filter_delta`,
`p64_display_sample_position` and `p64_bandlimit_sample_position` over typed
`P64Width` inputs. RGB, component and system bandlimit paths use the shared
methods for the separately rounded width ratio, sample-position multiply and
divide, floor, fraction subtraction, and nearest-index addition/floor. The
original binary32 clamping and downstream filter-tap operations remain at the
call sites. The display line-width and output-index bounds also use P64
arithmetic.

The production consumer harness now invokes this API directly and compares it
with the independent binary64/rational oracle. The focused Vulkan sampling,
real-texture nearest-sample, and full-filter presentation regressions pass.
These checks do not certify every deskew, tap, rate, texture-size, compiler, or
backend combination; the remaining production FP64 width interfaces and
acceptance obligations are tracked in the [Stage 4 mapping](PSEUDO64_STAGE4_MAPPING.md).

### Focused RetroArch compiler results

The changed consumer shaders were staged with:

```text
python tests/harness/build-shader-presets.py --shader display-rgb-filter.slang --shader display-ybr-filter.slang --shader sys-bandlimit.slang --release stable --release nightly
```

The stable compile command used `.vscode/retroarch.shaders-stable.json`,
`--release stable`, both `--driver vulkan` and `--driver d3d12`, and each of
`--preset shaders/aaa-generic-display-rgb-filter.slangp`,
`--preset shaders/aaa-generic-display-ybr-filter.slangp`, and
`--preset shaders/aaa-generic-sys-bandlimit.slangp`. Result: **3/6 passed**
(all Vulkan cases); all three D3D12 cases failed because SPIRV-Cross rejects
`packDouble2x32`/`unpackDouble2x32`.

The Nightly command used `.vscode/retroarch.shaders-nightly.json`,
`--release nightly`, both drivers, and the same three presets. Result: **0/6
passed**; RSLC rejected `unpackDouble2x32` in the vertex stage on both Vulkan
and D3D12. Logs are under `var/retroarch-test-logs/run-39ytn5t0` and
`var/retroarch-test-logs/run-oyxmgkag`. This confirms that the remaining
binary64 compatibility transport at the shader boundary still blocks these
full consumer shaders; passing isolated P64 candidates does not close that
integration gap.

## Sampling and precomputation experiment

The [production-facing harness](../../tests/harness/consumer_precision.py)
compiles the maintained
[consumer fixture](../../tests/shadercases/integration/reference-consumer-sampling.comp),
which directly calls the production P64 sampling methods and the real
`contract_hsync_sample_offset` and `contract_data_length` functions on Vulkan.
It checks each separately rounded binary64 operation against an independent
rational model. The [FP32 control](../../tests/experiments/shadercases/integration/pseudo64-consumer-float.comp)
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

The maintained shader fixture exercises the shared functions, not full filter
functions or their texture fetches. The independent rational model validates
the operation sequence, but this does not establish behavior under every
compiler contraction policy. The 1 kHz input is a lower bound, not frequency
quantization.

The [sampled RGB regression](../../tests/test_vulkan_pseudo64_consumers.py)
compares production `display_rgb_sample` in debug nearest-sample bypass with
an FP64-free profile-width and sample-position candidate. Eleven selected
profile modes/rates and first-line output positions perform actual RGBA32F
texture reads; sampled indices and color channels match bit-for-bit, with at
least six distinct selected indices. The bounded candidate preserves the
separate multiply/divide rounding and uses nominal integer output width. This
does not cover deskewed rows, all 24 modes, bandlimit, FIR tap placement, or
filtered output.

## Bounded uniform field-length candidate

The [candidate](../../tests/experiments/shadercases/integration/pseudo64-consumer-length.comp)
feeds the stage 2 GPU profile-width producer directly into the stage 3 limb
boundary operation, halves the positive width with the production lower
bound of one, and computes the uniform `ceil(width * height)`. The paired
[reference](../../tests/shadercases/integration/reference-consumer-length.comp)
executes the real width producer, display output-width and length functions.
The [regressions](../../tests/test_vulkan_pseudo64_consumers.py) compare all 24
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
adaptation of this candidate passed the [RetroArch compiler matrix](PSEUDO64_STAGE4_COMPILATION.md#candidate-compiler-matrix).

The candidate's worst-case loops are statically bounded: the width producer
uses at most 24 product, 53 normalization and 52 quotient iterations; the
boundary routine uses at most 24 product, 24 normalization, 52 denominator
normalization, 52 quotient and 52 fractional-bit iterations. These counts are
per field-length invocation, not per filter tap. The present FP64-dependent
code is not a performance bottleneck; compare operation frequency
and isolated timings where useful rather than treating these loop bounds as a
production-pass measurement.

### Packaged VGA mode-zero uniform length

The [Vulkan regression](../../tests/test_vulkan_pseudo64_consumers.py) now
calls the actual `display_rgb_frame` with dynamically selected mode zero and
the packaged VGA shader's `0..300 MHz` output-rate parameter. Mode zero passes
the existing binary32 `59.94` legacy value as field height. It compares
`OutputDataLength` and the produced width with an independent binary64 oracle
and a [bounded uniform-length candidate](../../tests/experiments/shadercases/integration/pseudo64-vga-uniform-length.comp).
The candidate uses the shared test-only
[`experiment_uniform_data_length`](../../tests/experiments/shadercases/integration/pseudo64-profile-storage.inc)
method, which accepts positive binary32 heights and exact width bits; it is
not a mode-specific production replacement.

On the RTX 4060 Ti, all **264** rates matched production and the oracle,
including zero, 1 kHz, 300 MHz, adjacent counterexample rates and 256
seeded draws (seed 92173; duplicates removed). Directly narrowing the width
and multiplying in binary32 changed **10** lengths. At rate bits
`0x4171e85c` (15.11922836303711 MHz), production returns **57,598**
samples and the direct FP32 control **57,597**, with the actual frame's
texture-fit checks passing. This rate is within the
parameter range but is not a 0.1 MHz menu step; fractional settings are not
assumed quantized. The result rejects that priority-0 method for an actual
packaged caller; it does not reject every alternative or establish the lowest
feasible priority.

The candidate's compute and isolated fragment SPIR-V contain no FP64.
Its isolated RetroArch probe passed stable/nightly Vulkan and Windows D3D12
in `var/retroarch-test-logs/run-pnatm4x2`. These checks do not execute D3D
numerically. The sampled mode-zero coverage does not establish a general
contract API's entire height, width, invalid-input or caller domain.

### Mode-zero fixed-point uniform length

The [integer candidate](../../tests/experiments/shadercases/integration/pseudo64-modezero-length.inc)
uses the originating binary32 MHz rate, with zero selecting the nominal
13.5 MHz clock, and a flag for the clamped half-width. It reproduces the
mode-zero `contract_data_length` result without forming a binary64 width.
The [caller audit and selected priority dispositions](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#mode-zero-uniform-length-resolution)
explain why this is sufficient for the current callers and why it is not a
general uniform-length API.

Let `F` be the binary32 result of multiplying the requested MHz value by
`1e6`. The mode-zero nominal width is 858, its pixel clock is 13,500,000 Hz,
and `59.94f` is exactly `15712911/262144`. Before width clamps, the ideal
length is `F * 249660697/65536000000`, or half that for the output
half-width. Clamping the width to one is equivalent after ceiling to
clamping the length to 60. For `F < 8192`, both widths clamp and the result
is 60; zero-rate fallback uses `F = 13500000`.

The [rounding-bound test](../../tests/test_vulkan_pseudo64_consumers.py) uses
integer floor sums to find the nearest modular residue on both sides of an
integer for every 24-bit binary32 significand and exponent 13-28. This is a
superset of `8192 <= F <= 300000000`, including both width scales. The
minimum distance is `411667/134217728000000`, greater than `3e-9`.
The original binary64 product `858 * F` is exact. Its division rounding,
followed by the final binary64 multiplication rounding, changes the ideal
length by at most `60 * 2^-39 + 2^-33 < 2.3e-10` in the supported range;
halving is exact and cannot enlarge the bound. Therefore neither separate
binary64 rounding nor the final ceiling crosses an integer boundary.

The candidate multiplies and divides bounded unsigned integers with at most
24 product and 64 division iterations; numerator and denominator fit in 64
bits, and the result is below `2^24` and exactly representable in binary32.
On the RTX 4060 Ti, **1,675** distinct rates, including neighbors of
thresholds and clamps, produced **3,350** full- and half-width results
matching the actual FP64 operations and an independently rounded oracle.
The compute and isolated fragment SPIR-V have no FP64. The isolated probe
passed stable/nightly RetroArch Vulkan and Windows D3D12 (4/4); this does not
establish D3D12 numerical execution or a complete preset render.

## Bounded physical H-sync deskew candidate

The [FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-deskew.inc)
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

The [focused deskew compiler probe](../../tests/experiments/shadercases/integration/pseudo64-profile-deskew.slang)
passed stable and nightly Vulkan and Windows D3D12. Logs under
`var/retroarch-test-logs` are `run-imtxeamb`, `run-ea588w3c`,
`run-3tqyb8ss` and `run-ud_as5rb` for the earlier candidate; the updated
below-one probe passed in `run-qpo2nhpy`, `run-g5x_fq6q`, `run-ofugeov_`
and `run-470wnv1f`, respectively. Nightly D3D12 used RSLC's
direct HLSL/tables path. These are compilation results, not D3D numerical
execution or evidence for untested GPUs.
