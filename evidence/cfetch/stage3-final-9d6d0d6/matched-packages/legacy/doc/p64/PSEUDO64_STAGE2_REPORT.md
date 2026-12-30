# Pseudo-FP64 Stage 2: Double-Free Width Production

This reference preserves stage 2 findings from the [evaluation plan](PSEUDO64_EVALUATION_PLAN.md).

## Implementation feedback

The test-only [width procedure](../../tests/experiments/shadercases/integration/pseudo64-profile-width.inc)
now derives working and output widths from a JSON-derived GPU catalog and
passes the resulting components directly to the uniform raster candidate.
The historical experiment compared it with the then-current generated profile,
FP64 contract, transport pack/unpack, and uniform raster procedures. Those
historical-operation tests have been removed. Its independent model used the physical JSON clock,
the separately rounded production clock, and the binary32 rate conversion.
Generated catalog and staged probe files are kept under `var/`. Candidate
SPIR-V contains no FP64 types or capability; per-case clock and width output
slots are initially poisoned.

The positive finite arithmetic multiplies two at-most-24-bit binary32
significands into at most 48 bits. It normalizes the product against the
53-bit binary64 clock significand and uses 52 quotient iterations with a
guard/sticky decision and ties-to-even rounding. The shifted remainder is less
than twice the 53-bit denominator, so it fits in two 32-bit limbs. The
normalization shift is bounded by 53 iterations, and the multiplication by 24;
there is no `umulExtended` or fused `fma` dependency. For these bounded operands,
an exact binary64 division halfway tie cannot occur: normalization adds at
least five zero bits to the at-most-48-bit numerator, and the 53 quotient
positions require another 52; a 53-bit denominator cannot provide the extra
factor of two needed for a half-integer quotient. The rounding branch remains
implemented. Packing has separate binary32 halfway tests in both tie
directions and around exponent transitions.

On the NVIDIA RTX 4060 Ti, Vulkan API 1.4.357, **5,914 sampled cases**
cover all 24 mode IDs including legacy, rate selection, invalid IDs, rate
overflow, nonfinite values, exponent and transport boundaries, two
MHz-to-Hz halfway ties and their neighbors, seeded inputs (seed 12479), and
SFC PAL lines 234 and 237 and neighbors. The GPU reference returned 5,792
finite widths, 120 infinities, and two NaNs. Candidate and reference had zero
width/classification or clock mismatches, and their component values agreed
ignoring equivalent signed zeros. All 5,757 sampled widths in `[1, 2^31]`
reconstructed exactly; all 5,624 eligible uniform raster start/end pairs
below `2^24` agreed, with no eligible pairs omitted. The rational
binary64-product oracle also agreed for those raster pairs.

There are **72 model/reference differences**, all involving positive
subnormal rate inputs. For example, legacy mode with working-rate bits
`0x00000001` returns nominal width `858` on both GPU paths, while the
gradual-underflow model selects that positive rate and clamps the width to
`1`. This is consistent with the GPU comparison treating the input as zero,
not evidence of portable subnormal behavior. The exact physical widths differ
from the rounded GPU widths in 5,170 samples; all 72 physical boundary
differences and all 72 differences after rounding physical width to binary64
are in these subnormal-model cases. No other physical boundary differences
were observed. These observations are samples, not a proof or a policy for
other drivers.

### Additional arithmetic and subnormal investigation

The `--arithmetic-study` option adds two independent unit-level checks on the
same GPU; unlike the profile integration test, their operands are supplied
directly by the host. A synthetic FP64 shader evaluates the same
multiply/divide/max expression, and a rational oracle independently rounds
the exact quotient. Of 16,849 cases, including 16,384 seeded cases (seed
42027) and 465 clock values constructed near binary64 quotient halfways
across exponents 0 through 30, there were no candidate/FP64 or FP64/oracle
differences; the maximum candidate error was zero ULP.

The same study checks 20,107 binary64 widths against the actual FP64 packer,
and independently derives each component from exact rational residuals. These
include high-component halfway ties, positive and negative residual rounding
ties, exponent transitions, 16,384 seeded widths (seed 42028), and the
`2^31` boundary and neighbors. There were no component differences, including
zero signs. All 20,106 in-range values reconstructed exactly in both the
candidate and the production GPU unpacker. The single outside-range sample is
reported separately and is not evidence that the transport guarantees values
outside its documented range.

The `--subnormal-study` option tests 138 positive and negative zero,
subnormal, and adjacent normal inputs. In a separate comparison/multiplication
wrapper, all 66 sampled positive subnormals compared as zero, while both
sampled positive normals compared as positive. Conversion to Hz differed from
the gradual-underflow model for 132 inputs: the sampled nonzero subnormals of
both signs. In 1,656 working/output selection cases over three modes, the
candidate and actual FP64 contract matched in every case; 594 differed from
the gradual-underflow oracle, all with a positive subnormal selected by that
oracle. This narrows the observed behavior on this GPU but does not establish
portable treatment of subnormals or mandate that other implementations
flush them. The regression accepts either behavior only when the candidate
matches the actual contract.

Eight focused Vulkan tests cover profile/rate selection, invalid and nonfinite
inputs, rate-conversion and division boundaries, packing ties and transport
endpoints, subnormal selection, and the SFC PAL boundaries and contiguous
lines. They are opt-in. The unused `contract_frame_width_at_sample_rate`
helper was removed rather than replacing its different semantics.

With 1,024 invocations, two warmups and five measured runs, isolated
producer-plus-raster dispatch median timings were 14,496 ns FP64 versus
14,560 ns limbs for representative inputs, and 14,976 ns versus 14,432 ns
for the boundary-input workload. Ranges overlapped substantially; these
small dispatch measurements neither establish equivalent performance nor
measure real-pass or worst-case costs. After live testing was authorized,
the isolated generated-profile width probe passed individually on stable and
nightly Vulkan and Windows D3D12. Nightly D3D12 reported RSLC with its HLSL
and tables directly; nightly Vulkan reported RSLC. These are compilation
smoke tests, not D3D numerical execution or real-pass validation.

Remaining stage 2 follow-up: characterize
subnormal input behavior on other implementations or decide its supported
domain; expand adversarial/exhaustive arithmetic and transport coverage; and
generalize bounded worst-case work. The sampled result supports further
investigation but does not establish migration readiness. At the end of stage
2, nonuniform geometry, texture transport, and timing sends remained for
[stage 3](PSEUDO64_STAGE3_REPORT.md).
