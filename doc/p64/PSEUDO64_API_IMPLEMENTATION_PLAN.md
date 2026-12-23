# Pseudo64 API Implementation Plan

This plan finalizes the shader-facing API and implementation sequence for the
Pseudo64 migration. The API names, source paths, registration format and work
order below are the implementation handoff. Numerical and compatibility
acceptance remain open as described in
[PSEUDO64_ACCEPTANCE.md](PSEUDO64_ACCEPTANCE.md); finalizing this plan does not
certify a replacement or change Stage 4's conditional evaluation decision.

Migration scope includes all production FP64-related shader and
generated-profile work, whether it uses this API, a different precision
technique, or removes an operation as unnecessary. The registration catalog
tracks only direct P64 API usage; a solution that does not use the P64 API
does not register. Tests and tools are outside the registration requirement.

## Migration progress

Snapshot: 2026-12-22. Counts below are source-inventory counts, not a
completion percentage: API files, operations and caller sites overlap, and
Stage 4 evidence status is separate from implementation status.

### Completed slices

- **Registration lint:** 16 direct production P64 consumers are registered;
  strict lint reports no missing or stale entries. Registration remains a
  lint-time source-review requirement.
- **Raster line ranges:** all 16 production call sites across 10 files invoke
  `p64_raster_line_range`; the old `raster_line_range` overload has zero
  production call sites. An independent test-only FP64 reference is restored.
  Focused GPU regressions cover uniform and exception-based boundaries,
  shipped pixel/working raster geometry, clamp, RGB/YBR filters, timing-texture
  readers, FrameH and Famicom raster use.

### API implementation inventory

- **5 of 7 planned P64 include files exist:** `p64-real.inc`,
  `p64-width.inc`, `p64-profile.inc`, generated `p64-profile-data.inc`, and
  `p64-raster.inc`.
- **2 API files remain:** `p64-sampling.inc` and `p64-phase.inc`.
- Existing arithmetic, width, profile, storage and transport methods have GPU
  coverage, but implementing a method does not count as migrating all of its
  callers. The exact call-site status remains in the
  [Stage 4 mapping](PSEUDO64_STAGE4_MAPPING.md).

### Remaining consumer inventory

- **Inverse raster position:** 14 production call sites in 14 files still use
  the shared `raster_position` implementation. Its optimized and general
  search paths have not yet been migrated.
- **Width/profile forwarding:** migrate the remaining production producers,
  compatibility boundaries and consumers to typed values or a reviewed
  non-P64 alternative; keep timing-texture and preset layouts unchanged.
- **Storage and clamp:** migrate and validate H-sync storage and clamp-window
  arithmetic end to end, including sampled taps and fallback behavior.
- **Sampling:** implement and integrate display floor/fraction/nearest
  selection and bandlimit sampling; preserve binary32 clamps and source
  operation order.
- **Phase:** implement the phase module and migrate contract/Famicom phase and
  carrier operations, including invalid-input handling and discrete gates.
- **Production FP64 audit:** the remaining file-level operations and
  declarations are tracked by the Stage 4 mapping. Do not infer completion
  from module presence or from the number of registered consumers.

## Migration exit criteria

The migration may be marked **complete** only when every condition below is
met:

1. **Production coverage is closed.** Every production FP64 operation in
   `.slang`, `.inc`, and generated shader-profile source is migrated to P64,
   replaced by a documented non-P64 solution, or removed with caller evidence.
   There are no unreviewed production occurrences or FP64 compatibility
   adapters; FP64 is retained only in explicitly test-only references and
   host-side tooling.
2. **Callers and registration are closed.** The Stage 4 mapping identifies the
   disposition and callers for every operation. Every direct production P64
   consumer, including `.inc` files, has valid `reason` and `scope` metadata;
   the catalog has no missing, stale, or out-of-tree records. Include-only
   callers, tests and tools remain exempt.
