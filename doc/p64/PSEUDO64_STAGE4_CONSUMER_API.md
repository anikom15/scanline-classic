# Pseudo-FP64 Stage 4: Raster and Consumer API

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and [code-change map](PSEUDO64_STAGE4_MAPPING.md).

### Shared raster contract sketch and audit

The shared `p64_raster_line_range` and `p64_raster_position` methods accept
the existing descriptor, exception span, binary32 line or sample coordinate,
and exact `P64Width`, and return the existing binary32 pairs. Profile-generated
entry points retain their mode, field and invalid-mode selection, using the
same representation and contract operations. They need not be replaced by
descriptor calls unless their behavior is separately shown equivalent.

The general path retains each existing branch, exception adjustment, binary
search and float operation. Convert binary32 operands exactly to `P64Real`,
perform binary64 multiply, divide, floor, ceil, subtraction and ordered
comparisons in source order, and round each result to binary32 at the original
conversion point. In particular, keep the binary32 `line + 1.0`, descriptor
clock calculations and returned offset subtraction as binary32 operations;
do not replace rounded intermediate boundaries by exact rational arithmetic.
Preserve the uniform `-1` span path, invalid negative-span NaNs and the
generated functions' mode-zero and invalid-mode paths. The implementation
must preserve defined inputs and observed exceptional behavior; bounds and
compiler contraction remain acceptance obligations.

An internal pixel-domain fast path can use nominal-width clock sums only
under its documented descriptor, integer-input and representability bounds.
For other widths, the stage 3 limb candidate applies only within its tested
bounded profile domain; the general `P64Real` path handles the remainder
without requiring a mode-specific function split. Pixel-domain priority 1
and non-pixel priority 6 are provisional for the bounded candidates: the
tested direct-FP32 control has counterexamples, while other representative
lower-numbered methods remain deferred. The optional full-domain software
fallback is priority 7. It is not a blocker when a viable lower-numbered
candidate covers the required domain.
[Raster GPU evidence](PSEUDO64_STAGE4_RASTER.md) covers 282,976 sampled
pixel positions and 140,532 non-pixel records; it does not establish full
descriptor, width, compiler or device coverage.

The following **37** additional explicit references are mapped; their width
parameter declarations were already counted in the width audit.

| Source | Physical lines | Lines |
|---|---|---:|
| `raster-mapping.inc` | 48-49, 56-57, 68-69, 76-77, 82, 89-91, 93-94, 96-98, 100-102, 106, 115-116, 121 | 24 |
| `generate_timing_profiles.py` raster position and line-range templates | 724-725, 733-735, 737, 739, 743-744, 761-762, 766-767 | 13 |

### Deskew, clamp, length and presentation audit

These callers use the same exact width and `P64Real` operations; method names
describe semantic outputs rather than a required common algorithm:

| Method | Required source behavior |
|---|---|
| `p64_hsync_sample_offset` | Promote clock start, base width and stored start; multiply clock start by width, divide by base width, subtract the stored start, then convert to binary32. This aligns to the physical boundary, not the ceil-rounded sample boundary. |
| `p64_clamp_sample_window` | Retain both raster range queries. Compute the binary64 physical start and each first/end clock offset using the existing multiply, divide and add order, then ceil and convert at the original points before the binary32 range intersection. |
| `p64_component_output_length` | Preserve uniform versus descriptor clock selection, including the binary64 product in the uniform branch, and the product/division/ceil/conversion sequence and binary32 minimum clamp. |
| `p64_component_presentation_fits` | Retain width/height/texture validation, maximum-line fast path and per-line fallback, and compare the binary64 ceiling of each rounded product/division to the promoted texture width. Keep the existing binary32 maximum and line calculations. |
| `p64_profile_presentation_fits` | Preserve generated mode/field/height conditions, the fast-path maximum test, and the generated line-range scan fallback, including the original conversions, comparisons and invalid-input behavior. |

