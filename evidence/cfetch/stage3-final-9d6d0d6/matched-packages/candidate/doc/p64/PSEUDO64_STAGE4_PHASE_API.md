# Pseudo-FP64 Stage 4: Phase API

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and [PSEUDO64_STAGE4_API.md](PSEUDO64_STAGE4_API.md).
Historical proposals; see [current status](FP32X_API_IMPLEMENTATION_PLAN.md).

### Current initial-phase path

The production contract now uses the unsigned-32 modular and FP32 method in
[`phase.inc`](../../shaders/include/phase.inc). Its supported receiver domain,
numerical and discrete-gate evidence, and remaining acceptance are recorded
in the [production disposition](PSEUDO64_STAGE4_FIELD_PHASE.md#production-initial-phase-disposition).
The P64 implementation below remains as a test/reference API and is no longer
the production initial-phase path.

### Historical bounded P64 profile path

`shaders/include/p64-phase.inc` routes catalog modes through the integer-limb
and FP32-expansion implementation in `p64-phase-fast.inc`. The former production
`contract_initial_subcarrier_phase_frac` adapter used this phase API.
Generated field-clock numerators and
denominators are now `uvec4` integer records; carrier ticks and pixel ratios
remain tagged integer lookups. The unused generated FP64 raster-position
function and duplicate FP64 profile clock/ratio adapters are removed.

The path is bounded to the current catalog: field-clock fractions must be
integral, generated initial phase offsets must be zero, and the shared
`PHASE_ZERO` parameter is bounded to `[-180, 180]` degrees. The generator
rejects fractional field clocks or nonzero generated phase offsets instead of
emitting values the fast API cannot represent. Receiver validation, mode-zero
fallback, profile field selection, carrier-zero behavior, frame parity and
the Famicom phase-bin decision remain explicit. Supported offset endpoints
compare circular phase and discrete bin results against the legacy FP64 path.
This is not a general-domain software binary64 phase fallback or full phase
acceptance.

The focused Vulkan suite compares generated-profile and receiver cases with
the test-only legacy FP64 oracle and rational expectations. Synthetic GCD,
overflow, invalid/legacy cases, and Famicom phase gates are covered separately.
The experimental wide-offset suite continues to exercise its distinct
reference candidate; those wider offsets are outside the production parameter
domain.

### Remaining extended-domain phase contract

This heading preserves a historical link. The former proposal described a
general binary64-bit `P64Real` fallback for out-of-catalog phase arithmetic.
It is **not a production option**, whether general or bounded. Supported
inputs that the current non-emulating initial-phase method cannot cover must
be reported as concrete blockers for a user decision; do not silently use
an emulation fallback. Exact multiword integer ticks remain allowed.

The [stage 1 evaluation](PSEUDO64_STAGE1_REPORT.md#findings-and-follow-up)
tested bounded integer field and receiver computations with a three-float
phase expansion on the reference GPU. It did not establish full numerical,
compiler or gate acceptance. For current initial phase and the distinct
accepted Famicom integer gate, see the
[field-phase evidence](PSEUDO64_STAGE4_FIELD_PHASE.md) and
[handoff](FP32X_API_IMPLEMENTATION_PLAN.md).

The following **83** additional references in the former `contract.inc`
umbrella are mapped to these operations. `timing_fractional_clock_phase` is the separately counted
unused removal; ratio lookup and fixed/relative selection at lines 365 and
367 were counted in the profile-integer audit. Explicit operations only are
listed here; implicit expressions remain part of the closing audit.

| Source operation | Lines | Count |
| --- | --- | ---: |
| Decimal ticks, modular add/remainder, GCD, modular multiply and rational phase | 154, 156, 157, 162, 169, 171, 172, 180, 182, 183, 191, 194-196, 198, 205, 207-208, 210-218, 220, 224-226, 228, 232 | 33 |
| Initial and legacy phase calculation and interfaces | 254-256, 258-265, 269-272, 278-279, 282-283, 286, 289-290, 293, 299-301, 307-308, 314-318, 330, 337-343, 347-349, 352, 361 | 46 |
| Field-clock selection, pixel clock and rate calculation | 108, 111, 112, 115 | 4 |

