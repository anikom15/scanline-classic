# Pseudo-FP64 Stage 4: Presentation

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).
Historical evidence; see [current status](FP32X_API_IMPLEMENTATION_PLAN.md).

## Realized presentation fitting

The [production reference](../../tests/shadercases/integration/reference-profile-presentation.comp)
calls `timing_profile_presentation_fits` with the real output width, the
profile-derived field height and the preset filter dimensions. The
[FP64-free candidate](../../tests/shadercases/integration/pseudo64-profile-presentation.comp)
feeds the stage 2 output width through the stage 3 profile raster limbs and
compares each separately rounded line width against the texture width. The
earlier candidate incorrectly used differences of rounded cumulative sample
boundaries; an out-of-scope boundary probe exposed that arithmetic error, but
did not establish an observed failure at a shipped preset's filter dimensions.

The original RTX 4060 Ti regression covered 556 frame/field cases for
selected SD and VGA RGB presets; all fit and matched production and an
independently rounded oracle. That test supplies mode IDs directly. An earlier
matrix mislabeled modes 2-6 as profile IDs and used source height in place of
production field height; its broader coverage claim was invalid.

The expanded [preset regression](../../tests/shader_tests/consumer_precision/test_consumer_presentation.py)
derives all 41 shipped presets, filter dimensions, parameters and documented
source modes from JSON. It runs the actual GPU `timing_profile_select` and
checks 1,676 automatic, regional-remap and documented manual mode selections
against the JSON rules. The mode-specific fit comparison covers 8,816
frame/field records: 7,040 fit and 1,776 do not. Defaults for the shipped
presets fit; the historical non-fit cases used then-valid `VGA_OUTPUT_FS` settings on the two
shipped VGA presets, including zero/pixel-clock fallback, the 300 MHz limit,
and neighboring 0.1 MHz UI steps around each sampled transition. The FP64
reference, candidate and independent separately rounded oracle agree in every
record. The current menu maximum is 250 MHz; the former limit is now outside
scope.

The [filter integration harness](../../tests/harness/presentation_filter.py)
executes the real RGB and legacy YBR frame and full FIR sample procedures with
only the fit decision replaced by the candidate. It uses actual preset filter
parameters and input/output dimensions, including 2048-by-2048 VGA inputs and
1024-by-1024 SD inputs. Across all 39 non-send presets, 2,724 requested
fragment records cover the first and last documented source cases per selected
mode, both fit and non-fit VGA settings, active and out-of-frame positions,
deskew and real sampled RGBA32F images. Production and candidate outputs
matched bit-for-bit; records are padded to the harness's 11-pixel row size.

The two shipped PC Engine timing-send presets use a different
`display_raster_presentation_fits` path. A separate
[FP64-free descriptor candidate](../../tests/experiments/shadercases/integration/pseudo64-send-presentation.inc)
uses the transported width components, exact half-width scaling and maximum
line clocks. Its supported valid-descriptor domain has positive integral
clocks and `ceil(height) * maximum <= 2^24`; the tested send presets satisfy
it. All 144 documented send-mode/frame/field fit cases matched the actual
descriptor function and a separately rounded oracle. For 792 requested
fragment records, the actual send-based YBR fragment also matched with the
candidate substituted. The timing texels come from the production GPU send
fragment and are read through a sampled image; the test places them in the
first row of the same image as the synthetic filter input and supplies their
logical 11-by-1 size. It does not exercise two separate sampled resources.

