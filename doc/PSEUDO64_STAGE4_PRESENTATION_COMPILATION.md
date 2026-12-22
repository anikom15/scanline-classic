# Pseudo-FP64 Stage 4: Presentation and Compiler Matrix

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).

## Realized presentation fitting

The [production reference](../tests/shadercases/integration/reference-profile-presentation.comp)
calls `timing_profile_presentation_fits` with the real output width, the
profile-derived field height and the preset filter dimensions. The
[FP64-free candidate](../tests/shadercases/integration/pseudo64-profile-presentation.comp)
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

The expanded [preset regression](../tests/test_vulkan_pseudo64_consumers.py)
derives all 41 shipped presets, filter dimensions, parameters and documented
source modes from JSON. It runs the actual GPU `timing_profile_select` and
checks 1,676 automatic, regional-remap and documented manual mode selections
against the JSON rules. The mode-specific fit comparison covers 8,816
frame/field records: 7,040 fit and 1,776 do not. Defaults for the shipped
presets fit; the non-fit cases use valid `VGA_OUTPUT_FS` settings on the two
shipped VGA presets, including zero/pixel-clock fallback, the 300 MHz limit,
and neighboring 0.1 MHz UI steps around each sampled transition. The FP64
reference, candidate and independent separately rounded oracle agree in every
record. These are valid settings of real pipelines, not hypothetical pipeline
combinations.

The [filter integration harness](../tests/harness/presentation_filter.py)
executes the real RGB and legacy YBR frame and full FIR sample procedures with
only the fit decision replaced by the candidate. It uses actual preset filter
parameters and input/output dimensions, including 2048-by-2048 VGA inputs and
1024-by-1024 SD inputs. Across all 39 non-send presets, 2,724 requested
fragment records cover the first and last documented source cases per selected
mode, both fit and non-fit VGA settings, active and out-of-frame positions,
deskew and real sampled RGBA32F images. Production and candidate outputs
matched bit-for-bit; records are padded to the harness's 11-pixel row size.

