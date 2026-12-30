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

For these probes, the standalone shader harness separated stable and nightly
variants: stable used `config/options.cfg` with `#define OPTION_STABLE_HDR 0`,
while nightly omitted `options.cfg`. Isolated stable and nightly bezel presets
passed their matching actual RetroArch binaries with the matching configuration.
For the current per-release and per-driver harness, see
[`CONTRIBUTING.md`](../../CONTRIBUTING.md#single-shader-compilation).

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

## Post-migration compilation and investigations

These are compilation observations on the RTX 4060 Ti, not D3D12 numerical
or visual verification. Stable package probes used `OPTION_STABLE_HDR 0`.
Times include RetroArch startup and are not isolated compiler measurements.

The original SFC preset passed both Vulkan releases, but stable D3D12 timed out
at 300 s in legacy YBR and nightly D3D12 overflowed its stack in noise
(`run-vcwabb6o`). Isolated nightly D3D12 reproduced the noise overflow and RGB
and legacy-YBR timeouts. Reducing the filters to constant fragments still
timed out; bypassing generated presentation fitting compiled. Hoisting both
sets of checked scaled-ceiling calls out of the 92-branch generated dispatch,
while retaining the fallback loop, compiled. Hoisting either set alone did
not. Logs: `timed-d3d-fuvs32ux`, `filter-candidate-y5aofm4s`.

The integrated shared dispatch matched the original and a rational oracle in
3,264 fast/fallback/unsupported-denominator records plus 24 invalid records.
Three isolated filters passed all four targets. A direct-FP32 control compiled
but changed 304 line values and 156 fit decisions in 52 synthetic fallback
states; it was rejected, not used to relax the exact fit contract. The
supported-domain cases were sampled, not exhaustively proven.

For noise, bypassing uniform raster work or the checked product compiled;
the precise compiler cause was not established. The integrated bounded
product uses a rounded multiplication, `fma` residual and correction, with
support checks and correction loops retained. It matched the previous search
in 12,060 GPU records; a CPU binary32 model matched 1,186,995 sampled
boundaries. Disabling residual correction exposed four position errors.
The same bounded boundary in the timing-send filter's uniform range passed
1,514 rational-oracle GPU cases. The RSLC emitter lowers `fma` to `mad`;
D3D12 compilation does not establish fused numerical behavior. Logs:
`noise-investigation-vpjbx5rw`, `fp32x-noise-beam`,
`send-filter-integrated`, `full-integrated-raster`.

Nightly D3D12 also rejected beam's `textureQueryLevels`: RSLC emitted a
texture and sampler for a helper that accepts only the texture. A local
emitter correction passed `rslc_test` and a minimal D3DCompile reproduction;
the installed nightly was not changed. The temporary beam workaround derives
mip count from dimensions and is valid only for a complete mip chain. All
five shipped beam pipelines request mipmaps, enforced by a build regression;
source markers and a local RetroArch TODO identify the restoration work.
All three isolated beam variants passed all four targets. Logs:
`beam-mip-workaround`.

After the uniform-range fix, isolated timing-send YBR, legacy YBR, RGB, VGA
RGB, noise and Famicom harnesses passed all four targets. Complete-preset
startup times were:

| Preset | Stable Vulkan | Stable D3D12 | Nightly Vulkan | Nightly D3D12 |
| --- | ---: | ---: | ---: | ---: |
| `consumer/pceav-send.slangp` | 10.55 s | 39.10 s | 2.90 s | 32.92 s |
| `consumer/sfc_snes.slangp` | 8.82 s | 72.22 s | 2.29 s | 65.89 s |
| `computer/pckd863g.slangp` | 4.81 s | 40.97 s | 1.87 s | 37.95 s |

The VGA case used the SFC core as a compilation fixture. These elapsed
results preceded the all-preset matrix below and are not render evidence.

### Full preset compilation matrix

On 2026-12-24, before the later test-reference lookup separation, all **244**
assigned preset/system/target cases from 41 presets passed with fresh shader
caches. Generic presets used all five
configured systems; other presets used their assigned core. The 20 initial
nightly Neo Geo failures occurred before shader loading and passed on retry
with temporary configurations pointing to the existing BIOS directory.
Successful logs were checked against preset shader sequences, GPU driver and
audio-start markers.

| Target | Slowest preset | System | Startup |
| --- | --- | --- | ---: |
| Stable Vulkan | `professional/md-rf.slangp` | MD | 11.67 s |
| Stable D3D12 | `professional/md2-rf.slangp` | MD | 79.22 s |
| Nightly Vulkan | `consumer/pce.slangp` | PCE | 2.29 s |
| Nightly D3D12 | `professional/md2-rf.slangp` | MD | 71.35 s |

These are observed maxima, not guaranteed upper bounds. Logs and timing
sidecars: `var/retroarch-test-logs/all-presets-20261224` and
`var/retroarch-test-logs/all-presets-20261224-retry`. The separately packaged
Famicom shader passed the four-target isolated matrix. Compilation alone does
not establish rendered output or D3D12 numerical equivalence.
