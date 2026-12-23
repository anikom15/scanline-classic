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

Snapshot: 2026-12-22 (implementation continuation). Counts below are source-inventory counts, not a
completion percentage: API files, operations and caller sites overlap, and
Stage 4 evidence status is separate from implementation status.

### Completed slices

- **Registration lint:** 38 direct production P64 consumers are registered;
  strict lint reports no missing or stale entries. Registration remains a
  lint-time source-review requirement.
- **Raster line ranges:** all 16 production call sites across 10 files invoke
  `p64_raster_line_range`; the old `raster_line_range` overload has zero
  production call sites. An independent test-only FP64 reference is restored.
  Focused GPU regressions cover uniform and exception-based boundaries,
  shipped pixel/working raster geometry, clamp, RGB/YBR filters, timing-texture
  readers, FrameH and Famicom raster use.
- **Inverse raster position:** all 14 production call sites across 13 shader
  files now invoke `p64_raster_position`; the legacy FP64 implementation is
  retained only in test references. Focused GPU comparisons cover migrated
  position behavior.
- **Bounded phase/profile path:** contract phase and Famicom carrier setup use
  the typed APIs. Generated field-clock data is integer-valued, and duplicate
  FP64 clock/ratio helpers plus generated profile raster-position code have
  been removed. The phase path is bounded to the current catalog and is not a
  general-domain replacement or an acceptance claim.
- **Mapped priority corrections:** canonical half-width uses the selected
  exponent adjustment in display and IQ-noise callers; valid SD RGB/component
  paths use the selected constant `Delta`; generated-profile field rates use
  the priority-3 binary32 lookup for integral catalog clocks and 1-16
  subframes. The timing-send YBR caller uses priority-0 FP32 length and fit
  scaling without mode-specific branches. Focused Vulkan tests cover the PC
  Engine send presets and profile-derived controls; broader caller and
  backend acceptance remains open.

### API implementation inventory

- **7 of 7 planned P64 include files exist:** `p64-real.inc`,
  `p64-width.inc`, `p64-profile.inc`, generated `p64-profile-data.inc`,
  `p64-raster.inc`, `p64-sampling.inc`, and `p64-phase.inc` (with its private
  `p64-phase-fast.inc` implementation).
- Existing arithmetic, width, profile, storage and transport methods have GPU
  coverage, but implementing a method does not count as migrating all of its
  callers. The exact call-site status remains in the
  [Stage 4 mapping](PSEUDO64_STAGE4_MAPPING.md).

### Remaining consumer inventory

- **Width/profile forwarding:** migrate the remaining production producers,
  compatibility boundaries and consumers to typed values or a reviewed
  non-P64 alternative; coordinate the versioned timing-texture change below
  with every producer, reader and generated preset.
- **Storage and clamp:** migrate and validate H-sync storage and clamp-window
  arithmetic end to end, including sampled taps and fallback behavior.
- **Priority candidates not yet integrated:** mode-zero uniform length still
  uses generic P64 multiplication/ceiling; the selected priority-5 candidate
  needs originating rate and half-width inputs not carried by the current
  `contract_data_length` interface. H-sync deskew/clamp-window candidates
  also remain test-only. No real-preset-backed no-go is recorded for these
  departures; they remain implementation work.
