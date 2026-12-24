# Pseudo-FP64 Stage 4: Phase API

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and [PSEUDO64_STAGE4_API.md](PSEUDO64_STAGE4_API.md).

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

For domains outside the bounded catalog, a general fallback would use the
same low/high binary64-bit layout as `P64Width`, but expose a distinct
`P64Real` type so exact intermediate arithmetic is not confused with width
semantics. A `P64Real` value can represent all finite binary64 values, signed
zeros, infinities and NaNs. The following broader operations remain
unimplemented for phase:

- exact binary32-to-binary64 promotion and binary64 constants; compare with
  unordered NaN behavior and preserve sign/classification;
- separately rounded binary64 addition, subtraction, multiplication and
  division, with normalization, guard/round/sticky bits, ties-to-even,
  subnormal and overflow handling; long division is bounded by the significand
  and rounding bits;
- binary64 `floor`, `ceil` and `fract` in their original order, and conversion to
  binary32 with the specified rounding. Each source operation remains a
  separate operation; do not silently fuse or reassociate it.

Special-value handling must reproduce the relevant production decisions,
including invalid ratio/receiver rejection and NaN classification. Match the
reference device's observed subnormal-input behavior or explicitly resolve
that supported-input policy before acceptance. The fallback's handling of
compiler contraction, exceptional cases and its full domain remains
unvalidated; it is a defined implementation strategy, not an implemented
or accepted library.

`p64_initial_subcarrier_phase_frac` takes mode, source height, frame count,
field selection, phase offset and receiver parts, returning binary32. Its
semantic path preserves frame-zero anchoring, mode-zero fallback, profile
and field-order validation, receiver overrides and carrier-zero behavior.
For discrete gates it must preserve the production gate decision, not just
the one-degree phase bound. The existing bounded integer/expansion candidate
can be selected only where it satisfies the consumer's contract; otherwise
the exact fallback evaluates the source sequence. Normalizing previously
unnormalized offsets is a separate behavior decision, not an automatic
consequence of changing representation.

| Internal method | Concrete fallback |
| --- | --- |
| `p64_decimal_ticks` | Convert the validated binary32 integer parts exactly, multiply by 100000000000 and 100000 and add with bounded limbs; values are below `2^53`. |
| `p64_add_mod` | Keep the original conditional subtraction and addition on exact bounded integer residues; preserve its precondition and comparisons. |
| `p64_remainder` | Evaluate the original rounded division, `floor`, multiplication, subtraction and two correction comparisons with `P64Real`. Do not assume mathematical integer remainder always equals the rounded source sequence. |
| `p64_gcd` / `p64_multiply_mod` | Retain the 80- and 53-iteration bounds, branch order and `p64_remainder`/`p64_add_mod` calls; use the tested integer implementations only on domains where they reproduce the required decisions. |
| `p64_rational_clock_phase` | Preserve the 53-step quotient/remainder loop and each binary64 division, addition and final conversion via the general fallback. Fractional field-clock inputs are not covered by the stage 1 optimized candidate. |
| `p64_initial_subcarrier_phase_frac` | Preserve the source validation and each ratio, modular, fractional-phase and final offset operation; translate generated profile values through the tagged contract above. Use exact fallback intermediates for the general supported path. |
| `contract_subframe_field_rate` | Uses the generated lookup for catalog modes and supported subframe counts 1-16. The former P64 fallback and profile-0 legacy-rate input are removed; unsupported generated-mode counts return NaN. |

The [stage 1 evaluation](PSEUDO64_STAGE1_REPORT.md#findings-and-follow-up)
tested bounded integer field and receiver computations with a three-float
phase expansion on the reference GPU, but not every fallback operation or
fractional field-clock path. Focused GPU tests also cover invalid/legacy
inputs, long GCD and overflow, and modular limb boundaries. These establish
useful components and a concrete fallback plan, not full numerical,
compiler or gate acceptance. The bounded catalog initial-phase path combines
priority-5 integer/modular arithmetic and a compensated float expansion, so
its composite candidate is provisionally priority 5. Lower-priority
representatives are **Deferred**; the distinct Famicom carrier-product phase
candidate and extended-domain fallback are tracked separately in the
[operation map](PSEUDO64_STAGE4_MAPPING.md).

The following **83** additional `contract.inc` reference lines are mapped to
these operations. `timing_fractional_clock_phase` is the separately counted
unused removal; ratio lookup and fixed/relative selection at lines 365 and
367 were counted in the profile-integer audit. Explicit operations only are
listed here; implicit expressions remain part of the closing audit.

| Source operation | Lines | Count |
| --- | --- | ---: |
| Decimal ticks, modular add/remainder, GCD, modular multiply and rational phase | 154, 156, 157, 162, 169, 171, 172, 180, 182, 183, 191, 194-196, 198, 205, 207-208, 210-218, 220, 224-226, 228, 232 | 33 |
| Initial and legacy phase calculation and interfaces | 254-256, 258-265, 269-272, 278-279, 282-283, 286, 289-290, 293, 299-301, 307-308, 314-318, 330, 337-343, 347-349, 352, 361 | 46 |
| Field-clock selection, pixel clock and rate calculation | 108, 111, 112, 115 | 4 |

