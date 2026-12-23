# RetroArch nightly compiler compatibility

## Scope and status

On December 21, 2026, targeted compilation tests used RetroArch 1.22.2
nightly, Git `9561845`, with RSLC, Vulkan, and Windows D3D12. Tests selected
one preset at a time; they did not cover every shader or preset. Compilation
smoke tests do not establish numerical or visual correctness.

The PC Engine `pceav-send` consumer preset failed on nightly Vulkan with
multiple two-channel format lookup errors and then failed to compile
`send-timing.slang` because RSLC rejected `dvec4`. The test used configured
SFC content to exercise compilation, not to validate PC Engine rendering.
The failures below are separate: fixing one does not establish that the others
are fixed.

## Two-channel format lookup

**Observed:** Nightly Vulkan and D3D12 reported
`Failed to find format "R16G16_SFLOAT"` for the `display-cv.slang` harness.
Stable Vulkan accepted the same format in that harness. The production
`pceav-send` smoke test reported five such errors before shader compilation.
The format lookup error can cause an unintended render-target format even when
the shader itself compiles.

**Cause:** In RetroArch Git `9561845`,
[`glslang_find_format`](https://github.com/libretro/RetroArch/blob/9561845/gfx/drivers_shader/glslang_util.c#L1133)
checks `fmt[5]` for the underscore in `R16G16_*`; the underscore is at index
6. The `R32G32_*` branch has the same indexing defect. Fifteen source
`.slang` files declared `R16G16_SFLOAT` at the time of this investigation;
this is a count of declarations, not a complete count of affected presets.

**Candidates:** Correct both lookup branches in RetroArch and add tests for
valid and invalid two-channel formats. Retest both graphics drivers and verify
the actual render-target format. Replacing two-channel formats with
four-channel formats could avoid this lookup but increases resource usage and
requires separate behavioral validation; it has not been adopted.

[RetroArch #20365](https://github.com/libretro/RetroArch/issues/20365) tracks
the defect; [PR #20366](https://github.com/libretro/RetroArch/pull/20366)
corrects both index checks. Focused Windows regression tests cover the affected
two-channel formats and adjacent four-channel formats; the fix has not yet
been validated in a running RetroArch build on Vulkan or D3D12. The compilation
harness reports the exact nightly format diagnostic as an expected failure;
other errors still fail the case, even if they may be consequences.

## RSLC double-vector types

**Observed:** Nightly Vulkan rejected the vertex stage of `send-timing.slang`
with `expected a type, got dvec4` in generated `timing-profiles.inc`.
The standalone `frameh.slang` harness failed at the same declaration.

**Scope:** [`generate_timing_profiles.py`](../scripts/generate_timing_profiles.py)
emits double-vector field-clock numerators and denominators and a `dvec2`
pixel ratio. The profile contract and its consumers depend on these values.
The observed first error establishes that `dvec4` is rejected in this build;
it does not establish that replacing only that declaration will compile the
rest of the shader.

**Priority:** Replace the double vectors with scalar `double` values. Field
clock numerators and denominators each contain progressive/interlaced and
even/odd values; select the required values without narrowing them. Represent
the pixel-clock ratio's numerator and denominator as separate scalars. Update
the generator, its IDE declarations, the contract, and `famicom-special`
together, preserving the existing invalid-mode behavior and arithmetic order.
The exact scalar interface remains to be determined.

Validate profile-derived field durations and phase boundaries, including both
scan modes, field parities, fixed clocks, and fractional ratios. Then compile
individual affected shaders on stable and nightly Vulkan, one preset at a
time. Compilation alone does not establish numerical equivalence. Changes to
RSLC or compiler fallback are not being considered for this blocker now.

## RSLC D3D12 double output

**Observed:** The `display-ybr-filter.slang` harness reached RSLC on nightly
D3D12, but reported `only the SPIR-V destination takes double` followed by
`No HLSL with tables ... nothing else prints it`. This is a failure to provide
the HLSL and reflection tables required by that path, not proof that the
shader's double arithmetic is numerically correct on D3D12.

**Scope:** Shaders that genuinely require double precision remain blocked on
this tested RSLC HLSL path. Float-only users of the timing texture can avoid
unnecessary double declarations by including
[`timing-send-read.inc`](../shaders/include/timing-send-read.inc). After that
split, targeted nightly D3D12 harnesses for `framev`, `phosphor-trichrome`,
and the then-named `send-display-setup` (now `send-display-setup-yc`) passed
using RSLC's HLSL and tables directly.

**Direction:** Preserve the required precision using shader-side arithmetic
that RSLC can translate to HLSL. Changes to RSLC's double support and a
glslang/SPIRV-Cross fallback are not being considered.

### Stitched singles

A high/low pair of binary32 values can carry roughly 48 significant bits, but
is not a general binary64 replacement. For example, splitting the valid width
`0x1.0000008000008p+0` into a nearest binary32 high part and a binary32
residual loses `2^-49`. The current
[`frame-width-transport.inc`](../shaders/include/frame-width-transport.inc)
uses three floats to retain binary64 width bits over its documented range.
Keeping those three components without reconstructing a `double` is a possible
starting point, but preserving their storage bits alone does not implement
addition, multiplication, division, comparison, `floor`, or `ceil`.

Exact boundaries matter: the profile-derived SFC PAL CPU reference gives
line 237's boundary as 486086 with a binary64 width and 486087 with a
binary32 width. For line 234, narrowing the product changes the boundary
from 479934 to 479933. These are CPU reference results, not GPU validation.
Any expansion arithmetic must preserve boundary decisions and the existing
binary64 rounding behavior where that behavior is part of the contract.

Error-free float transforms depend on compiler and hardware behavior. In the
tested RetroArch revision, RSLC's
[HLSL emitter](https://github.com/libretro/RetroArch/blob/9561845/libretro-common/gfx/shaders/rslc_emit.c)
translates GLSL `fma` to HLSL `mad`; Microsoft documents that
[`mad` need not be fused](https://learn.microsoft.com/en-us/windows/win32/direct3dhlsl/mad).
An algorithm requiring a fused residual therefore cannot assume `fma` is
exact on this path. Reassociation, contraction, and subnormal handling also
require verification on the actual compiler and GPU. Two-float arithmetic is
not established as sufficient, and three-float arithmetic is not automatically
equivalent to IEEE binary64.

### Other shader-side approaches

- **Bounded integer or rational arithmetic:** Use multiple 32-bit limbs for
  exact field-clock and phase calculations, and compute raster boundary
  decisions from bounded integer representations where feasible. This avoids
  float reassociation for those operations, but is a larger rewrite and must
  reproduce the existing rounding and invalid-input behavior, not merely an
  idealized rational result. RSLC's tested HLSL emitter rejects GLSL
  `umulExtended`, so limb multiplication cannot assume that builtin works.
- **Operation-specific decomposition:** Carry a split width or local residual
  through the critical raster and resampling calculations, using floats only
  after a bounded precision analysis. This may cost less than a general
  software floating-point implementation but needs proofs and boundary tests
  for each use; an unchecked float downgrade is not sufficient.
- **Software binary64:** Emulate the necessary double operations with integer
  limbs if preserving binary64 semantics cannot be achieved more narrowly.
  This has the broadest potential coverage but substantial implementation and
  performance costs; it has not been prototyped.

The changes affect generated profile math, timing sends, raster mapping, and
display sampling, not just the texture representation. Start with a focused
precision prototype for frame-width boundary and phase operations, compare
against independent profile-derived references and the existing binary64
behavior, then test actual shader results and compilation on stable and
nightly Vulkan and Windows D3D12. Generalize bounded work and invocation
frequency before choosing a representation; production-pass timing is not an
evaluation requirement. No complete replacement has been validated on the
RSLC D3D12 path.

### Profile-derived width producer

The test-only [limb producer](../tests/experiments/shadercases/integration/pseudo64-profile-width.inc)
now constructs working/output width components on the GPU from a
JSON-derived profile catalog and feeds them directly to the uniform raster
prototype. On the RTX 4060 Ti, 5,914 sampled cases had zero candidate/FP64
width or classification differences, zero unequal reconstructions among
5,757 in-range widths, and zero differences among 5,624 eligible start/end
pairs below `2^24`. The candidate SPIR-V has no FP64. The gradual-underflow
oracle disagreed with both GPU paths for 72 positive-subnormal rate cases;
other implementations' behavior remains open. Additional synthetic division
and packing studies matched their GPU FP64 and exact oracles in 16,849 and
20,107 cases respectively. A separate subnormal study confirmed the observed
input flushing in the sampled Vulkan wrappers, not a cross-driver guarantee.

The isolated generated-profile width probe passed individual live stable and
nightly Vulkan and Windows D3D12 compilation tests. Nightly D3D12 reported
RSLC with its HLSL and tables directly; these tests do not establish D3D
numerical behavior.

### Profile-derived nonuniform geometry

The test-only [geometry candidate](../tests/experiments/shadercases/integration/pseudo64-profile-raster.inc)
matched FP64 production boundaries and positions in 16,422 sampled profile
cases on the RTX 4060 Ti, within its documented bounded domain. Its isolated
[fragment probe](../tests/experiments/shadercases/integration/pseudo64-profile-geometry.slang)
compiled on stable and nightly Vulkan and Windows D3D12; nightly D3D12 used
RSLC's HLSL and tables directly. This does not establish D3D numerical
correctness or production migration readiness. A real Vulkan RGBA32F
texture test now feeds the candidate width and descriptor into an FP64-free
fragment consumer. An isolated texture-consumer probe also compiled on all
four targets. A sampled discrete phase gate can change with tiny phase changes
or contraction, and an isolated candidate fragment pass was substantially
slower than FP64 on the tested GPU. See the
[stage 3 report](p64/PSEUDO64_STAGE3_REPORT.md)
for limits and remaining work.
Isolated dispatch timings were close and noisy, not evidence of real-pass
performance. Exact counts, arithmetic bounds, limitations, and next steps are
in the [stage 2 report](p64/PSEUDO64_STAGE2_REPORT.md#implementation-feedback).
Full-domain geometry, all texture consumers, and a complete production
replacement remain unvalidated.

### Other consumer precision

Stage 4's profile-derived Vulkan study found sample-index, nearest-sample,
deskew and field-length differences in a simple FP32 control. Even a nominal
2:1 display ratio can cross an integer boundary because production rounds the
multiply and division separately. A bounded FP64-free uniform-field length
candidate matched the sampled production path. A bounded physical deskew
candidate also matched standalone and profile-derived Vulkan cases and five
sampled-texture cases; its focused probe compiled on stable and nightly Vulkan
and Windows D3D12. It now also covers below-one starts, including a targeted
1 kHz width-record texture override. Other consumers and D3D numerical
execution remain open. A separate bounded fractional-clock clamp-window
candidate matched 45,871 production/oracle Vulkan records and compiled in
focused stable/nightly Vulkan and Windows D3D12 probes; it does not cover the
full profile-driven consumer. A bounded two-line RGBA32F sample/tap/read
comparison now also matches production bit-for-bit on Vulkan. See the
[stage 4 report](p64/PSEUDO64_STAGE4_REPORT.md).

### Initial GPU prototype: uniform raster boundaries

The remaining evaluation work is tracked in the separate
[pseudo-FP64 evaluation plan](p64/PSEUDO64_EVALUATION_PLAN.md).

The test-only [FP32 expansion](../tests/experiments/shadercases/integration/pseudo64-raster.inc)
computes the start of a uniform raster line from the existing three-float
width encoding. It uses compensated float arithmetic without `fma`; one variant
also accounts for binary64 product rounding before `ceil`. It is not production
shader code, a general binary64 implementation, or an implementation of the
full profile raster procedure.

On an NVIDIA RTX 4060 Ti, the
[experiment](../tests/experiments/harness/pseudo64_raster_experiment.py) compared GPU
results with the current FP64 `raster_line_range` uniform branch and an
independent rational oracle. Its 23,916 cases comprise 19,683 profile-derived
width/line combinations, 137 adversarial boundary cases, and 4,096 seeded
cases. Profile widths use the production working-width contract's binary64
pixel clock; the uniform branch is used for the differential comparison even
when a profile's actual raster is not uniform. The tested starts are below
`2^24`. The candidate SPIR-V was checked to contain no FP64 types or capability.

| Candidate | Boundaries differing from GPU FP64 | Maximum difference |
| --- | ---: | ---: |
| Width narrowed to one float | 209 | 1 sample |
| Two-float expansion | 31 | 1 sample |
| Three-float expansion, without binary64 product rounding | 74 | 1 sample |
| Three-float expansion, with rounding correction | 0 | 0 samples |

These are sample counts, not a proof of equivalence or an error-rate estimate
for real content. The two-float input loses width bits in 15,498 of these
cases, even though its 31 observed boundary errors were all in adversarial
cases. For width `0x1.02aaaaaaaaaaap+5` at line 3, the two-float candidate
returns 98 while FP64 returns 97. The uncorrected three-float candidate
instead tracks the exact product of the *rounded binary64 width*: for width
`0x1.fc71c71c71c72p+10` at line 9 it returns 18305, while the FP64 product
rounds to the integer 18304 before `ceil`. These are reference distinctions,
not by themselves evidence of a shader bug.

Separately, 19,683 first-field progressive cases exercised the actual generated
profile descriptor, `contract_working_frame_width`, and `raster_line_range`,
including alternating line clocks. They agreed with the exact profile-clock
boundary oracle on this GPU. This checks the existing FP64 path, not the
experimental replacement for the nonuniform profile path.

A single-pass [compilation probe](../tests/experiments/shadercases/integration/pseudo64-raster.slang)
compiled on RetroArch 1.22.2 nightly Git `9561845` and stable Git `69a4f0e`,
on both Vulkan and Windows D3D12. The nightly D3D12 log confirms RSLC and its
HLSL/tables path. This establishes only compilation of the isolated
float-only probe, not that RSLC preserves its numerical assumptions or that D3D
executes it correctly.

### Initial GPU prototype: phase modular multiplication

A separate test-only [integer-limb prototype](../tests/experiments/shadercases/unit/pseudo64-mod.inc)
uses pairs of 32-bit unsigned integers for modular multiplication, without
`double` or `umulExtended`. On the same Vulkan GPU,
[`pseudo64_phase_experiment.py`](../tests/experiments/harness/pseudo64_phase_experiment.py)
compared the production FP64 `timing_multiply_mod` and the limb implementation
against exact host integer arithmetic. Both matched all 2,028 cases: 704
profile-derived operand cases, 300 boundary cases, and 1,024 seeded cases,
with operands below `2^53` and positive modulus below `2^53`. The candidate
SPIR-V contains no FP64 capability or type.

The isolated [limb compilation probe](../tests/experiments/shadercases/unit/pseudo64-mod.slang)
also compiled on nightly D3D12 with RSLC's HLSL/tables path. This tests a
building block, not the complete phase procedure, and does not establish D3D
numerical behavior. Its bounded loops have not been performance-tested.

### Initial GPU prototype: profile field phase

The original test-only [integer-field phase candidate](../tests/experiments/shadercases/integration/pseudo64-field-phase.inc)
composed the limb primitive and rounded the resulting phase ratio to binary32.
Its inputs were supplied independently from the timing-profile JSON. It handled
integer field clocks, the profile carrier, and zero initial phase; it was not
the complete production procedure.

On the RTX 4060 Ti, the
[experiment](../tests/experiments/harness/pseudo64_field_phase_experiment.py) compared
1,496 cases with the actual GPU `contract_initial_subcarrier_phase_frac` and an
exact rational oracle rounded directly to binary32. Cases cover progressive and
interlaced clocks explicitly present in the JSON, both field-order inputs,
frame-count boundaries through `2^32 - 1`, and eight additional counts from
seed 7411. The raw JSON does not specify interlaced field clocks for the two PC
Engine modes, so those scans were omitted rather than inferred.

The candidate matched the oracle's binary32 bits in every case; the FP64
contract matched numerically in every case. In the first wrapper, which passed
literal zero as the phase offset, the FP64 contract returned negative zero in
all 68 zero-carrier Neo Geo MVS cases while the oracle and candidate returned
positive zero. After changing the wrapper to pass zero from the input buffer,
the same GPU returned positive zero for those cases. This demonstrates that
the observed sign is sensitive to the compiled wrapper; neither sign should be
assumed as a cross-compiler bitwise contract. Both paths had maximum circular
error of approximately `2.98e-8` cycles against the exact rational phase,
due to binary32 output. These samples do not establish equivalence for
untested inputs or devices.

The current in-tree consumers treat the phase numerically: the zero-carrier
YC and YC3 modulators and the trace carrier short-circuit without using it,
and the decoder's color-lock path bypasses chroma when the system carrier is
zero. The Famicom and nonzero-carrier paths add or wrap the phase rather than
testing its sign bit. A Vulkan regression compares the actual modulation,
trace-carrier, and `carrier_phase` helpers for both signed zeros at four sample
indices with zero and nonzero carriers; their tested outputs were numerically
equal. Thus preserving the zero sign is not necessary for the reviewed in-tree
numerical behavior. The timing send writes phase to an
`R32G32B32A32_SFLOAT` record, so a raw bit observer could distinguish the signs
if preserved by the graphics path; texture transport and third-party
consumers were not tested. Numerical behavior on GPUs other than the RTX 4060
Ti evaluation reference and D3D execution are outside this evaluation; focused
D3D compilation is a separate compatibility check. No production change is
needed solely to reproduce the observed sign.

For receiver overrides, a separate 880-case experiment supplied PAL-M and
PAL-N carrier values to the real FP64 contract. It supplied independently
reduced JSON-derived ratios to the limb candidate, including fixed-clock and
zero-carrier profiles. Both matched the exact rational oracle's binary32 bits
in all cases; maximum circular error was approximately `2.96e-8` cycles.
This initial experiment supplied those reduced ratios on the host; the later
generated-profile experiment below constructs them on the GPU.

As a control, 880 nonzero-offset cases added the offset only *after* rounding
the limb phase to binary32. This naive approach differed from the FP64 GPU
output in 135 cases; its maximum circular error against the rational oracle
was approximately `7.95e-8` cycles. Both implementations also returned
`1.0` where the exact wrapped oracle returns `0.0` in 14 cases; those are
equal as normalized phase, though their floating-point bits differ. The
rounded-first control is not a proposed replacement: phase and offset must be
combined with sufficient precision before the final rounding and wrap.

The original candidate SPIR-V has no FP64 type or capability. Its
[single-pass compilation probe](../tests/experiments/shadercases/integration/pseudo64-field-phase.slang)
passed nightly and stable D3D12; the nightly log confirms RSLC and its direct
HLSL/tables path. This does not test D3D numerical execution. Fractional field
clocks, GPU-side receiver-ratio construction, nonzero offsets, invalid inputs,
profile production, other shader stages, and performance were outside that
original probe.

### Generated-profile phase experiment

The current test-only [profile procedure](../tests/experiments/shadercases/integration/pseudo64-profile-phase.inc)
uses a JSON-derived generated GPU lookup, integer limbs, receiver decimal-tick
conversion, GCD cancellation and checked products. The host-provided
clock/ratio slots are poisoned in this path. A three-float expansion combines
the residue and offset before final rounding; a special integer path handles
tiny normal offsets when the phase is zero. Finite offsets are normalized
modulo 360 degrees to `[-180, 180]`. Its SPIR-V has no FP64 types or
capability. This is a new test representation, not a production profile
generator replacement, and it supports only integral field clocks.

On the RTX 4060 Ti, Vulkan API 1.4.357, the generated-profile experiment
compared the actual FP64 contract and candidate with a JSON-derived exact
rational oracle. The cases include supported JSON scan modes, both field-order
inputs, frame counts up to `2^32 - 1`, offsets within `[-720, 720]`, and
receiver overrides. Counts below are samples, not error rates or proofs.

| Cases | Count | Candidate bit differences vs oracle | Candidate bit differences vs FP64 |
| --- | ---: | ---: | ---: |
| Profile carrier, zero offset | 1,496 | 0 | 0 |
| PAL-M/PAL-N receiver override, zero offset | 880 | 0 | 0 |
| Fixed nonzero offsets | 880 | 0 | 14 |
| Wrap-adjacent offsets, seed 9202 | 708 | 63 | 92 |
| Seeded offsets, seed 9202 | 4,096 | 0 | 0 |
| Seeded receiver overrides and offsets, seed 29017 | 1,024 | 0 | 0 |
| Full-range finite offsets, seed 54021; normalized FP64 | 2,048 | 20 | 15 |

All 63 candidate/oracle bit differences in the wrap-adjacent sample were
`0.0` versus `1.0`, which are equal as normalized phase. Maximum circular
error across the table was approximately
`2.98e-8` cycles. The FP64 result itself differs from the exact oracle in
13 non-wrap cases in the wrap-adjacent sample. A separate cancellation
regression for Neo Geo AES PAL progressive, frame `3338865849`, odd field,
offset `-29.88070297241211` yielded exact/candidate `0x2da4be8d` versus FP64
`0x2da4be8b` on this GPU. More accurate agreement with the physical oracle is
not the same as reproducing the current FP64 bits.

The full-range sample includes both signs, values around 180 and 360 degrees,
large exponents and the largest finite binary32 value. Its maximum circular
error versus the exact oracle was `2.99e-8` cycles, and versus the FP64
procedure with an independently normalized offset was `1.47e-39` cycles;
both are below the one-degree (`1/360` cycle) acceptance limit. Four of its
20 candidate/oracle bit differences were circularly equivalent zero/one.
The measured comparison is not an exhaustive proof. The report classifies
zero and one as the same phase while retaining their bits as diagnostics.

The existing FP64 procedure does not normalize first: in the same full-range
sample it differed from the candidate in 746 bit patterns, with maximum
circular difference of 180 degrees. For Mega Drive PAL 320 interlaced, frame
3, field-odd input 0, offset bits `0xf714fe6c` normalize to zero; the old
FP64 result is `0x00000000`, while the normalized candidate and exact oracle
give `0x3f000000`. FP64 loses the half-cycle when adding the huge offset.
Normalization therefore corrects existing extreme-input behavior: unwrapped
stored phase was not intended, and offsets differing by whole turns represent
the same physical phase. The shared UI now uses `-180..180` degrees. No
automatic preset migration is required because no forward-compatible presets
from an official release exist.

The production `carrier_phase` helper now maps the full-cycle endpoint to zero
before adding the sample phase. Without this correction, a Vulkan test of the
production YC/YC3 and trace helpers observed endpoint-dependent differences of
up to `7.31e-7` in their outputs. The same tests now produce numerically
identical results for both endpoints. This covers the actual helpers, not
texture-backed transport or a complete preset chain.

For tiny normal input `0x00800000` at zero phase, the initial expansion lost
the subnormal result; the new integer branch reproduces FP64 and the oracle
(`0x00005b06`) in the focused Vulkan regression. On this GPU, subnormal input
`0x00000167` instead produced zero from both shader paths while the exact
oracle gives `0x00000001`; other devices and float controls remain untested.
Invalid modes, receiver components, clock ratios and overflow have focused
comparisons with the production procedure; malformed generated field-clock
data and all invalid paths are not exhaustively covered.

An earlier version of this generated-profile probe passed individual nightly
and stable Vulkan and D3D12 compilation tests. The nightly D3D12 log
`var/retroarch-test-logs/run-pq77ecq0/0001-nightly-d3d12.log` confirms RSLC's
direct HLSL/tables path. The current normalization and tiny-offset branches
were added afterward: the revised probe is staged but has **not** been compiled
in RetroArch.
Neither version has been numerically executed on D3D.

Vulkan timestamp queries measured 1,024-invocation compute dispatches after
two warmups, with five samples each. Median FP64 versus candidate times were
167.232 versus 61.760 microseconds for profile carriers, 312.064 versus
273.248 microseconds for receiver overrides, and 587.136 versus 331.840
microseconds for a synthetic 55-step Fibonacci GCD. A largest-finite binary32
offset measured 172.896 versus 59.648 microseconds, exercising normalization;
the unnormalized FP64 path does not necessarily produce equivalent results for
such an offset. Each run used a separate
process/pipeline; timestamps cover dispatch, not host setup. These are not
real-pass costs, general device comparisons, or worst-case guarantees.

**Initial assessment (historical):** A rounding-aware three-float approach is promising for this
bounded uniform operation, and integer limbs are promising for the tested phase
primitive, but neither is a demonstrated resolution to the D3D12 blocker. The
raster experiment obtains its three input components using the existing FP64
packing shader; a double-free producer is still needed. Profile clock division,
nonuniform rasters, positions, production phase normalization, timing sends,
texture-backed procedures, and D3D numerical behavior were then unvalidated.
See the later stage reports above for subsequent progress. In particular,
Vulkan `precise`/`NoContraction` behavior
does not establish that RSLC's emitted HLSL preserves the same operations.

Run the GPU measurement using the Vulkan SDK prerequisites in
[`CONTRIBUTING.md`](../CONTRIBUTING.md#vulkan-shader-execution-tests):

```text
python tests/experiments/harness/pseudo64_raster_experiment.py
python tests/experiments/harness/pseudo64_phase_experiment.py
python tests/experiments/harness/pseudo64_field_phase_experiment.py --generated-profiles
python tests/experiments/harness/pseudo64_field_phase_experiment.py --benchmark
```

For the isolated RetroArch probe, first run the same command with
`--prepare-retroarch`, then run one release/driver at a time:

```text
python tests/harness/compile-retroarch.py --portable-config var/pseudo64-compilation/experiments/retroarch.json --system sfc --preset aaa-generic-pseudo64-raster.slangp --release nightly --driver d3d12
```

Use `pseudo64_phase_experiment.py --prepare-retroarch` and the resulting
`var/pseudo64-phase-compilation/experiments/retroarch.json` and
`aaa-generic-pseudo64-mod.slangp` to compile the limb probe separately.
For the generated-profile phase probe, use
`pseudo64_field_phase_experiment.py --prepare-retroarch --generated-profiles`
and select the printed content-addressed configuration and preset.

## Double rounding precision risk

Earlier offline D3DCompile investigation found `floor(double)` lowering
through float conversion and precision-loss warnings for `ceil(double)`.
This is a numerical correctness risk, not the cause of the RSLC HLSL failure
above. It has not been revalidated on the new RSLC D3D path, which currently
cannot emit HLSL for the double-using shader.

Frame-width and boundary calculations can be sensitive to binary32 rounding.
[`frame_width_precision_reference.py`](../tools/frame_width_precision_reference.py)
provides a profile-derived SFC PAL reference and CPU experiment; it does not
validate shader translation or GPU results. Investigate range-checked exact
rounding or another precision-preserving implementation, and compare actual
GPU results against independent profile-derived boundary cases before relying
on it. Do not replace doubles with floats merely to make compilation pass.

## Already addressed during investigation

- RSLC Vulkan rejected `isinf(double)`. The positive finite width check now uses
  a comparison with the binary64 maximum in
  [`frame-width-transport.inc`](../shaders/include/frame-width-transport.inc).
  The `display-ybr-filter` harness subsequently passed nightly Vulkan and
  stable Vulkan and D3D12 compilation checks.
- The float-only timing reader split avoids importing double declarations into
  consumers that do not need them, without narrowing the transported width.
  The full timing interface remains available to double-using consumers.

These are compilation results, not proof of GPU numerical equivalence.

## Reproduction and follow-up

Configure local RetroArch installations and use the single-shader workflow in
[`CONTRIBUTING.md`](../CONTRIBUTING.md#single-shader-compilation). Generate
and run one harness at a time, selecting the relevant release and driver.
Useful targets are `display-cv.slang` for format lookup, `send-timing.slang`
for double-vector parsing, and `display-ybr-filter.slang` for D3D12 double
output. Use a regular preset compilation test separately for integration.
After fixes, check both the reported errors and the actual selected output
formats, then validate numerical behavior on the target GPU.

Representative local logs from this investigation are retained under
`var/retroarch-test-logs/`: `run-0dmv2t0b` (nightly Vulkan format),
`run-72_wunw6` (nightly D3D12 format), `run-ywgq5n_4` (production Vulkan
preset), and `run-9xsjh57s` (nightly D3D12 double output). These are local
development artifacts, not distributed test fixtures.