Use the existing bounded deskew, clamp and presentation candidates where
their documented domains apply; otherwise evaluate the source operation
sequence through the general fallback. Exceptional values, full caller
bounds and shader compiler/device behavior still require acceptance. The
[deskew and clamp evidence](PSEUDO64_STAGE4_SAMPLING.md) and
[presentation evidence](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md) provide
sampled GPU comparisons, not general acceptance. The intended PC Engine
send caller has analytically bounded priority-0 candidates for
[output length](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#pc-engine-timing-send-output-length-resolution)
and [presentation fitting](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#pc-engine-timing-send-fit-resolution);
these preserve their source results without requiring general FP64 arithmetic.
Other listed callers retain their separate priority and acceptance obligations.

The following **15** additional explicit references are mapped; the relevant
width declarations and promoted pixel-width raster calls were counted earlier.

| Source | Physical lines | Lines |
|---|---|---:|
| `contract-storage.inc` | 25-26 | 2 |
| `clamp-render.inc` | 99-101 | 3 |
| `display-component-timing.inc` | 28-30, 60, 65, 68 | 6 |
| `generate_timing_profiles.py` presentation templates | 788, 792-794 | 4 |

### Filter design and sampling audit

`p64_filter_delta(output_width, input_width)` performs the existing binary64
maximum with one, division and binary32 conversion; it must not substitute a
fixed-rate constant outside a documented equivalent domain. For RGB/YBR,
`p64_display_sample_position` preserves the promoted clock-range length
product/division and ceiling comparison, then the two rounded additions of
line start, output coordinate and binary32 deskew. Preserve the signed
position checks before the rounded width product/division. Return the same
integer floor index, binary32 fractional residual, and, where requested, the
nearest index computed by the original add-0.5/floor sequence. Keep the
original binary32 clamp and subsequent filter calculations outside the API.

`p64_bandlimit_sample_position` uses the same rounding primitives but takes
the already computed **binary32** field index; promoting and recomputing that
index in higher precision would change behavior. For both methods, use the
general `P64Real` fallback and preserve each binary64-to-integer or binary32
conversion at its original point. Retain the original branch order and
supported integer-conversion domain; exceptional inputs, possible contraction
and full filter output remain acceptance obligations.

This includes implicit FP64 comparisons and the subtraction and nearest
operations following the explicit declarations. Existing
[sampling controls](PSEUDO64_STAGE4_SAMPLING.md#sampling-and-precomputation-experiment)
reject direct binary32 for sampled boundaries; bounded candidates are not a
full FIR acceptance result. Priorities remain unresolved and representative
lower-numbered alternatives are deferred.

| Additional source references | Physical lines | Lines |
|---|---|---:|
| `display-component-frame.inc` and `display-rgb-filter.inc` filter Delta | 62; 79 | 2 |
| `display-ybr-filter.slang` filter Delta | 134 | 1 |
| `display-rgb-filter.inc` sample mapping | 116-117, 139, 144-145 | 5 |
| `display-ybr-filter.inc` sample mapping | 114-115, 131, 138-139 | 5 |
| `sys-bandlimit-filter.inc` sample mapping | 90-91 | 2 |

### Famicom carrier-phase audit

`p64_carrier_per_clock` promotes the two existing binary32 operands exactly
and performs their binary64 division. Its caller retains the binary64
comparison to zero and the monochrome branch, including signed-zero and
unordered behavior. `p64_famicom_phase_cycles` accepts that result and the
existing binary32 sample index and phase inputs. Preserve the binary32
offset `mix`, the binary64 multiply, two additions and `fract` in source
order, conversion to binary32, and the subsequent binary32 PAL sign and
`fract`. Keep the existing downstream phase-bin gate unchanged.

The general `P64Real` operations provide a concrete fallback; the bounded
Famicom candidate is usable only on its demonstrated domain. Reference
compiler contraction, subnormal handling and exact gate equivalence remain
open acceptance decisions. If an applicable reference contracts a binary64
multiply-add, a software fused operation must retain the full product and
aligned addend in limbs and round once; it is not equivalent to silently
substituting separately rounded operations. The existing binary32 gate can
also differ under contraction, independently of the carrier representation.
The [Famicom GPU probes](PSEUDO64_STAGE4_FIELD_PHASE.md) demonstrate selected
gate cases, not general waveform or cross-device acceptance. The
[carrier lookup](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#famicom-carrier-per-clock-resolution)
is a priority-3 candidate for the four intended SFC modes; phase arithmetic
retains separate priority and acceptance obligations.

| Additional source references | Physical lines | Lines |
|---|---|---:|
| `famicom-special.slang` carrier and phase arithmetic | 264, 268, 326-327 | 4 |