The two shipped PC Engine timing-send presets use a different
`display_component_presentation_fits` path. A separate
[FP64-free descriptor candidate](../tests/experiments/shadercases/integration/pseudo64-send-presentation.inc)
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
matrix below. No production migration or D3D12 numerical equivalence is claimed.
The profile candidate computes one bounded scaled boundary per field line and
is used in frame setup; the current test adaptation repeats setup per fragment.
The send candidate computes the maximum clock count and one boundary per
fragment. Each boundary can require the 24-bit product and normalization and
up to 52 quotient and 52 fractional-bit iterations described in the
[uniform field-length candidate](PSEUDO64_STAGE4_SAMPLING.md#bounded-uniform-field-length-candidate); these are
operation bounds, not production-pass timings.

### VGA fitting priority controls

The [Vulkan transition regression](../tests/test_vulkan_pseudo64_consumers.py)
finds each sampled real VGA preset's binary32-rate fit transition with the
independently rounded oracle, then tests four adjacent binary32 rates on each
side. It derives dimensions, modes, source heights and frame/field parity
from the shipped presets. These rates are within the configured
`0..300 MHz` range; they include fractional values between menu steps.

On the RTX 4060 Ti, the FP64 production decision and oracle matched all
**936** distinct records. The FP64-free
[controls](../tests/experiments/shadercases/integration/pseudo64-profile-presentation-float.comp)
use the GPU-generated width's binary32 high component. Directly demoting the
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

The [texture-state regressions](../tests/test_vulkan_pseudo64_consumers.py)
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

## Bezel reflection and include isolation

The post-pipeline `BORDER` texture is explicitly declared and maps to valid
PNG assets under `share/`; it is not missing from the preset. An include-only
audit containing `common.inc`, `decibel.inc`, `color.inc`, `digital.inc`,
`gamma.inc`, `random.inc`, and `subframe.inc` passed both actual RetroArch
stable and nightly Vulkan binaries.

A reduced bezel-shell probe passed both binaries when it contained only
`MVP`, `OutputSize`, and a compile-time HDR constant. A single push-member
probe containing only `EnableHDR` failed on stable Vulkan with
`Unknown semantic found`, while the same probe passed nightly Vulkan.
This isolates the stable-compatible blocker to the unavailable
`EnableHDR` reflection semantic, not to include resolution or `#ifndef`
preprocessing.

The `#ifndef OPTION_STABLE_HDR` sanity probes also passed:

- a compile-time `OPTION_STABLE_HDR` variant passed stable and nightly;
- the runtime `EnableHDR` branch passed nightly;
- the runtime branch failed stable with `Unknown semantic found`.

The standalone shader harness now separates stable and nightly variants:
stable output uses `config/options.cfg` with `#define OPTION_STABLE_HDR 0`,
while nightly output omits `options.cfg`. Stable/nightly portable configs point
to separate `var/shader-compilation/stable/presets` and
`var/shader-compilation/nightly/presets` directories. Isolated stable and
nightly bezel presets passed their matching actual RetroArch binaries with the
matching configuration.

## Candidate compiler matrix

Seventeen isolated candidate probes passed the actual stable and nightly
RetroArch binaries on Vulkan and Windows D3D12 with the NVIDIA RTX 4060 Ti:
68 individual runs, with no failures. Each run used one preset and driver.
Nightly Vulkan reported RSLC and compiler-table reflection; nightly D3D12
reported RSLC and direct compiler HLSL/tables. Logs under
`var/retroarch-test-logs` contain all four releases/drivers per directory:

| Probe | Log directory |
| --- | --- |
| Field rate | `run-y_yws4po` |
| Generated-profile phase | `run-1qy5m79_` |
| Profile width | `run-bk1fwcp4` |
| Profile geometry | `run-p865w3_i` |
| Timing-texture consumer | `run-0o2z3_ap` |
| Profile deskew | `run-5rz4azbo` |
| Profile clamp | `run-me61s9hn` |
| Uniform field length | `run-rk0dbxdo` |
| Exceptional-field storage | `run-yg26ilqn` |
| VGA storage | `run-wnyiv6h5` |
| Presentation fitting | `run-oq_xl6xf` |
| Timing-send presentation fitting | `run-pas36for` |
| Famicom phase and index | `run-t18ni34o` |
| Famicom full waveform | `run-qxvcpj9k` |
| RGB nearest texture sampling | `run-klr3d3et` |
| Clamp window generation | `run-s1fl5z0f` |
| Clamp texture sampling | `run-_3k2_zpx` |

The [field-rate staging helper](../tests/experiments/harness/pseudo64_field_rate_experiment.py)
shares its JSON-derived profile data with the GPU regressions.
The [consumer staging helper](../tests/experiments/harness/pseudo64_consumer_compilation.py)
adapts the existing compute or sampled-fragment candidates to standalone
Slang fragments, preserving their arithmetic while replacing buffer transport
with sampled inputs. Generated sources and presets are content-addressed under
`var/`. Separately compiled Vulkan fragment SPIR-V for all 17 probes has no
FP64. These probes do not include the bezel options file; the stable/nightly
options distinction for actual package shaders is tested separately above.

These are compilation smoke tests, not numerical comparisons on D3D12,
complete production shader integration, or a claim that the Famicom and
presentation candidates are ready for migration. Future candidates or
changed implementations require their own compilation checks.

The new half-width probe and the refactored timing-send presentation probe
also passed individually on stable/nightly Vulkan and Windows D3D12. Their
respective logs under `var/retroarch-test-logs` are
`run-fbz1ofwj`, `run-_tzf2crq`, `run-d3v46w3h`, `run-2vk6hqlw`, and
`run-u1x4w1cy`, `run-5j5zridx`, `run-cxl1299n`, `run-xkoqqb7c`
(stable Vulkan, stable D3D12, nightly Vulkan, nightly D3D12). Both isolated
fragment SPIR-V modules are FP64-free. Nightly Vulkan used RSLC and
compiler-table reflection; nightly D3D12 used RSLC and direct HLSL/tables.
The isolated SD Delta candidate also passed those four compiler paths in
`run-sx8vw5hp`, `run-uewvvvxm`, `run-vgmv8wsu` and `run-jq0dgi98`,
respectively. Its compute and isolated fragment SPIR-V are FP64-free; nightly
again used RSLC with compiler-table reflection on Vulkan and direct
HLSL/tables on D3D12.
