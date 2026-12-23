# Pseudo-FP64 Stage 4: Raster Domains and VGA

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).

## Nominal-width fallback

The [width-fallback regression](../../tests/test_vulkan_pseudo64_consumers.py)
compares both production width functions with an independently generated
[FP64-free binary32 lookup](../../tests/experiments/shadercases/integration/pseudo64-width-fallback.comp).
On the RTX 4060 Ti, **1,320** fallback cases cover all 23 generated modes and
packaged mode zero, signed zero, negative and nonfinite control rates, and
the working/output selection paths. The returned nominal width is exactly
representable as binary32; the production binary64 result equals that value,
and its canonical transport has zero residual components. The same test
checks **124** invalid-mode cases for NaN classification and **168**
positive-rate cases for experimental rejection. The sentinel for a positive
rate is not a production error policy.

The proposal is priority 0 for the existing nonpositive-selected-rate branch:
retain the binary32 nominal width and promote or encode it exactly where a
consumer requires width bits. Preserve the existing valid-clock check,
output-before-working selection and NaN/fallback behavior. Positive-rate width
production, exact-width consumers and transport remain separately mapped.
The compute and isolated fragment SPIR-V contain no FP64. Stable/nightly
RetroArch Vulkan and Windows D3D12 compilation passed in `run-r080ry0i`,
`run-cyh59143`, `run-h5c2k1dr` and `run-93ijpny0`, respectively. Nightly
used RSLC with compiler-table reflection on Vulkan and direct HLSL/tables on
D3D12. These are compiler checks, not D3D numerical execution. The fallback
is a constant-time profile lookup.

## Pixel-domain raster boundary priorities

The [pixel-raster regression](../../tests/test_vulkan_pseudo64_consumers.py)
compares the real `raster_line_range` with an independent JSON clock-sum oracle
and an [FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-pixel-raster.comp).
It covers **70,782** line records: **70,302** from **244** distinct mode,
source-height and field/frame-parity combinations derived from all 41 shipped
presets, plus **480** packaged mode-zero records.
Every integer line from the start through the final line is exercised, including
alternating and exceptional profiles. The final partial line is tested as a
line range, not as the shorter storage endpoint. Inputs use pixel-domain width,
exactly equal to the selected profile's nominal clocks per line.

On the RTX 4060 Ti, production, the oracle and the algebraic candidate agree
on all boundaries. The candidate returns the already computed start and end
clocks directly: for positive integer nominal width and clock sums below
`2^24`, the binary64 product is exact and division by that same width returns
the clock sum. This is a priority-1 proposal for the pixel-domain line range,
not for sample-position search or non-pixel working widths.

The direct-FP32 multiply/divide/ceiling control differs in **8,046** records.
For `hdtv/psx-rgb-ws.json`, mode 5, source 256 by 240, frame 0,
field 0 and zero-based line 4, production ends at **17,062** and the control
at **17,063**. Although direct FP32 matches some profiles, the shared function
is mapped to priority 1 rather than introducing a mode-specific implementation.
The proposal is limited to the tested generated profiles and mode-zero cases,
integer line inputs and canonical descriptor domain. The test does not cover
arbitrary descriptors or full rendering.

The compute and isolated fragment SPIR-V contain no FP64. Stable/nightly
RetroArch Vulkan and Windows D3D12 compilation passed in `run-jnh6qrje`,
`run-2r_43u7f`, `run-alf3vynm` and `run-crhjjle3`, respectively, under
`var/retroarch-test-logs`. Nightly used RSLC with compiler-table reflection on
Vulkan and direct HLSL/tables on D3D12. These are compiler checks, not D3D
numerical execution. Both pixel candidates add constant work per line range;
the simplified path omits the multiply and divide.

### Pixel-domain sample positions

The [position regression](../../tests/test_vulkan_pseudo64_consumers.py) compares
the production `raster_position` with the JSON-derived line and offset and
an [FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-pixel-position.comp).
For the same **244** preset-derived fields, it tests the first two samples,
midpoint and last valid sample of every line. All **281,064** profile
positions agree, including alternating clocks, exceptions and fractional-height
final fields. An additional **1,912** packaged mode-zero positions match.
The candidate applies to canonical generated descriptors with at most one
exception, integer in-field samples, and the tested sub-`2^24` boundaries;
full caller rendering and arbitrary descriptors are not covered.

