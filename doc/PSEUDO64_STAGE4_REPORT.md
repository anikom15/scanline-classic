# Pseudo-FP64 Stage 4: Other Consumers

This evaluation is **in progress**. The
[evaluation plan](PSEUDO64_EVALUATION_PLAN.md) defines mapping, numerical
acceptance and the final feasibility decision separately. A proposed map
entry is not an accepted production replacement.

## Scope

Cover production shader and generated-profile FP64 occurrences, declarations,
packaged shaders and unused helpers. Malformed descriptors and transport are
out of scope. Resolve entries for domains represented by real presets,
including their reachable parameter ranges and runtime states. For shaders
without an associated preset, define the applicable domain explicitly;
Famicom uses SFC timing modes 1-4. Numerical results use the NVIDIA RTX 4060
Ti reference GPU; other GPUs are out of scope. RetroArch compiler probes do
not demonstrate D3D12 numerical equivalence.

## Progress and decisions

| Track | Current status | Completion condition |
| --- | --- | --- |
| Mapping coverage | **290 of 290 explicit reference lines** mapped; **0** remain in the lexical inventory. Implicit-operation audit remains open. | Every occurrence has a concrete change and viable approach or fallback, with domain assumptions and obligations recorded. |
| Unresolved map entries | **19 of 47** operation-map entries are unresolved. This is the highest-priority Stage 4 blocker; the [breakdown](PSEUDO64_STAGE4_PRIORITY_AUDIT.md#unresolved-entry-progress) tracks remaining work. | Reach zero unresolved entries with an evidence-backed disposition; do not relabel or merge entries merely to improve the count. |
| Provisional map entries | **8 of 47** entries separately identify provisional priorities with deferred alternatives. | Resolve the selected deferred or not-certified representatives; provisional classification does not remove this blocker. |
| Priority resolution | **Blocking.** The [initial re-audit](PSEUDO64_STAGE4_PRIORITY_AUDIT.md) identifies analytical exclusions and empirical rejections, but representatives remain deferred or not certified. | Resolve those statuses for the defined representative space; record provisional priorities and residual uncertainty without requiring a proven global minimum. |
| Candidate acceptance | Sampled GPU and compilation evidence exists, but acceptance is not established by mapping or this report. | Meet the plan's numerical, transport, compatibility and performance criteria. |
| Overall evaluation | In progress. | Publish a supported feasibility decision and handoff, including any blockers. |

### Conservative line metric

The [width and length audit](PSEUDO64_STAGE4_API.md#width-and-length-occurrence-audit)
reclassified 83 lines and the [profile-integer audit](PSEUDO64_STAGE4_API.md#proposed-profile-integer-contract-and-audit)
mapped another 15, in addition to the previous 38. The [phase audit](PSEUDO64_STAGE4_PHASE_API.md#proposed-phase-arithmetic-contract-and-audit)
maps 83 more to bounded candidates and a defined, unimplemented general
fallback. The raster audit maps another 37 lines, the deskew, clamp,
length and fitting audit maps 15, the sampling audit maps 15, and the
Famicom carrier-phase audit maps 4.
Unresolved priority no longer automatically makes a concrete viable
mapping unaddressed. The completion target remains **zero unaddressed
occurrences**, including those missed by lexical line counting.

The unresolved-entry metric counts rows in the operation-level priority map
whose priority column starts with `Unresolved`, including unresolved interface
rows. It is not a count of unresolved FP64 lines or of all Stage 4 blockers:
provisional entries can still contain deferred or not-certified methods.
Update the numerator, denominator and grouped breakdown when the map changes;
split or merge only to reflect genuine operation granularity.

| Source | Reference lines | Mapped | Unaddressed or not yet audited |
| --- | ---: | ---: | ---: |
| `contract.inc` | 110 | 110 | 0 |
| Other production `.inc` and `.slang` files | 140 | 140 | 0 |
| Generated shader source templates | 40 | 40 | 0 |
| Total | 290 | 290 | **0** |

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
| Raster, storage and clamp | Validate fallback domains and exceptional behavior beyond sampled bounded candidates. | [Raster](PSEUDO64_STAGE4_RASTER.md), [storage and clamp](PSEUDO64_STAGE4_STORAGE_CLAMP.md) |
| Sampling, deskew and fitting | Validate full-domain behavior and filter output beyond the mapped bounded candidates. | [Sampling and deskew](PSEUDO64_STAGE4_SAMPLING.md), [presentation](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md) |
| Field rate, phase and gates | Resolve contraction and exact gate semantics; validate general fallback and receiver overrides. | [Field and phase](PSEUDO64_STAGE4_FIELD_PHASE.md), [stage 1](PSEUDO64_STAGE1_REPORT.md) |
| Declarations, forwarding and callers | Audit all occurrences, implicit operations and generated signatures against real consumers; do not require a single representation for every method. | [Code-change map and crosswalk](PSEUDO64_STAGE4_MAPPING.md) |

Before a new investigation, identify the outstanding mapping decision or
acceptance criterion it addresses. Use focused real-GPU tests when numerical
evidence is needed; consolidate redundant tests and retire obsolete tests
only while preserving distinct evidence and regression coverage. Additional
priority optimization is not a mapping blocker when the plan's stopping rule
is met. Deferred or not-certified selected priority representatives **do
block Stage 4 completion**, even when their occurrences are mapped.

## Detailed reports

- [Sampling, uniform length and deskew](PSEUDO64_STAGE4_SAMPLING.md)
- [Clamp and generated storage](PSEUDO64_STAGE4_STORAGE_CLAMP.md)
- [Raster domains and VGA](PSEUDO64_STAGE4_RASTER.md)
- [Field rate and Famicom phase](PSEUDO64_STAGE4_FIELD_PHASE.md)
- [Width and noise consumers](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md)
- [Beam and frame consumers](PSEUDO64_STAGE4_FRAME_CONSUMERS.md)
- [Presentation](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md)
- [Compiler matrix](PSEUDO64_STAGE4_COMPILATION.md)
- [Code-change priority map and crosswalk](PSEUDO64_STAGE4_MAPPING.md)
- [Priority disposition re-audit](PSEUDO64_STAGE4_PRIORITY_AUDIT.md)
- [Width and profile API](PSEUDO64_STAGE4_API.md)
- [Phase API](PSEUDO64_STAGE4_PHASE_API.md)
- [Raster and consumer API](PSEUDO64_STAGE4_CONSUMER_API.md)
