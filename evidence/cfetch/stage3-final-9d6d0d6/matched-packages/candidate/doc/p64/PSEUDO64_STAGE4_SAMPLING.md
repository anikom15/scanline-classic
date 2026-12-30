# Pseudo-FP64 Stage 4: Sampling, Uniform Length and Deskew

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).
Historical evidence; see [current status](FP32X_API_IMPLEMENTATION_PLAN.md).

## Current production implementation

Display line clipping now uses checked FP32 raster arithmetic. Fixed-rate SD
RGB and YBR sampling use a checked split integer/shift mapping for their 2:1
width ratio; the send YBR caller validates that ratio. Unshifted equal-width
VGA display sampling uses the corresponding 1:1 mapping. Adjusted-width VGA
display and unequal-width SD bandlimit share a compensated FP32 split mapping
with a bounded filtering-fraction tolerance. Clamping and downstream filter-tap
operations remain at the call sites. Unsupported sampling inputs produce the
existing diagnostic.

The [SD regression](../../tests/shader_tests/consumer_precision/test_consumer_sampling.py) checks all
field lines at four horizontal positions, both deskew settings and complete
horizontal sweeps on representative lines, against independently evaluated
binary64 operations. Additional Vulkan audits covered 281,208 requested
records across 122 distinct shipped SD mode/height/frame states and 502,072
full-horizontal-sweep requests, with no observed validity, floor, fraction or
nearest mismatches. Full RGB, YBR and timing-send YBR filter tests compare
against the former P64 sampler. These are bounded observations, not proof for
arbitrary shifts or inputs.

For VGA, an equal-width identity control covered 240,992 records on every
shipped field line at four horizontal positions and both deskew settings;
the 240,864 in-field records matched P64 in floor, fraction and nearest.
The maintained VGA regression also checks the production fixed-ratio helper.
The width-adjusted direct FP32 control is not equivalent: among 18,576
in-field, preset-derived records with output width at most 2048 in a
39,936-record Vulkan audit it changed
592 floors, 15,956 fractions and 184 nearest choices. For example, mode 17,
height 224, frame 1, field toggle 1, line 17 and 1.3 MHz maps the first x to
floor 58,140 in P64 versus 58,139 in direct FP32. These observations reject
that control, not every possible priority 1-5 method.

The production split integer/fraction VGA mapping with compensated products
was evaluated at every 0.1 MHz UI rate with output width at most 2048,
using six representative lines, four horizontal positions and both deskew
settings for each preset-derived VGA field. Across **1,558,144** in-field
records it preserved all floors and nearest choices but changed 4,964
fractional values, with maximum absolute error `2^-24` input samples. A second
numerical probe for widths above 2048 and at most 4096 covered **1,565,436**
in-field records: floors and nearest choices matched, while 4,280 fractions
differed by at most `2^-24` samples. This is not a full 4096x4096 texture or
render test. Complete horizontal sweeps on five representative lines for
three modes and selected rates through 64 MHz covered another **454,020**
in-field records without observed field-bound, floor or nearest differences;
fraction error remained at most `2^-24` samples. A separate GPU test exercised
**1,056** VGA filter records on actual 4096x4096 input textures and compared
against the former P64 sampler, with a `1e-5` per-channel output tolerance.
Full-image and cross-backend numerical acceptance remain open.

For SD bandlimit, a compensated FP32 candidate changed 37 fractional results
among 12,348 preset-derived in-field indices. One actual fitting case is
`arcade/nss.json`, mode 1, 256x224, index 208463, with input width 1364 and
32 MHz output width 2032.2880859375. The exact-rational fraction rounded
directly to binary32 is `0x3b91a205`, whereas the required binary64 division
followed by binary32 conversion is `0x3b91a206`. The new
[acceptance exception](PSEUDO64_ACCEPTANCE.md) permits at most `2^-24` input
samples of fractional error for SD bandlimit and VGA display filtering, while
still requiring exact floors, nearest decisions, field bounds, validity and
bypass results.

The compensated method was audited on Vulkan for every in-field index of the
15 distinct shipped SD width pairs, using the maximum preset-derived field
length for each pair: **8,761,150** records. It had zero floor or nearest
differences, 18,071 fractional bit differences, and maximum absolute fraction
error `2^-24` samples. The maximum difference was 735 ULP near zero, so a
one-ULP rule would not describe this result. The maintained tests also check
the production path against an independent binary64 oracle and exercise
multi-tap Gaussian, Butterworth and bypass filtering with real SD widths.
This is not full-image or cross-backend visual acceptance.

For equal positive finite binary32 input and output widths, a nonnegative
integral binary32 field index below `2^31` maps to itself. Their product has
at most 48 significant bits, so it is exact in binary64, and division by the
same width returns the integer exactly. The shared bandlimit sampler now
cancels this ratio, including the shipped VGA path; checked compensated FP32
handles the supported unequal-width SD domain. The latter requires an integral
output index below `2^20`, integral input width and positive output width below
`2^14`, and an estimated source index below `2^22 - 1`. Adjusted VGA sampling
supports integral line and output coordinates with their sum at most `2^24`,
a field length at most `2^24`, and deskew shifts in `[-1, 0]`. Both paths
return the magenta diagnostic for unsupported inputs. The source-origin limit
can reject future multi-scan fields even when their storage fits a 4096x4096
texture; the current texture test does not certify those hypothetical fields.

Historically, on the RTX 4060 Ti, the P64 sampler matched independent expectations
for 912 in-field equal-width records across 24 modes and 840 unequal-width
records. A direct FP32 multiply/divide control differed in 99 equal-width
records; at mode zero, nominal width 858 and index 47339 it produced fraction
`0.00390625` instead of zero. Texture-backed tests cover equal and unequal
widths through Gaussian, Butterworth and bypass paths. The test corpus is
sampled, not full rendering or cross-device acceptance.

