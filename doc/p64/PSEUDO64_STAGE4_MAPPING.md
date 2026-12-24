# Pseudo-FP64 Stage 4: Code-Change Priority Map

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).

## Implemented production map

This table describes current implementation, not acceptance or an intended
replacement. Width transport priority 0 does not establish a priority for
downstream arithmetic. Historical exact-rate proposals are in
[separate notes](PSEUDO64_STAGE4_HISTORICAL_WIDTH_NOTES.md).

| Production family | Implemented path | Remaining limitation |
| --- | --- | --- |
| [Width contract](../../shaders/include/contract.inc) and [profiles](../../shaders/include/p64-profile.inc) | Fixed SD widths/rates are generated; selectable widths/rates use FP32 geometry. Working/output widths are binary32. | Selectable rounding reproducibility and complete caller acceptance remain open. |
| [Timing send](../../shaders/send-timing.slang) and [readers](../../shaders/include/timing-send-read.inc) | Version 1015 record 8 carries scalar working/output widths and output rate; record 9 carries working storage and effective rate; record 7 carries pixel/carrier data. | Mixed versions, full chain and backend behavior still need acceptance. |
| [Beam](../../shaders/include/beam-frame.inc), [RGB](../../shaders/include/display-rgb-filter.inc) and [YCC](../../shaders/include/display-ycc-frame.inc) | Fixed SD Delta and checked 2:1 display sampling use FP32. Equal-width VGA display sampling cancels its ratio; adjusted VGA uses checked split FP32. | VGA filtering fractions have an explicit `2^-24`-sample tolerance; deskew, generated presentation fitting and cross-backend acceptance remain open. |
| [Bandlimit](../../shaders/include/sys-bandlimit-filter.inc) | Equal-width VGA sampling cancels its ratio; unequal-width SD sampling uses a checked compensated FP32 split position. | SD fractional filtering has an explicit `2^-24`-sample tolerance; full rendering and backend acceptance remain open. |
| [Noise](../../shaders/include/noise-frame.inc), [RF](../../shaders/include/rf-frame.inc), [Sys-YC](../../shaders/include/sys-yc-frame.inc) and [YC3](../../shaders/include/sys-yc3-pixel-render.inc) | State and stage varyings carry scalar widths. Pixel and trace noise use the nominal-clock raster; DSP and IQ noise use checked FP32 working raster. IQ halves its scalar width without a minimum-one clamp. | Full rendering and backend acceptance remain open. |
| [Clamp](../../shaders/include/clamp-render.inc) | Legacy contract and timing-send readers carry scalar width through state; pixel and working raster use FP32 paths. | Clamp-window arithmetic still reconstructs FP64; no precision replacement is claimed. |
| [Raster](../../shaders/include/raster-mapping.inc), [storage](../../shaders/include/contract.inc), [phase](../../shaders/include/phase.inc) | Raster uses checked FP32 paths; profile storage uses nominal-clock cancellation, split-width arithmetic or fixed-rate lookup. Initial phase uses 32-bit modular arithmetic and FP32 composition. Generated subframe rates use a lookup. | Full rendering, arbitrary storage and receiver inputs, and backend acceptance remain open. |
| Profile storage interface | Profile-0 fallback is removed; shipped generated-profile fields use the [storage disposition](PSEUDO64_STAGE4_STORAGE_CLAMP.md#production-storage-disposition) without P64. | Exceptional field totals reject unknown widths; arbitrary widths, backend and full-render acceptance remain open. |
| Famicom carrier operands | The Famicom and phase callers use generated tagged integer ratio components directly; the P64 ratio wrapper and Famicom registration are removed. | The separate per-sample Famicom carrier/phase calculation still uses FP64 and needs migration. |
| Width transport | The former three-component adapters, unused P64 pack/unpack and half-width interfaces, and their historical tests are removed; timing sends carry scalar widths. | Clamp and other downstream arithmetic still use binary64. |

There are no direct P64 registrations. Sampling and initial phase are
dispositioned for shipped domains; complete rendering and backend acceptance
remain open.
Timing profile 0 and manually entered parameter values finer than the UI step
are outside the migration scope. Historical controls involving them do not
establish a current requirement; actual preset values and supported UI values
remain in scope.

## Remaining native-FP64 compilation barriers

The production source and generated runtime inventory has four arithmetic
families. The generated `timing-presentation.inc` also contains the
`timing_profile_line_range` fallback and both FP64 declarations. The following
is a migration map, not a claim that the replacements are integrated or
certified. The candidate implementations below use their own bounded integer
or FP32 operations, not the `P64Real`, `P64Width`, or domain-specific P64 API.
Some reproduce binary64 rounding with integer limbs; avoiding the P64 API does
not mean avoiding all software-emulated wide arithmetic.

| Native FP64 occurrence and callers | P64-API-free replacement and evidence | Remaining obligation |
| --- | --- | --- |
| [`contract_hsync_sample_offset`](../../shaders/include/contract-storage.inc), called by the [RGB](../../shaders/include/display-rgb-filter.inc) and [YCC](../../shaders/include/display-ybr-filter.inc) sample paths | Accept the already-binary32 output width and use the [bounded limb residual](PSEUDO64_STAGE4_LENGTH_DESKEW.md#bounded-physical-h-sync-deskew-candidate), preserving separately rounded scale and subtraction. The candidate matched profile-derived GPU cases and an independent oracle; direct FP32 was rejected for sampled deskew bits. | Adapt to current scalar widths and raster inputs; establish every supported caller is in bounds or explicitly disposition any uncovered cases. Check sampled tap decisions, filtering output, performance and backends. |
| [`clamp_sample_window`](../../shaders/include/clamp-render.inc), reached by clamp and AGC passes through `clamp_reference` | Use the [bounded limb window candidate](PSEUDO64_STAGE4_STORAGE_CLAMP.md#bounded-profile-clamp-window-candidate), including the separately rounded terms, ceiling and range intersection. Profile-derived window and sampled-consumer tests matched on Vulkan; combining clock terms has a synthetic counterexample. | Validate actual pixel and working domains, including generated endpoint bounds, both windows, selected taps and timing-send input. Adapt the candidate to scalar width and define failure behavior for supported inputs outside its bounds. Check performance and other backends. |
| Generated `timing_profile_presentation_fits` and `timing_profile_line_range` in [`generate_timing_profiles.py`](../../scripts/generate_timing_profiles.py), with declarations in [`timing-presentation.inc`](../../shaders/include/timing-presentation.inc); fit is called by [RGB](../../shaders/include/display-rgb-filter.inc) and [YCC](../../shaders/include/display-ycc-frame.inc) frame setup | Change the width interface to binary32. Use the existing [direct-FP32 fit candidate](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md#adjusted-width-contract) where its decisions are established, and adapt the independently implemented [bounded fit candidate](../../tests/experiments/shadercases/integration/pseudo64-profile-presentation.inc) where needed. Replace the fallback line scan with checked nominal-clock descriptor/raster calculations, or retain a native-FP64-free equivalent if required; remove the generated line-range helper only if no callers remain. | The direct-FP32 evidence covers sampled VGA transitions, not every preset or backend; the older limb candidate used the former width representation. Validate scalar-width fit thresholds, field/descriptor coverage, fallback behavior and invalid inputs. Update generator and IDE declarations together and test complete filters. |
| `CarrierPerClock` division and [`famicom_phase_cycles`](../../shaders/famicom-special.slang) product, additions and fractional reduction | Preserve the generated integer carrier operands and use a bounded per-sample FP32/integer or [limb phase candidate](PSEUDO64_STAGE4_FIELD_PHASE.md#field-rate-and-famicom-carrier-probes) without the P64 API. The SFC limb experiment matches sampled production phase indices and waveform output on Vulkan; a previous FP32-residue candidate changed adversarial gate decisions. | Adapt the candidate to the *current* initial-phase input rather than recomputing the historical phase; cover the documented SFC modes, active bounds and UI offsets. Preserve monochrome and PAL behavior, gate decisions and contraction semantics; verify other backends and full rendered output. |

The generated fit fallback is part of the compilation barrier even when a
specific preset takes its optimized branch: shader compilation sees the whole
generated function. The historical candidate results predate some scalar-width
and initial-phase changes. They demonstrate feasible P64-API-free techniques,
not that every current supported input already has a validated replacement.
Resolve those gaps before removing native FP64; retain independent reference
tests throughout. The separate timing-send YBR fit already uses FP32 and is
not this generated-profile barrier.

After the profile-data include rename, the isolated `sys-ybr.slang` harness
passed stable Vulkan/D3D12 and nightly Vulkan; nightly D3D12 failed with
`No HLSL with tables`. The RetroArch logs are in
`var/retroarch-test-logs/run-34ifcmdv` and `run-ne2zxhd0`. The error does not
by itself identify a particular operation, and this compiler check does not
establish numerical or full-preset acceptance.

## Intended design and priority map

The map is complete when it identifies concrete proposed changes that would
eliminate every FP64 occurrence from production shader code, including generated
shader implementations and declarations, packaged shaders without a current
preset, and unused helpers. Mapping completion is separate from migration
completion. For production reconciliation, a mapped viable candidate is the
default choice; a deviation requires a real-preset-backed no-go and must be
documented. A candidate-only row is not approval to retain the current code.
Test-only FP64 references and host-side oracle arithmetic are not production
shader code. Real preset and packaged-shader scope still applies; arbitrary
hypothetical pipeline combinations do not need mapping or validation.

An occurrence is mapped when it identifies its callers and concrete change,
states its domain and semantics or explicit assumptions, identifies a
technically viable approach or fallback for the required domain, and records
its priority and exact evidence disposition. A priority need
not be resolved to complete an otherwise sufficient mapping. A bounded
prototype alone does not establish a fallback outside its bounds. An entry
labeled unresolved must not automatically be counted as either
mapped or unmapped. The explicit line inventory has been reviewed under this
rule; implicit operations and acceptance obligations remain open.

Lower priority values are preferred. Use the exact evidence vocabulary:
**Viable candidate**, **Rejected empirically**, **Excluded analytically**,
**Inapplicable**, **Not certified**, and **Deferred**.
A counterexample rejects the tested method, not every method at its tier;
priority 1 needs evidence against the tested priority-0 method, not priorities
2 and above. Record the lowest demonstrated viable priority when available,
and preserve any separate **Deferred** or **Not certified** representatives.
The finite representative families and
stopping rule are in the [evaluation plan](PSEUDO64_PRIORITY_FRAMEWORK.md#bounded-priority-investigation).
A proposed priority is not a proven minimum unless the explicitly bounded
candidate space is exhausted. Separate operations with different priorities,
without introducing unnecessary mode-specific functions.

The table gives one priority per operation or forwarding interface. Priority 0
on forwarding or already-FP32 code describes that interface or calculation
only; it does not assign priority 0 to its producer. A composite method is
classified by its highest-numbered computational technique; encoding or
decoding a split representation is part of that representation, not a
separate arithmetic method. Removed operations have no applicable priority.
A separately bounded fallback or dependency is not included in the selected
priority. Each rejection or exclusion below
applies only to the named representative and domain; untested alternatives
are **Deferred**, not implicitly rejected. Priority 0 has no lower-numbered
method to dispose.

The [priority disposition re-audit](PSEUDO64_STAGE4_PRIORITY_AUDIT.md)
records analytical exclusions, structural inapplicability, empirical
rejections and remaining obligations. A viable-candidate map entry may retain
**Deferred** or **Not certified** representatives; these are deferred to
post-migration, not treated as certified or as Stage 4 handoff blockers.

Production replacements need not use the P64 API. Specify semantic, transport
and computational requirements separately; integer limbs reproducing exact
binary64 rounding are one bounded candidate, not a universal representation.
Methods may dispatch by documented domain, but must cover other supported
inputs or explicitly disposition them. Each crosswalk row distinguishes
production integration from candidate evidence and acceptance.

The proposed [width and profile API](PSEUDO64_STAGE4_API.md),
[phase API](PSEUDO64_STAGE4_PHASE_API.md) and
[raster and consumer API](PSEUDO64_STAGE4_CONSUMER_API.md) contain detailed
contracts and line audits.

### Priority reconciliation checkpoint

Production now uses scalar adjusted-width halving, SD filter `Delta`, and
generated-profile subframe field rates. The display retains its minimum-one
clamp while IQ noise does not. SD callers use `0.5` only for valid profiles
with their fixed SD rates; VGA uses corrected FP32 division. Field-rate
lookup uses generated binary32 values for integral
catalog clocks and 1-16 subframes; the profile-0 branch and out-of-domain P64
fallback have been removed.

The timing-send YBR output length and presentation-fit calculations now use
binary32 for every mode instead of PC Engine-specific branches. Profile-derived
controls cover all 23 generated modes, but only the two PC Engine send presets
are shipped; general descriptor equivalence is **Not certified**.

The historical exact-rate width and downstream counterexamples in the
[historical notes](PSEUDO64_STAGE4_HISTORICAL_WIDTH_NOTES.md) do not
establish priorities under the adjusted-width contract. The adjusted-width
storage and raster controls are mapped separately below. The validity and beam rows describe only a
predicate or final binary32 conversion of canonical widths, not lossless
width production or transport. Their documented domain and downstream
acceptance limits still apply. The field-rate table has priority 3 rather
than a general priority-0 claim; the out-of-table P64 fallback is removed.

The pixel-domain raster candidate is integrated for nominal-clock callers.
Bounded uniform and nonuniform adjusted-width raster are integrated across
the working callers; unsupported geometry is rejected. H-sync deskew and
clamp-window paths still use FP64 implementations described below. No new
real-preset-backed no-go justifying those departures was found: these are pending implementation/acceptance
items, not approved deviations. The mode-zero uniform-length resolution is
historical and does not justify retaining `contract_data_length` for in-scope
callers.

| Real shader operation/change | Priority | Proposal, tested lower-priority methods and residual uncertainty |
| --- | --- | --- |
| Generated exact pixel-clock lookup and declaration | 3, implemented; acceptance in progress | **Viable candidate:** generated binary64-rounded clock words. In the [lookup resolution](PSEUDO64_STAGE4_PRIORITY_LOOKUPS.md#exact-pixel-clock-lookup-resolution), priority 0 direct demotion is **Excluded analytically**; priority 1 lookup cancellation is **Inapplicable** and single-float power-of-two scaling is **Excluded analytically**; priority 2 legacy-clock offset and untagged fractional residue are **Excluded analytically**. GPU comparisons cover all current modes; width and field-rate arithmetic are separate. |
| Generated carrier ticks and pixel ratio; lookup callers | 3, implemented; acceptance in progress | **Viable candidate:** tagged precomputed integer profile values. The [lookup resolution](PSEUDO64_STAGE4_PRIORITY_LOOKUPS.md#carrier-and-ratio-lookup-resolution) marks priority 0 single-float ticks **Excluded analytically**; priority 1 lookup cancellation **Inapplicable** and single-float scaling **Excluded analytically**; priority 2 untagged residue and single-float normalization **Excluded analytically**. GPU checks cover all 23 catalog modes and legacy mode; phase and waveform arithmetic remain separate. |
| [contract_output_frame_width](../../shaders/include/contract.inc), nominal fallback | 0, proposed | **Viable candidate:** [nominal-width fallback](PSEUDO64_STAGE4_RASTER.md#nominal-width-fallback) retains binary32 width after output/working rate selection; retain clock validation and fallback decisions. |
| Width declarations, send and caller forwarding | 0, implemented interface | Forward authoritative binary32 widths, promoting exactly at separately mapped arithmetic boundaries. Complete consumer acceptance is **Not certified**. |
| Width validity for scalar timing sends | 0, implemented | Validate the scalar directly as positive and finite; the former three-component transport predicate is removed. |
| [clamp_state](../../shaders/include/clamp.inc), positive-width decision | 0, implemented | Compare the scalar width directly with zero. Positive infinity remains positive here; the separate finite-width predicate rejects it. |
| [raster-mapping.inc](../../shaders/include/raster-mapping.inc), pixel-domain line range | 1, implemented | Cancel the nominal pixel-width ratio and return clock boundaries. Priority 0 direct FP32 multiplication/division/ceiling is **Rejected empirically** by [8,046 boundary records](PSEUDO64_STAGE4_RASTER.md#pixel-domain-raster-boundary-priorities). Arbitrary-descriptor and full-render acceptance is **Not certified**. |
| `raster-mapping.inc`, pixel-domain inverse position | 1, implemented | Simplify pixel-width ratios while retaining the search and descriptor branches. Priority 0 direct FP32 demotion is **Rejected empirically** by [14,800 position records](PSEUDO64_STAGE4_RASTER.md#pixel-domain-sample-positions). Arbitrary descriptors and full rendering are **Not certified**. |
| Pixel-width forwarding in [Famicom RGB](../../shaders/famicom-rgb.slang), [Famicom special](../../shaders/famicom-special.slang), [Famicom raster](../../shaders/include/famicom-raster.inc), [Sys-YC3 render](../../shaders/include/sys-yc3-pixel-render.inc) and [timing-send Sys-YC3](../../shaders/sys-ybr-yc3-pixel.slang) | 0, implemented interface | **Viable candidate:** forward existing binary32 widths and descriptors. GPU evidence covers selected positions and ranges; preserve legacy callers and validity decisions. Raster arithmetic, width, storage and phase have separate priorities. |
| Nominal-clock line ranges in [clamp](../../shaders/include/clamp-render.inc), [RGB](../../shaders/include/display-rgb-filter.inc), [YBR](../../shaders/include/display-ybr-filter.inc) and [presentation fitting](../../shaders/include/display-ybr-timing.inc) | 1, implemented | Reuse the pixel-domain clock-boundary identity above. Priority 0 direct multiply/divide/ceiling is **Rejected empirically** by the same [pixel boundary controls](PSEUDO64_STAGE4_RASTER.md#pixel-domain-raster-boundary-priorities). Production uses `raster_pixel_line_range`; 1,764 in- and out-of-field line ranges match the clock oracle. Full caller acceptance is **Not certified**. |
| `raster-mapping.inc`, non-pixel inverse position | Bounded compensated FP32 implemented | Compensated clock boundaries and a bounded search cover nonuniform fixed-SD preset fields; unsupported geometry is rejected. See the [raster evidence](PSEUDO64_STAGE4_RASTER.md#nonuniform-adjusted-width-raster). Full rendering, performance and backend acceptance remain **Not certified**. |
| Generated field-clock numerator and denominator lookups, declarations and field-rate forwarding | 0, implemented; bounded | **Viable candidate:** integer-valued catalog components, exactly representable in binary32, with duplicate FP64 lookups removed; see [field-clock evidence](PSEUDO64_STAGE4_FIELD_PHASE.md#generated-field-clock-components). The generator rejects fractional clocks. A general fractional-clock fallback is **Not certified** and downstream arithmetic is separate. |
| [contract_subframe_field_rate](../../shaders/include/contract.inc), catalog table | 3, implemented; acceptance in progress | Generated binary32 results cover integral catalog field clocks and 1-16 subframes. The [field-rate resolution](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#subframe-field-rate-resolution) marks priority 0 direct binary32 division/multiply and priority 1 multiply-before-divide **Rejected empirically**, and priority 2 untagged modulo-one residue **Excluded analytically**. Out-of-table inputs return NaN; full consumer/backend acceptance is **Not certified**. |
| Former profile-0 field-rate branch | Removed | The legacy-rate input and branch had no in-scope caller. |
| Former out-of-table field-rate fallback | Removed | Actual callers use one subframe or RetroArch's supported 1-16 setting. Generated modes return NaN for counts outside that range or missing lookup data. |
| Former uniform field length and storage mode-zero fallback | Removed; out of scope | Generated-profile storage ignored this legacy input. The uniform-length interfaces, fallback and obsolete tests are removed; historical controls do not establish an in-scope precision requirement. |
| [display_ybr_output_length](../../shaders/include/display-ybr-timing.inc), timing-send YBR caller | 0, implemented; acceptance in progress | **Viable candidate:** separately rounded binary32 arithmetic for uniform and nonuniform descriptors, without a mode-specific exception. [Vulkan controls](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#timing-send-fp32-profile-controls) cover 244 profile-derived cases and the intended PC Engine send presets; equivalence for arbitrary descriptors and cross-backend acceptance are **Not certified**. |
| [contract_hsync_sample_offset](../../shaders/include/contract-storage.inc) | 6, proposed; not integrated | **Viable candidate:** the [bounded limb deskew](PSEUDO64_STAGE4_LENGTH_DESKEW.md#bounded-physical-h-sync-deskew-candidate). Priority 0 direct FP32 deskew is **Rejected empirically** for [sampled deskew bits](PSEUDO64_STAGE4_SAMPLING.md#sampling-and-precomputation-experiment); priority 1-5 representatives are **Deferred**. Production still uses FP64; complete real-caller acceptance is **Not certified**. |
| [clamp_sample_window](../../shaders/include/clamp-render.inc) | 6, proposed; not integrated | **Viable candidate:** the [bounded limb clamp](PSEUDO64_STAGE4_STORAGE_CLAMP.md#bounded-profile-clamp-window-candidate). Priority 1 combining clock terms before scaling is **Rejected empirically** on a synthetic empty-window control, not a real-preset no-go. Priority 0 direct FP32 is **Not certified**; other priority 1-5 representatives are **Deferred**. Production still uses FP64; full caller state and texture taps are **Not certified**. |
| VGA filter-design `Delta` | Corrected FP32, implemented | A residual correction matches the binary64-first result for tested preset-derived modes at every UI rate. Direct FP32 division has real fitting-preset counterexamples. Full-filter and cross-backend acceptance remain **Not certified**; see [VGA Delta](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#vga-bounded-delta). |
| RGB/YBR display floor, fraction and nearest selection | Fixed SD 2:1, unshifted equal-width VGA and adjusted VGA split mapping implemented | Direct FP32 adjusted VGA changes discrete decisions; compensated split mapping keeps sampled decisions exact and fractions within the `2^-24`-sample filtering tolerance. See [sampling disposition](PSEUDO64_STAGE4_SAMPLING.md#current-production-implementation). Cross-backend acceptance is **Not certified**. |
| Bandlimit floor, fraction and nearest selection | Equal-width cancellation and compensated unequal-width FP32 implemented | An exhaustive Vulkan audit of 8,761,150 shipped width/index combinations found no floor or nearest differences and a maximum `2^-24`-sample fractional error. The [SD filtering exception](PSEUDO64_ACCEPTANCE.md) permits this error, not changed discrete decisions. Cross-backend and full-preset acceptance are **Not certified**. |
| [timing_profile_presentation_fits](../../scripts/generate_timing_profiles.py) | 0, provisional | Direct FP32 scaling/ceiling and cross-multiplication match [adjusted-width VGA transition controls](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md#adjusted-width-contract). Former exact-rate counterexamples no longer establish a rejection. Other domains and backends need validation; production integration and full caller acceptance are **Not certified**. |
| [display_ybr_presentation_fits](../../shaders/include/display-ybr-timing.inc), timing-send YBR width scaling | 0, implemented; acceptance in progress | **Viable candidate:** binary32 width scaling for all modes. The separate large-field nominal-raster scan has its own priority above. [Vulkan controls](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#timing-send-fp32-profile-controls) cover 488 fit-boundary decisions across 244 profile-derived states; general descriptor and cross-backend equivalence remain **Not certified**. |
| [contract_initial_subcarrier_phase_frac](../../shaders/include/contract.inc), catalog initial phase | 5, implemented; provisional | **Viable candidate:** exact unsigned-32 modular field reduction and ordinary FP32 phase composition. A direct FP32 elapsed-clock control is **Rejected empirically** by the real PSX example in the [phase disposition](PSEUDO64_STAGE4_FIELD_PHASE.md#production-initial-phase-disposition). Other priority 1-4 representatives remain **Deferred**; full rendering and cross-backend acceptance are **Not certified**. |
| [famicom-special.slang](../../shaders/famicom-special.slang) `carrier_per_clock`, SFC modes | 3, proposed | **Viable candidate:** precompute the exact rounded operand. The [carrier resolution](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#famicom-carrier-per-clock-resolution) marks priority 0 direct FP32 division **Rejected empirically**, priority 1 single-float ratio cancellation/scaling **Excluded analytically**, and priority 2 single-float modulo-one/normalization **Excluded analytically**. Phase and waveform acceptance are separate. |
| [`famicom_phase_cycles`](../../shaders/famicom-special.slang), carrier product and fractional phase | 6, proposed; not integrated | **Viable candidate:** reproduce separately rounded binary64 carrier product and phase additions with bounded limbs. Priority 2 FP32 residue is **Rejected empirically** by the [synthetic adversarial gate controls](PSEUDO64_STAGE4_FIELD_PHASE.md#field-rate-and-famicom-carrier-probes), not by a documented real-preset no-go; priority 0 full-expression demotion is **Not certified**, and priority 1 and 3-5 representatives are **Deferred**. Full frame/offset coverage and cross-backend gate behavior are **Not certified**. |
| Famicom carrier and phase forwarding in [famicom-special.slang](../../shaders/famicom-special.slang) | 0, implemented interface | Forward generated integer ratio components without a P64 wrapper. Focused phase-bin GPU controls pass; cross-backend contraction and waveform acceptance are **Not certified**. This forwarding priority does not describe the carrier lookup or phase calculation. |
| Famicom gate index calculation | 0, implemented | **Viable candidate:** retain the existing binary32 [fused gate semantics](PSEUDO64_STAGE4_FIELD_PHASE.md#field-rate-and-famicom-carrier-probes). Cross-backend numerical behavior is **Not certified**; phase tolerance cannot excuse a changed gate. |
| Noise frame width forwarding | 0, interface | **Viable candidate:** forward exact profile width bits or exactly promoted pixel width bits. Width producers, half-scaling and raster consumers have separate priorities. |
| [noise_frame](../../shaders/include/noise-frame.inc) IQ width multiplication | 0, implemented; acceptance in progress | Halve the authoritative scalar width without the display clamp. The focused GPU test checks shipped noise callers; allocation and fragment acceptance are **Not certified**. Former exact-rate counterexamples are historical. |
| [noise_frame](../../shaders/include/noise-frame.inc) IQ length scaling and ceiling | 0, implemented | **Viable candidate:** retain binary32 scaling and ceiling after the separate field-length operation; [sampled caller state](PSEUDO64_STAGE4_FRAME_CONSUMERS.md#shipped-frame-state-callers) matches. |
| [rf_frame](../../shaders/include/rf-frame.inc) storage calculation | Shared storage, implemented | Reuses the dispositioned profile storage path; [sampled caller state](PSEUDO64_STAGE4_FRAME_CONSUMERS.md#shipped-frame-state-callers) matches. Full rendering is **Not certified**. |
| `rf_frame` width forwarding and allocation | 0, interface | **Viable candidate:** forward the existing width representation and retain binary32 allocation decisions. Shared width and storage producers have separately mapped priorities; full allocation and rendering are **Not certified**. |
| [rf_frame](../../shaders/include/rf-frame.inc) IQ length scaling | 0, implemented | **Viable candidate:** retain the binary32 half-scale and ceiling after the separate CV length. |
| [sys_yc_frame](../../shaders/include/sys-yc-frame.inc) storage calculation | Shared storage, implemented | Reuses the dispositioned profile storage path; sampled caller state and actual timing-send transport match. Full rendering is **Not certified**. |
| `sys_yc_frame` width forwarding | 0, interface | **Viable candidate:** forward the shared width representation; its producer has a separate priority. Full texture transport and rendering are **Not certified**. |
| `sys_yc_frame` initial phase forwarding | 0, interface | **Viable candidate:** forward the separately mapped phase result and preserve normalization, carrier and validity behavior. |
| Legacy phosphor/FrameV field-rate use | 0, interface | **Viable candidate:** retain unchanged binary32 downstream calculations and forward the separately mapped field-rate result; see [caller evidence](PSEUDO64_STAGE4_FIELD_PHASE.md#field-rate-and-famicom-carrier-probes). |
| Timing-send beam width interface and validity | 0, implemented interface | Fetch and validate the scalar output width. Width production and full backend acceptance remain separate. |
| Profile-based beam SD/VGA `OutputFrameWidth` | 0, implemented interface | Use the scalar output-width contract, including VGA fallback and packaged mode zero. Width production and invalid-input behavior are separate. |
| `contract_frame_width_at_sample_rate` | N/A, removed | No arithmetic replacement is needed; no shader or test caller was found. |

### Proposed rate-adjusted width contract

These are changed-contract operations, not additional operations in the
report's historical row counts. The generated and runtime producers and version 1015 payload are implemented,
but full acceptance remains incomplete. Comparisons requiring the old exact-rate
binary64 width remain historical controls, not acceptance tests for the new
authoritative width.
See the [rate-adjustment evidence and obligations](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#rate-adjusted-fp32-width-alternative).

| Rate domain and operation | Priority | Proposal and disposition |
| --- | --- | --- |
| Fixed 32/16 MHz working/output width and effective rate | 3, provisional | Generated nearest binary32 widths and corresponding effective rates are implemented. Priority 0 direct FP32 was **Rejected empirically** in 24 of 48 fixed records for the selected nearest-width contract; priority 1-2 alternatives are **Deferred**. Consumer integration and full acceptance are **Not certified**. |
| Selectable working/output width and approximate effective rate | 0, provisional | FP32 width and approximate implied rate are implemented. The VGA control covers 0-250 MHz; sampled rates, adjacent rates and clamp controls meet the audit's error measurements. Some GPU widths differ by one ULP from a host correctly-rounded FP32 sequence, so strict rounding and cross-backend reproducibility are **Not certified**. Finite intermediate overflow returns invalid geometry instead of invoking a P64 fallback for hypothetical rates. Full consumer acceptance is **Not certified**. |
| Width transport under the adjusted-width contract | 0, implemented | Version 1015 and display varyings carry scalar widths. Former packing adapters are removed; P64 API pack/unpack definitions have no production callers. Complete caller acceptance is **Not certified**. |
| Fixed SD output width and filter-design `Delta` | 0, provisional | **Viable candidate:** use the generated scalar output width and `0.5` for valid fixed-rate profiles. The fixed-width GPU regression checks the 2:1 relation for all current modes, including mode zero. Direct FP32 division can produce a value one ULP below `0.5` on the tested GPU, so do not substitute that division for the constant. Invalid-profile and full-filter acceptance remain **Not certified**. |
| Uniform-line raster boundaries | Split and compensated FP32 implemented | Split integer/fractional width and correct rounded fractional products with FMA. VGA RGB calls this directly; SD callers use checked working raster. See the [GPU audit](PSEUDO64_STAGE4_RASTER.md#adjusted-width-uniform-raster-audit). Out-of-range inputs, full rendering and backends are **Not certified**. |
| Fixed SD nonuniform-descriptor raster boundaries | Compensated FP32 implemented | Correct a quotient using exact product residuals; priority 0 direct FP32 is **Rejected empirically** by 60 of 13,388 nonuniform controls. Unsupported geometry is rejected. See [nonuniform evidence](PSEUDO64_STAGE4_RASTER.md#nonuniform-adjusted-width-raster). Full rendering and backends are **Not certified**. |
| Profile storage with an integral or half-integral number of nominal lines | 1, implemented mapped split method | Split half-width and use the exact doubled line count. The current [VGA audit](PSEUDO64_STAGE4_STORAGE_CLAMP.md#production-storage-disposition) covers every UI step and finds a direct-FP32 counterexample that fits the shipped presentation width. Arbitrary binary32 widths and backend acceptance are **Not certified**. |
| Other fixed SD profile storage | 3, implemented | Generate each profile/field storage length from the fixed adjusted width. Priority 0 direct FP32 matched the sampled fixed-rate records but is **Not certified** for the complete domain; priority 1-2 alternatives remain **Deferred**. Full render and backend acceptance are **Not certified**. |
| Other selectable-rate profile storage | Removed from shipped domain | Shipped VGA fields are integral or half-integral and use the split method. Other field totals reject widths outside their nominal and fixed-rate values; arbitrary other widths are not certified. No hypothetical P64 fallback is retained. |

The [implementation sequence](PSEUDO64_API_IMPLEMENTATION_PLAN.md#rate-adjusted-width-implementation)
specifies the contract, remaining validation and candidate resolutions.
Scalar forwarding does not establish full acceptance.

### Intended occurrence and interface crosswalk

This design crosswalk identifies intended behavior and pending work, not the
current implementation. See the production table above for actual status.
Preserve NaN/invalid and fallback decisions; prototype rejection sentinels do
not by themselves define production behavior. Unsupported domains and
unverified fallbacks remain open.

| Production occurrence | Proposed change and dependent operations |
| --- | --- |
| [`generate_timing_profiles.py`](../../scripts/generate_timing_profiles.py): `timing_profile_pixel_clock_exact_hz` and its [`timing-profiles.inc`](../../shaders/include/timing-profiles.inc) declaration | Generate rounded clock bits with explicit validity; update width and field-rate producers while retaining mode-zero and invalid-mode behavior. |
| Generated field-clock numerators/denominators and their [`timing-profiles.inc`](../../shaders/include/timing-profiles.inc) declarations | Emit integer components for the bounded catalog API and preserve mode-zero and invalid tags. The generator rejects unsupported fractional values rather than narrowing them. |
| Generated `timing_profile_subcarrier_ticks` and pixel-ratio lookups and their [`timing-profiles.inc`](../../shaders/include/timing-profiles.inc) declarations | Use the [tagged integer profile contract](PSEUDO64_STAGE4_API.md#proposed-profile-integer-contract-and-audit). Update phase and Famicom callers together; preserve mode-zero tags and invalid-mode classification. The priority-3 lookup and its selected lower-priority representatives are resolved for the current catalog; downstream arithmetic remains separate. |
| Generated `timing_profile_storage_length` and its [`timing-profiles.inc`](../../shaders/include/timing-profiles.inc) declaration | The generated FP64 routine has been removed. Production calls use `contract_profile_storage_length` and the [scalar-width storage contract](PSEUDO64_STAGE4_STORAGE_CLAMP.md#production-storage-disposition); invalid profiles return NaN. Full numerical and backend acceptance remain open. |
| Generated `timing_profile_raster_position` | Removed as unused; production callers use the shared pixel or checked FP32 working raster API. Its FP64 implementation and declaration are no longer generated. |
| Generated `timing_profile_presentation_fits` and its [`timing-presentation.inc`](../../shaders/include/timing-presentation.inc) declaration | Accept the authoritative scalar width and replace both optimized maximum-line fit and fallback scan with validated native-FP64-free decisions; see the barrier map above. |
| [`contract.inc`](../../shaders/include/contract.inc): working and output width producers | Return authoritative scalar adjusted widths and effective rates. Preserve the fixed/generated and selectable-rate contracts, fallback and clamp decisions. |
| Former `contract_data_length` | Removed with the out-of-scope profile-0 fallback; generated storage did not use its result. |
| [`contract.inc`](../../shaders/include/contract.inc): `contract_subframe_field_rate` | Select the generated field-clock integers and precomputed rate for 1-16 subframes; reject missing data and out-of-range generated-mode counts. The former P64 fallback is removed. |
| [`contract.inc`](../../shaders/include/contract.inc): decimal ticks and modular add/remainder/GCD/multiply | Replace integer-valued doubles with bounded checked integer limbs. Preserve receiver override validation and product bounds. |
| [`contract.inc`](../../shaders/include/contract.inc): rational/fractional and initial phase | Contract initial phase uses unsigned-32 modular reduction and FP32 composition. It covers catalog field clocks, profile carriers and positive quarter-Hz receiver overrides below 11 MHz with 32-bit reduced ratios; unsupported values return NaN. Fractional field clocks and the extended domain are outside this disposition. |
| [`timing_fractional_clock_phase`](../../shaders/include/contract.inc) | Removed from production together with its unused FP64 operations; no production caller depended on it. |
| [`timing-send.inc`](../../shaders/include/timing-send.inc) and [`send-timing.slang`](../../shaders/send-timing.slang) | Maintain scalar widths and rates in version 1015. Historical packing adapters are removed; separately audit remaining arithmetic. |
| `frame_width_positive_finite` and its timing-send consumers | Use the separately mapped priority-0 high-component validity check in its supported domain, and retain the consumers' other existing validity checks. |
| [`raster-mapping.inc`](../../shaders/include/raster-mapping.inc) | Pixel-domain callers use direct clock-boundary cancellation. Working callers use checked split or compensated FP32 geometry and reject unsupported inputs. Production no longer includes `p64-raster.inc`; full rendering and backend acceptance remain open. |
| Binary32-width promotions in [`famicom-raster.inc`](../../shaders/include/famicom-raster.inc), [`famicom-rgb.slang`](../../shaders/famicom-rgb.slang) and [`famicom-special.slang`](../../shaders/famicom-special.slang) | Forward the existing binary32 widths to the shared pixel-domain descriptor method above. Preserve active-region and phase logic. |
| [`contract-storage.inc`](../../shaders/include/contract-storage.inc) | Use the scalar width in a native-FP64-free physical H-sync residual while preserving the required rounding and decisions. Existing bounded deskew evidence does not cover every caller state. |
| [`clamp-render.inc`](../../shaders/include/clamp-render.inc), [`clamp.inc`](../../shaders/include/clamp.inc), [`clamp-timing.inc`](../../shaders/include/clamp-timing.inc) | Forward scalar widths into clamp state; replace FP64 window arithmetic only with a separately validated method preserving boundaries, taps and validity decisions. |
| Former display-output-width adapter | Removed; current callers use scalar contract or sent output widths. |
| [`display-ybr-timing.inc`](../../shaders/include/display-ybr-timing.inc) | Length and fit scale the binary32 output width for uniform/nonuniform descriptors; preserve texture-size checks and the separate pixel-clock raster scan for large fields. General descriptor equivalence remains **Not certified**. |
| [`display-ycc-frame.inc`](../../shaders/include/display-ycc-frame.inc), [`display-rgb-filter.inc`](../../shaders/include/display-rgb-filter.inc), [`display-ybr-filter.inc`](../../shaders/include/display-ybr-filter.inc), [`sys-bandlimit-filter.inc`](../../shaders/include/sys-bandlimit-filter.inc) | RGB/YCC frame and sampling interfaces forward scalar adjusted widths. SD display, bandlimit and VGA sampling use FP32. Line clipping uses checked FP32. H-sync deskew and generated presentation fit retain binary64 interfaces. Complete caller acceptance is **Not certified**. |
| [`display-ybr-filter.slang`](../../shaders/display-ybr-filter.slang), [`display-rgb-filter.slang`](../../shaders/display-rgb-filter.slang), [`display-rgb-vga-filter.slang`](../../shaders/display-rgb-vga-filter.slang), [`display-ypbpr.slang`](../../shaders/display-ypbpr.slang), [`legacy-display-ybr-filter.slang`](../../shaders/legacy-display-ybr-filter.slang) | Legacy passes forward scalar widths as flat varyings; send YBR validates the 2:1 relationship and uses fixed Delta. Focused GPU filter comparisons cover the current sampler. Earlier isolated backend probes predate this sampling migration; complete current backend acceptance remains open. |
| [`sys-bandlimit-cv.slang`](../../shaders/sys-bandlimit-cv.slang), [`sys-bandlimit.slang`](../../shaders/sys-bandlimit.slang), [`sys-bandlimit-vga.slang`](../../shaders/sys-bandlimit-vga.slang), [`legacy-sys-bandlimit-cv.slang`](../../shaders/legacy-sys-bandlimit-cv.slang) | Forward scalar widths to the shared sampler and validate floor/fraction/nearest decisions and full filter output independently of transport. |
| [`beam.slang`](../../shaders/beam.slang), [`beam-frame.inc`](../../shaders/include/beam-frame.inc) | Timing-send beam fetches the scalar output width; profile beam uses the scalar output contract directly. Focused GPU width checks pass; cross-backend selectable-rate reproducibility remains **Not certified**. |
| [`noise-frame-data.inc`](../../shaders/include/noise-frame-data.inc), [`noise-frame.inc`](../../shaders/include/noise-frame.inc), [`noise-txrx-dsp.slang`](../../shaders/noise-txrx-dsp.slang) | Forward scalar state and retain unclamped IQ half-width. Validate full rendering and backend behavior. |
| [`rf-frame.inc`](../../shaders/include/rf-frame.inc), [`sys-yc-frame.inc`](../../shaders/include/sys-yc-frame.inc), [`sys-yc3-pixel-render.inc`](../../shaders/include/sys-yc3-pixel-render.inc), [`sys-ybr-yc3-pixel.slang`](../../shaders/sys-ybr-yc3-pixel.slang) | Forward scalar RF and Sys-YC widths; validate shared storage, modulation and backend acceptance. Preserve the distinct Sys-YC3 pixel-width path. |
| [`display-cv.slang`](../../shaders/display-cv.slang), [`display-yc-demod.slang`](../../shaders/display-yc-demod.slang), [`legacy-display-cv.slang`](../../shaders/legacy-display-cv.slang), [`legacy-display-yc-demod.slang`](../../shaders/legacy-display-yc-demod.slang), [`legacy-display-yc-sharpen-amp.slang`](../../shaders/legacy-display-yc-sharpen-amp.slang) | Send consumers no longer materialize unused binary64 widths; legacy CV and YC demodulation pass scalar widths between stages, and sharpening uses scalar storage. Raster calls use checked FP32 geometry. Full-pass acceptance is **Not certified**. |
| [`sys-ybr.slang`](../../shaders/sys-ybr.slang), [`sys-yc-luma-filter.slang`](../../shaders/sys-yc-luma-filter.slang), [`sys-yc-chroma-filter.slang`](../../shaders/sys-yc-chroma-filter.slang) | Pass scalar contract widths to the dispositioned scalar storage interfaces instead of materializing FP64 locals; full-pass backend acceptance remains open. |
| [`famicom-special.slang`](../../shaders/famicom-special.slang) | Carrier setup uses the tagged integer profile ratio and initial phase uses the 32-bit modular path. The separate per-sample carrier-product phase still uses FP64. Pixel-domain raster uses the nominal-clock implementation; preserve the observed fused gate and discrete-index checks. Cross-backend numerical behavior remains open. |

This crosswalk is not yet a completed full-domain map: fallback coverage and
caller domains still require audit, and generated signatures must be addressed
consistently with their callers. These obligations are deferred to
post-migration; deferral does not make the coverage complete.
