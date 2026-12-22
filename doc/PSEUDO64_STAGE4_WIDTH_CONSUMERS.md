# Pseudo-FP64 Stage 4: Width, Noise and Beam Consumers

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).

## Display width and filter-ratio priority controls

The [priority regression](../tests/test_vulkan_pseudo64_consumers.py) calls
the production `display_rgb_frame` in a Vulkan
[compute probe](../tests/shadercases/integration/reference-display-delta.comp).
It compares the real binary64 `Delta`, the fixed-half expression and direct
binary32 narrowing; a separately rounded rational oracle checks both widths
and `Delta`. The source allocation is deliberately too small to fit: the
probe tests width and filter setup, not rendered images or a real allocation.

On the RTX 4060 Ti, **24 SD records** cover all generated modes and the
packaged legacy mode at the fixed 32/16 MHz rates. The production `Delta`
is exactly `0.5` in all of them. The real half-width and
`display_component_output_width` agree with exact halving and clamping, but
rounding the input width to binary32 before halving changes its binary64
result in **21 of 24** records. The direct binary32 *division* control
changes `Delta` in **9 of 24** SD records; for mode 0 it returns
`0x3effffff` instead of production `0x3f000000`. Replacing the complete SD
width with a float is therefore not interchangeable with an exact
representation, while algebraic half-scaling is a priority-1 proposal.

