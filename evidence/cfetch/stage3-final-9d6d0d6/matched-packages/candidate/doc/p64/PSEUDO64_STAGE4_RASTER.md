# Pseudo-FP64 Stage 4: Raster Domains and VGA

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).
Historical evidence; see [current status](FP32X_API_IMPLEMENTATION_PLAN.md).

## Nominal-width fallback

The [width-fallback regression](../../tests/shader_tests/consumer_precision/test_consumer_storage_raster.py)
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

The [pixel-raster regression](../../tests/shader_tests/consumer_precision/test_consumer_storage_raster.py)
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

The [position regression](../../tests/shader_tests/consumer_precision/test_consumer_storage_raster.py) compares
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

The [descriptor regression](../../tests/shader_tests/consumer_precision/test_consumer_storage_raster.py) feeds
the production GPU's binary32 width, raster descriptor and exception into a
[shared FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-pixel-raster.inc).
It does not look up or branch on the profile mode. For all **282,976** position
records above, the candidate and actual `raster_position` and
`raster_line_range` procedures match the independent JSON-derived line,
offset, start and width on the RTX 4060 Ti. The inputs are passed through
buffers, not timing textures. Seven unsupported descriptor/sample controls
return an explicit experimental rejection sentinel.

The [clock-line regression](../../tests/shader_tests/consumer_precision/test_consumer_storage_raster.py)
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

Both pixel-domain noise passes now select this same pixel raster explicitly.
The production noise line-start helper matched the JSON-derived start for all
282,976 sampled pixel positions, including mode zero; the adjusted-width path
matched 140,604 fixed-SD line-end cases. Trace noise uses the pixel path;
DSP and IQ noise now use the checked FP32 working path. These are
sample-position checks, not complete noise render comparisons.

The compute and isolated fragment SPIR-V contain no FP64. Focused RetroArch
stable/nightly Vulkan and Windows D3D12 compilation passed, respectively, in
`run-anj4kxvj`, `run-127naij1`, `run-swbultsw` and `run-vst36pjt` under
`var/retroarch-test-logs`. Compilation does not establish D3D numerical
equivalence. The descriptor conversion is constant work; the candidate's
existing search bound is unchanged.

## Adjusted-width uniform raster audit

The [adjusted-width regression](../../tests/shader_tests/consumer_precision/test_consumer_storage_raster.py)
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

Production uses a split with an FMA residual for uniform descriptors when
the width is a finite binary32 value at least one, and the requested exact
boundary does not exceed `2^24`. Non-sentinel descriptors also require a
positive integer nominal clock count below 16384. An FMA residual checks the
product against the boundary limit even when binary32 rounding lands exactly
on `2^24`; another corrects the fractional product's ceiling. The resulting
integer boundary is exactly representable. The inverse mapping accepts
integer samples below `2^24`, then corrects its binary32 line estimate against
the exact boundaries until it contains the sample. It does not require the
following boundary to be representable when that boundary exceeds `2^24`.
The P64 raster implementation remains available to tests as a reference, but
production working-domain callers reject inputs outside the supported domain.

A Vulkan boundary regression covers seeded widths and samples near `2^24`,
including widths above 16384. On the RTX 4060 Ti, width
`1.5163707733154297` at sample 16777214 produced an initial division estimate
two lines above the rational result; correcting only once gave offset -1.
Iterative correction matches the rational line and offset in this case.

On the RTX 4060 Ti, **14,626** first/last/adjacent boundary positions across
**563** widths matched independent rational expectations and both uniform
descriptor forms. Widths include GPU-produced fixed and selectable values
for all modes and 500 seeded synthetic values; **259** inverse estimates
required correction. The existing fixed-SD audit also passes all 140,604
line-end records, including the 127,216 uniform records. These are sampled
arithmetic checks, not complete rendering or cross-device acceptance.

Isolated `sys-yc` and `display-cv` compilation passed stable Vulkan/D3D12
and Nightly Vulkan. Both Nightly D3D12 probes failed with `No HLSL with
tables`; no run timed out. Logs under `var/retroarch-test-logs` are
`run-qx24371m`, `run-oe6bpndk`, `run-45bgxin_`, `run-ne09u6tc`,
`run-lv5xzauq`, `run-rj40u0hm`, `run-nnjhobzl`, and `run-kplfp9ta`,
respectively. At the time of those probes the dispatch retained the P64
fallback; the later caller migration removes that production dependency.

The extended regression also covers the real VGA presets' 0.1-8.0 MHz UI
steps and an FMA rounding counterexample at width `1.9025559425354004`,
boundary 626. With the current 0-250 MHz menu, all **130,052** combinations
of the two shipped VGA presets' selected modes, source heights, field parities
and 0.1 MHz steps pass the production uniform-width descriptor and boundary
guards through line 512, even for rates rejected by presentation fitting.
Widths below 512 reach raster. The shipped 2048-by-512 presentation texture
still rejects much of the menu range; this result does not certify full
pipeline support or every raster sample caller.