These are sampled filter integrations, not complete preset renders: the
non-send frame procedures and send vertex-derived filter designs are evaluated
per fragment, the input colors are synthetic, and output is compared as
RGBA32F before the production R16 conversion. Other FP64 operations in the
hybrid filter remain production code. The fitting candidates and their isolated
RetroArch fragment probes are FP64-free; both candidates passed the compiler
matrix below. These historical candidate checks do not certify the later
production migration or D3D12 numerical equivalence.
The profile candidate computes one bounded scaled boundary per field line and
is used in frame setup; the current test adaptation repeats setup per fragment.
The send candidate computes the maximum clock count and one boundary per
fragment. Each boundary can require the 24-bit product and normalization and
up to 52 quotient and 52 fractional-bit iterations described in the
[uniform field-length candidate](PSEUDO64_STAGE4_LENGTH_DESKEW.md#bounded-uniform-field-length-candidate); these are
operation bounds, not production-pass timings.

### PC Engine uniform FP32 fitting

For the two intended PC Engine send presets, the priority-0
[uniform FP32 candidate](../../tests/experiments/shadercases/integration/pseudo64-send-presentation.inc)
preserves the multiply/divide order while using the transported width's high
component. The [domain and threshold proof](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#pc-engine-timing-send-fit-resolution)
establishes a required width of 1,017 for both modes and their frame/field
states; the actual 2048-by-512 textures fit.

On the RTX 4060 Ti, the focused compute regression compared production,
candidate and a separately rounded oracle in 80 records across both presets,
both modes and frame/field inputs. In addition to actual dimensions, it uses
synthetic dimensions on either side of the width and height fit boundaries;
these are robustness controls, not additional preset configurations. The
sampled-image full-filter test also matched production for all 792 requested
fragment records with this candidate substituted. It has the same shared-image
and hybrid-filter limitations described above.

The isolated send-presentation probe, retaining both the uniform FP32 and
bounded descriptor candidates, compiled under stable and nightly RetroArch
with Vulkan and Windows D3D12 (4/4). This is compiler evidence, not D3D12
numerical execution or a production migration.

### PC Engine uniform FP32 output length

The [uniform FP32 length candidate](../../tests/experiments/shadercases/integration/pseudo64-send-presentation.inc)
uses the same transported width component and preserves the clock-count,
product and division order. The [rounding argument](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#pc-engine-timing-send-output-length-resolution)
establishes output lengths 266425 and 267442 for the two intended modes.

The RTX 4060 Ti compute regression compared the candidate with production
and a separately rounded oracle in 80 records across both presets, modes and
frame/field inputs. Texture dimensions varied as fitting controls; they do
not affect the length. The sampled-image full-filter comparison also matched
production for all 792 requested fragment records with only length replaced,
subject to the shared-image and hybrid-filter limits above. The updated
isolated probe compiled in stable and nightly RetroArch on Vulkan and Windows
D3D12 (4/4); D3D12 numerical execution was not tested.

### VGA fitting priority controls

#### Adjusted-width contract

The transition regression now searches production decisions using the
GPU-produced adjusted width, then checks four neighboring binary32 rates on
each side against an independent JSON geometry and binary64 arithmetic oracle.
On the RTX 4060 Ti, production, direct FP32 scaling and cross-multiplication
all matched in **936** sampled cases. This makes direct FP32 a priority-0
candidate for this contract, not a proof over all profiles, rates, dimensions
or backends. It is not yet integrated or certified.

#### Historical exact-rate contract

The following counterexamples use the former exact-rate width and do not
establish a need for P64 under the adjusted-width contract.

The [Vulkan transition regression](../../tests/shader_tests/consumer_precision/test_consumer_presentation.py)
previously found each sampled real VGA preset's binary32-rate fit transition
with the independently rounded oracle, then tested four adjacent binary32
rates on each side. It derived dimensions, modes, source heights and frame/field parity
from the shipped presets. These rates are within the configured
former `0..300 MHz` range; they include fractional values between menu steps.

On the RTX 4060 Ti, the FP64 production decision and oracle matched all
**936** distinct records. The FP64-free
[controls](../../tests/experiments/shadercases/integration/pseudo64-profile-presentation-float.comp)
used the GPU-generated width's binary32 high component. Directly demoting the
multiply/divide/ceiling changes **56** decisions. An algebraic control that
cross-multiplies the binary32 width and texture threshold also changes
**56**. For `computer/pckd863g.json`, mode 23, source 282 by 242, frame
and field 0, output 2048 by 512, and rate bits `0x4200e525`
(32.22377395629883 MHz), production rejects the fit while both controls
accept it. These reject the tested priority-0 and priority-1 approaches,
not every approach at either tier. The controls' SPIR-V contains no FP64;
the bounded limb fitting candidate and its compatibility tests are separate
from these negative controls.

## Representative texture and filter states

The [texture-state regressions](../../tests/shader_tests/consumer_precision/test_consumer_presentation.py)
compare production and the presentation-fit replacement on actual sampled
RGBA32F images for all five shipped display pipeline families. Four
representative non-send presets exercise CV, YC, SD RGB and VGA RGB at their
real input and output dimensions, both frame counts and field inputs, three
valid filter settings (preset, narrow and wide), six output positions and
three source patterns (gradient, alternating and sparse impulses). All
**864** requested fragment records match bit-for-bit on the RTX 4060 Ti.
The tests also require the patterns and filter settings to produce distinct
outputs, rather than passing only because every fragment is blank.

The timing-send regression exercises the shipped PC Engine composite preset
in modes 22 and 23 with three frame/field combinations, the same filter
settings and source patterns, and eleven output positions. All **594**
requested records match. Its timing texels are generated by the production
send fragment and sampled with the image; timing and color share one test
image. Both studies substitute only presentation fitting: other FP64 filter
operations remain production code. Together with the broader preset and
texture comparisons above, this covers representative texture and filter
states, not every setting, an entire preset render, or numerical acceptance
of the still-unmapped filter arithmetic.

Details continue in [Pseudo-FP64 Stage 4: Compiler Evaluation](PSEUDO64_STAGE4_COMPILATION.md).