The consumer harness also invokes the retained P64 reference API directly and
compares it with the independent binary64/rational oracle. The focused Vulkan sampling,
real-texture nearest-sample, and full-filter presentation regressions pass.
These checks do not certify every deskew, tap, rate, texture-size, compiler, or
backend combination; the remaining production FP64 width interfaces and
acceptance obligations are tracked in the [Stage 4 mapping](PSEUDO64_STAGE4_MAPPING.md).

### Current isolated RetroArch checks

After the shared split-sampler migration, isolated VGA RGB, SD bandlimit and
VGA bandlimit presets passed stable Vulkan, stable D3D12 and Nightly Vulkan.
All three failed Nightly D3D12 with `No HLSL with tables`; RSLC reported that
only its SPIR-V destination accepts `double`. The logs are in
`var/retroarch-test-logs/run-tkyq9m2s` and `run-22lhgkdp`, respectively.
The earlier send YBR check also passed stable Vulkan, stable D3D12 and Nightly
Vulkan, and failed Nightly D3D12 with the same error; its logs are in
`run-_jb6rsmo` and `run-c0i2fxg0`. These are compilation checks, not
rendered-output or full-preset acceptance.

### Historical RetroArch compiler results

Before the present sampling changes, the consumer shaders were staged with:

```text
python tests/harness/build-shader-presets.py --shader display-rgb-filter.slang --shader display-ybr-filter.slang --shader sys-bandlimit.slang --release stable --release nightly
```

The stable compile command used `.vscode/retroarch.shaders-stable.json`,
`--release stable`, both `--driver vulkan` and `--driver d3d12`, and each of
`--preset shaders/aaa-generic-display-rgb-filter.slangp`,
`--preset shaders/aaa-generic-display-ybr-filter.slangp`, and
`--preset shaders/aaa-generic-sys-bandlimit.slangp`. Result: **3/6 passed**
(all Vulkan cases); all three D3D12 cases failed because SPIRV-Cross rejects
`packDouble2x32`/`unpackDouble2x32`.

The Nightly command used `.vscode/retroarch.shaders-nightly.json`,
`--release nightly`, both drivers, and the same three presets. Result: **0/6
passed**; RSLC rejected `unpackDouble2x32` in the vertex stage on both Vulkan
and D3D12. Logs are under `var/retroarch-test-logs/run-39ytn5t0` and
`var/retroarch-test-logs/run-oyxmgkag`. This confirms that the remaining
binary64 compatibility transport at the shader boundary still blocks these
full consumer shaders; passing isolated P64 candidates does not close that
integration gap.

## Sampling and precomputation experiment

The [production-facing harness](../../tests/harness/consumer_precision.py)
compiles the maintained
[consumer fixture](../../tests/shadercases/integration/reference-consumer-sampling.comp),
which directly calls the retained P64 reference sampling methods and the real
`contract_hsync_sample_offset` function on Vulkan. The former profile-0-only
length component and its tests have since been removed.
It checks each separately rounded binary64 operation against an independent
rational model. The [FP32 control](../../tests/experiments/shadercases/integration/pseudo64-consumer-float.comp)
deliberately narrows widths and intermediates; its SPIR-V has no FP64. It is
a negative control, not a migration candidate.

The historical run on the NVIDIA RTX 4060 Ti, Vulkan API 1.4.357, covered
**5,689 cases** across all 24
mode IDs, including legacy, 1 kHz, 13.5, 32 and 54 MHz, several lines and
binary32 offsets, plus a seeded length boundary (seed 42031). There were 4,849
display and 840 bandlimit records. The production arithmetic matched the
independently rounded oracle for all five recorded values. Against production,
the FP32 control differed in 1,630 floors, 3,470 fractions, 122 nearest-sample
choices, 3,234 physical deskew offsets and one field length. These counts
overlap and characterize this input set, not a failure rate for real images.

For example, mode 5 at rate bits `0x4290480f` and height 313 produces length
717650 in the FP64 path but 717649 in the float control. In a separate
display case, mode 1 at 13.5 MHz, line 234, `start=100313`, `x=1` and
zero shift, the 2:1 widths give an ideal position of 200628, while the
separately rounded FP64 operations produce floor 200627 and a binary32
fraction of 1.0. Across 4,177 tested display records with an exact 2:1 width
ratio, the ideal doubled position had a different floor in 68 cases.
Zero shift is a synthetic input here and can also arise with debug deskew
bypass; the experiment does not assert that every offset/line combination
occurs in normal presentation.

The maintained shader fixture exercises the shared functions, not full filter
functions or their texture fetches. The independent rational model validates
the operation sequence, but this does not establish behavior under every
compiler contraction policy. The 1 kHz input is a lower bound, not frequency
quantization.

The [sampled RGB regression](../../tests/shader_tests/consumer_precision/test_consumer_sampling.py)
compares production `display_rgb_sample` in debug nearest-sample bypass with
an FP64-free profile-width and sample-position candidate. Eleven selected
profile modes/rates and first-line output positions perform actual RGBA32F
texture reads; sampled indices and color channels match bit-for-bit, with at
least six distinct selected indices. The bounded candidate preserves the
separate multiply/divide rounding and uses nominal integer output width. This
does not cover deskewed rows, all 24 modes, bandlimit, FIR tap placement, or
filtered output.

For uniform length and deskew, see [length and deskew](PSEUDO64_STAGE4_LENGTH_DESKEW.md).
