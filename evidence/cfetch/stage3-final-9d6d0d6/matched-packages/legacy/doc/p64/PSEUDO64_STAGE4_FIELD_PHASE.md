# Pseudo-FP64 Stage 4: Field Rate and Famicom Phase

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).

## Accepted integer Famicom gate

The test-only [integer gate probe](../../tests/experiments/shadercases/integration/famicom-integer-gate.comp)
reduces elapsed clocks and sample indices modulo the carrier period and
computes phase in integer degrees. SFC mode 2 uses 75 degrees per clock;
the other modes use 60. PAL inversion and NTSC/PAL offsets precede the
30-degree gate. The experiment has no 64-bit types or FP64-emulation limbs.

On the RTX 4060 Ti, the [Vulkan regression](../../tests/test_vulkan_pseudo64_consumers.py)
matched an independent JSON-derived rational phase and waveform-decision
oracle in **702,720** records. It covers SFC modes 1-4, heights 224 and 448,
both field selections, frames 0 and 1, every integer UI offset from -180 to
180, 24 active samples on each of the first two active lines, and forced PAL
for NTSC. Frames `2^32-2` and `2^32-1` use five representative offsets.
All 360 degree values and all 1,536 color/emphasis/gate combinations occur.
Each generated even-plus-odd field-clock sum is divisible by its carrier
period, so the tested SFC field residue repeats every two frames.

The user accepted this candidate against the rational phase and discrete
waveform decisions; legacy FP64 gate or bit equivalence is not required.
It is integrated in the packaged shader and passed the isolated four-target
compiler matrix. The historical tests are sampled rather than complete
renders. At the time of this report, D3D12 visual verification remained open;
it was later deemed no longer a Stage 5 gate. D3D12 numerical verification is
out of scope. No current preset uses `famicom-special`;
SFC timing is its documented estimate.

### Migration checkpoint

This is a historical checkpoint, superseded by the integrated integer gate
and subsequent four-target compilation. The former limb implementation's
PAL carrier selector was corrected from
denominator 12 to 24. Focused phase/gate and texture-backed waveform tests
passed on Vulkan. A finer-than-UI-step offset test found 928 gate differences
between production and an experimental path, all outside the supported UI
steps; the timing-texture gate test cannot compile due to an obsolete deskew
signature. These results do not alter the accepted integer contract.

The isolated current Famicom shader passed stable Vulkan, stable D3D12 and
nightly Vulkan. Nightly D3D12 failed because `phase_receiver_quarters`
leaves its `quarters` output incompletely initialized on a return path.
These are compilation checks, not full-preset or D3D numerical tests.

## Production initial-phase disposition

The [initial-phase contract](../../shaders/include/contract-phase.inc) now calls
[`phase.inc`](../../shaders/include/phase.inc), not the P64 phase API. It
reduces the field clock/carrier ratio with unsigned 32-bit modular arithmetic
before composing the bounded phase and degree offset in FP32. Multiplication
uses modular doubling and addition without overflowing 32 bits; no generated
phase table is required. The former scalar sample-geometry helper was also
separated from the P64 width API.

The path covers the generated integral field clocks and profile carrier ratios
for all 23 catalog modes, the full `uint` frame counter, both field selections,
and `PHASE_ZERO` from -180 to 180 degrees in the UI's one-degree steps. Profile
carrier ticks are converted exactly to quarter-Hz units when needed. Receiver
overrides must be positive quarter-Hz values below 11 MHz, encoded as integral
decimal limbs, whose reduced carrier/pixel ratio fits unsigned 32-bit numerator
and denominator; unsupported values return NaN.
The PAL-M and PAL-N overrides handled by the legacy receiver branch are
covered. Arbitrary finer decimal receiver limbs and fractional field clocks
are not covered; the current region selector follows the profile carrier.
Timing profile 0 remains outside acceptance scope.

On the RTX 4060 Ti, **130,592** Vulkan records covered every integer UI offset
for each generated mode/scan/field at frames 0, 1, 3 and `2^32-1`, plus both
PAL receiver overrides at ten representative offsets and frames 1 and
`2^32-1`. The two PC Engine interlaced scans are not defined by the timing
JSON and were omitted. There were no invalid results in this corpus. The
largest circular error was **0.000064095°** against the exact rational oracle
and **0.000064373°** against the test-only FP64 shader. Binary32 output bits
differed from FP64 in 37,071 cases; the one-degree phase acceptance does not
require bit identity.

The real Famicom carrier and gate expressions were then exercised on
**2,079,360** records using **34,656** initial-phase states: all four SFC
standards, both supported heights and field selections, frames 0, 1, 2, 3, 7
and `2^32-1`, and every integer UI offset. The cases covered the first two
active lines, a full 24-clock residue period, and forced PAL for NTSC.
No gate decisions differed from the independent former-FP64 initial-phase
reference. These are sampled Vulkan results, not full-field or cross-backend
numerical acceptance.

For comparison, a CPU binary32 simulation of direct elapsed-clock multiplication
reaches **180°** circular error at PSX NTSC progressive frame 75: the exact
phase is zero while separately rounded FP32 produces one half-cycle. That
rejects this direct control, not every possible lower-priority alternative.
The maintained tests cover profile and receiver cases, overflow-safe modular
multiplication, invalid inputs, the PSX example and production Famicom gates.

Isolated Famicom-special and Sys-YBR/YC presets passed stable Vulkan, stable
D3D12 and Nightly Vulkan. Both failed Nightly D3D12 with `No HLSL with tables`;
RSLC reported that only its SPIR-V destination accepts `double`. Logs are in
`var/retroarch-test-logs/run-2xr5vp14` and `run-mks7aho6`. This separate
native-FP64 barrier and full-preset/render acceptance remain open.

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
numerical equivalence. This limb-based candidate and its gate semantics are
historical; the accepted integer gate above supersedes them for production.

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

For generated field-rate and carrier tables, see [field lookups](PSEUDO64_STAGE4_FIELD_LOOKUPS.md).
