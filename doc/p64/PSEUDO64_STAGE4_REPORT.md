# Pseudo-FP64 Stage 4: Other Consumers

The full evaluation is **not complete**. The
[evaluation plan](PSEUDO64_EVALUATION_PLAN.md) defines mapping, numerical
acceptance and the final feasibility decision separately. A proposed map
entry is not an accepted production replacement.

This report preserves historical findings and priority labels. Its former
bounded and general software-FP64 proposals are prohibited in production.
The [current handoff](FP32X_API_IMPLEMENTATION_PLAN.md) supersedes them,
and the [accepted integer Famicom candidate](PSEUDO64_STAGE4_FIELD_PHASE.md#accepted-integer-famicom-gate)
is test-only until integrated and certified.

## Final Stage 4 disposition

Stage 4 is **frozen as a conditional handoff** as of 2026-12-23. Remaining
mapping, priority and acceptance obligations are planned for post-migration
follow-up; they are not resolved or certified by this decision. Subsequent
documentation changes record actual implementation and certification, not a
new Stage 4 evaluation. If a real-preset-backed issue prevents a selected
production replacement, report it before deviating from the frozen map:

- Some operation-map entries have bounded or forwarding proposals without
  evidence for their complete required domains; labels alone do not close them.
- Selected bounded candidates remain **Viable candidate** entries with separate
  **Not certified** or **Deferred** obligations where their real-caller
  domain or acceptance evidence is incomplete. Uncovered supported inputs
  require a concrete blocker report and user decision, not an FP64-emulation
  fallback.
- The **Not certified** and **Deferred** counts overlap and do not capture all
  inherited or unmarked obligations.
- Stage 5 compatibility and numerical-assumption work and Stage 6 performance
  and final feasibility work are also deferred until after migration.

The [Pseudo64 API implementation plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md)
is in progress; continue the mapped migration and its validation. Mapped
proposals are implementation handoffs, not accepted production replacements;
the full-evaluation recommendation remains conditional.

## Finalized API and implementation plan

The current plan defines the no-emulation policy and ordered migration sequence. It
consolidates the provisional [width and profile](PSEUDO64_STAGE4_API.md),
[phase](PSEUDO64_STAGE4_PHASE_API.md), and
[raster and consumer](PSEUDO64_STAGE4_CONSUMER_API.md) contracts with the
[operation map](PSEUDO64_STAGE4_MAPPING.md). Supported-domain, fallback and
numerical acceptance obligations remain open as listed below. Preserve FP64
reference procedures or equivalent test fixtures during migration so the
deferred comparisons remain possible.

## Scope

Cover production shader and generated-profile FP64 occurrences, declarations,
packaged shaders and unused helpers. Invalid and malformed inputs, and
hypothetical inputs outside concrete preset or application domains, are out
of scope. Resolve entries for domains represented by real presets,
including their reachable parameter ranges and runtime states. For shaders
without an associated preset, define the applicable domain explicitly;
Famicom uses SFC timing modes 1-4. Valid zero and fallback paths remain in
scope when reachable with a real production preset. Debug parameters and
profile/mode selections outside their intended use are unreachable, even
when exposed as parameters. Numerical results use the
NVIDIA RTX 4060 Ti reference GPU; other GPUs are out of scope. RetroArch
compiler probes do not demonstrate D3D12 numerical equivalence.

## Historical progress and decisions

These are the conditional-handoff snapshot, not current implementation
metrics. Consult the [implementation plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md#migration-progress)
and current map for progress since that snapshot.

The 2026-12-23 migration snapshot recorded 24 native-FP64 source markers on
12 lines in four shader files and 839 generated markers on 283 presentation
lines. A subsequent extraction removed native FP64 declarations and
operations from the production and generated runtime paths, but deskew,
clamp and Famicom still use unaccepted FP64-emulation limbs. The current
[implementation handoff](FP32X_API_IMPLEMENTATION_PLAN.md) controls their
replacement and packaging cleanup.

Earlier isolated raster and filter probes and the PC Engine send preset
passed some Vulkan targets; D3D12 probes also reported timeouts or missing
HLSL tables. A later nightly D3D12 full-preset probe failed in
`phase_receiver_quarters` due to an uninitialized output. These historical
results are not the required final four-target compilation matrix. Detailed
arithmetic, input domains and earlier checkpoints remain in the linked
[raster](PSEUDO64_STAGE4_RASTER.md), [storage](PSEUDO64_STAGE4_STORAGE_CLAMP.md),
[sampling](PSEUDO64_STAGE4_SAMPLING.md) and
[field-phase](PSEUDO64_STAGE4_FIELD_PHASE.md) studies.

| Track | Current status | Post-migration follow-up |
| --- | --- | --- |
| Mapping coverage | The crosswalk references **290 of 290 explicit reference lines**; full-domain viability and the implicit-operation audit remain open. | Audit implicit operations, callers, unsupported domains and fallback viability. |
| Unresolved map entries | No rows explicitly use the unresolved label; the number genuinely resolved against all required domains has not been established. | Audit evidence-backed dispositions rather than counting labels. |
| Not-certified entries | **32 of 51** operation-map rows explicitly contain **Not certified** text. | Resolve each obligation over its defined preset/parameter domain; audit inherited and unmarked obligations. |
| Deferred entries | **17 of 51** rows explicitly contain **Deferred** text; all 17 also contain **Not certified** text. | Triage the remaining representatives and document their dispositions. |
| Priority resolution | The [bounded re-audit](PSEUDO64_STAGE4_PRIORITY_AUDIT.md) records exclusions and rejections alongside unresolved representatives. | Resolve or explicitly retain residual uncertainty without requiring a proven global minimum. |
| Candidate acceptance | The 88-test Pseudo64 suite passed, including GPU and host-side cases. Existing compilation evidence covers the candidate matrix; full numerical, transport and caller acceptance remains open. | Meet the plan's numerical, transport, candidate compatibility and performance criteria. |
| Stages 5 and 6 | Deferred until after migration, despite the compatibility and performance evidence already collected. | Complete their outstanding checks and publish the final feasibility decision. |
| Overall evaluation | **Conditional; full acceptance incomplete**. | Close or explicitly disposition each acceptance gap with supporting evidence. |

These are overlapping row-text counts, not counts of independent blockers.
The revised counts reflect split operations and explicit inherited or previously
unmarked obligations, not new failures or a change in test evidence.
The [rate-adjusted FP32 width proposal](PSEUDO64_STAGE4_MAPPING.md#proposed-rate-adjusted-width-contract)
adds viable fixed-rate and selectable-rate alternatives under changed
semantics; it does not change the existing-contract row counts or certify
their production integration.

## Live Vulkan evidence rerun

On 2026-12-22, the NVIDIA GeForce RTX 4060 Ti was confirmed through Vulkan
API 1.4.357. A focused rerun passed:

- **88/88** tests under `discover -p 'test_vulkan_pseudo64*.py'`, including
  host-side oracle and domain tests as well as Vulkan tests.
- The focused all-mode [pixel-clock lookup regression](PSEUDO64_STAGE4_PRIORITY_LOOKUPS.md#exact-pixel-clock-lookup-resolution)
  also passed after resolving its selected lower-priority representatives.
- The [canonical width decoder regression](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#canonical-width-decoder-resolution)
  passed with actual GPU-packed profile and IQ widths as well as independent
  boundary and seeded inputs.
- The [PC Engine send-fit candidate](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md#pc-engine-uniform-fp32-fitting)
  matched the production fit decision and sampled fragment output; its isolated
  probe compiled in the stable/nightly Vulkan and Windows D3D12 matrix.
- The [PC Engine output-length candidate](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md#pc-engine-uniform-fp32-output-length)
  matched production and an independent oracle on the GPU; its isolated
  probe compiled in the same four configurations.
- The [Famicom carrier lookup](PSEUDO64_STAGE4_FIELD_LOOKUPS.md#famicom-carrier-lookup)
  matched all four intended SFC modes; a single-FP32 control changed phase
  gates, and the isolated lookup compiled in all four configurations.
- The [subframe field-rate lookup](PSEUDO64_STAGE4_FIELD_LOOKUPS.md#precomputed-subframe-field-rate)
  matched all catalog field-clock/subframe combinations and the sampled
  FrameV/phosphor callers; its isolated probe compiled in all four configurations.
- The [mode-zero uniform-length candidate](PSEUDO64_STAGE4_LENGTH_DESKEW.md#mode-zero-fixed-point-uniform-length)
  has an all-domain rounding bound, focused GPU comparisons and a passing
  four-configuration isolated compiler matrix; it is now historical and
  outside the implementation scope.

The run validates the sampled live-GPU procedures and transport
resources used by these suites. It does not certify complete caller domains
or eliminate selected **Deferred** lower-priority representatives.

### Conservative line metric

The [width and length audit](PSEUDO64_STAGE4_API.md#width-and-length-occurrence-audit)
cross-referenced 83 lines and the [profile-integer audit](PSEUDO64_STAGE4_API.md#proposed-profile-integer-contract-and-audit)
another 15, in addition to the previous 38. The [phase audit](PSEUDO64_STAGE4_PHASE_API.md#remaining-extended-domain-phase-contract)
cross-references 83 more to bounded candidates and a defined, unimplemented general
fallback. The raster audit maps another 37 lines, the deskew, clamp,
length and fitting audit maps 15, the sampling audit maps 15, and the
Famicom carrier-phase audit maps 4.
Unresolved priority does not automatically make a concrete viable mapping
unaddressed. The full mapping target remains **zero unaddressed occurrences**,
including those missed by lexical line counting; that audit is post-migration.

The unresolved-entry metric counts rows in the operation-level priority map
whose priority column starts with `Unresolved`, including unresolved interface
rows. It is not a count of unresolved FP64 lines or of all Stage 4 blockers:
viable-candidate entries can still contain **Deferred** or **Not certified** methods.
Update the numerator, denominator and grouped breakdown when the map changes;
split or merge only to reflect genuine operation granularity.

| Source | Reference lines | Cross-referenced | Not cross-referenced |
| --- | ---: | ---: | ---: |
| `contract.inc` | 110 | 110 | 0 |
| Other production `.inc` and `.slang` files | 140 | 140 | 0 |
| Generated shader source templates | 40 | 40 | 0 |
| Total | 290 | 290 | **0** |

Count a physical source line once if it contains an explicit `double`,
`dvec*`, `dmat*`, double pack/unpack operation or `lf`-suffixed literal,
excluding comments. Generator counts include template expressions followed by
`lf` and count template lines, not duplicated generated instances. The counts
denote cross-references, not proof that every operation and interface meets the
[full mapping rule](PSEUDO64_EVALUATION_PLAN.md#stage-45-code-change-priority-mapping)
for all applicable domains. An unsupported domain or merely hypothetical
fallback does not establish a complete mapping.
Audit implicit FP64 expressions, declarations and generated code separately:
the lexical count alone cannot establish closure.

The previous 38-line breakdown was the unused fractional-clock helper (9),
canonical finite-width check (2), SD half-width (2), IQ half-width (1),
clamp width positivity (1), pixel-width descriptor consumers (5),
nominal-clock line-range callers (7), timing-send beam width handling (2),
and generated field-clock lookups, declarations and field-rate forwarding
(9). This is historical accounting, not an independent acceptance claim.

## Post-migration mapping and acceptance work

| Operation family | Decision or blocker | Evidence and proposed changes |
| --- | --- | --- |
| Width production and transport | Establish the required semantics and information at each interface; audit valid fallback coverage and remaining **Deferred**/**Not certified** representatives. | [Width consumers](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md), [stage 2](PSEUDO64_STAGE2_REPORT.md), [stage 3](PSEUDO64_STAGE3_REPORT.md) |
| Raster, storage and clamp | Validate fallback domains and exceptional behavior beyond sampled bounded candidates. | [Raster](PSEUDO64_STAGE4_RASTER.md), [storage and clamp](PSEUDO64_STAGE4_STORAGE_CLAMP.md) |
| Sampling, deskew and fitting | Validate full-domain behavior and filter output beyond the mapped bounded candidates. | [Sampling and deskew](PSEUDO64_STAGE4_SAMPLING.md), [presentation](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md) |
| Field rate, phase and gates | Validate current initial-phase receiver behavior and integrate the accepted rational Famicom gate; no software-FP64 fallback. | [Field and phase](PSEUDO64_STAGE4_FIELD_PHASE.md), [stage 1](PSEUDO64_STAGE1_REPORT.md) |
| Declarations, forwarding and callers | Audit all occurrences, implicit operations and generated signatures against real consumers; do not require a single representation for every method. | [Code-change map and crosswalk](PSEUDO64_STAGE4_MAPPING.md) |

When this work resumes, identify the mapping decision or acceptance criterion
addressed. Use focused real-GPU tests when numerical evidence is needed;
preserve distinct evidence and regression coverage when retiring experiments.
**Deferred** and **Not certified** remain open statuses, not claims that a
method has passed. They no longer block the Stage 4 handoff.

## Detailed reports

- [Sampling, uniform length and deskew](PSEUDO64_STAGE4_SAMPLING.md)
- [Uniform length and deskew](PSEUDO64_STAGE4_LENGTH_DESKEW.md)
- [Clamp and generated storage](PSEUDO64_STAGE4_STORAGE_CLAMP.md)
- [Raster domains and VGA](PSEUDO64_STAGE4_RASTER.md)
- [Field rate and Famicom phase](PSEUDO64_STAGE4_FIELD_PHASE.md)
- [Field and carrier lookups](PSEUDO64_STAGE4_FIELD_LOOKUPS.md)
- [Width and noise consumers](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md)
- [Beam and frame consumers](PSEUDO64_STAGE4_FRAME_CONSUMERS.md)
- [Presentation](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md)
- [Compiler matrix](PSEUDO64_STAGE4_COMPILATION.md)
- [Code-change priority map and crosswalk](PSEUDO64_STAGE4_MAPPING.md)
- [Priority disposition re-audit](PSEUDO64_STAGE4_PRIORITY_AUDIT.md)
- [Lookup priorities](PSEUDO64_STAGE4_PRIORITY_LOOKUPS.md)
- [Width priorities](PSEUDO64_STAGE4_PRIORITY_WIDTH.md)
- [Width and profile API](PSEUDO64_STAGE4_API.md)
- [Phase API](PSEUDO64_STAGE4_PHASE_API.md)
- [Raster and consumer API](PSEUDO64_STAGE4_CONSUMER_API.md)
