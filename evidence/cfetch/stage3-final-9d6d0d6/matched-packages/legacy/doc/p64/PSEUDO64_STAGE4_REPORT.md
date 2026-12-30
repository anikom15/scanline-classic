# Pseudo-FP64 Stage 4: Other Consumers

This is a **historical Stage 4 snapshot**, frozen as a conditional handoff
on 2026-12-23. Its proposals, counts, candidate statuses and pre-migration
limitations are not current implementation or acceptance status. See the
[evaluation plan](PSEUDO64_EVALUATION_PLAN.md) and
[FP32X handoff](FP32X_API_IMPLEMENTATION_PLAN.md) for current decisions.
Production FP64 emulation, including historical bounded-limb proposals, is
prohibited. The accepted Famicom integer gate is now integrated.

## Historical progress and decisions

The handoff snapshot recorded 24 native-FP64 source markers on 12 lines in
four shader files and 839 generated markers on 283 presentation lines.
Mapping, priority and acceptance were distinct: a viable candidate could
still have unassessed domain, fallback or numerical obligations. The
[priority audit](PSEUDO64_STAGE4_PRIORITY_AUDIT.md) retains the individual
rejections, exclusions and deferred alternatives.

| Historical measure | Handoff snapshot |
| --- | --- |
| Explicit FP64 reference lines | 290 of 290 cross-referenced; implicit operations and full-domain viability were not established. |
| Explicit unresolved-label rows | None; this did not prove all required domains resolved. |
| `Not certified` rows | 32 of 51; inherited and unmarked obligations were not counted. |
| `Deferred` rows | 17 of 51, all overlapping the `Not certified` rows. |
| Evaluation decision | Conditional handoff, not production or full-evaluation certification. |

These are overlapping row-text counts, not independent blocker counts.
The [historical operation map](PSEUDO64_STAGE4_MAPPING.md) and its supporting
reports preserve the proposed methods and concrete counterexamples.

### Conservative line metric

| Historical source | Reference lines | Cross-referenced |
| --- | ---: | ---: |
| Contract API modules (formerly `contract.inc`) | 110 | 110 |
| Other production `.inc` and `.slang` files | 140 | 140 |
| Generated shader source templates | 40 | 40 |
| Total | 290 | 290 |

Physical lines with explicit FP64 types, pack/unpack or `lf` literals were
counted once; generated template lines were counted rather than expanded
instances. This is cross-reference coverage, not proof of the
[mapping rule](PSEUDO64_EVALUATION_PLAN.md#stage-45-code-change-priority-mapping)
or of absence of implicit operations.

## Live Vulkan evidence rerun

On 2026-12-22, 88 Pseudo64 GPU and host tests passed on the NVIDIA RTX 4060
Ti, Vulkan API 1.4.357. Focused controls covered pixel-clock lookups,
canonical width decoding, PC Engine send fitting and length, Famicom carrier
lookup, subframe field-rate lookup and the historical out-of-scope mode-zero
length candidate. These sampled results did not establish all caller domains.
The [compiler report](PSEUDO64_STAGE4_COMPILATION.md) records the historical
isolated matrix and subsequent full-preset compilation.

## Detailed reports

- [Priority map and crosswalk](PSEUDO64_STAGE4_MAPPING.md),
  [priority re-audit](PSEUDO64_STAGE4_PRIORITY_AUDIT.md), and
  [priority framework](PSEUDO64_PRIORITY_FRAMEWORK.md)
- [Width priorities](PSEUDO64_STAGE4_PRIORITY_WIDTH.md),
  [lookup priorities](PSEUDO64_STAGE4_PRIORITY_LOOKUPS.md),
  [consumer priorities](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md), and
  [historical width notes](PSEUDO64_STAGE4_HISTORICAL_WIDTH_NOTES.md)
- [Width and noise consumers](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md),
  [beam and frame consumers](PSEUDO64_STAGE4_FRAME_CONSUMERS.md), and
  [width/profile API](PSEUDO64_STAGE4_API.md)
- [Raster](PSEUDO64_STAGE4_RASTER.md),
  [storage and clamp](PSEUDO64_STAGE4_STORAGE_CLAMP.md),
  [sampling](PSEUDO64_STAGE4_SAMPLING.md),
  [length and deskew](PSEUDO64_STAGE4_LENGTH_DESKEW.md), and
  [raster/consumer API](PSEUDO64_STAGE4_CONSUMER_API.md)
- [Field and phase](PSEUDO64_STAGE4_FIELD_PHASE.md),
  [field lookups](PSEUDO64_STAGE4_FIELD_LOOKUPS.md), and
  [phase API](PSEUDO64_STAGE4_PHASE_API.md)
- [Presentation](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md) and
  [compiler evaluation](PSEUDO64_STAGE4_COMPILATION.md)