3. **Behavior is evidenced per family.** TDD regressions exercise migrated
   producers and all in-scope callers. GPU comparisons use an independent
   FP64 oracle and independent expected values where applicable, and cover
   supported domains, fallback branches, transport, boundary decisions and
   discrete gates. A test reference must not call the P64 implementation it
   is meant to check.
4. **Build and compiler checks pass.** Run the documented unit and strict
   shader-lint/build commands, plus the stable/nightly RetroArch Vulkan
   compilation probes and Windows D3D12 probes for affected families. Record
   exact commands and results; an unavailable required backend is an open
   criterion, not a pass.
5. **The handoff is current.** Update this progress snapshot, the Stage 4
   mapping and relevant acceptance records with results, supported domains,
   remaining risks and evidence links.

### Current remaining metrics

Snapshot: 2026-12-22. These are measurable work indicators, not completion
percentages. The FP64 marker audit strips comments from production `.slang` and
`.inc` source using the helper in
[`scripts/lint_shaders.py`](../../scripts/lint_shaders.py) and counts `double`,
`dvec2`/`dvec3`/`dvec4`, and `packDouble2x32`/`unpackDouble2x32`. Generated
counts come from `generate_source_parts` in
[`scripts/generate_timing_profiles.py`](../../scripts/generate_timing_profiles.py)
using [`timing-profiles.json`](../../presetdata/timing-profiles.json). Counts
include declarations, compatibility interfaces and repeated generated cases;
they are not counts of unique operations.

1. **Production coverage**
   - Measured: **241** source markers on **171** code lines across **44**
     shader files; generated runtime includes add **1,437** markers on **564**
     lines across three files (`timing-profiles.inc`: 85,
     `timing-raster-position.inc`: 513, `timing-presentation.inc`: 839).
     Generated `p64-profile-data.inc` has zero markers.
   - Remaining: disposition all **1,678** markers and reduce production
     markers to zero. The disposition must distinguish live operations,
     declarations and adapters; the count must not be used as an operation
     completion percentage.
2. **Callers and registration**
   - Measured: **16/16** direct production P64 consumers have registration
     records; strict shader lint currently reports no registration or
     structural findings across **200** files. All **16** production
     `p64_raster_line_range` calls across **10** files are migrated.
   - Remaining: **14** production `raster_position` call sites across **14**
     files remain. The complete caller/disposition total for other occurrences
     is unquantified; it requires semantic caller mapping, not just lexical
     marker classification.
3. **Behavior evidence**
   - Measured: the [raster evidence](PSEUDO64_STAGE4_RASTER.md) records
     **282,976** profile and mode-zero position/range comparisons against an
     independent oracle; the pixel boundary subset covers **70,782** line
     records. Width fallback evidence covers **1,320** cases, plus **124**
     invalid-mode and **168** positive-rate experimental rejection controls.
     These are candidate/evidence results, not proof that all production
     callers have migrated.
   - Remaining: **5** tracked consumer workstream groups are still open:
     inverse raster position, width/profile forwarding, storage/clamp,
     sampling, and phase. Each must reconcile its final caller set with
     behavior evidence for supported domains and fallback/gate behavior.
4. **Build and compiler checks**
   - Measured: `python scripts/lint_shaders.py --strict-structure` passes
     (200 files). The [raster evidence](PSEUDO64_STAGE4_RASTER.md) records
     stable/nightly Vulkan and Windows D3D12 compilation for four focused
     candidate sections; prior migration validation also passed
     `python build.py --lint-shaders --strict-structure` and
     `python scripts/lint_py.py`.
   - Remaining: final affected-family compiler results for the **5** open
     workstream groups. The exact number of individual shader/backend runs is
     not yet fixed because those production caller sets are still changing;
     candidate probes do not count as final migration probes.
