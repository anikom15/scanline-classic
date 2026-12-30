# Pseudo-FP64 Stage 4: Width and Noise Consumers

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).
Historical evidence; see [current status](FP32X_API_IMPLEMENTATION_PLAN.md).

## Display width and filter-ratio priority controls

The [priority regression](../../tests/test_vulkan_pseudo64_consumers.py) calls
the production `display_rgb_frame` in a Vulkan
[compute probe](../../tests/shadercases/integration/reference-display-delta.comp).
It compares the real binary64 `Delta`, the fixed-half expression and direct
binary32 narrowing; a separately rounded rational oracle checks both widths
and `Delta`. The source allocation is deliberately too small to fit: the
probe tests width and filter setup, not rendered images or a real allocation.

On the RTX 4060 Ti, **24 SD records** cover all generated modes and the
packaged legacy mode at the fixed 32/16 MHz rates. The production `Delta`
is exactly `0.5` in all of them. The real half-width and
`display_output_width` agree with exact halving and clamping, but
rounding the input width to binary32 before halving changes its binary64
result in **21 of 24** records. The direct binary32 *division* control
changes `Delta` in **9 of 24** SD records; for mode 0 it returns
`0x3effffff` instead of production `0x3f000000`. Replacing the complete SD
width with a float is therefore not interchangeable with an exact
representation. Production now uses the priority-1 exponent adjustment for
canonical half-widths and the mapped `0.5` SD `Delta`; generic P64 arithmetic
remains the fallback outside those caller domains.

