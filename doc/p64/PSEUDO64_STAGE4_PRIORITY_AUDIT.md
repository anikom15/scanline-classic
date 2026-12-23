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
lower-priority alternatives. Of 47 operation rows, **11** explicitly contain
**Not certified** and **14** contain **Deferred**, including all 11
not-certified rows. These overlapping row-text counts are not counts of
independent blockers; shared obligations can occur in multiple rows, and
other rows still need a domain audit. Both categories remain visible as
post-migration work.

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
| PC Engine timing-send component output length | Viable candidate at priority 0 for the intended caller domain |
| Deskew; clamp window | Viable candidate at priority 6 |
| SD Delta; VGA Delta | SD priority 1 candidate; [bounded VGA priority 6 candidate](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#vga-bounded-delta), with lower-priority alternatives deferred |
| RGB/YBR floor and fraction; RGB/YBR nearest; bandlimit sampling | Viable candidate at priority 6; alternatives **Deferred** |
| Generated-profile fit | Viable candidate at priority 6; alternatives **Deferred** |
| PC Engine timing-send component fit | Viable candidate at priority 0 for the intended caller domain |
| Famicom carrier | Viable candidate at priority 3 for the four SFC modes |
| Subframe field rate | Viable candidate at priority 3 for catalog modes and supported subframe counts; mode zero retains its binary32 fallback |
| Uniform length | Viable candidate at priority 5 for the mode-zero caller domain |
| Integer/modular phase; fractional phase; Famicom phase | Viable candidate at priority 6; alternatives **Deferred** |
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
| Working/output width and profile storage length | Direct-FP32 controls are **Rejected empirically**. Viable bounded limb candidates match sampled cases, but wider domains and their general fallback are **Not certified**; applicable priority 1-5 representatives are **Deferred**. The mode-zero uniform length is resolved separately above. |
| Non-pixel raster | Direct-FP32 working-rate control is **Rejected empirically** on the documented SD cases. The viable bounded candidate and general fallback are **Not certified** for all required domains; applicable lower-priority representatives are **Deferred**. |
| Field rate | The selected lower-priority representatives and finite precomputed candidate are resolved above; full downstream pass acceptance is separate. |
| Display Delta and generated-profile presentation fit | Direct-FP32 and the tested VGA algebraic controls are **Rejected empirically**. The bounded VGA Delta method covers its caller domain conditional on exact width input. Full caller acceptance of the bounded generated-profile fit remains **Not certified**; other representatives are **Deferred**. The PC Engine timing-send fit is resolved separately above. |
| Deskew, clamp and sampling | The tested sampling control is **Rejected empirically**. Viable bounded methods and full caller behavior are **Not certified**; representative alternatives and untested domains are **Deferred**. The PC Engine timing-send output length is resolved separately above. |
| Phase and gate-sensitive consumers | Viable sampled candidates do not cover the full phase, receiver and discrete-gate domains. Required contraction and candidate behavior are **Not certified**; lower-priority representatives are **Deferred**. The Famicom carrier lookup is resolved separately above. |
| Packing, unpacking and forwarding | The canonical decoder is resolved above. Packing, forwarding and downstream consumer acceptance retain separate obligations. |

Define the remaining representative methods and domains before assigning
individual dispositions. Do not treat a family-wide label in this summary as
a proof that every member fails or is inapplicable. The optional priority-7
general software fallback is a specified design, not a blocker when a viable
lower-numbered candidate covers the required domain.
