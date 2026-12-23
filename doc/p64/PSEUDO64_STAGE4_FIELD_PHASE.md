# Pseudo-FP64 Stage 4: Field Rate and Famicom Phase

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).

## Generated carrier and ratio components

The [lookup regression](../../tests/test_vulkan_pseudo64_consumers.py) compares
the production binary64 carrier-tick and pixel-ratio lookups with the
[generated integer-profile candidate](../../tests/experiments/shadercases/integration/pseudo64-profile-integers.comp)
and independently parsed timing JSON. On the RTX 4060 Ti, all **23** catalog
modes and legacy mode zero match exactly. Four invalid modes produce NaN in
the reference and an explicit invalid tag in the candidate. A tagged legacy
ratio preserves the original `(-1, 1)` sentinel; fixed clocks and
carrier-relative ratios have distinct tags. The test only checks lookup
values and classification, not subsequent phase or waveform arithmetic.

The candidate uses two integer limbs for carrier ticks and 32-bit integer
ratio components. The largest catalog carrier value is **443,361,875,000**
ticks; all fit below `2^53`. The generator validates fixed pixel clocks at
1-500,000,000 Hz and reduced relative ratio components at or below `2^24`.
The candidate compute SPIR-V has no FP64. The stage 1 generated-profile
phase and receiver studies exercise these representations as inputs to a
larger bounded candidate; fallback and complete phase/gate acceptance remain
separate. No new RetroArch compilation or full consumer execution was
performed for this lookup-specific test.

## Generated field-clock components

The generated field-clock numerator and denominator lookups can return
binary32 components for the current catalog. The
[candidate](../../tests/experiments/shadercases/integration/pseudo64-field-clock-values.comp)
directly demotes the actual generated lookup functions; the
[reference](../../tests/shadercases/integration/reference-field-clock-values.comp)
executes their original binary64 versions. A
[GPU regression](../../tests/test_vulkan_pseudo64_consumers.py) independently
reads the timing JSON and compares every component bit-for-bit with both paths.

On the RTX 4060 Ti, all eight components match for each of the 23 generated
modes and the legacy mode-zero sentinel. Four invalid modes produce NaN in
both paths. The current catalog's largest numerator is 1,070,460 and its
denominators are all 1; the test enforces the general exact-integer bound of
`[1, 2^24]`, including copied progressive values for unspecified interlace.
The map must not silently narrow a future catalog exceeding that bound: the
generator needs an explicit validation failure or an exact wider
representation. Mode zero retains its `-1` sentinel and invalid modes retain
NaN classification.

This is priority 0 for lookup and forwarding, not for the subsequent field
division or phase arithmetic. Those operations and the general phase helper's
wider input domain remain separately unresolved. Equal lookup values preserve
the field-rate operands only if the downstream contract performs its original
separately rounded operations; this lookup test does not execute those consumers.
Both compute and isolated
fragment candidate SPIR-V are FP64-free. The isolated fragment passed
stable/nightly RetroArch Vulkan and Windows D3D12 in `run-i8_6sskh`,
`run-yrazllul`, `run-3e3eabr_` and `run-zfr6nr2v`, respectively.
These are compilation checks, not D3D numerical execution.

## Field-rate and Famicom carrier probes

The [field-rate production reference](../../tests/shadercases/integration/reference-profile-field-rate.comp)
calls `contract_subframe_field_rate` directly. The
[FP32 control](../../tests/experiments/shadercases/integration/pseudo64-profile-field-rate-float.comp)
uses JSON-derived pixel clocks and field clocks, but it is a negative-control
narrowing rather than an accepted double-free candidate.

The FP32 narrowing control has no FP64 SPIR-V. On the tested GPU it differed
from the real `contract_subframe_field_rate` in **306 of 976** documented
profile/source-height/frame/field/subframe cases. For SFC mode 1, source
height 448, frame 0, field 0 and three subframes, production returned
`0x43339c21` and the control returned `0x43339c20`. This rules out that
direct FP32 calculation, not every technique with a smaller priority value.
An algebraic control that instead multiplies the binary32 clock by the
subframe count before division differs in **292 of 976** cases, including
the same example. It rejects that rearrangement, not all priority-1 methods.

The integer-limb candidate reproduces the production binary64 division and
subframe multiplication with bounded uvec2/uvec3 arithmetic, then rounds the
result to binary32. It contains no FP64 SPIR-V. On the NVIDIA RTX 4060 Ti,
Vulkan matched the real FP64 contract in all 912 generated profile/height,
parity, frame and subframe-count cases tested (subframes 1-4).

