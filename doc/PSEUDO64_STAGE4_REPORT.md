# Pseudo-FP64 Stage 4: Other Consumers

This evaluation is **in progress**. The
[evaluation plan](PSEUDO64_EVALUATION_PLAN.md) defines mapping, numerical
acceptance and the final feasibility decision separately. A proposed map
entry is not an accepted production replacement.

## Scope

Cover production shader and generated-profile FP64 occurrences, declarations,
packaged shaders and unused helpers. Malformed descriptors and transport are
out of scope. Numerical results use the NVIDIA RTX 4060 Ti reference GPU;
other GPUs are out of scope. RetroArch compiler probes do not demonstrate
D3D12 numerical equivalence.

## Progress and decisions

| Track | Current status | Completion condition |
| --- | --- | --- |
| Mapping coverage | Re-audit pending under the revised mapping rule below. | Every occurrence has a concrete change and viable approach or fallback, with domain assumptions and obligations recorded. |
| Priority resolution | Existing entries have proposed or unresolved priorities; they have not been re-audited under the finite candidate-space rule. | Record the lowest demonstrated viable priority or provisional/unresolved status and residual uncertainty for each operation. A proven minimum is not required. |
| Candidate acceptance | Sampled GPU and compilation evidence exists, but acceptance is not established by mapping or this report. | Meet the plan's numerical, transport, compatibility and performance criteria. |
| Overall evaluation | In progress. | Publish a supported feasibility decision and handoff, including any blockers. |

### Conservative line metric

The previous, stricter priority-based inventory estimated **252** unaddressed
lines out of **290** reference lines, with **38** addressed. This remains a
baseline, not a measured count under the revised mapping criteria: unresolved
priority no longer automatically makes a concrete viable mapping unaddressed.
Re-audit the inventory before publishing a revised numeric mapping count; do
not relabel all prior unresolved entries as mapped. The completion target
remains **zero unaddressed occurrences**, including those missed by lexical
line counting.

| Source | Reference lines | Previously addressed | Previous unaddressed baseline |
| --- | ---: | ---: | ---: |
| `contract.inc` | 110 | 11 | 99 |
| Other production `.inc` and `.slang` files | 140 | 22 | 118 |
| Generated shader source templates | 40 | 5 | 35 |
| Total | 290 | 38 | **252** |

Count a physical source line once if it contains an explicit `double`,
`dvec*`, `dmat*`, double pack/unpack operation or `lf`-suffixed literal,
excluding comments. Generator counts include template expressions followed by
`lf` and count template lines, not duplicated generated instances. A line is
mapped only when every relevant operation and interface on it meets the
[mapping completion rule](PSEUDO64_EVALUATION_PLAN.md#stage-45-code-change-priority-mapping),
including all applicable domains. An unresolved priority alone does not
prevent mapping; an unsupported domain or merely hypothetical fallback does.
Audit implicit FP64 expressions, declarations and generated code separately:
the lexical count alone cannot establish closure.

The previous 38-line breakdown was the unused fractional-clock helper (9),
canonical finite-width check (2), SD half-width (2), IQ half-width (1),
clamp width positivity (1), pixel-width descriptor consumers (5),
nominal-clock line-range callers (7), timing-send beam width handling (2),
and generated field-clock lookups, declarations and field-rate forwarding
(9). This is historical accounting, not an independent acceptance claim.

## Outstanding mapping and acceptance work

| Operation family | Decision or blocker | Evidence and proposed changes |
| --- | --- | --- |
| Width production and transport | Establish the required semantics and information at each interface; audit fallback coverage, invalid inputs and provisional priorities. | [Width consumers](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md), [stage 2](PSEUDO64_STAGE2_REPORT.md), [stage 3](PSEUDO64_STAGE3_REPORT.md) |
| Raster, storage and clamp | Account for pixel and non-pixel domains, generated and legacy paths, field lengths and clamp windows; identify fallbacks beyond sampled bounds. | [Raster](PSEUDO64_STAGE4_RASTER.md), [storage and clamp](PSEUDO64_STAGE4_STORAGE_CLAMP.md) |
| Sampling, deskew and fitting | Map rounding-sensitive filter positions, field lengths and fit decisions; separate bounded candidates from unverified full-domain behavior. | [Sampling and deskew](PSEUDO64_STAGE4_SAMPLING.md), [presentation](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md) |
| Field rate, phase and gates | Record required arithmetic and supported inputs, including receiver overrides; retain discrete-gate requirements and identify remaining fallback obligations. | [Field and phase](PSEUDO64_STAGE4_FIELD_PHASE.md), [stage 1](PSEUDO64_STAGE1_REPORT.md) |
| Declarations, forwarding and callers | Audit all occurrences, implicit operations and generated signatures against real consumers; do not require a single representation for every method. | [Code-change map and crosswalk](PSEUDO64_STAGE4_MAPPING.md) |

Before a new investigation, identify the outstanding mapping decision or
acceptance criterion it addresses. Use focused real-GPU tests when numerical
evidence is needed; consolidate redundant tests and retire obsolete tests
only while preserving distinct evidence and regression coverage. Additional
priority optimization is not a mapping blocker when the plan's stopping rule
is met.

## Detailed reports

- [Sampling, uniform length and deskew](PSEUDO64_STAGE4_SAMPLING.md)
- [Clamp and generated storage](PSEUDO64_STAGE4_STORAGE_CLAMP.md)
- [Raster domains and VGA](PSEUDO64_STAGE4_RASTER.md)
- [Field rate and Famicom phase](PSEUDO64_STAGE4_FIELD_PHASE.md)
- [Width, noise and beam consumers](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md)
- [Presentation and compiler matrix](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md)
- [Code-change priority map and crosswalk](PSEUDO64_STAGE4_MAPPING.md)