5. **Handoff**
   - Measured: this plan has a quantitative snapshot; the [Stage 4
     mapping](PSEUDO64_STAGE4_MAPPING.md) records the raster-range disposition,
     and the [acceptance record](PSEUDO64_ACCEPTANCE.md) distinguishes
     migration from full evaluation acceptance. This plan tracks the completed
     16-call raster-range slice and the 14 remaining raster-position callers.
   - Remaining: update the mapping and relevant acceptance evidence as each
     of the **5** open workstream groups closes, including supported domains,
     results, risks and links. Keep the final compiler and caller totals
     synchronized before declaring this criterion complete.

Migration completion and **full evaluation acceptance** are separate
decisions. A Stage 4 **Deferred** or **Not certified** label alone does not
block migration; if it prevents a behavior-preserving replacement in a
required domain, resolve that gap before declaring migration complete. Do not
claim full evaluation acceptance until all applicable acceptance thresholds
and cross-backend obligations are satisfied.

## Throughput bottlenecks and batching

Continue in vertical slices: typed producer, shared include interface,
production callers, focused GPU regression, registration and tracker update
together. The raster line-range slice is complete across all 16 production
call sites. The display YBR timing-send path covers typed width validation,
half-width, output-length and presentation-fit calculations; sampling and
filter positions remain a binary64 boundary.

Generated profile data and source IDE declarations are separate compilation
paths. A focused wrapper can therefore expose include collisions or unresolved
generated functions that the structural build lint cannot catch. For each
slice, compile and execute the real consumer harness before starting another
family. The next high-leverage boundary is inverse raster position and its 14
production callers, followed by shared storage/clamp consumers. Migrate each
interface family as a whole rather than adding per-shader adapters.

## API contract

`P64` names public types and `p64_` prefixes public functions. The API is a
software implementation of the required binary64 semantics using 32-bit
integer operations; production API code must not use shader `double`,
`dvec*`, or 64-bit integer arithmetic.

- Document globally scoped declarations for IDE hover help. Function comments
  describe each parameter and return value where applicable. Prefer shared
  classification or validation helpers over repeating the same invariant
  checks; low-level operations document their input preconditions.
- `P64Real` stores an IEEE-754 binary64 encoding as `uint lo` and `uint hi`,
  with the low word first. It represents finite values, signed zero,
  infinities, and NaNs; NaN payload preservation is not required.
- `P64Width` is a distinct semantic type with the same two-word encoding.
  Keep width-only operations type-separated from general intermediate
  arithmetic. Use the existing three-`float` width transport and preserve its
  rounding order and canonical-domain guarantees.
- Profile lookups that cannot be represented by one binary32 value return
  explicit integer components and a tag. Do not encode invalid or legacy
  states as fabricated valid numeric values.
- Preserve each source operation, branch, rounding point, conversion and
  discrete decision. Do not fuse, reassociate, normalize, clamp, or replace an
  established fallback unless the source contract or an accepted domain
  explicitly requires it. A bounded fast path is allowed only with its
  documented domain and a correct general path for the remaining supported
  inputs.
- Each shader includes only the P64 modules it needs. Modules declare their
  dependencies before their include guards, in keeping with the shader include
  convention. There is no all-purpose umbrella include.

## Source files and symbols

These are the production API source files. Public functions listed here are
the stable names for the migration; their exact source-order behavior is
specified in the linked Stage 4 API contracts.