The profile source-mode matrix covers SFC, PSX, canonical/generic, Mega Drive,
Neo Geo and PC Engine. It derives generated mode IDs and documented source
heights from the timing JSON rather than treating profile IDs as mode IDs.
All 976 profile/mode/height/parity/subframe cases matched the production
function and an independently rounded oracle on the RTX 4060 Ti; their
55 Hz PAL/NTSC classification decisions also matched. This passes selected
mode IDs directly and does not test the preset's mode-selection procedure or
complete FrameV/phosphor output. An earlier matrix mislabeled modes 2-6 as
profile IDs and did not establish the claimed preset coverage.
The candidate also rejects invalid/negative modes, zero or infinite heights,
zero subframes and invalid profile selections explicitly. Legacy mode 0 remains
outside the candidate and retains its documented fallback behavior; malformed
descriptors and transport are out of scope.
The [focused Slang probe](../../tests/experiments/shadercases/integration/pseudo64-profile-field-rate.slang)
passed the [RetroArch compiler matrix](PSEUDO64_STAGE4_COMPILATION.md#candidate-compiler-matrix). This does not claim D3D numerical
equivalence or full FrameV/phosphor integration.

The [caller regression](../../tests/test_vulkan_pseudo64_consumers.py) feeds
the production and candidate GPU field-rate results into the same
FP64-free [caller probe](../../tests/shadercases/integration/field-rate-callers.comp),
which executes production `framev_state`, `framev_average_gain`, and
`phosphor_persistence`. On the RTX 4060 Ti, **9,516 records** cover the
976 documented profile/source-height/frame/field/subframe cases, double
refresh settings 0, 1 and 2, and subframe values 0, 1, total minus one and
total. FrameV
refresh decisions, offsets and gain, and phosphor scaled decay constants and
sampled persistence outputs match bit-for-bit. An independent JSON-based
rounded rate oracle and separate FrameV decision and decay-scale checks also
match. The caller probe's SPIR-V has no FP64.

In legacy FrameV, the rate only influences the double-refresh decision and
its subframe offset; all other `FrameVState` fields and texture inputs are
independent of it. Equal binary32 rate bits therefore preserve the entire
state and the unchanged source/feedback texture coordinates for the same
remaining inputs. In legacy phosphor, the rate only scales `vtau`, while
source and feedback texture coordinates are unchanged. Equal rate bits
therefore preserve `vtau` and the unchanged feedback calculation for the
same inputs. The sampled GPU calculations check both implications. This is a
same-state argument, not execution of complete passes, real feedback textures
or D3D numerical execution; compiler changes to downstream arithmetic need
separate verification. The mode-zero fallback is already binary32 in the
production contract and must be retained when integrating the profile
candidate; the candidate itself rejects mode zero.

The existing texture-backed Famicom gate probe exercises injected phases
and contraction-sensitive gate boundaries, but its reader uses a fixed
`1/12` carrier ratio; it does not establish SFC profile carrier coverage.
No double-free migration is accepted from that probe.

A prior profile-1 probe compared 33,152 sample/color/emphasis cases with a
hand-written FP64 calculation that omitted the shader's initial phase and
system offset. It did **not** execute the production phase function and cannot
establish production gate equivalence.

The new [production reference](../../tests/shadercases/integration/reference-famicom-phase.comp)
calls the actual contract initial-phase and signal-standard functions and
extracts `famicom_phase_cycles` from the packaged shader. The
[experimental candidate](../../tests/experiments/shadercases/integration/pseudo64-famicom-phase.inc)
uses the stage 1 profile-phase candidate and integer limbs to reproduce the
separately rounded binary64 carrier product, initial-phase addition and
system-offset subtraction before converting the fractional phase to binary32.
It handles the four SFC modes only; SFC is a
[documented Famicom timing estimate](../theory/famicom.md), not a dedicated
Famicom hardware profile. Active-video sample indices are bounded to
`[24, 2^24)`; actual SFC active samples start above that lower bound.
Candidate SPIR-V contains no FP64.

On the RTX 4060 Ti, 259,680 sampled cases covered all four SFC standards,
documented 224-line and 448-line source heights, both field orders, frame
counts 0-3, 7 and `2^32-1`, selected active lines and complete 24-clock
residue periods, including debug-forced PAL on NTSC. All integer UI phase
offsets from -180 to 180 degrees were tested for one frame and field order;
five offsets were tested across the broader matrix. The revised candidate's
largest circular phase error was zero against the FP64 reference and
`6.391e-8` cycles against the independent rational oracle; all 12-step phase
indices matched.

The previous FP32-residue candidate was not adequate at gate boundaries:
10,408 of 309,120 adversarial fractional-offset cases changed the phase index.
The revised candidate matched the production index in a separate **80,864**
case regression: 59,136 adjacent-float threshold cases, 20,000 seeded
fractional offsets (seed 93814), and 1,728 zero/subnormal-transition cases.
On this GPU the production expression matched explicit fused multiply-add in
all those cases; explicitly preventing contraction changed **628** indices.
The candidate therefore specifies `fma` for this gate. This selects the
observed Vulkan reference semantics; it does not assert that every production
compiler currently contracts the implicit expression, or establish D3D12
numerical equivalence.

The [fragment harness](../../tests/harness/famicom_waveform.py) extracts the
packaged waveform fragment and compares its real raster and phase procedures
with the FP64-free SFC candidate on actual Vulkan images. A 1024-by-512
RGBA32F producer is read at the shader's real packed coordinates; 29,590
fragment records matched production output bits and an independently
constructed voltage/gate oracle. They cover every one of the 512
color/level/emphasis combinations at all 12 phase indices and both 256- and
512-pixel source widths, plus four SFC standards, both source heights and
field orders, selected exceptional/active/blanking boundaries, texture-fit
failure and out-of-range samples. The output comparison is RGBA32F before
the production R16 output conversion. The harness supplies vertex-derived
state per fragment, rather than executing the production vertex stage; it is
not a full preset rendering. The oracle models this GPU's binary32 reciprocal
lowering for the voltage division, while candidate-versus-production output
comparison is bit-exact.

Both updated Famicom probes passed the [RetroArch compiler matrix](PSEUDO64_STAGE4_COMPILATION.md#candidate-compiler-matrix).
Famicom timing is restricted to SFC modes; zero carrier and unrelated timing
modes are outside its scope. These are sampled results, not a proof over all
frames, offsets or pixels. The packaged shader still contains FP64 and no
production migration is claimed. In particular, migration must preserve the
chosen gate semantics and resolve backend behavior before making a broader
cross-backend equivalence claim.

### Precomputed subframe field rate

Production `p64_subframe_field_rate` now uses the generated
`timing_profile_subframe_field_rate_bits` lookup for catalog modes with
integral field-clock counts and subframes 1-16. The generated table selects
JSON-derived, separately rounded binary32 rates by mode, selected field clock
and subframe count. Mode zero retains its binary32 legacy rate validation and
multiplication; counts outside 1-16 and non-integral field clocks retain the
general P64 arithmetic fallback.

The RTX 4060 Ti [GPU regression](../../tests/test_vulkan_pseudo64_consumers.py)
compares the production lookup, contract and an independently rounded oracle
for 3,904 documented profile/height/frame/field/subframe records and 48
mode-zero cases. Its coverage assertion verifies all 736 distinct catalog
`(mode, field clocks, subframes)` combinations, including both scan and
field choices where their clocks differ. All matched bit-for-bit. The
[priority audit](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#subframe-field-rate-resolution)
explains why this finite enumeration covers the selected domain.

The existing 9,516-record FrameV/phosphor caller regression also passed with
the precomputed rates substituted; it remains a sampled compute comparison,
not a full-pass or feedback-texture test. The production P64 compute shader
and generated lookup compile and execute on the Vulkan test device with no
FP64 operations in the candidate shader. The previously documented isolated
RetroArch matrix applies to the experimental probe, not to the current
production include; production RetroArch compilation and D3D12 numerical
equivalence remain open.

### Famicom carrier lookup

The [FP64-free lookup](../../tests/experiments/shadercases/integration/pseudo64-famicom-phase.inc)
used by the phase candidate returns the separately rounded carrier bits for
each SFC mode. A focused [GPU regression](../../tests/test_vulkan_pseudo64_consumers.py)
compares all four actual production divisions and lookup results with an
independently JSON-derived binary64 oracle. The finite carrier domain and
selected lower-priority dispositions are described in the
[priority audit](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#famicom-carrier-per-clock-resolution).

For the direct binary32 control, 34,656 cases span all four modes, integer
UI offsets -180 through 180 degrees and 24 first-active-line samples at
height 224, frame/field zero and debug off. The control uses the production
phase function and compares the gate against the original binary64 carrier.
On the RTX 4060 Ti, 300 gate results differ, all in mode 2; for offset -180
and sample 24805 the original gate is 0 and the control gives 11. This is a
compute-buffer arithmetic comparison, not a texture-backed fragment test.

The isolated carrier lookup contains no FP64 SPIR-V and compiled on stable
and nightly RetroArch with Vulkan and Windows D3D12 (4/4). These results
establish the carrier lookup on the finite intended domain, not complete
phase, gate or waveform acceptance, and D3D12 numerical execution was not
tested.

The fragment experiment currently recalculates profile phase and geometry per
fragment. The scaled-product helper has bounded 24-bit product and
normalization loops and up to 52 quotient iterations; the new subtraction
adds at most 56 alignment and 56 normalization shifts, and the fractional
conversion adds at most 53 normalization and 23 mantissa steps. These bounds
exclude the stage 1 phase and geometry-search work and are not real-pass
timings; moving shared work out of fragments is a migration/performance task.
