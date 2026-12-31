# Pseudo-FP64 Stage 3: Raster Geometry and Timing Sends

This reference preserves stage 3 findings from the [evaluation plan](PSEUDO64_EVALUATION_PLAN.md).

## Bounded profile geometry

On an NVIDIA GeForce RTX 4060 Ti, the FP64 production procedures and the
test-only double-free candidate matched JSON-derived descriptors, widths,
clock starts, line boundaries and sample positions in 16,422 Vulkan cases.
The GPU candidate obtains its width directly from the stage 2 producer.
Cases cover both field-order inputs and frame parities, supported progressive
and interlaced scans, alternating clocks and exception-adjacent lines, and
0.001, 0.0010005, 13.5, 13.500001, 32 and 54 MHz rates, and legacy mode
0 at zero and the same rates. The sampled FP64 boundaries also matched
the exact physical reference. PC Engine interlace is intentionally omitted:
neither mode defines it.

An independent synthetic study exercised 4,229 nonuniform boundaries,
including neighbors of exact integer boundaries and 4,096 seeded inputs
(seed 11383). The candidate matched the production operation order and the
separately rounded binary64 oracle; 166 out-of-range results were explicitly
rejected. No sample-boundary differences were observed. These results are
sampled evidence, not proof for every input or GPU.

The candidate uses integer limbs to reproduce binary64 multiplication and
division rounding and then searches line boundaries for sample positions.
Its supported profile subset requires at most one exception per field,
integer clocks, widths from 1 through `2^31`, and field clock and sample
endpoints below `2^24`. It rejects invalid inputs, rates below 1 kHz other
than zero instead of silently approximating them. Uniform mode 0 has a
separate candidate search, tested against the legacy division path on 512
additional seeded cases. A synthetic alternating raster also tests empty
lines and duplicate sample boundaries.
Out-of-range profile data must fail generation rather than truncate.
This prototype does not change production behavior or define unsupported
input semantics for a future implementation.

The revised isolated geometry fragment probe compiled individually on nightly and
stable Vulkan and Windows D3D12. Nightly D3D12 used RSLC's HLSL and tables
directly; nightly Vulkan also reported RSLC. Logs are under `var/`:
`run-29f4_6sx`, `run-6dqdhd1g`, `run-4o5dc2qp` and `run-pnviswev`,
respectively. These are compilation tests only, not D3D numerical or visual
validation.

## Texture and consumer evaluation

The [fragment harness](../../tests/harness/vulkan-fragment.c) renders into an
11-by-1 RGBA32F image, transitions it for sampled access, then runs a second
fragment pass and copies its result to a host buffer. With Vulkan validation
enabled, tests execute the actual `send-timing.slang` fragment body with
test-provided vertex inputs, then production send readers and selected
modulation, simple demodulation, trace and Famicom gate code. The candidate
producer can replace only the width and phase results in that body. An
independent FP64-free fragment consumer reads the actual texture components,
descriptor and exception and feeds them into the candidate raster arithmetic.
Its SPIR-V has no FP64 capability or type. The test wrapper is not the complete
RetroArch pass, and Famicom gate code is exercised with a texture phase as a
future consumer, not claimed to be a current send consumer.

The texture tests cover legacy mode 0, selected SFC and PSX progressive and
interlaced fields, width-component reconstruction, invalid version and size,
and matching legacy/send descriptors and selected consumers. Candidate width
and phase are fed through the GPU image without host round trips. Separately,
7,818 valid widths, including exponent and halfway transitions and 4,096
seeded values, decoded the three independently packed components back to
the exact binary64 bits; the decoder assumes valid canonical packed components
in `[1, 2^31]`, not arbitrary malformed texels. A rounded-up high component
requires an extra bit while decoding near powers of two.

On this GPU, RGBA32F fetch preserved sampled `+0`, `-0`, both subnormal
extremes and the smallest normal phase as bits. Sampled subnormal phases
were then flushed by `carrier_phase` arithmetic; modulation and trace
agreed with zero to the tested tolerance. Endpoint phases 0 and 1 produced
equal sampled modulation, simple demodulation and gate results. These are
device-specific observations, not promises about other GPUs.

**Discrete phase risk:** a one-degree circular tolerance does not preserve
a gate decision. With sample index 0, NTSC offset and color phase 5,
texture phases `0x3f3fff73` and `0x3f3fff75` produce gate values 0 and 1,
despite differing by only two binary32 ULPs. At intermediate phase
`0x3f3fff74`, the tested GPU selected phase bin 6; separately rounded
binary32 evaluation of `12 * phase + 1e-4` selects bin 7, while a fused
evaluation selects bin 6. The current source permits contraction. Decide
the required gate semantics and cross-driver determinism before treating a
bounded phase approximation as interchangeable at discrete gates; do not hide
this difference under the phase tolerance.

The isolated timing-texture consumer probe compiled individually on nightly
and stable Vulkan and Windows D3D12 (`run-93ypbwka`, `run-rvp7rf1b`,
`run-tvc3apr9`, `run-fk4jm9z2`). Nightly D3D12 used RSLC's direct HLSL and
tables. These checks do not execute or numerically validate D3D.

For an isolated texture-backed fragment comparison of 2,816 fragments after
two warmups, five GPU timestamp samples on this GPU gave median FP64 versus
candidate times of 7.168 versus 53.248 microseconds for the SFC exceptional
line and 6.144 versus 52.224 microseconds for the PSX alternating line.
The benchmark checks every output against the JSON oracle; its constant-input
test pass is not a full production pass, and timestamp resolution is coarse.
The candidate was roughly 7-9 times slower in these samples. Generalize its
cost and consider optimization or redesign after migration; production-pass
measurements are not required for this evaluation.

Stage 3's bounded prototype and sampled local evaluation are complete.
Carry forward the discrete-gate decision, canonical/malformed transport
validation, broader geometry and other GPUs, D3D numerical execution, and
performance generalization to stages 4-6. Only one physical Vulkan GPU was
available locally. The present results do not establish that all send
consumers are covered.
