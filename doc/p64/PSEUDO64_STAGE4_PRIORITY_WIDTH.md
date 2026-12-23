# Pseudo-FP64 Stage 4: Historical Width Priorities

Part of the [priority audit](PSEUDO64_STAGE4_PRIORITY_AUDIT.md). Exact-rate
evidence is historical; adjusted-width implementation status is in the
[implementation plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md).

## Canonical width decoder resolution

The required input is the uncorrupted three-component output of
`frame_width_pack`, including its vertex/fragment and timing-send uses.
The [width API audit](PSEUDO64_STAGE4_API.md#width-contract-api)
bounds generated catalog widths at rates through the 300 MHz menu limit to
`[1, 19285]`; the width calculation is monotone between positive endpoints.
SD consumers use fixed 32/16 MHz, and VGA uses the zero fallback or the
bounded output rate. IQ noise halves the fixed 32 MHz width without a clamp;
across the current catalog that input is at least 2030, so its packed
half-width is above 1. Pixel widths and the clamp's nominal fallback also
use positive catalog widths. Thus these inputs are inside `[1, 2^31]`.
Only intended profile/mode combinations and non-debug configurations are
required; testing the entire catalog is a conservative superset.

| Priority and selected representative | Disposition |
|---|---|
| 0: add the three components in binary32 and retain only that result | **Rejected empirically:** the shipped PC Engine IQ width `0x408fc71cb57a7aff` narrows to `0x408fc71cc0000000` in the [IQ regression](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#iq-noise-width-scaling). Widening the binary32 result cannot restore its discarded bits. |
| 1: cancel terms in the component sum, or scale a single binary32 result by a power of two | Cancellation is **Inapplicable** as a general identity: the high, middle and low components of that IQ width do not cancel. Single-component scaling is **Excluded analytically** by the same lost-significand counterexample. |
| 2: retain only the middle/low residual, or normalize the entire width into one binary32 value | Residual-only decoding is **Excluded analytically**: the zero-rate VGA paths for `pckd863g` mode 23 and `teradrive` mode 13 produce widths 1365 and 3420, respectively, and both have zero middle and low components. Single-binary32 normalization is **Excluded analytically** by the IQ counterexample. Width is an absolute quantity, so an untagged periodic residue cannot generally replace it. |
| 3: retain the canonical split components and reconstruct exact bits using bounded integer operations | **Viable candidate:** the [decoder](../../tests/experiments/shadercases/integration/pseudo64-profile-raster.inc) uses two 32-bit words for the aligned significand. The argument below covers the full canonical interval; GPU tests and the existing candidate compiler matrix check the implementation. |

For a width `W` in `[1, 2^31]`, let the high binary32 component have exponent
`h` and set `U = 2^(h-53)`. The original binary64 width, high component and
both residual components are integer multiples of `U`. The first rounded
residual and its remaining low part are exactly representable in binary32:
the high rounding error has at most 30 bits in units of `U`, and binary32
rounding leaves at most six low bits. If the high component crossed a power
of two, the residual is negative and `h` is one above the original exponent;
otherwise all components are multiples of `2U`. Consequently the production
`high + middle` and subsequent `+ low` are both exactly representable in
binary64 and yield `W`.

The candidate aligns each nonzero residual to units of `U`; its shifts range
from -23 to 6, and the shifted-out bits are zero. Signed additions and
subtractions remain within 54 bits. Its final normalization either decrements
the exponent or shifts an even significand right by one, so it returns the
same binary64 bits without rounding. The smallest possible nonzero component
in this interval is normal binary32, so subnormal flushing is not required.

On the RTX 4060 Ti, the focused
[GPU regression](../../tests/experiments/test_vulkan_pseudo64_profile_geometry.py)
matched all **7,818** independently packed boundary and seeded widths,
**96** production-generated and packed profile widths at 0, 16, 32 and
300 MHz, and **24** production IQ widths packed by the actual shader helper.
The latter two groups also match independently computed widths. The compute
comparison uses buffers, not an image; the separate
[texture study](PSEUDO64_STAGE3_REPORT.md#texture-and-consumer-evaluation)
exercises the RGBA32F send/read path. The decoder's isolated timing-texture
candidate passed the stable/nightly Vulkan and Windows D3D12 compilation
matrix. These results do not complete the width producer or downstream
consumer migrations.

## Working-width priority resolution

`contract_working_frame_width` is one shared operation, not a priority-0
operation plus a separate positive-rate producer. It validates the profile
clock, returns the nominal binary32 width when the selected rate does not
compare positive, and otherwise rounds MHz-to-Hz in binary32 before the
binary64 width product, division and minimum-one clamp. The selected
priority applies to the complete operation; retaining its existing fallback
is not a preset-specific exception.

The shared function is used at 32 MHz by the shipped
[PC Engine RF preset](../../presetdata/input/consumer/pce-rf.json), including
its IQ noise width. The
[PC-KD863G preset](../../presetdata/input/computer/pckd863g.json) uses the VGA
display, which calls the same working-width producer for the selectable
output rate; its [default](../../presetdata/params/disp/necpc98.json) is
25 MHz. The VGA parameter range extends to 300 MHz, not merely its menu
steps. Mode 23 has nominal width 1,365 and rounded pixel clock 21,477,270 Hz.

The [focused Vulkan controls](../../tests/test_vulkan_pseudo64_width.py)
compare production P64, an independent FP64 reference and the bounded
limb candidate against the JSON-derived oracle. For mode 23 at 32 MHz, all
three produce width bits `0x409fc71cb57a7aff`. The FP32 operation-order
control produces `0x44fe38e5`; the correctly rounded high component of the
exact width is `0x44fe38e6`. This is a producer-level difference on a real
preset input, not merely a different representation. The
[IQ caller](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#iq-noise-width-scaling)
separately confirms that narrowing the produced width changes its exact
half-width for the PC Engine RF preset. These are arithmetic and caller-state
tests, not complete preset renders.

| Priority and selected representative | Disposition |
|---|---|
| 0: demote the positive-rate multiplication and division to binary32 in the same order | **Rejected empirically:** the mode-23 PC Engine control above returns a different binary32 value. The nonpositive-rate branch itself is exact binary32, but does not implement the positive-rate contract. |
| 1: precompute `nominal / clock` rounded to binary64, then multiply by the rounded binary32 rate in Hz | **Rejected empirically:** the [GPU control](../../tests/experiments/shadercases/integration/control-working-width-priorities.comp) returns `0x409fc71cb57a7b00` instead of `0x409fc71cb57a7aff` for that same input. It deliberately retains FP64 to isolate the proposed reassociation; it is not an FP64-free candidate. |
| 2: normalize the absolute width by a power of two and retain it in one binary32 value | **Excluded analytically:** exact power-of-two scaling does not change the required significand precision; the mode-23 width is not representable in one binary32 value. Other range reductions or tagged residuals are not excluded. |
| 3: precompute one width per mode or per VGA menu step | **Inapplicable:** the same mode 23 yields different widths at the reachable 25 and 32 MHz rates, and the [adjacent-rate GPU control](../../tests/test_vulkan_pseudo64_width.py) produces different widths for 25 MHz and its next binary32 value, even though both fall within one menu step. A table covering other representable rates or a split representation with a suitable rate-dependent producer is a different method and remains **Deferred**. |
| 4: compute a compensated quotient that returns a two-float expansion formed by rounding the exact width to a high component and rounding its residual to a low component | **Excluded analytically:** for the same width, the residual from the rounded high component is `-176522497 / 2^42`; its odd numerator requires 28 bits, exceeding binary32's 24. The GPU control reconstructs `0x409fc71cb57a7b00`, not the original, regardless of how that expansion was computed. |
| 4: split the clock into two floats and use FMA product residuals and three FP32 quotient terms | **Rejected empirically:** the [GPU control](../../tests/experiments/shadercases/integration/control-working-width-compensated.comp) matches mode 23 at 32 MHz but, for PlayStation mode 5 at 32 MHz, exact summation of its three output floats followed by binary64 rounding yields `0x409fc84dd9a05866`, rather than the contract's `0x409fc84dd9a0585c`. This is a profile used by the shipped [PlayStation S-Video preset](../../presetdata/input/professional/psx-svideo.json); the control tests the producer, not a full preset render. Other compensated methods remain **Deferred**. |
| 5: calculate the unscaled nominal-width-times-Hz numerator in one unsigned 32-bit integer | **Excluded analytically:** the PC Engine input requires `1365 * 32000000 = 43680000000`, exceeding `2^32 - 1`. |
| 5: store the rounded width as one 32-bit fixed-point integer with a power-of-two scale | **Excluded analytically:** the PC Engine result is `8944650395745023 / 2^42` in lowest terms; its odd numerator requires 53 bits, so no change of binary scale fits it in one 32-bit integer. This does not exclude multiword or other representations. |
| 5: retain the exact numerator/clock rational without rounding it to binary64 | **Excluded analytically:** the same input produces the reduced rational `1456000000 / 715909`, which is not a finite binary value. The contract requires the rounded binary64 width `0x409fc71cb57a7aff`, not that unrounded rational; later transport and consumers must receive the rounded value. Explicit multiword binary64 rounding is a priority-6 method. Other bounded integer representations remain **Deferred**. |
| 6: bounded integer-limb multiplication, division and binary64 rounding with the original branch and clamp | **Viable candidate:** the [stage 2 width study](PSEUDO64_STAGE2_REPORT.md#implementation-feedback) covers profile-derived cases and arithmetic boundaries, and the focused controls above match the independent reference. The candidate contains no FP64 SPIR-V and its isolated compiler matrix passed. Production still uses general P64 arithmetic rather than this bounded implementation; full caller, exceptional-input and backend acceptance are **Not certified**. |

The stage 2 profile experiment was rerun on Vulkan: all 5,914 candidate
widths matched the FP64 reference, as did their clocks, packed components,
reconstruction and eligible raster results. The 72 host-oracle differences
were confined to positive-subnormal selection, consistent with the previously
observed GPU flush behavior. A separate sampled RGBA32F test now exercises
PC Engine mode 23 at 32 MHz as well as SFC, PlayStation and legacy geometry,
including candidate width transport and raster decoding. These samples do not
establish every consumer, supported rate or device's subnormal behavior.

Production compilation remains **Not certified**: the standalone
`send-timing.slang` and `display-yc-demod.slang` harnesses passed stable
Vulkan, but stable D3D12 rejected double pack/unpack in SPIRV-Cross, and
nightly Vulkan and D3D12 rejected `unpackDouble2x32` in the vertex stage
through RSLC. The isolated bounded candidate's compiler matrix does not
resolve these production-pass failures.

This resolves the named representatives, not every technique at priorities
0-5. In particular, rate-dependent split or compensated computations and
other bounded integer representations remain **Deferred**. Priority 6 is
the lowest demonstrated viable method for the shared contract, not a proven
global minimum. Preserve the general P64 fallback where the bounded
candidate's required domain is not established.

### Rate-adjusted FP32 width alternative

The measurements below predate production integration. Generated fixed-rate
and selectable-rate geometry are now implemented, while caller migration and
acceptance remain open; see the [current plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md).

The preceding resolution assumes the former exact-rate contract. The
adjusted-width contract instead chooses an FP32 width, and treats
the sample rate corresponding to that width as the effective rate. The
existing VGA path already supports a range of output rates, so preserving
the exact originally requested rate is not inherently required by every
caller. This is a shared fixed/adjustable-rate design, not a PC Engine
exception. It is not bit-equivalent to the former contract.

For a finite positive rate above the existing minimum-width clamp, define
`effective_hz = width_f32 * clock64 / nominal_width` mathematically.
For fixed 32/16 MHz, the generator can round the existing width to FP32 and
provide that width and its corresponding exact rate or exact ratio. For a
selectable rate, the tested priority-0 representative computes
`max(1, (nominal_f32 * requested_hz_f32) / clock_f32)` with separately
rounded FP32 operations; the implied effective rate follows from that
width. Zero/nonpositive and invalid-profile branches retain their existing
selection and validation. When the original minimum-width clamp is active,
keep the requested sample rate; do not infer a new rate from the clamped
width. Other exceptional inputs and the complete positive-rate domain
remain **Not certified**.

The [FP64-free GPU probe](../../tests/experiments/shadercases/integration/control-adjusted-width.comp)
uses the existing generated FP32 profile lookups. The
[regressions](../../tests/test_vulkan_pseudo64_width.py) ran on the RTX
4060 Ti using the JSON-derived profile clock and nominal width as an
independent rational rate oracle:

- **Fixed:** 48 generated-width inputs cover 16 and 32 MHz across all 23
  profile modes and legacy. The largest implied-rate adjustment is
  **0.0354 ppm**, or **1.132 Hz** at 32 MHz. The 16 MHz width is exactly
  half the 32 MHz width for all 24 modes. These are host-generated test
  inputs for the original experiment. For canonical NTSC,
  used by the shipped [generic composite preset](../../presetdata/input/consumer/generic-composite.json),
  the independently evaluated line-261 boundary changes from 530,816 to
  530,817 samples. This is a discrete consequence of the changed rate,
  not evidence of a visible artifact.
- **Selectable:** 31,044 GPU records cover the ten modes reached by shipped
  VGA presets, all 0.1 MHz menu steps from 0.1 to 300 MHz, both adjacent
  representable values around 25 MHz, and 1,024 seeded values (seed 42055)
  between 0.016 and 300 MHz. The largest implied-rate adjustment is
  **0.1448 ppm**, or **37.60 Hz** in absolute terms. The probe's FP32
  effective-rate calculation differs from the exact implied rational by at
  most **0.1312 ppm**. Sampling is not an exhaustive error bound.
- **Fallback controls:** zero rate for three modes returns the nominal
  width; 0.001 MHz clamps to one and retains the requested rate for all 24
  modes; an invalid mode returns NaN. These do not cover every exceptional
  case.
- **Filter caps:** the [generator test](../../tests/test_generators.py)
  finds unchanged reference tap counts when the nominal 32 MHz rate is
  perturbed by either -4 or +4 Hz. This covers the measured fixed-rate
  adjustment but does not establish coefficient, threshold, or rendering
  equivalence for all settings.

Fixed-rate generation is a priority-3 precomputation candidate; the
real-time selectable-rate arithmetic is a priority-0 candidate under the
changed contract. Direct FP32 width computation differs from the
nearest-FP32 generated width in 24 of the 48 fixed controls, but that
rejects it only if the generated path requires that nearest-width choice.
The prior priority-0 rejection and priority-6 result remain correct for
the unchanged exact-rate contract; they do not reject this alternative.

An FP32 `effective_hz` does not generally equal the exact rational implied
by the FP32 width. A generator may preserve that ratio, or provide a
representation with an explicitly accepted error; each rate consumer must
use a compatible interpretation. The selectable priority-0 probe computes
an FP32 approximation of the implied rate; it does not demonstrate exact
rational-rate transport. If exact rate transport or evaluation is required,
its representation and arithmetic have separate priorities and must not be
counted as priority 0. Before integration, reconcile both
working and output rates, the timing texture's single-float rate, fixed
32/16 MHz and IQ relationships, equality guards, filters and tap caps,
carrier phase, storage, raster, deskew, allocation and fallback paths.
Downstream consumers may still require P64 for boundary arithmetic even
when the width itself is FP32. Full transport, phase/gate, performance,
real-preset and stable/nightly backend acceptance are **Not certified**;
coordinated caller migration remains in progress.