| File | Public types and symbols |
| --- | --- |
| `shaders/include/p64-real.inc` | `P64Real`; `p64_real_from_f32`, `p64_real_from_u32`, `p64_real_from_bits`, `p64_real_to_f32`; `p64_real_add`, `p64_real_sub`, `p64_real_mul`, `p64_real_div`; `p64_real_floor`, `p64_real_ceil`, `p64_real_fract`; `p64_real_is_nan`, `p64_real_is_inf`, `p64_real_is_finite`, `p64_real_is_zero`, `p64_real_eq`, `p64_real_lt`, `p64_real_le`, `p64_real_gt`, `p64_real_ge` |
| `shaders/include/p64-width.inc` | `P64Width`; `p64_width_from_f32`, `p64_width_to_real`, `p64_width_from_real`, `p64_width_working`, `p64_width_output`, `p64_width_pack`, `p64_width_unpack`, `p64_width_positive`, `p64_width_positive_finite`, `p64_width_half`, `p64_width_half_min_one`, `p64_width_to_f32`, `p64_uniform_length`, `p64_profile_storage_length` |
| `shaders/include/p64-profile.inc` | `P64ProfileCarrierTicks`, `P64ProfilePixelRatio`; `P64_PROFILE_VALID`, `P64_PROFILE_INVALID`, `P64_RATIO_RELATIVE`, `P64_RATIO_FIXED`, `P64_RATIO_LEGACY`, `P64_RATIO_INVALID`; `p64_profile_carrier_ticks`, `p64_profile_pixel_ratio`, `p64_profile_pixel_clock_exact_hz`, `p64_profile_nominal_width`, `p64_profile_field_clock`, `p64_subframe_field_rate` |
| `shaders/include/p64-profile-data.inc` (generated by `scripts/generate_timing_profiles.py`) | `timing_profile_pixel_clock_exact_bits`, `timing_profile_nominal_width_bits`, `timing_profile_field_clock_bits`, `timing_profile_storage_factors_bits`, `timing_profile_subcarrier_ticks_parts`, `timing_profile_pixel_ratio_components` |
| `shaders/include/p64-raster.inc` | `p64_raster_line_range`, `p64_raster_position`, `p64_hsync_sample_offset`, `p64_clamp_sample_window`, `p64_component_output_length`, `p64_component_presentation_fits`, `p64_profile_presentation_fits` |
| `shaders/include/p64-sampling.inc` | `p64_filter_delta`, `p64_display_sample_position`, `p64_bandlimit_sample_position` |
| `shaders/include/p64-phase.inc` | `p64_carrier_per_clock`, `p64_famicom_phase_cycles`, `p64_initial_subcarrier_phase_frac`; private helpers `p64_decimal_ticks`, `p64_add_mod`, `p64_remainder`, `p64_gcd`, `p64_multiply_mod`, `p64_rational_clock_phase` |

`P64ProfileCarrierTicks` contains a validity tag and two-limb tick count.
`P64ProfilePixelRatio` contains a ratio tag and two-limb numerator and
denominator; the legacy tag represents the existing `(-1, 1)` sentinel
without pretending it is an unsigned valid ratio. `P64Real` and `P64Width`
operations are deliberately separate from consumer-level methods: consumer
methods own the source operation ordering
and fallback decisions, and may use a bounded implementation where the
documented input domain permits it. The width, profile, raster/consumer and
phase method contracts are detailed in
[PSEUDO64_STAGE4_API.md](PSEUDO64_STAGE4_API.md),
[PSEUDO64_STAGE4_CONSUMER_API.md](PSEUDO64_STAGE4_CONSUMER_API.md), and
[PSEUDO64_STAGE4_PHASE_API.md](PSEUDO64_STAGE4_PHASE_API.md).

## Consumer registration

Every production `.slang` or `.inc` source file that directly uses the P64 API
must be registered once in
`config/pseudo64-registrations.json`. Registration is a source-review record
and a **lint-time requirement only**: it is not loaded by shaders, the build
runtime, or RetroArch, and it does not enable or alter execution.

Use this version-1 shape, with normalized repository-relative paths and `/`
separators:

```json
{
  "version": 1,
  "files": {
    "shaders/include/raster-mapping.inc": {
      "reason": "FP32 collapses distinguishable profile-derived raster boundaries.",
      "scope": "Raster line range and position.",
      "error": "FP32 changes the selected line at the upper endpoint.",
      "reference": "doc/p64/PSEUDO64_STAGE4_RASTER.md"
    }
  }
}
```

