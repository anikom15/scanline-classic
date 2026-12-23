# Pseudo-FP64 Stage 4: Sampling, Uniform Length and Deskew

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).

## Current production implementation

`shaders/include/p64-sampling.inc` now provides `p64_filter_delta`,
`p64_display_sample_position` and `p64_bandlimit_sample_position` over typed
`P64Width` inputs. RGB, component and system bandlimit paths use the shared
methods for the separately rounded width ratio, sample-position multiply and
divide, floor, fraction subtraction, and nearest-index addition/floor. The
original binary32 clamping and downstream filter-tap operations remain at the
call sites. The display line-width and output-index bounds also use P64
arithmetic.

The production consumer harness now invokes this API directly and compares it
with the independent binary64/rational oracle. The focused Vulkan sampling,
real-texture nearest-sample, and full-filter presentation regressions pass.
These checks do not certify every deskew, tap, rate, texture-size, compiler, or
backend combination; the remaining production FP64 width interfaces and
acceptance obligations are tracked in the [Stage 4 mapping](PSEUDO64_STAGE4_MAPPING.md).

### Focused RetroArch compiler results

The changed consumer shaders were staged with:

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
which directly calls the production P64 sampling methods and the real
`contract_hsync_sample_offset` and `contract_data_length` functions on Vulkan.
It checks each separately rounded binary64 operation against an independent
rational model. The [FP32 control](../../tests/experiments/shadercases/integration/pseudo64-consumer-float.comp)
deliberately narrows widths and intermediates; its SPIR-V has no FP64. It is
a negative control, not a migration candidate.

On the NVIDIA RTX 4060 Ti, Vulkan API 1.4.357, **5,689 cases** covered all 24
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

The [sampled RGB regression](../../tests/test_vulkan_pseudo64_consumers.py)
compares production `display_rgb_sample` in debug nearest-sample bypass with
an FP64-free profile-width and sample-position candidate. Eleven selected
profile modes/rates and first-line output positions perform actual RGBA32F
texture reads; sampled indices and color channels match bit-for-bit, with at
least six distinct selected indices. The bounded candidate preserves the
separate multiply/divide rounding and uses nominal integer output width. This
does not cover deskewed rows, all 24 modes, bandlimit, FIR tap placement, or
filtered output.

For uniform length and deskew, see [length and deskew](PSEUDO64_STAGE4_LENGTH_DESKEW.md).
