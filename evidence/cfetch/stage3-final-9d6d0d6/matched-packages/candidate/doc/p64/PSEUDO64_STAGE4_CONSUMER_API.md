# Pseudo-FP64 Stage 4: Raster and Consumer API

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and [code-change map](PSEUDO64_STAGE4_MAPPING.md).
Historical proposals; see [current status](FP32X_API_IMPLEMENTATION_PLAN.md).

This is a historical audit, not a production implementation specification.
FP64-emulating `P64Real` methods and fallbacks are prohibited in production;
the [current handoff](FP32X_API_IMPLEMENTATION_PLAN.md) and
[acceptance criteria](PSEUDO64_ACCEPTANCE.md) supersede earlier contracts.

### Shared raster contract sketch and audit

The historical `p64_raster_line_range` and `p64_raster_position` sketches accepted
the existing descriptor, exception span, binary32 line or sample coordinate,
and exact `P64Width`, and return the existing binary32 pairs. Profile-generated
entry points retain their mode, field and invalid-mode selection, using the
same representation and contract operations. They need not be replaced by
descriptor calls unless their behavior is separately shown equivalent.

The historical general path proposed preserving the original binary64
operations and conversion points with `P64Real`; the former bounded
non-pixel candidate used limbs. Neither is a production fallback. Current
pixel and non-pixel raster paths and their remaining acceptance obligations
are recorded in the [map](PSEUDO64_STAGE4_MAPPING.md#implemented-production-map).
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

The historical contracts below distinguish exact-width operations from the
timing-send FP32 length and fit calculations now used in production. For
deskew and clamp, their exact-rounding sketches are superseded by the
[frozen deskew](PSEUDO64_STAGE4_LENGTH_DESKEW.md#post-handoff-bounded-offset-candidate)
and [clamp](PSEUDO64_STAGE4_STORAGE_CLAMP.md#frozen-clamp-disposition)
dispositions; they remain reference descriptions, not replacement mandates:

| Method | Historical or reference behavior |
|---|---|
| `p64_hsync_sample_offset` | Promote clock start, base width and stored start; multiply clock start by width, divide by base width, subtract the stored start, then convert to binary32. This aligns to the physical boundary, not the ceil-rounded sample boundary. |
| `p64_clamp_sample_window` | Retain both raster range queries. Compute the binary64 physical start and each first/end clock offset using the existing multiply, divide and add order, then ceil and convert at the original points before the binary32 range intersection. |
| Timing-send YBR output length | Use a binary32 width, preserve uniform versus descriptor clock selection, and compute the product/division/ceiling and minimum clamp in binary32. Equivalence to the historical binary64 sequence is not asserted for arbitrary inputs. |
| Timing-send YBR presentation fit | Retain width/height/texture validation, maximum-line fast path and per-line fallback; scale and compare in binary32. The fallback's nominal-clock raster query remains a separate P64 operation. |
| `p64_profile_presentation_fits` | Preserve generated mode/field/height conditions, the fast-path maximum test, and the generated line-range scan fallback, including the original conversions, comparisons and invalid-input behavior. |

Use the frozen mapped deskew and clamp candidates for their required domains;
do not add a general FP64 fallback for hypothetical inputs. Presentation
retains its own mapped candidate and caller obligations. Exceptional values,
full caller bounds and shader compiler/device behavior still require acceptance. The
[deskew and clamp evidence](PSEUDO64_STAGE4_SAMPLING.md) and
[presentation evidence](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md) provide
sampled GPU comparisons, not general acceptance. The intended PC Engine
send caller has analytically bounded priority-0 evidence for
[output length](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#pc-engine-timing-send-output-length-resolution)
and [presentation fitting](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#pc-engine-timing-send-fit-resolution);
production now uses FP32 scaling for all modes, with broader equivalence
still not certified.
Other listed callers retain their separate priority and acceptance obligations.

The following **15** additional explicit references are mapped; the relevant
width declarations and promoted pixel-width raster calls were counted earlier.

| Source | Physical lines | Lines |
|---|---|---:|
| `contract-storage.inc` | 25-26 | 2 |
| `clamp-render.inc` | 99-101 | 3 |
| `display-raster-timing.inc` (formerly `display-ybr-timing.inc`) | 28-30, 60, 65, 68 | 6 |
| `generate_timing_profiles.py` presentation templates | 788, 792-794 | 4 |

### Filter design and sampling audit

The former `p64_filter_delta(output_width, input_width)` sketch reproduced binary64
maximum with one, division and binary32 conversion; it must not substitute a
fixed-rate constant outside a documented equivalent domain. For RGB/YBR,
`p64_display_sample_position` preserves the promoted clock-range length
product/division and ceiling comparison, then the two rounded additions of
line start, output coordinate and binary32 deskew. Preserve the signed
position checks before the rounded width product/division. Return the same
integer floor index, binary32 fractional residual, and, where requested, the
nearest index computed by the original add-0.5/floor sequence. Keep the
original binary32 clamp and subsequent filter calculations outside that API.

`p64_bandlimit_sample_position` uses the same rounding primitives but takes
the already computed **binary32** field index; promoting and recomputing that
index in higher precision would change behavior. The proposed general
`P64Real` fallback is historical and prohibited in production. Current SD and
VGA fraction limits and exact sampling decisions are in the
[acceptance criteria](PSEUDO64_ACCEPTANCE.md); full filter output remains
an acceptance obligation.

This includes implicit FP64 comparisons and the subtraction and nearest
operations following the explicit declarations. Existing
[sampling controls](PSEUDO64_STAGE4_SAMPLING.md#sampling-and-precomputation-experiment)
reject direct binary32 for sampled boundaries; bounded candidates are not a
full FIR acceptance result. Priorities remain unresolved and representative
lower-numbered alternatives are deferred.

| Additional source references | Physical lines | Lines |
|---|---|---:|
| `display-ycc-frame.inc` and `display-rgb-filter.inc` filter Delta | 62; 79 | 2 |
| `display-ybr-filter.slang` filter Delta | 134 | 1 |
| `display-rgb-filter.inc` sample mapping | 116-117, 139, 144-145 | 5 |
| `display-ybr-filter.inc` sample mapping | 114-115, 131, 138-139 | 5 |
| `sys-bandlimit-filter.inc` sample mapping | 90-91 | 2 |

### Famicom carrier-phase audit

The former proposal reproduced binary64 carrier and phase arithmetic using
`P64Real`, including a possible fused-operation fallback. It is superseded
by the [accepted integer phase/gate candidate](PSEUDO64_STAGE4_FIELD_PHASE.md#accepted-integer-famicom-gate):
exact rational phase and discrete waveform decisions are the target, not
legacy FP64 gate equivalence. The candidate is test-only; production
integration, full rendering and cross-backend acceptance remain open.

| Additional source references | Physical lines | Lines |
|---|---|---:|
| `famicom-special.slang` carrier and phase arithmetic | 264, 268, 326-327 | 4 |