`reason` and `scope` are required non-empty strings. `reason` must explain
why FP32 is insufficient for this consumer; `scope` must identify the
computation using P64. Each catalog entry is keyed by the production source
file that directly uses P64, including an `.inc` consumer. A file that only
includes another file which uses P64, but contains no P64 usage of its own,
does not need a record. Files implementing the P64 API are not consumers and
do not register their internal implementation. `error` is recommended and
should describe the observed or unacceptable numerical failure. `reference`
is optional and should point to supporting tests, an issue, or numerical
analysis when available.

Add `load_pseudo64_registrations` and `check_pseudo64_registrations` to
`scripts/lint_shaders.py`, and call the check from the normal shader-lint
entry point. Check direct P64 symbols in each production `.slang` and `.inc`
file; do not propagate registration requirements through include chains.
Exclude comments and API implementation definitions from consumer-use
detection; the six P64 implementation modules listed above and the generated
profile-data prototype are not consumers. Tests, tools, and generated build
output under `out/`, including their P64 references, are exempt. Generated
production shader source inputs under `shaders/` are subject to the same
direct-use rule.
Lint must fail explicitly for malformed JSON, missing/blank `reason` or
`scope`, a production file with direct P64 use but no record, a stale record,
or a path outside the production shader sources. Validate optional fields
when present. Do not silently accept unrecognized paths or skip an unreadable
manifest.

Add focused coverage in `tests/test_lint_shaders.py` for valid direct `.inc`
and `.slang` records, an include-only file that needs no record, missing
registration, missing required metadata, stale registration,
implementation-module exemption, test/tool/build-output exemptions and
malformed JSON. The check must run from
`python scripts/lint_shaders.py --strict-structure` and therefore also from
`python build.py --lint-shaders --strict-structure`; no execution-time
registration machinery is to be added.

## Ordered implementation plan

Use test-driven development at every stage: first add or adapt a focused test
that fails for the missing or incorrect behavior, then implement the smallest
change that makes it pass, and run the focused test before proceeding. Tests
need not exhaust every value or operation; they must pin the public contract
and catch regressions that would make the API dishonest. Retain the current
FP64 procedures as test references where useful. Stage 4 **Not certified** or
**Deferred** labels are not automatic migration blockers. If a gap prevents a
behavior-preserving production replacement, investigate and resolve it as
part of the relevant migration stage. Keep full-evaluation acceptance
separate: completing migration does not certify every candidate or close
every evaluation obligation.

1. **Test and establish lint registration.** First add the focused
   registration tests, then add `config/pseudo64-registrations.json` and the
   two lint functions above. Register each production file that directly uses
   P64; do not register include-only consumers, non-P64 solutions, tests or
   tools. Confirm missing and stale records fail lint before relying on the
   catalog.
2. **Test and implement the arithmetic and width foundation.** First add or
   adapt focused tests for exact binary32 promotion, core arithmetic and
   width/transport behavior. Then add
   `shaders/include/p64-real.inc` and `shaders/include/p64-width.inc`.
   Implement exact binary32 promotion, classification/comparisons, separately
   rounded limb arithmetic and conversions, then width producer, exceptional
   values, packing/unpacking and bounded width/length methods. Keep
   `p64_width_pack` and `p64_width_unpack` compatible with
   `shaders/include/frame-width-transport.inc` and `shaders/include/timing-send.inc`.
3. **Test and implement generated profile interfaces.** Add focused profile
   lookup tests before changing the implementation. Add
   `shaders/include/p64-profile.inc`; update the generated declarations and
   call sites in `shaders/include/timing-profiles.inc` and
   `scripts/generate_timing_profiles.py` together. Preserve
   `out/shaders/include/timing-profiles.inc` as build output only. Implement
   the tagged carrier-tick and pixel-ratio lookups and their legacy,
   mode-zero and invalid-mode decisions before converting their consumers.