The VGA RGB filter rejects out-of-field rows before directly using the
bounded split-width line range, without a P64 raster fallback. The SD RGB path
now uses the checked working raster. The direct result matches rational line
starts and lengths in the adjusted-width regression and the wider VGA audit.
The full RGB filter also matches a test-only P64-range reference on sampled
4096-sized presentation inputs, including padding rows. VGA and system
pixel-clock clamp and pixel-clock trace noise use the existing pixel raster;
working-domain clamp, DSP and IQ noise use checked working raster. Shipped
sampling, storage and initial phase have since moved off P64. A GPU check of
**3,056** automatically selected preset-field clamp windows matches the
independent clock oracle.

For a hypothetical 4096-by-4096 output, the same VGA field/rate audit finds
**16,740** additional fitting combinations, with maximum fitting rates from
63.7 to 64.4 MHz depending on mode. **100,194** boundary-adjacent positions in
all fitting combinations match the rational oracle through the production
uniform raster, including **50,220** in the additional combinations. A separate
fragment test exercises **1,056** sampled records with an
actual 4096-by-4096 input image and a 4096-by-4096 presentation size; its
small output image collects selected fragments rather than rendering a full
4096-by-4096 frame. It includes accepted 40 MHz and rejected 250 MHz settings.

An earlier **156,052**-record run covered the former 0-300 MHz menu range.
Its fit gates allowed widths as small as **6.3555565** and rejected widths
at least 16384. Those high-width cases are outside the current menu range.
The VGA audits do not cover manual changes to a preset's timing profile or mode.

### Hypothetical UXGA/85

For future multi-scan work, a synthetic progressive 1600x1200 at 85 Hz uses
2,160 clocks per line, 1,250 total lines and a 229.5 MHz pixel clock. At
229.5 and 250 MHz Fs its adjusted binary32 widths are 2,160 and
2,352.941162109375 samples, respectively; both fit the dimensions of a
4096-by-4096 texture. A Vulkan compute test compares **52** first, boundary
and last-line cases with a rational oracle. Production range and inverse position results match. All 52 cases now use
the uniform FP32 fast path, including lines past 1023. This observation does
not certify future multi-scan support. No UXGA profile or complete UXGA
filter/render pipeline was tested.

## Nonuniform adjusted-width raster

The only nonuniform catalog descriptors are SFC modes 1-4, with one
exceptional line in affected fields, and PlayStation mode 5, with
alternating line clocks. At the fixed 16/32 MHz SD rates, the shared raster
now uses compensated binary32 products and corrects the candidate integer
boundary by comparing exact FMA residuals. In the supported domain, width is
in `[512, 16384)`, nominal and line clocks are positive integers below
16384, cumulative clocks and resulting boundaries are below `2^24`, and
fields have at most 1024 lines and one valid exception. Inverse mapping
searches these monotonic boundaries. Production rejects unsupported inputs;
the P64 reference remains test-only.

The width has at most 14 fractional bits, so a noninteger exact ratio is at
least `1 / (16383 * 2^14)` from an integer. In the stated boundary domain,
binary64 division cannot round such a value across an integer. FMA residuals
therefore reproduce the existing binary64 ceiling without a generated
boundary table. The focused Vulkan regression checks **40,164** first,
middle and last sample positions across **13,388** nonuniform line/rate
records, using independently derived JSON clocks and exact rational
binary32 widths. The direct-FP32 control differs in 60 line records.
Full rendering, runtime cost and cross-backend numerical acceptance remain
open.

The checked working raster is now used by both composite and YC display
families, Sys-YC modulation, DSP/IQ noise, working-domain clamp and SD
RGB/YBR line ranges. RGB/YBR skip padding rows before requesting a range.
Unsupported positions and ranges propagate a diagnostic, including
nonuniform samples at or beyond the last field boundary; they do not
silently select a line. Nonuniform sub-512 widths in historical synthetic
clamp controls are rejected, not treated as preset-supported rates.
An independent JSON/rational Vulkan audit checks the first and last stored
samples, noise line starts and clamp previous-line bounds for **976** DSP/IQ
records across **244** preset field states, including half-line storage and
exceptional descriptors. The production working-range audit covers **140,604**
fixed-SD line records; the nonuniform position audit covers **40,164**
first/middle/last positions. These arithmetic checks do not certify rendered
output, multi-scan nonuniform geometry or other GPUs and backends.

## Non-pixel working-rate raster controls

The following results use the historical exact-rate width.

The [working-raster regression](../../tests/shader_tests/consumer_precision/test_consumer_storage_raster.py)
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