The candidate retains the production uniform, alternating, exceptional and
fallback-search structure while simplifying pixel-width ratios to clock sums.
Integer clock starts are exactly representable in binary32. In the sampled
fields, nominal widths are at most 3,420 and line indices at most 313; adjacent
integer samples remain separated from the next uniform-line or line-pair
boundary by more than a binary32 ULP at the corresponding quotient. The
priority-0 control demotes the original multiply/divide/ceiling sequence in
uniform fields and changes **14,800** sampled positions. For
`consumer/generic-composite.json`, mode 7, source height 224, frame 0, field 0
and sample **81,510**, production returns offset **0** on line **95**, while
the control returns offset **-1** on that line. A shared priority-1 proposal
therefore retains the common logic and substitutes the pixel-domain
simplifications, without a mode-specific implementation.

The compute and isolated fragment SPIR-V contain no FP64. Stable/nightly
RetroArch Vulkan and Windows D3D12 compilation passed in `run-b9o9bt4z`,
`run-ynukisyx`, `run-uv_7toma` and `run-mh_q5t7y`, respectively. Nightly
used RSLC with compiler-table reflection on Vulkan and direct HLSL/tables on
D3D12. These are compiler checks, not D3D numerical execution. The existing
fallback search is bounded by the field line count: at most nine iterations
for the sampled profiles; mode zero takes the uniform path.

### Pixel-domain descriptor consumers

The [descriptor regression](../../tests/test_vulkan_pseudo64_consumers.py) feeds
the production GPU's binary32 width, raster descriptor and exception into a
[shared FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-pixel-raster.inc).
It does not look up or branch on the profile mode. For all **282,976** position
records above, the candidate and actual `raster_position` and
`raster_line_range` procedures match the independent JSON-derived line,
offset, start and width on the RTX 4060 Ti. The inputs are passed through
buffers, not timing textures. Seven unsupported descriptor/sample controls
return an explicit experimental rejection sentinel.

The [clock-line regression](../../tests/test_vulkan_pseudo64_consumers.py)
also compares **1,764** descriptor-based ranges for 252 fields, including
the field end and lines 511, 1,023 and 2,047. Production, candidate and
the JSON-derived clock oracle agree, including mode zero. These additional
lines matter because display filters can compute clock ranges before rejecting
out-of-field output pixels. They are sampled boundaries, not proof for
arbitrary line indices.

The proposed contract accepts a positive integer binary32 pixel width,
valid generated descriptor with at most one exception, and integer in-field
samples with field clocks below `2^24`. It retains the existing uniform,
alternating and exception paths and simplifies pixel-width ratios to clock
values. Invalid or out-of-domain production behavior still needs a defined
contract; malformed transport remains excluded. Forwarding a binary32 width
without promotion is priority 0, while the shared raster operation is the
priority-1 proposal and uses the direct-FP32 counterexamples above.

The Famicom RGB/special shaders use binary32 `FrameWidth`; the active-region
helper consumes the same line range. Both current timing-send and legacy
Sys-YC3 pixel callers also supply binary32 widths. Reusing the candidate's
position/range results preserves the unchanged downstream inputs for the
sampled states; this is a same-state argument, not a texture-backed consumer
or complete render test. Other phase, storage, transport and width-generation
operations are not resolved by this mapping.
Clamp's clock-window and active-left queries, the RGB/YBR filters' clock
ranges, and the timing-send fit scan also use the nominal binary32 base width.
Their clock-range calls can use the same method; their working-width raster,
sampling, window and fit operations remain independently unresolved.

The compute and isolated fragment SPIR-V contain no FP64. Focused RetroArch
stable/nightly Vulkan and Windows D3D12 compilation passed, respectively, in
`run-anj4kxvj`, `run-127naij1`, `run-swbultsw` and `run-vst36pjt` under
`var/retroarch-test-logs`. Compilation does not establish D3D numerical
equivalence. The descriptor conversion is constant work; the candidate's
existing search bound is unchanged.

## Adjusted-width uniform raster audit