4. **Test and migrate width/profile producers and forwarding.** Pin the
   affected consumer behavior first. Replace mapped FP64
   sequences in `shaders/include/contract.inc`,
   `shaders/include/frame-width-transport.inc`,
   `shaders/include/timing-send.inc`, and the generated timing-profile
   templates. Update all callers in
   [the Stage 4 mapping](PSEUDO64_STAGE4_MAPPING.md), including frame, noise,
   RF, Sys-YC, display and timing-send passes. Keep external preset and
   texture layouts unchanged.
5. **Test and migrate raster and storage consumers.** Add focused boundary,
   fallback and discrete-result cases first. Add
   `shaders/include/p64-raster.inc`; route
   `shaders/include/raster-mapping.inc`,
   `shaders/include/contract-storage.inc`,
   `shaders/include/clamp-render.inc`, and
   `shaders/include/display-component-timing.inc` through the named raster,
   length, clamp and presentation methods. Preserve generated-profile
   entry-point behavior and binary32 operations that occur between extended
   precision operations.
6. **Test and migrate sampling consumers.** Add representative index,
   fraction and nearest-selection cases first. Add
   `shaders/include/p64-sampling.inc`; migrate
   `shaders/include/display-rgb-filter.inc`,
   `shaders/include/display-ybr-filter.inc`, and
   `shaders/include/sys-bandlimit-filter.inc`. Keep downstream filter math,
   binary32 clamps and caller-specific preconditions outside the API unless
   they are part of the mapped FP64 sequence.
7. **Test and migrate phase consumers.** Add phase-output and discrete-gate
   regression cases first. Add
   `shaders/include/p64-phase.inc`; migrate the phase and carrier calculations
   in `shaders/include/contract.inc` and `shaders/famicom-special.slang`.
   Preserve receiver validation, field/mode fallbacks and discrete phase-bin
   decisions. Resolve contraction and subnormal assumptions against the
   reference compiler/GPU rather than assuming separate operations are
   equivalent.
8. **Close registration and migration.** Update the JSON catalog to exactly
   match production `.slang` and `.inc` files directly using P64. Run focused
   tests after each family. Remove or replace all production FP64 operations,
   including those handled without the P64 API; retain FP64 only in
   explicitly test-only reference code where needed. Update the Stage 4
   mapping and acceptance records with evidence and unresolved obligations.
   Do not mark full evaluation accepted while a required domain, fallback,
   transport, gate or compatibility check remains open.

The file-level call-site inventory and operation decisions remain in
[PSEUDO64_STAGE4_MAPPING.md](PSEUDO64_STAGE4_MAPPING.md); this plan defines
the implementation module boundaries and sequence, not a replacement
crosswalk.

## Verification and completion gates

- Lint registration and shader structure:
  `python -m unittest discover -s tests -p "test_lint_shaders.py" -v`
  and `python scripts/lint_shaders.py --strict-structure`.
- Production build/lint integration:
  `python build.py --lint-shaders --strict-structure`.
- Focused numerical regression after migrating a family:
  `python -m unittest discover -s tests -p "test_vulkan_pseudo64_*.py" -v`
  with `SCANLINE_VULKAN_TESTS=1`, plus API-specific regression cases in
  `tests/test_vulkan_pseudo64_api.py` or the existing focused family test.
  GPU tests must fail, not silently skip, when explicitly requested but
  unavailable. This is a focused correctness gate, not a requirement for
  exhaustive test matrices during migration.
- Keep test-only FP64 references separate from production implementation.
  Compare against both those references and independent expected values;
  follow the exact output, discrete-decision, supported-domain, compiler and
  transport thresholds in [PSEUDO64_ACCEPTANCE.md](PSEUDO64_ACCEPTANCE.md).
- Run the documented stable/nightly RetroArch Vulkan compilation probes and,
  on Windows, D3D12 compilation probes for affected shader families.
  Compilation alone is not numerical execution.

The registration lint proves that direct P64 use is declared and reviewable.
It does not regulate non-P64 solutions or prove numerical adequacy, correct
domains, consumer coverage or performance; those remain separate migration
acceptance obligations.
