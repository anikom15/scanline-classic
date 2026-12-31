# Pseudo-FP64 Stage 4: Priority Disposition Audit

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and
[priority map](PSEUDO64_STAGE4_MAPPING.md). Detailed evidence is organized by
[profile lookup](PSEUDO64_STAGE4_PRIORITY_LOOKUPS.md),
[width](PSEUDO64_STAGE4_PRIORITY_WIDTH.md), and
[consumer](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md).

This audit preserves the historical handoff snapshot. The
[frozen map](PSEUDO64_STAGE4_MAPPING.md) supersedes its older priority-6
deskew and clamp summary: deskew has a provisional priority-2 candidate and
clamp has a provisional priority-0 candidate. Neither is certified. The
Famicom integer candidate is accepted but not integrated. All bounded and
general FP64 emulation described here is prohibited in production; see the
[current handoff](FP32X_API_IMPLEMENTATION_PLAN.md#production-policy).

## Consumer priority resolutions

See the [consumer priority resolutions](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md).

## Final handoff disposition

The finite-resolution pass does not turn the remaining candidates into
production replacements. Rejected controls remain rejected only for their named
methods and domains, excluded priority-0 lookups do not establish a lower-tier
implementation, and bounded candidates remain useful only for their
demonstrated domains. Coverage of required caller domains, candidate
compilation and real-GPU acceptance remain separate obligations. If a
non-emulating candidate does not cover a required domain, report the concrete
case for a user decision rather than introducing an emulation fallback.

Stage 4 is frozen as a conditional handoff, not a claim of complete mapping
or accepted production replacements. Remaining obligations are deferred to
migration and certification. Record actual changes and certification against
the frozen map; do not reopen the Stage 4 priority evaluation.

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

| Former unresolved entry group | Historical disposition |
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
| Subframe field rate | Implemented at priority 3 for catalog modes and supported subframe counts; the profile-0 fallback and input are removed |
| Uniform length | The profile-0-only operation, fallback and obsolete candidate tests are removed; generated storage remains open |
| Catalog initial phase | Composite bounded integer/modular and compensated-float candidate at priority 5; lower-priority alternatives **Deferred**, full acceptance **Not certified** |
| Famicom carrier product and fractional phase | Bounded binary64-rounding limb candidate at priority 6; lower-priority alternatives **Deferred** or **Not certified** as specified in the map |
| RF storage/allocation; Sys-YC width/storage | Sampled caller evidence; shared storage and width obligations remain open |

This breakdown is a snapshot, not the current selected-priority map. Record
actual implementation and certification results without rewriting its
historical metrics. Do not count a **Viable candidate** as numerical acceptance
or hide its **Deferred**/**Not certified** obligations.

## Unresolved representatives and blockers

Each empirical rejection applies only to its named control and tested domain.
Other listed methods are **Deferred** unless marked **Not certified**; both
statuses identify post-migration follow-up. These historical groups are not
an exhaustive catalog of every mathematically conceivable alternative.

| Operation group | Re-audited disposition and remaining work |
|---|---|
| Exact clock, carrier and ratio lookups | The pixel-clock and carrier/ratio lookups' selected priority 0-2 representatives are resolved above. Downstream width, field-rate, phase and waveform arithmetic retain separate obligations. |
| Working width | For the historical exact-rate contract, the [working-width resolution](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#working-width-priority-resolution) selected a bounded priority-6 candidate. The [adjusted-width contract](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#rate-adjusted-fp32-width-alternative) uses priority 3 for fixed generated values and priority 0 for selectable rates. Producer implementation is in progress; full caller integration and acceptance are **Not certified**. |
| Output width and profile storage length | Direct-FP32 controls are **Rejected empirically**. Viable bounded limb candidates match sampled cases, but the remaining in-scope domains are **Not certified**; applicable priority 1-5 representatives are **Deferred**. Mode-zero uniform length is outside scope. |
| Non-pixel raster | Direct-FP32 working-rate control is **Rejected empirically** on the documented SD cases. The viable bounded candidate and general fallback are **Not certified** for all required domains; applicable lower-priority representatives are **Deferred**. |
| Field rate | The selected lower-priority representatives and finite precomputed candidate are resolved above; full downstream pass acceptance is separate. |
| Display Delta and generated-profile presentation fit | Historical direct-FP32 and VGA algebraic rejections used exact-rate widths. Under the adjusted-width contract, direct FP32 is provisional for presentation fit; see [adjusted VGA controls](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md#adjusted-width-contract). The bounded VGA Delta method covers its caller domain conditional on exact width input. Full caller acceptance remains **Not certified**. Timing-send YBR fit is tracked separately above. |
| Deskew, clamp and sampling | The tested sampling control is **Rejected empirically**. Viable bounded methods and full caller behavior are **Not certified**; representative alternatives and untested domains are **Deferred**. Timing-send YBR output length is tracked separately above. |
| Phase and gate-sensitive consumers | Viable sampled candidates do not cover the full phase, receiver and discrete-gate domains. Required contraction and candidate behavior are **Not certified**; lower-priority representatives are **Deferred**. The Famicom carrier lookup is resolved separately above. |
| Packing, unpacking and forwarding | The canonical decoder is resolved above. Packing, forwarding and downstream consumer acceptance retain separate obligations. |

The historical audit did not establish every representative method and
domain. Do not treat a family-wide label in this summary as proof that every
member fails or is inapplicable. The optional priority-7 general software
fallback is not a blocker when a viable lower-numbered candidate covers the
required domain.