The [adjusted-width regression](../../tests/test_vulkan_pseudo64_consumers.py)
uses each fixed SD width rounded to binary32, independently derives profile
clock boundaries from JSON, and compares production and two GPU controls.
It covers 140,604 line-end records at 16 and 32 MHz from shipped SD preset
field configurations. Direct binary32 multiply/divide/ceil differs in 2,384
records, including 60 with nonuniform descriptors.

For the 127,216 records with uniform descriptors, the experimental
[split-width control](../../tests/experiments/shadercases/integration/adjusted-raster-audit.comp)
computes `line * floor(width) + ceil(line * (width - floor(width)))` and
matches the independent separately rounded binary64 boundary in every
record. For the Mega 6 PAL 256 case, `width = 2057 + 43/4096`; at boundary
191, this gives 392890, whereas the direct binary32 control gives 392889.
These are arithmetic and GPU comparisons, not rendered-image evidence.

The split is a priority-1 candidate for the tested uniform fixed-width
domain, not a proof for arbitrary FP32 widths, line counts, descriptors or
compilers. Precomputed per-profile boundaries are an unimplemented
priority-3 candidate for fixed nonuniform descriptors. Earlier comparisons
against exact-rate widths remain historical and must not be used as
adjusted-width acceptance evidence.

## Non-pixel working-rate raster controls

The following results use the historical exact-rate width.

The [working-raster regression](../../tests/test_vulkan_pseudo64_consumers.py)
exercises the shared non-pixel profile-geometry candidate at the 32 MHz SD
working rate for fields derived from shipped SD display presets. It tests the
first and last valid sample of every line, with frame and field parity,
against production and independently rounded JSON-derived widths, boundaries
and positions. All **140,532** records matched on the RTX 4060 Ti, and the
candidate compute SPIR-V contains no FP64. This reuses the bounded candidate
and compiler probes in [stage 3](PSEUDO64_STAGE3_REPORT.md#bounded-profile-geometry).

The [direct-FP32 control](../../tests/shadercases/integration/control-working-raster.comp)
narrows the production width and separately computes the original boundary
multiply, divide and ceiling. It differs in **2,184** records. For
`arcade/m6.json`, mode 13, source height 192, frame 0, field 0 and zero-based
line 287, production ends at **592,420** while the control ends at **592,419**.
The discrepancy rejects that priority-0 method, not every possible higher-tier
approach. This is subset evidence within the single non-pixel raster entry:
variable VGA rates, mode-zero behavior, other callers and full supported
bounds remain unresolved.

## Realized VGA zero-working-rate domain

The zero-working-rate domain is covered only where shipped presets actually
reach it. The [Teradrive preset](../../presetdata/input/computer/teradrive.json)
combines profile 4 (MD) with `sys/rgb-vga` and `crt-rgb-vga`, and defines a
30 MHz VGA output rate. The
[PC-KD863G preset](../../presetdata/input/computer/pckd863g.json) combines profile
6 (PC Engine) with `crt-rgb-vga` and defines a 25 MHz VGA output rate.

In this domain, [display-rgb-vga-filter.slang](../../shaders/display-rgb-vga-filter.slang)
passes zero as the working rate and a positive parameter as the output rate.
The [VGA beam](../../shaders/beam-vga.slang) also uses the same zero-working,
positive-output split. `sys-bandlimit-vga.slang` uses zero directly for nominal
VGA geometry rather than the 32 MHz SD working rate.

The paired `pseudo64-profile-vga-storage` probe compares the real
`contract_working_frame_width(mode, 0.0)` input nominal width and
`contract_working_frame_width(mode, output_rate)` output width with the
stage-2 FP64-free width limbs. Profile IDs are not generated mode IDs:
Teradrive's profile 4 maps to modes 11-18, and PC-KD863G's profile 6 maps to
modes 22-23. The test derives those mode IDs and documented source sizes from
the timing JSON, and the rates from the presets. It tests both frame and field
parities. Candidate SPIR-V contains no FP64.

On the NVIDIA RTX 4060 Ti, 120 cases matched both the production storage lengths
and an independently rounded JSON-derived oracle. The previous test mistakenly
used generated modes 4 and 6, both SFC, while labeling them MD and PC Engine;
its VGA preset coverage claim was invalid. This does not establish full preset
allocation behavior.
