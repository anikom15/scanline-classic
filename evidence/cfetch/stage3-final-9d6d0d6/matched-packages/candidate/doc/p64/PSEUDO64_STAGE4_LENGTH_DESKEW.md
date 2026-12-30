# Pseudo-FP64 Stage 4: Uniform Length and Deskew

Part of the [sampling study](PSEUDO64_STAGE4_SAMPLING.md).
Historical evidence; see [current status](FP32X_API_IMPLEMENTATION_PLAN.md).

## Bounded uniform field-length candidate

The former uniform-length operation only served profile 0, which is outside
scope. Its production API, candidate fixtures and tests were removed.
Historical findings are summarized in
[width notes](PSEUDO64_STAGE4_HISTORICAL_WIDTH_NOTES.md).

### Mode-zero fixed-point uniform length

This historical candidate is not required by the current contract.

## Bounded physical H-sync deskew candidate

### Post-handoff bounded-offset candidate

The [bounded-offset candidate](../../tests/experiments/shadercases/integration/pseudo64-deskew-offset.inc)
is integrated in `fp32x_hsync_deskew`; it reduces the clock start around the
nearest nominal line before evaluating the residual. It computes
`q = roundEven(clocks / nominal)`, then
`remainder = fma(-q, nominal, clocks)` and
`fma(remainder, width / nominal, fma(q, width, -stored))`. Its inputs are
the production binary32 width and integer-valued clock, nominal and stored
boundaries. It has no limb representation or loops; the display callers
evaluate it per fragment. Complete domain and performance acceptance remain
open.

The [deskew acceptance](PSEUDO64_ACCEPTANCE.md) permits up to `2^-20` input
samples of additional filtering-fraction error attributable to deskew, while
requiring exact tap origins, nearest selections, field bounds and validity.
This is a distinct allowance from the existing sampling-method tolerances.

On the RTX 4060 Ti, Vulkan API 1.4.357, an exploratory audit covered 70,302
line records from 244 shipped SD preset-derived mode, height and field states.
At four horizontal positions per line it checked 281,208 positions, of which
281,120 were in-field. No tap origin, nearest selection or validity differed
from the same production sampler fed the binary64-reference residual. The
maximum observed deskew error was `2.086162567138672e-7` output samples and
the maximum same-origin fraction error was `4.172325134277344e-7` input
samples. An independently rounded rational oracle matched the binary64
residuals for all tested lines. This is not a full horizontal or image sweep.

A separate VGA audit used both shipped VGA presets, 36 distinct mode, scan and
field geometries, every `0.1` MHz UI rate from 0 to 250 MHz, and the packaged
2048-by-512 output and 2048-by-2048 input texture fit gates. The 8,668 fitting
geometry/rate combinations contained 2,469,270 field lines. Candidate and
binary64-reference residuals matched in every line, treating signed zeros as
equal. These geometries have nominal-length lines; this observation does not
cover nonuniform VGA descriptors or larger texture configurations.

The focused [preset sampling regression](../../tests/shader_tests/consumer_precision/test_consumer_deskew_clamp.py)
rechecks PSX, SFC and both shipped VGA presets against independent clock and
binary64-residual expectations and enforces the fraction and discrete
criteria. It is not a replacement for the broader exploratory audits.
With the Vulkan SDK configured, run it on Windows with:

```powershell
$env:SCANLINE_VULKAN_TESTS = '1'
$env:PYTHONPATH = 'tests'
.\.venv\Scripts\python.exe -m unittest shader_tests.consumer_precision.test_consumer_deskew_clamp.VulkanDeskewClampPrecisionTests.test_preset_bounded_offset_deskew_sampling -v
```

An isolated probe of the same expression passed stable and nightly RetroArch
Vulkan and D3D12 compilation in `var/retroarch-test-logs/run-pqwd1em0`.
Those results are compilation only, not a full-preset matrix or numerical
D3D execution.

For a PSX RGB preset and a synthetic texture, a full-filter Vulkan comparison
over 1,841 line/position records found a maximum per-channel difference of
`3.04e-6` between the binary64-reference residual and this candidate. This is
not a general bound on rendered output. As a separate alternative, keeping the
Kaiser FIR but interpolating two neighboring source samples per tap changes
the filter response: with the same preset and a roughly half-sample offset,
a 6.5 MHz tone was approximately 1.91 dB lower than with the current
fractional-tap FIR. The same synthetic texture comparison showed a maximum
per-channel difference of approximately `0.0312`. Interpolation is therefore
not an equivalent arithmetic replacement; its image quality and packed-row
boundary handling would require a separate design decision.

