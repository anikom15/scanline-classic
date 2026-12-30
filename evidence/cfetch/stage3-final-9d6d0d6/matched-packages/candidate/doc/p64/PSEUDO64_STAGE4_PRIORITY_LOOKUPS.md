# Pseudo-FP64 Stage 4: Lookup Priority Evidence

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and
[priority map](PSEUDO64_STAGE4_MAPPING.md). This is a bounded re-audit of
**Deferred** and unresolved items, not a complete disposition of the finite
representative space. Status names and the Stage 4 handoff rule are defined
in the [evaluation plan](PSEUDO64_PRIORITY_FRAMEWORK.md#bounded-priority-investigation).
The operation map remains distinct from candidate acceptance.

## Analytical screens

These screens concern exact lookup values, not consumers that require only a
binary32 result. Binary32 has 24 bits of significand precision; scaling a
finite binary32 value by an exact power of two does not add significand bits.

| Operation and representative method | Disposition and argument |
|---|---|
| Carrier ticks: return legacy mode zero's exact tick value as one binary32 value, optionally multiplied by an exact power of two | **Excluded analytically.** The required integer is `357954500000`; after removing five factors of two its odd significand needs 34 bits. One binary32 significand has only 24. Direct conversion gives `357954486272`, not the required value. This does not exclude a multi-component representation or a consumer-specific binary32 calculation. |
| Fixed pixel-clock and fixed-ratio component: return the exact fixed Hz value as one binary32 value, optionally scaled by a power of two | **Excluded analytically** for catalog modes 20 and 21. Their value `24167829` is an odd 25-bit integer; it rounds to `24167828` in binary32. This excludes the specified single-component exact lookup, not all priority-0 techniques or a consumer needing only rounded binary32. |
| Carrier-tick lookup: return only the residue modulo `357954500000` | **Excluded analytically** on the existing lookup domain: legacy mode zero returns `357954500000` ticks and generated mode 19 returns zero, but both residues are zero. Without a tag, quotient or other information, that method cannot reconstruct both exact outputs. Other moduli, tagged methods and multi-component representations are not excluded. |
| Generated exact lookup: compensate the rounding error of a sum already present in the lookup expression | **Inapplicable** to the source lookup itself: it selects a stored constant or invalid result and contains no such sum to compensate. This does not rule out compensated arithmetic introduced by a different representation or a downstream calculation. |

The current 23-mode catalog and legacy value are documented in the
[lookup evidence](PSEUDO64_STAGE4_FIELD_PHASE.md#generated-carrier-and-ratio-components);
the fixed clock comes from the timing profile JSON. These arguments do not
establish full-domain behavior or GPU acceptance for any replacement.

## Exact pixel-clock lookup resolution

The required lookup domain is the 23 current generated modes and legacy mode
zero. Invalid-mode checks are optional negative controls. Its contract is the
binary64-rounded absolute clock in Hz, not a phase or an approximate clock.
The following finite representative set addresses the priorities below the selected
precomputed representation:

| Priority and selected representative | Disposition |
|---|---|
| 0: directly demote the lookup to one binary32 clock | **Excluded analytically:** modes 20 and 21 return the odd integer `24167829`, which needs 25 bits. Binary32 rounds it to `24167828`; widening cannot recover the lost bit. |
| 1: cancel operations in the original lookup, or use one binary32 value scaled by a power of two | Cancellation is **Inapplicable**: the generated lookup selects constants and contains no arithmetic to cancel. Scaling is **Excluded analytically** because it does not reduce the 25-bit significand of `24167829`. |
| 2: return one binary32 offset from the legacy 13,500,000 Hz clock, or only the fractional-Hz residue | The offset is **Excluded analytically** on mode 5: `53693175 - 13500000 = 40193175`, an odd 26-bit integer. Its binary32 rounding is `40193176`, so adding the exact base cannot reconstruct the required clock. The untagged residue is **Excluded analytically**: modes 0 and 1 return different integer clocks, but both have fractional-Hz residue zero. Clock division is not periodic in the clock. Other bases, tagged residues and multi-component representations are not excluded. |
| 3: select precomputed low/high words of the rounded binary64 clock | **Viable candidate:** the [GPU width regression](../../tests/test_vulkan_pseudo64_width.py) checks clock bits against the actual generated lookup and a JSON-derived oracle for every current mode, in both width paths. Its invalid-mode cases preserve NaN classification. The candidate uses integer limbs and has no FP64 SPIR-V; the [profile-width fragment](PSEUDO64_STAGE4_COMPILATION.md#candidate-compiler-matrix) also passed the stable/nightly Vulkan and Windows D3D12 compilation matrix. |

On the RTX 4060 Ti, the focused regression passed 506 records: three rate
selections and seven line inputs for each of the 24 valid modes, plus two
invalid modes. Because clock selection depends only on mode, enumeration
covers the current valid lookup domain; the invalid branches are default
branches rather than a lookup table. The focused run checks both width
consumers, not every possible width input. The field-rate experiment uses the
same clock bits for the current catalog, but its downstream arithmetic and
full consumer acceptance remain separately tracked. Future catalogs must
regenerate the words and rerun the comparison.

### Approximate binary32 MHz clock alternative

Historical investigation only: the existing priority-3 representation is
retained; this alternative is not selected.

The exact-bit requirement above is stronger than an approximate physical
pixel-clock contract. A separate priority-0 candidate is a generated
binary32 clock in MHz, retaining the validated profile clock as the
high-precision host-side source. The shader may use the rounded MHz value
where consumer precision is adequate. Scaling from Hz to MHz does not add
binary32 significand bits; it changes the rounding, and a later binary32
MHz-to-Hz conversion adds another rounding. The previous analytical
exclusions still apply to exact reconstruction, not to this changed contract.

An independent host-side enumeration of the 23 catalog modes and mode zero,
using JSON rational frequencies and round-to-nearest binary32, found:

- The maximum error of `float32(C_hz / 1e6) * 1e6`, with the final product
  evaluated exactly, is **0.03203 ppm**. Converting that product to binary32
  Hz raises the observed maximum to **0.05639 ppm**. Direct binary32 Hz has
  a different rounding and an observed maximum of **0.04138 ppm**.
- For Neo Geo mode 20, the source is 24,167,829 Hz. Direct binary32 Hz is
  24,167,828 Hz; binary32 MHz represents approximately 24.16782951355 MHz,
  or 24,167,829.51355 Hz before conversion to binary32 Hz. Neither
  representation reconstructs the source exactly.
- If the rounded MHz clock were instead made the authoritative source for
  all fixed-width generation, **18 of 48** nearest binary32 widths at 16/32
  MHz would differ from generation using the original profile clock. Among
  **736** unique profile field-clock/subframe combinations (subframes 1-16),
  **181** binary32 field-rate results would change; the largest absolute
  difference is **0.00006104 Hz**. These are host simulations using the
  rounded MHz value converted to Hz in higher precision, not shader results.
  Existing exact-source generated widths and field-rate tables can instead
  remain unchanged if MHz is only a shader-side approximation.
- A host simulation of `float32(float32(N * rate_mhz) / clock_mhz)` over
  the same 31,044 sampled VGA rate/mode inputs as the earlier GPU study
  changes **13,647** widths relative to that study's FP32-Hz expression.
  Its largest implied-rate adjustment relative to the binary32 requested
  Hz is **0.15783 ppm**, and the largest error of
  `float32(float32(float32(W / N) * clock_mhz) * 1e6)` relative to the
  exact implied rate is **0.16422 ppm**. These measurements do not certify
  shader rounding, unsampled values, clamped/exceptional rates or consumers.

Do not silently substitute the approximate clock into carrier-relative
phase or into independently generated timing data. For example, on the real
Mega Drive PAL-M 320 profile, treating the rounded MHz clock as physically
authoritative while leaving its carrier fixed changes the calculated
carrier phase by about **0.689 degrees per progressive field** and accumulates
about **6.87 cycles per minute**. This is a hypothetical mixed-clock model,
not an observed rendered artifact. Preserve the profile's carrier/pixel
relationship, or explicitly define and validate the changed relationship,
including receiver overrides and long-running phase.

This clock candidate and the MHz width expression are **Not certified** on
the GPU or across consumers. Profile clock uncertainty alone does not prove
phase, gate or raster equivalence. Retain the exact source for host
generation and exact phase/ratio data, and retain the shader exact-clock
fallback until every required caller and exceptional domain has an approved
replacement. The [implementation plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md#width-and-rate-contract)
specifies the integration and focused validation.

## Carrier and ratio lookup resolution

The selected domain is the current 23 generated modes and legacy mode zero.
This operation returns exact carrier ticks and tagged fixed-clock, relative
ratio or legacy ratio components, not subsequent phase or waveform results.

| Priority and selected representative | Disposition |
|---|---|
| 0: directly demote each original result to one binary32 value | **Excluded analytically:** legacy ticks `357954500000` require 34 significant bits, so direct binary32 conversion loses information. |
| 1: cancel operations in the original lookup, or scale the tick by a power of two and return one binary32 value | Cancellation is **Inapplicable**: the lookup selects a constant, with no arithmetic to cancel. Scaling is **Excluded analytically**: shifting its binary point does not reduce its 34-bit significand to 24 bits. |
| 2: return the carrier residue modulo `357954500000` alone, or normalize it by an exact power of two into one binary32 value | The residue is **Excluded analytically**: legacy mode zero and generated mode 19 both return residue zero but have distinct ticks. Single-component normalization is **Excluded analytically** by the same significand bound. Neither result excludes tagged residues or multi-component representations. |
| 3: precompute exact two-word carrier ticks and tagged integer ratio components | **Viable candidate:** all 24 valid mode results match the production GPU lookup and independently parsed JSON in the [lookup regression](PSEUDO64_STAGE4_FIELD_PHASE.md#generated-carrier-and-ratio-components); candidate SPIR-V has no FP64. The regression enumerates this finite mode set. |

This resolves the lookup's selected lower-priority representatives, not the
downstream phase and waveform acceptance or production integration. Other
encodings are optional alternatives, not selected blockers. Future catalog
values must respect the generator and representation bounds.

### Compact MHz carrier ticks

Historical investigation only: the existing priority-3 representation is
retained; this alternative is not selected.

The existing profile and receiver tick unit is already `10^-11 MHz`,
equivalent to `10^-5 Hz`: changing only the unit name does not reduce the
integer. The generated profile carrier frequencies, unlike arbitrary
receiver overrides, all lie on a coarser exact grid. An independent
enumeration of all 23 JSON modes and legacy mode zero found that
`T = carrier_MHz * 4,000,000` is an integer from zero through **17,734,475**.
One tick is `0.00000025 MHz` (0.25 Hz); every current profile value fits in
one unsigned 32-bit integer without rounding. The previous tick count is
exactly `T * 25,000`. For PAL, for example, `T = 17,734,475` represents
4.43361875 MHz exactly.

**Viable candidate, priority 3:** precompute a tagged single-`uint` profile
tick value on that grid, and reconstruct the existing wide tick value at
the phase-ratio boundary where needed. This changes the lookup contract,
not the source carrier frequency. The exact integer identity proves the
catalog lookup's representation; the shader implementation, receiver
integration, compiler matrix and full phase/gate acceptance remain
**Not certified**. Use `uint`, not a binary32 number: the PAL tick count
is odd and exceeds `2^24`. Validate generation and retain a finer or wider
fallback for any supported future frequency outside the grid; do not
silently round it.

Receiver override limbs already specify MHz at `10^-11 MHz` resolution.
Do not quantize them to the profile grid: adjacent receiver inputs can
differ by `0.00001 Hz`. Reconstructing `T * 25,000` as two integer limbs
before the existing ratio, equality and zero-carrier logic preserves the
current receiver units and exact rational inputs. Subsequent modular phase
arithmetic may still need wide integers; compact lookup alone does not
establish a lower priority for that computation.

A separate priority-0 approximation stores the carrier MHz as one
binary32 value. Its maximum current-catalog frequency error is
**0.20447 Hz** (PAL), or **0.04612 ppm**. This does not meet the unchanged
phase contract merely because it is a small frequency error: with the
shipped Neo Geo PAL profile's fixed 24,167,829 Hz pixel clock and 479,232
clocks per field, using that rounded PAL carrier while retaining the
original clock changes the exact calculated phase by about **1.460 degrees
after one field**, exceeding the current one-degree threshold. This is an
analytical host counterexample for that particular mixed-frequency phase
calculation, not a GPU or rendered-output measurement. Other consumers and
explicitly changed phase contracts need separate evaluation; do not infer
that every MHz-based representation is rejected.

