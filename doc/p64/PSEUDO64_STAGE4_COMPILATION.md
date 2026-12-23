# Pseudo-FP64 Stage 4: Compiler Evaluation

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and [PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md).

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

The [field-rate staging helper](../../tests/experiments/harness/pseudo64_field_rate_experiment.py)
shares its JSON-derived profile data with the GPU regressions.
The [consumer staging helper](../../tests/experiments/harness/pseudo64_consumer_compilation.py)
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