The [FP64-free SD Delta candidate](../tests/experiments/shadercases/integration/pseudo64-sd-delta.inc)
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
the [presentation-fitting section](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md#realized-presentation-fitting). The constant candidate applies only
after establishing a valid SD mode and the fixed rates; it does not itself
preserve invalid-mode behavior. It is an experiment, not a defined general
contract API for division.

The [FP64-free half-width probe](../tests/shadercases/integration/pseudo64-send-half-width.comp)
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

The same probe covers **30,010 VGA records**: ten modes reached by the two
shipped VGA presets, each at zero fallback and every 0.1 MHz menu step through
300 MHz. Direct binary32 division differs in **8,752** records. For mode 11,
height 192 and 1.3 MHz, production returns `0x3cc6577f` versus control
`0x3cc6577e`. A priority-1 control cancels the nominal line width and
computes `max(1 / input_width, rate_hz / pixel_clock)` in binary32, with
zero-rate fallback to one. It differs in **8,570** records; for mode 11 at
1.5 MHz, production returns `0x3ce4db1c` versus `0x3ce4db1d`. These results
reject the tested priority-0 and priority-1 calculations, not every possible
method at those values or at priorities 2 through 5. Arbitrary fractional settings
between menu steps, full filters and visual output are not covered by this
probe.

## IQ noise width scaling

The [IQ-width regression](../tests/test_vulkan_pseudo64_consumers.py) calls
the production `noise_frame` with its IQ branch enabled and compares its
binary64 `frame_width` with an
[FP64-free exponent-adjustment candidate](../tests/experiments/shadercases/integration/pseudo64-noise-iq-width.comp)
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
`[0.5, 2^30]`. Unlike `display_component_output_width`, the IQ path does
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
[half-scaling method](../tests/experiments/shadercases/integration/pseudo64-scale.inc).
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

The [validity regression](../tests/test_vulkan_pseudo64_consumers.py) packs
widths with the production `frame_width_pack`, compares
`frame_width_positive_finite` both before and after production unpacking,
and feeds those GPU-produced components to the FP64-free
[high-component check](../tests/experiments/shadercases/integration/pseudo64-width-valid.inc).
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

## Beam width conversions

The [beam regression](../tests/test_vulkan_pseudo64_consumers.py) extracts
the production `beam_frame_from_timing` function from
[`beam.slang`](../shaders/beam.slang) and compares its `output_width` with
the [FP64-free candidate](../tests/experiments/shadercases/integration/pseudo64-beam-width.comp).
The candidate generates the profile width on the GPU and computes
`max(parts.x * 0.5, 1.0)` from its canonical transport's high component.
The reference generates the production width on the GPU; the rest of the
beam state is synthetic. An independently rounded width oracle checks both.

All **36** documented source/mode records for the two shipped PC Engine
timing-send presets matched bit-for-bit on the NVIDIA RTX 4060 Ti. For
positive canonical widths in `[1, 2^31]`, the high component is the
binary32 rounding of the width. Halving is an exact exponent adjustment in
that range, and clamping to one handles values below two, so direct binary32
demotion is proposed for this final output only. This does not justify
discarding the other width components for raster or filter operations.
The test does not execute the timing texture, the complete beam fragment,
or the profile-based SD/VGA beam.

The compute candidate and the isolated RetroArch fragment have FP64-free
SPIR-V. The latter passed stable/nightly Vulkan and Windows D3D12 in
`run-qgrn8464`, `run-fsl3y_hw`, `run-411d1jcf`, and `run-41ek26dt`,
respectively, under `var/retroarch-test-logs`. Nightly used RSLC with
compiler-table reflection on Vulkan and direct HLSL/tables on D3D12.
These are compiler smoke tests, not D3D numerical execution. The profile
width producer's bounded work remains; the final demotion adds only an FP32
multiply and maximum per beam setup.

The [canonical transport regression](../tests/test_vulkan_pseudo64_consumers.py)
also executes the actual timing-send encode/decode, finite-width predicate and
`beam_frame_from_timing`. Its [FP64-free candidate](../tests/experiments/shadercases/integration/pseudo64-beam-transport.inc)
checks the canonical high component and passes the original components to
the beam-width method, without decoding a binary64 value. All **4,116** GPU
records agree on validity and every beam-frame output: 4,103 bounded widths
including endpoints and 4,096 seeded values (seed 42036), six nonpositive or
nonfinite controls, six GPU-generated legacy/PCE widths and one invalid mode.
An independent binary64 oracle checks the output width. The candidate uses
the extracted production beam-frame body with only its width interface and
conversion replaced. Inputs pass through buffers; the timing texture and full
beam render are not executed. The existing header, component and finite
checks remain necessary, and malformed/noncanonical transport is excluded.

This maps both the beam-frame width parameter and its local decode/validity
use to priority 0 within canonical `[1, 2^31]` widths and the tested invalid
controls. Other consumers still need all components and separately mapped
decoding. The candidate compute and isolated fragment SPIR-V are FP64-free;
its RetroArch probe passed stable/nightly Vulkan and Windows D3D12 in `run-z__goq1g`,
`run-w9qpd75n`, `run-3eohrr86` and `run-bny6lfkw`, respectively. These are
compiler checks, not D3D numerical execution. Nightly logs confirm RSLC and
compiler-table reflection on Vulkan and the compiler's HLSL path on D3D12.

For the profile-based legacy and VGA beam, a separate
[reference](../tests/shadercases/integration/reference-profile-beam-width.comp)
calls the actual `beam_frame` procedure. The
[FP64-free candidate](../tests/experiments/shadercases/integration/pseudo64-profile-beam-width.comp)
returns the high component of the GPU-generated output width. All **1,772**
records from 39 shipped presets matched the actual binary32 output and the
independently rounded oracle, including default, zero-fallback and 300 MHz
VGA rates. Three additional packaged mode-zero SD/VGA cases also matched.
The test passes selected mode IDs directly, uses synthetic remaining beam
state, and checks only `OutputFrameWidth`, not rendering or the other
outputs. Retain the output-width producer's selection, clamping and invalid
behavior; returning its high component only replaces the final conversion.

That compute candidate and its isolated fragment have FP64-free SPIR-V.
The fragment passed stable/nightly Vulkan and Windows D3D12 in
`run-8uhxv32u`, `run-ygyziu73`, `run-shaww89s`, and `run-unrfo_bq`.
Nightly used RSLC with compiler-table reflection on Vulkan and direct
HLSL/tables on D3D12. This is not numerical execution on D3D12. The
final conversion adds no arithmetic beyond the existing width packing;
the bounded width producer's work remains.

## Shipped frame-state callers

The [frame-state regression](../tests/test_vulkan_pseudo64_consumers.py)
calls the actual `noise_frame`, `rf_frame` and `sys_yc_frame` procedures and
compares them with composed test-only width, storage, phase and half-scaling
methods. Inputs are resolved from shipped preset pipelines, including their
actual source and output allocations. It exercises pixel, working and IQ
noise, all three RF input/output domain pairs, pixel and working Sys-YC,
and noise-trace carrier state. The test includes frame counts 0, 1, 7 and
`2^32-1`, both field settings, noise sample counts 1, 11 and 21, and five
phase offsets where applicable. These are selected settings, not an
exhaustive test of every floating-point offset or frame.

On the RTX 4060 Ti, all **17,928** distinct records matched the production
frame-state results, including **144** packaged mode-zero controls. Width bits,
lengths, packed widths, texture-fit decisions, LODs and non-phase signal
rates match exactly. A separate JSON/binary64 oracle checks widths and field
lengths; independent integer calculations check packed sizes, fit and LOD.
The rational phase oracle stays within one degree. Production and candidate
phase bits are identical except for `0` versus `1`, which are equivalent
in the affected `carrier_phase` calls: that function explicitly maps `1` to
`0` before use.

Consequently, for the sampled states and the same textures and other inputs,
unchanged noise and RF consumers receive the same state and make the same
allocation, indexing and LOD decisions. Sys-YC and noise-trace carrier
calculations also receive the same normalized phase and rates; their unchanged
modulation and downstream texture accesses therefore agree. This argument
depends on preserving the separately mapped raster and width-transport
semantics; it is not evidence that those replacements are already accepted.
Timing-send's raw phase texel may differ at the equivalent zero/one endpoint.
No full noise, RF or Sys-YC render was executed.

The experiment's compute and isolated fragment SPIR-V are FP64-free. Unchanged FP32 production
helpers are extracted from their real sources for the candidate, rather than
reimplemented. An initial live probe that included unused production FP64
declarations failed nightly RSLC parsing; removing those declarations from
the probe's source fixed it. The resulting isolated candidate compiled in
stable/nightly Vulkan and Windows D3D12 under
`var/retroarch-test-logs/run-_qcg3khx`; the refactored storage probe passed
the same matrix under `run-cqmgshwh`. These are compilation checks, not D3D
numerical execution or a complete Pseudo64 contract.

For both beam paths, the separately tested binary32 output width is the
**only** value derived from the replaced FP64 width in `beam_frame` or
`beam_frame_from_timing`. Every other beam-frame field is computed from
unchanged inputs. Thus matching that width and retaining the existing
validity checks preserves all `beam_render` inputs and its texture coordinates
for the same state and texture. This is a same-state argument for the sampled
beam widths above, not a full beam render or an acceptance of width generation.
