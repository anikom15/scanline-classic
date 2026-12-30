# Pseudo-FP64 Stage 4: Beam and Frame Consumers

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and [PSEUDO64_STAGE4_WIDTH_CONSUMERS.md](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md).
Historical evidence; see [current status](FP32X_API_IMPLEMENTATION_PLAN.md).

## Beam width conversions

The [beam regression](../../tests/test_vulkan_pseudo64_consumers.py) extracts
the production `beam_frame_from_timing` function from
[`beam.slang`](../../shaders/beam.slang) and compares its `output_width` with
the [FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-beam-width.comp).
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

The historical canonical transport regression (now removed) also executed
the then-current timing-send encode/decode, finite-width predicate and
`beam_frame_from_timing`. Its [FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-beam-transport.inc)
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
[reference](../../tests/shadercases/integration/reference-profile-beam-width.comp)
calls the actual `beam_frame` procedure. The
[FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-profile-beam-width.comp)
returns the high component of the GPU-generated output width. All **1,772**
records from 39 shipped presets matched the actual binary32 output and the
independently rounded oracle, including default, zero-fallback and the former
300 MHz VGA limit. Three additional packaged mode-zero SD/VGA cases also matched.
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

The [frame-state regression](../../tests/test_vulkan_pseudo64_consumers.py)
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