Priority 2 is a **provisional candidate**, not a certified production
replacement. The direct FP32 control and several priority-1 rearrangements
changed nearest selections for the shipped PSX RGB preset; other priority-1
identities are not all excluded. The candidate still needs complete caller,
texture, output and backend acceptance before replacing production deskew.

### Historical bounded-limb candidate

The [FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-deskew.inc)
reconstructs the separately rounded binary64 physical start with integer
limbs and rounds its signed difference from the ceil-rounded stored start to
binary32, including ties-to-even. The helper assumes validated inputs. Its
standalone and profile wrappers reject unsupported inputs explicitly; they do
not define new production error semantics.

The supported output-width representation is `[1, 2^31]`, clock starts are
nonnegative integers below `2^24`, and nominal clocks are positive integers
below `2^24`. The stored start must equal the rounded-up physical start and
be below `2^24`. Zero and positive ratios below one are also supported.
The profile wrapper rejects invalid modes,
invalid heights or fields, nonfinite or nonzero sub-kHz rates, and
out-of-range widths and clock endpoints; zero rates retain nominal fallback.
Fractional-Hz rates above 1 kHz remain supported.
Characterizing deskew behavior outside this candidate's stated domain is out
of scope for the evaluation; this is not a claim about such inputs.

On the NVIDIA RTX 4060 Ti, Vulkan API 1.4.357, a standalone study used
16,449 accepted profile-derived and seeded synthetic cases, including
rounding ties and neighbors. Both the actual FP64 function and the candidate
matched the independent separately rounded rational oracle for every case;
five were below one and 606 endpoint-limit cases were excluded. A separate
seed-9207 regression covers more than 1,000 sub-unit cases, including
minimum-domain inputs and binary32 midpoint neighbors. The profile
integration test directly feeds GPU-generated widths and raster geometry to
the candidate: all 6,553 unique cases matched production and the oracle,
including 16 below one. This includes alternating
and exceptional lines and valid field parities; PC Engine interlace is not
required.

A real RGBA32F producer/consumer test also feeds transported production and
experimental widths and descriptors into a separate FP64-free fragment
consumer. Five selected legacy, SFC and PSX cases, including zero start,
match both the real `contract_hsync_sample_offset` and the independent
oracle. This is not a full display-filter texture-fetch or image comparison,
and malformed transport is excluded from this evaluation.
An additional PSX 1 kHz case injects a width generated by either the real
profile-width producer or the experimental producer into the timing texture;
the sampled physical start is `3412/3413`. This is a targeted width-record
override, not an unmodified end-to-end send at 1 kHz.

The shared scaled-width calculation uses bounded product, normalization and
quotient loops as for the field-length candidate above; the residual adds
bounded bit scans of at most 52 iterations and a 24-bit mantissa extraction.
The below-one path also rounds the subtraction to binary64 before converting
to binary32. This matters: for a physical start just below `3 * 2^-25`, the
binary64 subtraction rounds to a binary32 midpoint, producing `0xbf7ffffe`;
rounding the exact unrounded subtraction directly to binary32 would instead
produce `0xbf7fffff`. The below-one path runs the quotient loop rather than
the geometry-only boundary's early exit and adds at most 23 right shifts for
the subtraction under the stated bounds.
The profile and texture prototypes currently calculate the scaled ratio twice
per deskew invocation; these are feasibility costs, not measurements of a
production pass. The bounded residual cannot produce binary32 subnormals.

The [focused deskew compiler probe](../../tests/experiments/shadercases/integration/pseudo64-profile-deskew.slang)
passed stable and nightly Vulkan and Windows D3D12. Logs under
`var/retroarch-test-logs` are `run-imtxeamb`, `run-ea588w3c`,
`run-3tqyb8ss` and `run-ud_as5rb` for the earlier candidate; the updated
below-one probe passed in `run-qpo2nhpy`, `run-g5x_fq6q`, `run-ofugeov_`
and `run-470wnv1f`, respectively. Nightly D3D12 used RSLC's
direct HLSL/tables path. These are compilation results, not D3D numerical
execution or evidence for untested GPUs.