- **Rate-adjusted FP32 width proposal:** fixed generated widths and adjustable
  rates are [viable alternatives](PSEUDO64_STAGE4_MAPPING.md#proposed-rate-adjusted-width-contract)
  under a changed rate contract. The implementation sequence below specifies
  the coordinated producer, timing transport, consumer and filter changes.
  Existing production still implements the original exact-rate width.
- **Sampling:** the shared P64 delta, floor/fraction/nearest API is implemented
  and routed through RGB, component and bandlimit consumers. Complete focused
  GPU behavior, caller-domain and backend evidence; preserve binary32 clamps
  and source operation order.
- **Phase:** extend beyond the current catalog-bounded contract/Famicom path
  where required, and complete general-domain and cross-backend validation.
  Preserve invalid-input handling and discrete gates.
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
   - Measured: **90** source markers on **74** code lines across **40**
     shader files; generated runtime includes add **839** markers on **283**
     lines, all in `timing-presentation.inc`. Generated
     `timing-profiles.inc`, `timing-raster-position.inc`, and
     `p64-profile-data.inc` have zero markers.
   - Remaining: disposition all **929** markers and reduce production
     markers to zero. The disposition must distinguish live operations,
     declarations and adapters; the count must not be used as an operation
     completion percentage.
2. **Callers and registration**
   - Measured: **38/38** direct production P64 consumers have registration
     records; strict shader lint reported no registration or structural
     findings across **204** files. All **16** production
     `p64_raster_line_range` calls across **10** files and all **14**
     production `p64_raster_position` call sites across **13** files are
     migrated.
   - Remaining: the complete caller/disposition total for other FP64
     operations is unquantified; it requires semantic caller mapping, not just
     lexical marker classification.
3. **Behavior evidence**
   - Measured: the [raster evidence](PSEUDO64_STAGE4_RASTER.md) records
     **282,976** profile and mode-zero position/range comparisons against an
     independent oracle; the pixel boundary subset covers **70,782** line
     records. Width fallback evidence covers **1,320** cases, plus **124**
     invalid-mode and **168** positive-rate experimental rejection controls.
     These are candidate/evidence results, not proof that all production
     callers have migrated.
   - Remaining: **4** tracked consumer workstream groups are still open:
     width/profile forwarding, storage/clamp, sampling, and phase. Each must
     reconcile its final caller set with
     behavior evidence for supported domains and fallback/gate behavior.
4. **Build and compiler checks**
   - Measured: `python build.py --lint-shaders --strict-structure` passes
     (204 shader files); `python scripts/lint_py.py` passes (49 Python files).
     For the priority reconciliation, the generator suite and focused Vulkan
     tests pass for subframe rates, generated lookup coverage, display/noise
     half-width, SD Delta, and the shipped presentation full-filter path.
     Focused Vulkan phase tests pass (18), sampling/oracle tests pass (1),
     real display texture sampling passes (1), and the full-filter presentation
     tests pass (2). The priority-specific field-rate, half-width, noise-IQ,
     SD-Delta, PC Engine send-presentation and texture-state Vulkan tests pass.
     The [raster evidence](PSEUDO64_STAGE4_RASTER.md) records
     stable/nightly Vulkan and Windows D3D12 compilation for four focused
     candidate sections.
   - Remaining: final affected-family compiler results for the **4** open
     workstream groups. The focused changed-shader matrix currently passes
     stable Vulkan (3/3), fails stable D3D12 (0/3) because of unsupported
     double pack/unpack, and fails Nightly Vulkan and D3D12 (0/6) because RSLC
     rejects `unpackDouble2x32` in the vertex stage. These are open barriers,
     not passing migration probes. The subsequently changed standalone
     `display-yc-demod.slang` harness passed stable Vulkan and failed the
     same stable D3D12 and nightly Vulkan/D3D12 checks for those respective
     reasons.
5. **Handoff**
   - Measured: this plan tracks the completed 16-call raster-range slice and
     14-call inverse-raster-position slice. The [Stage 4
     mapping](PSEUDO64_STAGE4_MAPPING.md) and [acceptance
     record](PSEUDO64_ACCEPTANCE.md) distinguish implementation from full
     evaluation acceptance.
   - Remaining: update the mapping and relevant acceptance evidence as each
     of the **4** open workstream groups closes, including supported domains,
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
family. The next high-leverage boundary is shared storage/clamp consumers,
followed by sampling. Migrate each interface family as a whole rather than
adding per-shader adapters.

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
  arithmetic. Until the rate-adjusted contract is implemented, preserve the
  existing three-`float` transport and its rounding and canonical-domain
  guarantees. Once a producer establishes an FP32 width, forward that scalar
  and promote it exactly with `p64_width_from_f32` only where downstream
  extended-precision arithmetic requires `P64Width`.
- Profile lookups that cannot be represented by one binary32 value return
  explicit integer components and a tag. Do not encode invalid or legacy
  states as fabricated valid numeric values.
- Preserve each source operation, branch, rounding point, conversion and
  discrete decision except where the explicit rate-adjusted contract below
  changes it. Do not fuse, reassociate, normalize, clamp, or replace another
  established fallback unless the source contract or an accepted domain
  explicitly requires it. A bounded fast path is allowed only with its
  documented domain and a correct general path for the remaining supported
  inputs.
- Each shader includes only the P64 modules it needs. Modules declare their
  dependencies before their include guards, in keeping with the shader include
  convention. There is no all-purpose umbrella include.

## Source files and symbols

These are the production API source files. Public functions listed here are
the current migration interfaces; their exact source-order behavior is
specified in the linked Stage 4 API contracts. Width producers and transports
marked for replacement below are transitional, not mandatory final APIs.

| File | Public types and symbols |
| --- | --- |
| `shaders/include/p64-real.inc` | `P64Real`; `p64_real_from_f32`, `p64_real_from_u32`, `p64_real_from_bits`, `p64_real_to_f32`; `p64_real_add`, `p64_real_sub`, `p64_real_mul`, `p64_real_div`; `p64_real_floor`, `p64_real_ceil`, `p64_real_fract`; `p64_real_is_nan`, `p64_real_is_inf`, `p64_real_is_finite`, `p64_real_is_zero`, `p64_real_eq`, `p64_real_lt`, `p64_real_le`, `p64_real_gt`, `p64_real_ge` |
| `shaders/include/p64-width.inc` | `P64Width`; `p64_width_from_f32`, `p64_width_to_real`, `p64_width_from_real`, `p64_width_working`, `p64_width_output`, `p64_width_pack`, `p64_width_unpack`, `p64_width_positive`, `p64_width_positive_finite`, `p64_width_half`, `p64_width_half_min_one`, `p64_width_to_f32`, `p64_uniform_length`, `p64_profile_storage_length` |
| `shaders/include/p64-profile.inc` | `P64ProfileCarrierTicks`, `P64ProfilePixelRatio`; `P64_PROFILE_VALID`, `P64_PROFILE_INVALID`, `P64_RATIO_RELATIVE`, `P64_RATIO_FIXED`, `P64_RATIO_LEGACY`, `P64_RATIO_INVALID`; `p64_profile_carrier_ticks`, `p64_profile_pixel_ratio`, `p64_profile_pixel_clock_exact_hz`, `p64_profile_nominal_width`, `p64_profile_field_clock`, `p64_subframe_field_rate` |
| `shaders/include/p64-profile-data.inc` (generated by `scripts/generate_timing_profiles.py`) | `timing_profile_pixel_clock_exact_bits`, `timing_profile_nominal_width_bits`, `timing_profile_field_clock_bits`, `timing_profile_storage_factors_bits`, `timing_profile_subframe_field_rate_bits`, `timing_profile_subcarrier_ticks_parts`, `timing_profile_pixel_ratio_components` |
| `shaders/include/p64-raster.inc` | `p64_raster_line_range`, `p64_raster_position` |
| `shaders/include/p64-sampling.inc` | `p64_filter_delta`, `p64_display_sample_position`, `p64_bandlimit_sample_position` |
| `shaders/include/p64-phase.inc` | `p64_initial_subcarrier_phase_frac`; bounded implementation helper `p64_phase_try_fast` in `p64-phase-fast.inc` |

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

The raster API does not yet include the planned H-sync deskew, clamp-window,
YBR output-length, or presentation-fit methods. These remain migration work;
the generated presentation-fit implementation still contains FP64 operations.

## Rate-adjusted width implementation

This is the intended next implementation, not a claim that the current
exact-rate production path has already changed or that the candidate is
certified. The [mapping](PSEUDO64_STAGE4_MAPPING.md#proposed-rate-adjusted-width-contract)
and [evidence](PSEUDO64_STAGE4_PRIORITY_AUDIT.md#rate-adjusted-fp32-width-alternative)
distinguish the fixed priority-3 and selectable priority-0 candidates from
the current exact-rate contract. Implement working and output geometry
together; do not make a PC Engine-only exception.

### Width and rate contract

Let `N` be the profile nominal width and `C` the exact represented value of
the current binary64-rounded profile pixel clock, not its binary32
approximation. Keep this source for host generation and exact profile
carrier/clock relationships; it need not imply an exact-clock lookup in
every production shader. Within the adjusted contract's proven domain, the
authoritative stored width `W` is binary32. When a positive requested rate
is not subject to the minimum-width clamp, its exact implied effective rate
is the rational `W * C / N`; this is generally **not representable as a
single binary32 value**. Rate-dependent calculations currently consume
binary32 Hz, so supply a documented rounded/approximated binary32
representation, not an assertion that it is the exact rational. Validate
its error and downstream phase, filter and gate behavior. If a real consumer
needs the exact rational or a tighter representation, extend the contract
and send payload explicitly and evaluate that arithmetic separately; do not
silently treat the scalar as exact or claim the additional work is priority 0.

1. For the fixed SD working/output requests, extend
   `scripts/generate_timing_profiles.py` to generate per-mode binary32
   widths and effective-rate values, including legacy mode zero. Round the
   original exact-rate width once to binary32; generate the output width
   consistently with the fixed 32/16 MHz relationship and minimum-one
   rule. Provide matching declarations in `timing-profiles.inc` and any
   generated-data IDE declaration include used by the implementation. Keep
   exact source clock and nominal-width values available to the generator
   and tests so they can represent and verify the exact implied rate as
   `(W, C, N)`; generate the scalar effective rate from that rational with
   a stated rounding rule. Verify both independently generated fixed rates
   against the half-width/half-rate relationship rather than assuming it for
   future profiles.
2. Generate `timing_profile_pixel_clock_mhz(mode)` as a binary32 MHz value,
   with matching IDE declarations and invalid-mode behavior. Derive the
   existing shader-facing pixel-clock Hz getter from that value with an
   explicit binary32 `1e6` conversion, and update its contract callers and
   tests for the changed rounding. The proposed selectable-rate path
   computes `q = (N_f32 * requested_mhz) / C_mhz_f32`
   with separately rounded binary32 operations and sets `W = max(1, q)`.
   Above the clamp, approximate effective MHz as `(W / N_f32) * C_mhz_f32`
   with separate rounding, then convert to binary32 Hz for existing rate
   consumers. When the rounded `q < 1`, keep the requested binary32 Hz
   instead of inferring a rate from the clamped width. Pin `q == 1` and
   adjacent-input behavior. The [MHz candidate](PSEUDO64_STAGE4_PRIORITY_AUDIT.md#approximate-binary32-mhz-clock-alternative)
   has host-only evidence; it changes rounding from the earlier GPU-tested
   Hz expression and requires its own GPU and consumer validation.
3. Keep the existing output selection: positive output MHz wins, otherwise
   use working MHz. Validate the profile clock before the rate fallback;
   nonpositive or NaN selected MHz uses nominal width and the profile pixel
   rate. Preserve mode-zero selection, invalid-mode NaNs, positive-infinity
   and other exceptional-input behavior and existing consumer diagnostics;
   test the exact branches instead of silently turning failures into valid
   geometry. Fix the operation ordering with the repository's supported
   anti-contraction mechanism and verify it on the target compilers. Bound
   the runtime FP32 candidate against intermediate overflow, underflow and
   device subnormal handling; retain the existing exact-width/P64 fallback
   and transport for any supported input outside that bound until an
   alternative is proved. Do not silently narrow a finite width to infinity
   or invent an unsupported rate limit. Remove the shader's generated
   exact-clock lookup only after both width production and the
   out-of-table `p64_subframe_field_rate` fallback no longer require it.
4. Change `contract_working_frame_width` and
   `contract_output_frame_width` to provide these scalar widths and change
   `contract_working_sample_rate` and `contract_output_sample_rate` to
   provide the corresponding effective Hz. Use one shared non-contract
   selection/geometry implementation or equivalent generated lookup so the
   width and rate cannot choose different branches. Respect the existing
   rule that public `contract_*` getters do not call each other. Remove
   binary64 compatibility adapters and direct production FP64 boundaries
   after callers migrate; retain a typed P64 interface and transport wherever
   an out-of-domain exact-width fallback remains necessary.

Fixed-rate LUT coverage and the tested selectable VGA range are evidence,
not universal bounds: current samples show at most 0.0354 ppm fixed-rate
adjustment and 0.1448 ppm selectable-rate adjustment, with at most
0.1312 ppm error in the GPU-tested Hz-based rate approximation. The
separately evaluated MHz expression has different rounding and is not
covered by those GPU results. Define
and verify supported-domain limits for both width and effective-rate
representation before acceptance. Changing the authoritative width can
change integer boundaries: the measured canonical NTSC line 261 shifts by
one sample. Compare resulting boundaries with an independent oracle for the
**new** contract, and assess visible consequences rather than demanding
bit-identical old-contract output or assuming the change is invisible.

### Legacy producers and consumers

Legacy paths have no `Timing` sampler: obtain both widths and both effective
rates from the contract getters backed by profile lookups, not separate
rate-to-width calculations in each shader. Batch the shared state and callers:

- `display-rgb-filter.inc`, `display-ycc-frame.inc`, RGB/YPbPr and legacy
  YBR/CV/YC display passes, `beam-vga.slang`, and the VGA filter use the
  working and output contract values for storage, filter design, Delta,
  deskew and display placement. VGA's working rate is nominal and its output
  rate is selectable; preserve `VGA_OUTPUT_FS` fallback and parameter values
  between UI steps.
- Update `sys-yc-frame.inc`, legacy system/bandlimit and RF paths, noise
  frame/state and other width/rate users in the mapping in the same sweep.
  IQ half-width and half-rate must remain consistent; preserve its distinct
  unclamped half-width rule. Pixel-domain geometry and pixel-clock/subcarrier
  values remain profile-based and must not be replaced by working DSP rates.
- Route filter coefficient/tap selection, carrier/phase calculations,
  sample positions, allocation/texture-fit decisions and any use of
  `DSP_SD_WORKING_FS`, `DSP_SD_OUTPUT_FS` or their ratios through the
  appropriate effective rate where it represents actual sampling. Preserve
  nominal constants only where they describe filter design tables or a
  separate physical quantity, and prove that interpretation in tests.
  Review all users, including shared setup sends, rather than only direct
  width callers.
- Preserve the generated exact carrier/clock ratio, phase setup and existing
  host-generated fixed-width and field-rate tables unless their contracts
  are explicitly changed. A binary32 MHz lookup is an approximation to the
  profile clock, not permission to mix a newly authoritative rounded clock
  with an unchanged independent carrier. If redefining the underlying
  physical clock is desired, regenerate all dependent values consistently
  and assess long-running phase, frequency/gate and preset behavior.

### Timing-send producers and consumers

The shipped send system is `pce-cv-send.json`, with an 11-by-1 RGBA32F
`Timing` texture; `crt-cv-sd-send.json` consumes it. The VGA pipeline
`crt-rgb-vga.json` currently has no such send and must remain on the legacy
contract/profile path. If VGA is later converted to sends, explicitly add a
producer, alias/bindings and output size to that pipeline and make
`VGA_OUTPUT_FS` available to the producer; the existing send shader does not
receive it.

For the current SD send, change producer and all readers as one unit:

- Keep the 11-by-1 extent and other record meanings, but bump the header
  version from 1014 to 1015 because record 8 changes meaning. Write record 8
  as `(working_width_f32, output_width_f32, output_effective_hz_f32, 0)`.
  Record 9 remains `(working_storage_length, packed_storage_width,
  working_effective_hz_f32, horizontal_frequency)`. Record 7's rate is the
  **pixel** rate, not the working rate, and must remain so.
- Have `send-timing.slang` use the same contract/profile producers as legacy
  for both selected widths and rates. Add float-only timing-send accessors
  for working and output width and effective rate; send-path consumers fetch
  these authoritative values rather than recalculating the output width or
  assuming a nominal DSP rate. The scalar rate fields are the bounded FP32
  representations described above, not an exact rational payload. Version
  1015 supports the proved scalar-width domain only; a future send path
  requiring an exact-width fallback needs an explicitly versioned payload
  and matching readers rather than narrowing that fallback.
- Update `timing_send_valid` and every reader, including `beam.slang`,
  `display-ybr-filter.slang`, `display-cv.slang`, `display-yc-demod.slang`,
  `noise-txrx-dsp.slang`, `sys-bandlimit-cv.slang`, clamp readers, FrameH
  and setup sends as applicable. Replace equality to nominal 32 MHz with
  validation of positive finite fetched geometry and the applicable
  supported relationship; do not accept malformed widths/rates or lose the
  existing magenta error path. Use fetched output geometry for the display
  and beam, and effective working rate for setup/filter calculations.
- In particular, `display-ybr-filter.slang` currently designs its Kaiser
  filters in the vertex stage using the nominal constant, but declares
  `Timing` only in the fragment stage. Bind/read `Timing` in the vertex
  stage and design from the fetched working rate, with invalid input carried
  to the existing fragment error path; alternatively move that setup into
  the display setup send with a coordinated payload/version change. Verify
  the chosen binding on both graphics backends. Its fragment-stage deskew
  must use the fetched output rate, not `DSP_SD_OUTPUT_FS`.
- Regenerate the preset and all shaders together. New readers reject a 1014
  producer and old readers reject 1015; test both mixed-version directions,
  dimensions, invalid fields and valid records. Update the timing-send
  prototype/format documentation and fixtures with the migration.

### Width transport and remaining precision

Once every in-scope producer and supported fallback guarantees scalar FP32
widths, the three-part
`frame_width_pack`/`frame_width_unpack` representation carries no additional
width information. Replace the paired flat vertex/fragment varyings in RGB,
VGA, YPbPr, legacy YBR/CV/YC, system bandlimit/YC and noise passes together;
replace packed width state in clamp and noise, and the timing-send encoding
above. Pass a float through shared frame/filter interfaces and promote it
exactly to `P64Width` at operations that still need P64. Eliminate
`NoiseFrame`'s redundant double/typed copies and the double adapters in
`frame-width-transport.inc` after the last caller is migrated. Remove
`p64_width_pack`/`p64_width_unpack` and their tests only if a complete
production and supported-interface audit finds no remaining exact-width
domain; otherwise isolate and document that domain. Do not remove the
general `P64Width` type merely because width transport is scalar.

Re-evaluate, but do not automatically certify, these separate opportunities:

- Width positivity/finiteness can use scalar checks with each caller's
  existing distinction between positive infinity and finite width.
- Fixed SD half-width and `Delta = 0.5` may become scalar operations when
  the generated relationship, clamp and validity conditions hold. VGA and
  arbitrary-rate ratios still need their own evidence.
- The selected mode-zero integer length, pixel-raster cancellation,
  profile storage/ceil, H-sync deskew, clamp windows, sample floor/fraction
  and phase/gate candidates may simplify with exact FP32 width inputs, but
  each changes a different decision. Retest against the new rational
  contract and retain the mapped P64 or other supported fallback until a
  lower-priority resolution is demonstrated for its actual callers.

In particular, exact scalar width does not imply that products, quotients,
ceilings, field-sized coordinates or phase calculations are exact in FP32.
Update mapping priorities and acceptance evidence only after focused tests
prove the new operation and its entire required domain.

## Compact MHz carrier ticks

The [carrier audit](PSEUDO64_STAGE4_PRIORITY_AUDIT.md#compact-mhz-carrier-ticks)
identifies an exact single-`uint` representation for current generated
profiles: 4,000,000 ticks per MHz. It does not change the existing
`10^-11 MHz` receiver-override resolution or justify approximate phase.
Implement it as a coordinated profile/phase slice:

1. In `generate_timing_profiles.py`, derive each profile carrier from the
   exact source and emit `T = carrier_MHz * 4,000,000` as a tagged unsigned
   integer, including legacy mode zero and disabled-carrier zero. Check
   integrality and range before emitting; for any otherwise-supported future
   value outside this representation, retain a precise fallback rather than
   rounding it. Update the generated include and IDE prototype together.
2. Update `P64ProfileCarrierTicks`, `p64_profile_carrier_ticks` and
   `P64PhaseProfile` to carry the compact generated value and its validity.
   At the existing `p64_phase_carrier_ratio` boundary, reconstruct the
   original fine ticks as the checked two-limb product `T * 25,000`.
   Preserve the original ratio computation, bounds, zero/sentinel behavior
   and invalid decisions; optimize further only with independent evidence.
3. Keep `p64_phase_receiver_ticks` and receiver values in their existing
   finer unit. Compare receiver and reconstructed profile ticks in the
   same units, retaining both fixed-clock and carrier-relative branches,
   equality fast paths, mismatched overrides and the disabled-carrier case.
   Do not assume a single binary32 MHz carrier preserves long-running phase.
4. Adapt lookup and phase fixtures to verify all catalog modes, mode zero,
   invalid modes, disabled carriers, exact reconstructed ticks and receiver
   values one fine tick apart. Compare default and overridden phase against
   independent exact-rational and existing FP64 references, including large
   frame counts, one-degree circular error and unchanged discrete gates.
   Run focused Vulkan execution and affected stable/nightly Vulkan and
   Windows D3D12 compilation before replacing the current lookup.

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
   values, packing/unpacking and bounded width/length methods. Preserve the
   old transports until the coordinated scalar migration below removes their
   last supported caller.
3. **Test and implement generated profile interfaces.** Add focused profile
   lookup tests before changing the implementation. Add
   `shaders/include/p64-profile.inc`; update the generated declarations and
   call sites in `shaders/include/timing-profiles.inc` and
   `scripts/generate_timing_profiles.py` together. Preserve
   `out/shaders/include/timing-profiles.inc` as build output only. Implement
   the tagged carrier-tick and pixel-ratio lookups and their legacy,
   mode-zero and invalid-mode decisions before converting their consumers.
   Evaluate and migrate the compact MHz tick representation together with
   its phase consumer as described above.
4. **Test and migrate width/profile producers and forwarding.** Pin the
   affected consumer behavior first. Implement the rate-adjusted generated
   and selectable working/output contract, then migrate legacy callers and
   the versioned timing-send producer/readers together as detailed above.
   Replace packed transport with scalar-width transport where its domain is
   established, remove obsolete adapters and update all callers in
   [the Stage 4 mapping](PSEUDO64_STAGE4_MAPPING.md), including
   frame, noise, RF, Sys-YC, display, filter setup and timing-send passes.
   Regenerate affected presets and validate mixed versions explicitly.
5. **Complete raster acceptance and migrate storage/clamp consumers.** The
   shared raster line-range and inverse-position methods are implemented and
   routed through production callers. Finish their domain/backend evidence;
   then route `shaders/include/contract-storage.inc`,
   `shaders/include/clamp-render.inc`, and
   `shaders/include/display-ybr-timing.inc` through the mapped storage,
   clamp and presentation methods. Preserve generated-profile entry-point
   behavior and binary32 operations between extended-precision operations.
6. **Test and migrate sampling consumers.** Add representative index,
   fraction and nearest-selection cases first. Add
   `shaders/include/p64-sampling.inc`; migrate
   `shaders/include/display-rgb-filter.inc`,
   `shaders/include/display-ybr-filter.inc`, and
   `shaders/include/sys-bandlimit-filter.inc`. Keep downstream filter math,
   binary32 clamps and caller-specific preconditions outside the API unless
   they are part of the mapped FP64 sequence.
7. **Complete bounded phase acceptance and resolve extended-domain needs.**
   `shaders/include/p64-phase.inc` and its catalog-bounded integer-limb path
   now serve contract phase and Famicom carrier setup. Preserve receiver
   validation, field/mode fallbacks and discrete phase-bin decisions. Resolve
   contraction and subnormal assumptions against the reference compiler/GPU;
   do not present the bounded path as a general-domain fallback.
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
- For adjusted widths, test every generated fixed profile and mode zero,
  both working/output rates and their relationship, selectable VGA values
  including adjacent floats and arbitrary preset values, clamp boundaries,
  output fallback, invalid/nonfinite inputs and the exact implied-rate
  rational against an independent host oracle. Check scalar rate error and
  the new line/storage boundaries separately from old-contract differences.
- Test the generated MHz lookup and selectable MHz arithmetic against
  independent JSON-derived clocks on GPU and across the supported rate
  domain. Compare the earlier Hz expression, fixed lookup, field-rate
  fallback and carrier-relative phase, including long frame counts and
  discrete gates; define accepted bounds before replacing exact clock bits.
- Exercise the version-1015 send payload, mismatched versions and legacy
  contract path through real PC Engine send, generic composite/RGB/YPbPr and
  VGA presets. Check allocation, clamp, raster, deskew, sample positions,
  IQ ratios, phase/gates and filter coefficients/tap limits; the existing
  32 MHz +/- 4 Hz tap-count test alone is not full filter acceptance.
- Run the documented stable/nightly RetroArch Vulkan compilation probes and,
  on Windows, D3D12 compilation probes for affected shader families.
  Include complete affected presets as well as focused stages, and exercise
  the numerical GPU paths. Compilation alone is not numerical execution.

The registration lint proves that direct P64 use is declared and reviewable.
It does not regulate non-P64 solutions or prove numerical adequacy, correct
domains, consumer coverage or performance; those remain separate migration
acceptance obligations.