The [FP64-free SD Delta candidate](../../tests/experiments/shadercases/integration/pseudo64-sd-delta.inc)
returns `0.5`; its compute output matches production `Delta` in all 24 SD
records. A hybrid fragment test substitutes only that operation into the real
RGB and legacy YBR filters. Across **672 RGB** and **1,332 YBR** requested
records from 37 shipped SD presets, production and candidate outputs match
bit-for-bit on the reference GPU. Inputs are synthetic RGBA32F images and
other FP64 filter operations remain unchanged; this is not a full-preset
render or a fully FP64-free filter. A separate hybrid timing-send YBR fragment
substitutes the same candidate after the production descriptor and width
checks; all **792** requested records from the two shipped PC Engine presets
match production on the reference GPU. It uses actual GPU-produced timing
texels and synthetic input colors in the same RGBA32F image, as described in
the [presentation-fitting section](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md#realized-presentation-fitting).
Production now applies the constant after validating the SD profile and fixed
rates; VGA and invalid-profile paths retain the P64 division. This is a
caller-specific optimization, not a general API for division.

The [FP64-free half-width probe](../../tests/shadercases/integration/pseudo64-send-half-width.comp)
generates the working width on the GPU, decodes its three transport components
and uses the same exponent adjustment as the timing-send fitting candidate.
Its input and half-width bits match the production procedure for all 24 SD
records; its compute and isolated fragment SPIR-V have no FP64. The adjustment
is valid for positive canonical widths in the existing `[1, 2^31]` transport
domain. It clamps widths below two to one and otherwise subtracts one from
the binary64 exponent; it performs no per-bit loop beyond the existing width
decode. This is not a full beam or filter migration.
An additional host-supplied arithmetic study compares **4,103** widths with
the production half-width function and an independent exact-halving oracle:
the bounds and neighboring values around 1, 2 and `2^31`, plus 4,096
seeded values (seed 42032). All result bits match. This supplements, but
does not replace, the 24 GPU-generated profile-width comparisons.

These half-width results describe the former exact-width contract. The
unused P64 half-width methods and their historical-operation tests have since
been removed; current scalar-width and noise-IQ callers have separate tests.

The historical probe covers **30,010 VGA records**: ten modes reached by the two
shipped VGA presets, each at zero fallback and every 0.1 MHz menu step through
the former 300 MHz limit. Direct binary32 division differs in **8,752** records. For mode 11,
height 192 and 1.3 MHz, production returns `0x3cc6577f` versus control
`0x3cc6577e`. A priority-1 control cancels the nominal line width and
computes `max(1 / input_width, rate_hz / pixel_clock)` in binary32, with
zero-rate fallback to one. It differs in **8,570** records; for mode 11 at
1.5 MHz, production returns `0x3ce4db1c` versus `0x3ce4db1d`. These results
reject the tested priority-0 and priority-1 calculations, not every possible
method at those values or at priorities 2 through 5. Arbitrary fractional settings
between menu steps, full filters and visual output are not covered by this
probe.

### VGA bounded Delta

Production now divides the binary32 output width by the nominal width with
an FP32 quotient, an `fma` residual and a correction division. The maintained
Vulkan regression checks every 0.1 MHz UI rate through 250 MHz for
preset-derived VGA modes against an independent binary64/rational oracle.
The corrected result matches; a direct FP32 quotient has counterexamples even
when the output fits 2048 pixels. Full-filter and cross-backend acceptance
remain open. The following candidate and results are historical: they used
the former exact binary64 width input, not the current adjusted binary32
width.

The VGA RGB caller passes a zero working rate, so its input width is the
integer nominal profile width. The two shipped VGA presets reach modes 11-18
and 22-23, with nominal widths 3420 and 1365 respectively. The packaged VGA
shader also implements mode zero, with nominal width 858, but mode zero is
outside the current scope. Its output rate is selectable from zero through
250 MHz in 0.1 MHz UI steps; manually entered values between steps are outside
scope.
The existing catalog width bound is `[1, 19285]`; zero selects the nominal
width. Width production and transport remain separate obligations.

The [FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-vga-delta.comp)
reuses the bounded raster division and width conversion, taking the exact
binary64 output-width bits and the integer nominal width. Its arithmetic
covers every binary64 width `W` in `[1, 19285]` and integer denominator `D`
in `[1, 2^24)`, a superset of this caller domain:

- Multiplication by one leaves the 53-bit significand unchanged. Normalizing
  `D` to 53 bits and the numerator produces a ratio in `[2^-24, 19285]`,
  within the candidate's normal-number and exponent bounds.
- Restoring division emits 52 fraction bits; the next bit and exact
  remainder implement round-to-nearest-even binary64 division. The normalized
  denominator and doubled remainders fit the two 32-bit limbs.
- The existing width conversion rounds that binary64 result to binary32 with
  its discarded bits and ties-to-even. The ratio stays normal in binary32,
  so the candidate preserves the production's two successive roundings,
  including double-rounding cases.

The historical GPU regression fed the actual production output-width bits to
the candidate for all **33,011** VGA records, including mode zero, and matches
production Delta bit-for-bit on the RTX 4060 Ti. Independent rational-oracle checks also cover
width endpoints and binary64 neighbors around selected binary32 midpoint
ratios for three tested denominators, including out-of-scope mode zero. These cases check the arithmetic proof;
they are not an exhaustive GPU enumeration or a full-filter comparison.
The compute SPIR-V has no FP64. The isolated candidate also compiled in
stable/nightly RetroArch Vulkan and Windows D3D12, with logs in
`var/retroarch-test-logs/run-tr1f_bae`. D3D12 was not numerically tested.
This certifies the stated Delta operation conditional on the exact width input,
not the width producer, production integration or rendered image.

## IQ noise width scaling

The [IQ-width regression](../../tests/test_vulkan_pseudo64_consumers.py) calls
the production `noise_frame` with its IQ branch enabled and compares its
binary64 `frame_width` with an
[FP64-free exponent-adjustment candidate](../../tests/experiments/shadercases/integration/pseudo64-noise-iq-width.comp)
and an independently rounded oracle. The input width is generated on the
GPU from the selected profile, not supplied by the host. All **242** source
and mode records from the seven shipped presets containing `noise-txrx-iq`
match on the RTX 4060 Ti. The test passes selected modes directly, uses
synthetic remaining frame state, and checks width only, not the noise fragment
or allocation outputs.

The direct FP32 control changes the exact half-width in **220 of 242**
records. For `consumer/pce-rf.json`, mode 23 and source size 282 by 242,
production yields binary64 bits `0x408fc71cb57a7aff`; narrowing before
halving yields `0x408fc71cc0000000`. This is a real-preset counterexample
to priority 0 for the exact IQ width, not a visual comparison.

For positive canonical input widths in `[1, 2^31]`, subtracting one from
the binary64 exponent exactly halves the width and yields a value in
`[0.5, 2^30]`. Unlike `display_output_width`, the IQ path does
**not** clamp the result to one. An additional **4,103** host-supplied
boundary and seeded cases (seed 42034) match the production multiplication
sequence and independent oracle; these supplement the GPU-generated preset
cases and include inputs below two. The candidate rejects an invalid mode,
nonfinite values, and widths outside its stated range with an experimental
sentinel; production invalid-input behavior is a separate migration concern.

The candidate's compute and isolated fragment SPIR-V contain no FP64.
Stable/nightly Vulkan and Windows D3D12 compilation passed in
`run-2l7u3256`, `run-ryl8uyy2`, `run-lpaq5ttc` and `run-bahfhm7b`,
respectively, under `var/retroarch-test-logs`. Nightly used RSLC with
compiler-table reflection on Vulkan and direct HLSL/tables on D3D12.
These are compilation checks, not D3D numerical execution. The half-width
operation itself is constant work; the profile-width producer's bounded
work remains. Length scaling, texture allocation and full noise rendering
remain separate.

The display and IQ candidates now use the same test-only
[half-scaling method](../../tests/experiments/shadercases/integration/pseudo64-scale.inc).
Its input is a positive normal binary64 bit pattern whose half remains normal;
the tested consumer domain is `[1, 2^31]`. The display caller retains its
clamp to one, while the IQ caller does not. This is a contract-method
prototype, not a complete production API or a definition of unsupported-input
behavior. Both existing GPU regressions and the sampled timing-send fitting
and full-filter regressions pass with the shared method.

The three changed isolated fragments contain no FP64 SPIR-V and each compiled
in stable/nightly RetroArch Vulkan and Windows D3D12. In stable Vulkan,
stable D3D12, nightly Vulkan, nightly D3D12 order, logs under
`var/retroarch-test-logs` are `run-jhtcupte`, `run-5gfkapis`, `run-o_nebwcx`,
`run-n__h2ofa` for IQ noise; `run-28eswyw9`, `run-cbia6xce`, `run-a9z07d1e`,
`run-b9f0fd9q` for half-width; and `run-drx002tz`, `run-nmg_yug2`,
`run-ihhf64vk`, `run-rr8u7r4o` for timing-send fitting. These are compiler
checks, not D3D numerical execution.

## Canonical width validity

The [validity regression](../../tests/test_vulkan_pseudo64_consumers.py) packs
widths with the production `frame_width_pack`, compares
`frame_width_positive_finite` both before and after production unpacking,
and feeds those GPU-produced components to the FP64-free
[high-component check](../../tests/experiments/shadercases/integration/pseudo64-width-valid.inc).
On the RTX 4060 Ti, all **4,116** cases agreed: 4,103 positive canonical
widths in `[1, 2^31]` including endpoints and neighbors plus 4,096 seeded
values (seed 42033); six zero, negative and nonfinite controls; six
GPU-generated widths for legacy mode and the shipped PC Engine modes at zero
and 32 MHz; and
one invalid profile. No texture fetch was performed in this check.

For valid canonical widths in that range, the high component is positive
and finite. For the tested packed zero, negative, infinity and NaN controls,
`parts.x > 0.0 && !isinf(parts.x)` is false. This is a priority-0 proposal
for the width validity decision only, not for packing, reconstructing or
using an exact width. It assumes canonical generated components; malformed
transport is out of scope. It must not be generalized to arbitrary positive
binary64 values outside the supported range, including values that round
to binary32 zero or infinity.

The same GPU test separately compares the `clamp_state` width-positive
predicate with the contract-like `parts.x > 0.0` operation. It agrees for all
4,116 records, including positive infinity, which remains positive even
though the separate finite-width predicate rejects it. Six calls execute
the actual `clamp_state` on fitting and non-fitting texture dimensions;
their validity agrees with the other unchanged conditions and the
high-component positivity decision. No texture is sampled. This is a
priority-0 mapping of that comparison only; width generation, packing,
storage and clamp-window arithmetic remain separate.

The candidate's compute and isolated fragment SPIR-V contain no FP64.
Stable/nightly Vulkan and Windows D3D12 compilation passed in
`run-gfgqxpbr`, `run-5bvgbn0_`, `run-hkgn4rdm` and `run-k2zq2kht`,
respectively, under `var/retroarch-test-logs`. Nightly used RSLC with
compiler-table reflection on Vulkan and direct HLSL/tables on D3D12.
These are compilation checks, not D3D numerical execution. The check is
constant work per consumer invocation.
The updated combined positivity/finite probe additionally passed the same
four targeted RetroArch paths in `run-un8r5rmx`, `run-t84hcb3_`,
`run-41qbuml1` and `run-xb9738tt`, respectively. An extra nightly Vulkan
Neo Geo run could not load its BIOS; the focused SFC probe passed.

Details continue in [Pseudo-FP64 Stage 4: Beam and Frame Consumers](PSEUDO64_STAGE4_FRAME_CONSUMERS.md).
