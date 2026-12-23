# Pseudo-FP64 Stage 4: Priority Disposition Audit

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

## Canonical width decoder resolution

The required input is the uncorrupted three-component output of
`frame_width_pack`, including its vertex/fragment and timing-send uses.
The [width API audit](PSEUDO64_STAGE4_API.md#proposed-width-contract-api)
bounds generated catalog widths at rates through the 300 MHz menu limit to
`[1, 19285]`; the width calculation is monotone between positive endpoints.
SD consumers use fixed 32/16 MHz, and VGA uses the zero fallback or the
bounded output rate. IQ noise halves the fixed 32 MHz width without a clamp;
across the current catalog that input is at least 2030, so its packed
half-width is above 1. Pixel widths and the clamp's nominal fallback also
use positive catalog widths. Thus these inputs are inside `[1, 2^31]`.
Only intended profile/mode combinations and non-debug configurations are
required; testing the entire catalog is a conservative superset.

| Priority and selected representative | Disposition |
|---|---|
| 0: add the three components in binary32 and retain only that result | **Rejected empirically:** the shipped PC Engine IQ width `0x408fc71cb57a7aff` narrows to `0x408fc71cc0000000` in the [IQ regression](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#iq-noise-width-scaling). Widening the binary32 result cannot restore its discarded bits. |
| 1: cancel terms in the component sum, or scale a single binary32 result by a power of two | Cancellation is **Inapplicable** as a general identity: the high, middle and low components of that IQ width do not cancel. Single-component scaling is **Excluded analytically** by the same lost-significand counterexample. |
| 2: retain only the middle/low residual, or normalize the entire width into one binary32 value | Residual-only decoding is **Excluded analytically**: the zero-rate VGA paths for `pckd863g` mode 23 and `teradrive` mode 13 produce widths 1365 and 3420, respectively, and both have zero middle and low components. Single-binary32 normalization is **Excluded analytically** by the IQ counterexample. Width is an absolute quantity, so an untagged periodic residue cannot generally replace it. |
| 3: retain the canonical split components and reconstruct exact bits using bounded integer operations | **Viable candidate:** the [decoder](../../tests/experiments/shadercases/integration/pseudo64-profile-raster.inc) uses two 32-bit words for the aligned significand. The argument below covers the full canonical interval; GPU tests and the existing candidate compiler matrix check the implementation. |

For a width `W` in `[1, 2^31]`, let the high binary32 component have exponent
`h` and set `U = 2^(h-53)`. The original binary64 width, high component and
both residual components are integer multiples of `U`. The first rounded
residual and its remaining low part are exactly representable in binary32:
the high rounding error has at most 30 bits in units of `U`, and binary32
rounding leaves at most six low bits. If the high component crossed a power
of two, the residual is negative and `h` is one above the original exponent;
otherwise all components are multiples of `2U`. Consequently the production
`high + middle` and subsequent `+ low` are both exactly representable in
binary64 and yield `W`.

The candidate aligns each nonzero residual to units of `U`; its shifts range
from -23 to 6, and the shifted-out bits are zero. Signed additions and
subtractions remain within 54 bits. Its final normalization either decrements
the exponent or shifts an even significand right by one, so it returns the
same binary64 bits without rounding. The smallest possible nonzero component
in this interval is normal binary32, so subnormal flushing is not required.

On the RTX 4060 Ti, the focused
[GPU regression](../../tests/experiments/test_vulkan_pseudo64_profile_geometry.py)
matched all **7,818** independently packed boundary and seeded widths,
**96** production-generated and packed profile widths at 0, 16, 32 and
300 MHz, and **24** production IQ widths packed by the actual shader helper.
The latter two groups also match independently computed widths. The compute
comparison uses buffers, not an image; the separate
[texture study](PSEUDO64_STAGE3_REPORT.md#texture-and-consumer-evaluation)
exercises the RGBA32F send/read path. The decoder's isolated timing-texture
candidate passed the stable/nightly Vulkan and Windows D3D12 compilation
matrix. These results do not complete the width producer or downstream
consumer migrations.

## Working-width priority resolution

`contract_working_frame_width` is one shared operation, not a priority-0
operation plus a separate positive-rate producer. It validates the profile
clock, returns the nominal binary32 width when the selected rate does not
compare positive, and otherwise rounds MHz-to-Hz in binary32 before the
binary64 width product, division and minimum-one clamp. The selected
priority applies to the complete operation; retaining its existing fallback
is not a preset-specific exception.

The shared function is used at 32 MHz by the shipped
[PC Engine RF preset](../../presetdata/input/consumer/pce-rf.json), including
its IQ noise width. The
[PC-KD863G preset](../../presetdata/input/computer/pckd863g.json) uses the VGA
display, which calls the same working-width producer for the selectable
output rate; its [default](../../presetdata/params/disp/necpc98.json) is
25 MHz. The VGA parameter range extends to 300 MHz, not merely its menu
steps. Mode 23 has nominal width 1,365 and rounded pixel clock 21,477,270 Hz.

The [focused Vulkan controls](../../tests/test_vulkan_pseudo64_width.py)
compare production P64, an independent FP64 reference and the bounded
limb candidate against the JSON-derived oracle. For mode 23 at 32 MHz, all
three produce width bits `0x409fc71cb57a7aff`. The FP32 operation-order
control produces `0x44fe38e5`; the correctly rounded high component of the
exact width is `0x44fe38e6`. This is a producer-level difference on a real
preset input, not merely a different representation. The
[IQ caller](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#iq-noise-width-scaling)
separately confirms that narrowing the produced width changes its exact
half-width for the PC Engine RF preset. These are arithmetic and caller-state
tests, not complete preset renders.

| Priority and selected representative | Disposition |
|---|---|
| 0: demote the positive-rate multiplication and division to binary32 in the same order | **Rejected empirically:** the mode-23 PC Engine control above returns a different binary32 value. The nonpositive-rate branch itself is exact binary32, but does not implement the positive-rate contract. |
| 1: precompute `nominal / clock` rounded to binary64, then multiply by the rounded binary32 rate in Hz | **Rejected empirically:** the [GPU control](../../tests/experiments/shadercases/integration/control-working-width-priorities.comp) returns `0x409fc71cb57a7b00` instead of `0x409fc71cb57a7aff` for that same input. It deliberately retains FP64 to isolate the proposed reassociation; it is not an FP64-free candidate. |
| 2: normalize the absolute width by a power of two and retain it in one binary32 value | **Excluded analytically:** exact power-of-two scaling does not change the required significand precision; the mode-23 width is not representable in one binary32 value. Other range reductions or tagged residuals are not excluded. |
| 3: precompute one width per mode or per VGA menu step | **Inapplicable:** the same mode 23 yields different widths at the reachable 25 and 32 MHz rates, and the [adjacent-rate GPU control](../../tests/test_vulkan_pseudo64_width.py) produces different widths for 25 MHz and its next binary32 value, even though both fall within one menu step. A table covering other representable rates or a split representation with a suitable rate-dependent producer is a different method and remains **Deferred**. |
| 4: compute a compensated quotient that returns a two-float expansion formed by rounding the exact width to a high component and rounding its residual to a low component | **Excluded analytically:** for the same width, the residual from the rounded high component is `-176522497 / 2^42`; its odd numerator requires 28 bits, exceeding binary32's 24. The GPU control reconstructs `0x409fc71cb57a7b00`, not the original, regardless of how that expansion was computed. |
| 4: split the clock into two floats and use FMA product residuals and three FP32 quotient terms | **Rejected empirically:** the [GPU control](../../tests/experiments/shadercases/integration/control-working-width-compensated.comp) matches mode 23 at 32 MHz but, for PlayStation mode 5 at 32 MHz, exact summation of its three output floats followed by binary64 rounding yields `0x409fc84dd9a05866`, rather than the contract's `0x409fc84dd9a0585c`. This is a profile used by the shipped [PlayStation S-Video preset](../../presetdata/input/professional/psx-svideo.json); the control tests the producer, not a full preset render. Other compensated methods remain **Deferred**. |
| 5: calculate the unscaled nominal-width-times-Hz numerator in one unsigned 32-bit integer | **Excluded analytically:** the PC Engine input requires `1365 * 32000000 = 43680000000`, exceeding `2^32 - 1`. |
| 5: store the rounded width as one 32-bit fixed-point integer with a power-of-two scale | **Excluded analytically:** the PC Engine result is `8944650395745023 / 2^42` in lowest terms; its odd numerator requires 53 bits, so no change of binary scale fits it in one 32-bit integer. This does not exclude multiword or other representations. |
| 5: retain the exact numerator/clock rational without rounding it to binary64 | **Excluded analytically:** the same input produces the reduced rational `1456000000 / 715909`, which is not a finite binary value. The contract requires the rounded binary64 width `0x409fc71cb57a7aff`, not that unrounded rational; later transport and consumers must receive the rounded value. Explicit multiword binary64 rounding is a priority-6 method. Other bounded integer representations remain **Deferred**. |
| 6: bounded integer-limb multiplication, division and binary64 rounding with the original branch and clamp | **Viable candidate:** the [stage 2 width study](PSEUDO64_STAGE2_REPORT.md#implementation-feedback) covers profile-derived cases and arithmetic boundaries, and the focused controls above match the independent reference. The candidate contains no FP64 SPIR-V and its isolated compiler matrix passed. Production still uses general P64 arithmetic rather than this bounded implementation; full caller, exceptional-input and backend acceptance are **Not certified**. |

The stage 2 profile experiment was rerun on Vulkan: all 5,914 candidate
widths matched the FP64 reference, as did their clocks, packed components,
reconstruction and eligible raster results. The 72 host-oracle differences
were confined to positive-subnormal selection, consistent with the previously
observed GPU flush behavior. A separate sampled RGBA32F test now exercises
PC Engine mode 23 at 32 MHz as well as SFC, PlayStation and legacy geometry,
including candidate width transport and raster decoding. These samples do not
establish every consumer, supported rate or device's subnormal behavior.

Production compilation remains **Not certified**: the standalone
`send-timing.slang` and `display-yc-demod.slang` harnesses passed stable
Vulkan, but stable D3D12 rejected double pack/unpack in SPIRV-Cross, and
nightly Vulkan and D3D12 rejected `unpackDouble2x32` in the vertex stage
through RSLC. The isolated bounded candidate's compiler matrix does not
resolve these production-pass failures.

This resolves the named representatives, not every technique at priorities
0-5. In particular, rate-dependent split or compensated computations and
other bounded integer representations remain **Deferred**. Priority 6 is
the lowest demonstrated viable method for the shared contract, not a proven
global minimum. Preserve the general P64 fallback where the bounded
candidate's required domain is not established.

### Rate-adjusted FP32 width alternative

The preceding resolution assumes the *existing* exact-rate contract. A
different candidate changes that contract: choose an FP32 width, and treat
the sample rate corresponding to that width as the effective rate. The
existing VGA path already supports a range of output rates, so preserving
the exact originally requested rate is not inherently required by every
caller. This is a shared fixed/adjustable-rate design, not a PC Engine
exception. It is not bit-equivalent to the existing contract and is not
implemented in production.

For a finite positive rate above the existing minimum-width clamp, define
`effective_hz = width_f32 * clock64 / nominal_width` mathematically.
For fixed 32/16 MHz, the generator can round the existing width to FP32 and
provide that width and its corresponding exact rate or exact ratio. For a
selectable rate, the tested priority-0 representative computes
`max(1, (nominal_f32 * requested_hz_f32) / clock_f32)` with separately
rounded FP32 operations; the implied effective rate follows from that
width. Zero/nonpositive and invalid-profile branches retain their existing
selection and validation. When the original minimum-width clamp is active,
keep the requested sample rate; do not infer a new rate from the clamped
width. Other exceptional inputs and the complete positive-rate domain
remain **Not certified**.

The [FP64-free GPU probe](../../tests/experiments/shadercases/integration/control-adjusted-width.comp)
uses the existing generated FP32 profile lookups. The
[regressions](../../tests/test_vulkan_pseudo64_width.py) ran on the RTX
4060 Ti using the JSON-derived profile clock and nominal width as an
independent rational rate oracle:

- **Fixed:** 48 generated-width inputs cover 16 and 32 MHz across all 23
  profile modes and legacy. The largest implied-rate adjustment is
  **0.0354 ppm**, or **1.132 Hz** at 32 MHz. The 16 MHz width is exactly
  half the 32 MHz width for all 24 modes. These are host-generated test
  inputs, not a production generator implementation. For canonical NTSC,
  used by the shipped [generic composite preset](../../presetdata/input/consumer/generic-composite.json),
  the independently evaluated line-261 boundary changes from 530,816 to
  530,817 samples. This is a discrete consequence of the changed rate,
  not evidence of a visible artifact.
- **Selectable:** 31,044 GPU records cover the ten modes reached by shipped
  VGA presets, all 0.1 MHz menu steps from 0.1 to 300 MHz, both adjacent
  representable values around 25 MHz, and 1,024 seeded values (seed 42055)
  between 0.016 and 300 MHz. The largest implied-rate adjustment is
  **0.1448 ppm**, or **37.60 Hz** in absolute terms. The probe's FP32
  effective-rate calculation differs from the exact implied rational by at
  most **0.1312 ppm**. Sampling is not an exhaustive error bound.
- **Fallback controls:** zero rate for three modes returns the nominal
  width; 0.001 MHz clamps to one and retains the requested rate for all 24
  modes; an invalid mode returns NaN. These do not cover every exceptional
  case.
- **Filter caps:** the [generator test](../../tests/test_generators.py)
  finds unchanged reference tap counts when the nominal 32 MHz rate is
  perturbed by either -4 or +4 Hz. This covers the measured fixed-rate
  adjustment but does not establish coefficient, threshold, or rendering
  equivalence for all settings.

Fixed-rate generation is a priority-3 precomputation candidate; the
real-time selectable-rate arithmetic is a priority-0 candidate under the
changed contract. Direct FP32 width computation differs from the
nearest-FP32 generated width in 24 of the 48 fixed controls, but that
rejects it only if the generated path requires that nearest-width choice.
The prior priority-0 rejection and priority-6 result remain correct for
the unchanged exact-rate contract; they do not reject this alternative.

An FP32 `effective_hz` does not generally equal the exact rational implied
by the FP32 width. A generator may preserve that ratio, or provide a
representation with an explicitly accepted error; each rate consumer must
use a compatible interpretation. The selectable priority-0 probe computes
an FP32 approximation of the implied rate; it does not demonstrate exact
rational-rate transport. If exact rate transport or evaluation is required,
its representation and arithmetic have separate priorities and must not be
counted as priority 0. Before integration, reconcile both
working and output rates, the timing texture's single-float rate, fixed
32/16 MHz and IQ relationships, equality guards, filters and tap caps,
carrier phase, storage, raster, deskew, allocation and fallback paths.
Downstream consumers may still require P64 for boundary arithmetic even
when the width itself is FP32. Full transport, phase/gate, performance,
real-preset and stable/nightly backend acceptance are **Not certified**;
the generated producer and coordinated callers are **Deferred**.

## Consumer priority resolutions

See the [consumer priority resolutions](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md).

## Final handoff disposition

The finite-resolution pass does not turn the remaining candidates into
production replacements. Rejected controls remain rejected only for their named
methods and domains, excluded priority-0 lookups do not establish a lower-tier
implementation, and bounded candidates remain useful only for their
demonstrated domains. Coverage of required caller domains, candidate
compilation and real-GPU acceptance remain separate obligations. A general
fallback is needed only where the chosen candidate does not cover a required
domain.

Stage 4 is ready for a conditional finalization handoff, not a claim of
complete mapping or accepted production replacements. The remaining
obligations are deferred to post-migration. A future pass may close entries
only with focused evidence on the real preset or packaged-shader domain and
must update this audit, the operation map and the Stage 4 metrics together.

## Live GPU rerun

On 2026-12-22, the NVIDIA RTX 4060 Ti reference device was used for the
Pseudo64 test discovery described in the
[stage 4 report](PSEUDO64_STAGE4_REPORT.md#live-vulkan-evidence-rerun).
This evidence narrows which sampled candidates agree with reference arithmetic
and where transport behaves correctly. It does not change disposition status
for a representative that has not been evaluated on its complete selected
domain, and it does not certify the general software fallback or all
lower-priority alternatives. The subsequently revised operation map has 51
rows: **32** explicitly contain **Not certified** and **17** contain
**Deferred**, all of which also contain **Not certified**. These overlapping
row-text counts are not counts of independent blockers; splitting operations
and making inherited obligations explicit changes the counts without changing
the test evidence. Other rows still need a domain audit.

## Unresolved entry progress

The [operation-level map](PSEUDO64_STAGE4_MAPPING.md) has no rows explicitly
labeled unresolved, but several bounded proposals do not establish complete
required domains. Label changes are not evidence of mapping or acceptance.

Resolve each entry over the relevant real-preset domains, including their
reachable runtime configurations, rather than all conceivable inputs. For a
packaged shader without an associated preset, define its domain explicitly:
the Famicom shader evaluation uses SFC modes 1-4. Its sampled gate and phase
results are evidence for, not exhaustive coverage of, that domain.

| Former unresolved entry group | Final disposition |
|---|---|
| Width pack; width unpack | Viable candidate at priority 3 |
| Width declaration and forwarding interface | Priority 0 forwarding viable; exact producer interfaces remain **Not certified** |
| Timing-send YBR output length | Priority 0 implemented; profile-derived controls pass, general descriptor equivalence **Not certified** |
| Deskew; clamp window | Viable candidate at priority 6 |
| SD Delta; VGA Delta | SD priority 1 candidate; [bounded VGA priority 6 candidate](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#vga-bounded-delta), with lower-priority alternatives deferred |
| RGB/YBR floor and fraction; RGB/YBR nearest; bandlimit sampling | Viable candidate at priority 6; alternatives **Deferred** |
| Generated-profile fit | Viable candidate at priority 6; alternatives **Deferred** |
| Timing-send YBR fit | Priority 0 implemented; profile-derived boundary controls pass, general descriptor equivalence **Not certified** |
| Famicom carrier | Viable candidate at priority 3 for the four SFC modes |
| Subframe field rate | Viable candidate at priority 3 for catalog modes and supported subframe counts; mode zero retains its binary32 fallback |
| Uniform length | Viable candidate at priority 5 for the mode-zero caller domain |
| Catalog initial phase | Composite bounded integer/modular and compensated-float candidate at priority 5; lower-priority alternatives **Deferred**, full acceptance **Not certified** |
| Famicom carrier product and fractional phase | Bounded binary64-rounding limb candidate at priority 6; lower-priority alternatives **Deferred** or **Not certified** as specified in the map |
| RF storage/allocation; Sys-YC width/storage | Sampled caller evidence; shared storage and width obligations remain open |

When an entry is resolved, update its evidence and status in the map, then
update this breakdown and the report metric. Do not count a **Viable candidate**
as numerical acceptance or hide its **Deferred**/**Not certified** obligations.

## Unresolved representatives and blockers

Each empirical rejection applies only to its named control and tested domain.
Other listed methods are **Deferred** unless marked **Not certified**; both
statuses identify post-migration follow-up. These groups identify the current work,
not an exhaustive catalog of every mathematically conceivable alternative.

| Operation group | Re-audited disposition and remaining work |
|---|---|
| Exact clock, carrier and ratio lookups | The pixel-clock and carrier/ratio lookups' selected priority 0-2 representatives are resolved above. Downstream width, field-rate, phase and waveform arithmetic retain separate obligations. |
| Working width | For the existing exact-rate contract, the [working-width resolution](#working-width-priority-resolution) selects a bounded priority-6 candidate. The [rate-adjusted alternative](#rate-adjusted-fp32-width-alternative) proposes priority 3 for fixed generated values and priority 0 for selectable rates under changed semantics. Integration and full acceptance are **Not certified**. |
| Output width and profile storage length | Direct-FP32 controls are **Rejected empirically**. Viable bounded limb candidates match sampled cases, but wider domains and their general fallback are **Not certified**; applicable priority 1-5 representatives are **Deferred**. The mode-zero uniform length is resolved separately above. |
| Non-pixel raster | Direct-FP32 working-rate control is **Rejected empirically** on the documented SD cases. The viable bounded candidate and general fallback are **Not certified** for all required domains; applicable lower-priority representatives are **Deferred**. |
| Field rate | The selected lower-priority representatives and finite precomputed candidate are resolved above; full downstream pass acceptance is separate. |
| Display Delta and generated-profile presentation fit | Direct-FP32 and the tested VGA algebraic controls are **Rejected empirically**. The bounded VGA Delta method covers its caller domain conditional on exact width input. Full caller acceptance of the bounded generated-profile fit remains **Not certified**; other representatives are **Deferred**. Timing-send YBR fit is tracked separately above. |
| Deskew, clamp and sampling | The tested sampling control is **Rejected empirically**. Viable bounded methods and full caller behavior are **Not certified**; representative alternatives and untested domains are **Deferred**. Timing-send YBR output length is tracked separately above. |
| Phase and gate-sensitive consumers | Viable sampled candidates do not cover the full phase, receiver and discrete-gate domains. Required contraction and candidate behavior are **Not certified**; lower-priority representatives are **Deferred**. The Famicom carrier lookup is resolved separately above. |
| Packing, unpacking and forwarding | The canonical decoder is resolved above. Packing, forwarding and downstream consumer acceptance retain separate obligations. |

Define the remaining representative methods and domains before assigning
individual dispositions. Do not treat a family-wide label in this summary as
a proof that every member fails or is inapplicable. The optional priority-7
general software fallback is a specified design, not a blocker when a viable
lower-numbered candidate covers the required domain.
