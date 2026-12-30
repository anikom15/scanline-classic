# Contract Fetch Stage 3 Evidence

Each entry records the scope and revision of its results. The
[plan](CONTRACT_FETCH_MIGRATION_PLAN.md) owns progress and gates. The
[baseline](CONTRACT_FETCH_BASELINE.md) records earlier evidence.

Preserved artifacts are under [`evidence/cfetch/`](../../evidence/cfetch/INVENTORY.md).
Remaining `var/` paths record where a run or command wrote at the time; except
as noted here, those artifacts were not preserved. The final gate and Stage 5
packages referenced as `var/stage3-final-9d6d0d6/` are copied to
`evidence/cfetch/stage3-final-9d6d0d6/`, and the final gate's 39 matched-pair
runs to `evidence/cfetch/librashader-test-runs/`.

## Stage 3 closure and rerun guide

Stage 3 is closed. Work proceeded in graph order, retaining a legacy reference
for each family and auditing send placement, image bindings and allocations.
The [final gate](#final-stage-3-gate-current-candidate-snapshot) supersedes
earlier pending statuses in this historical record. The
[matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md#stage-3-final-verification)
summarizes the 39 paired presets and their results.

| Family | Stage 3 disposition |
| --- | --- |
| PCE composite and IQ/RF | Prototype standardized; applicable consumer/professional routes, runtime checks and paired comparisons passed on both backends. |
| SFC/PSX/MD/Neo Geo system/signal | Timing and setup routes implemented; placement and binding audit, applicable tests and matched rows passed. |
| CV/YC SD display and presentation | Fetch consumers selected in place; matched comparisons and full-preset compilation passed. |
| RGB SD/VGA | Compact clamp/filter sends and presentation fetch routes implemented; matched rows passed. Preserve `RGBFilterInput`. |
| Famicom RGB/YC/TTL | Active-left corrected and standalone shader tested. No production input selects a Famicom graph; paired graph comparison is excluded. |
| Timing-independent nodes | No fetch required; preserve image bindings and allocations. |

The system/signal [closure](#systemsignal-verification-closure), display
[migration](#display-migration-in-place-and-verified), texel-static
[audit](#texel-static-computation-audit) and [Kaiser/RF follow-up](#kaiser-window-and-rf-audit-follow-up)
retain family detail. The [API inventory](CONTRACT_FETCH_INTEGRATION_MATRIX.md#contract-fetch-api-unit-coverage)
maps 80 public functions to tests; the
[sampler graph record](#generated-preset-sampler-binding-graph) covers the
single [specified test](CONTRACT_FETCH_SAMPLER_TEST.md). VGA render checks
resolved a tested `Phosphor3Feedback` alias conflict but are not themselves
matched comparisons. Famicom standalone evidence is not graph coverage.

### Rerunning affected verification

Use the repository virtual environment and the setup in
[contributor testing](../../CONTRIBUTING.md#tests),
[Vulkan testing](../../CONTRIBUTING.md#vulkan-shader-execution-tests),
[RetroArch setup](../../CONTRIBUTING.md#retroarch-preset-compilation) and the
[librashader guide](../LIBRASHADER_COMPATIBILITY_TESTING.md). Use the plan's
change-propagation rule to select affected rows; retain each result's original
snapshot and package hash.

1. Run focused tests for the change. When the complete suite and package build
   are required, enable Vulkan explicitly and run:

   ```powershell
   $env:SCANLINE_VULKAN_TESTS = '1'
   .\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
   .\.venv\Scripts\python.exe build.py --lint-shaders --strict-structure
   ```

   The focused API command is
   `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_contract_fetch_api.py" -v`;
   use the command in the [sampler test instructions](CONTRACT_FETCH_SAMPLER_TEST.md)
   for that graph check. Missing dependencies or GPU skips do not constitute
   complete suite evidence.
2. Run `.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend retroarch`
   and separately with `--backend librashader` for the applicable preset
   matrix. Cover D3D12 and Vulkan; RetroArch also covers supported stable and
   nightly releases. Use `--dry-run` to audit selection and resolve mapping
   warnings rather than silently accepting skipped presets.
3. For standalone coverage, generate the applicable harnesses with
   `.\.venv\Scripts\python.exe tests\harness\build-shader-presets.py`, then
   run the release/driver configurations with both runtimes as described in
   [single-shader compilation](../../CONTRIBUTING.md#single-shader-compilation)
   and the [librashader example](../LIBRASHADER_COMPATIBILITY_TESTING.md#running-tests).
   Match each `retroarch.shaders-<release>-<driver>.json` to its target;
   librashader's `--release` does not select a different runtime.
4. For each affected candidate/reference pair and valid mode, follow the
   [matched comparison procedure](../LIBRASHADER_COMPATIBILITY_TESTING.md#running-tests)
   on D3D12 and Vulkan. For example, repeat this command with `--driver vulkan`:

   ```powershell
   .\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var\cfetch-display-inplace-merged\config.json --system pce --preset candidate\presets\consumer\pceav.slangp --compare-preset legacy\presets\consumer\pceav.slangp --driver d3d12
   ```

   The example uses its recorded local configuration; select preserved
   packages and configuration that exist in the rerun environment. Require
   central-10% mean-sRGB CIEDE2000 <= 1 with matching settings and static
   fixtures; retain PNGs, logs and measurement sidecars.
5. Record revision, routes, profile/mode/scan, dimensions, settings, formats,
   commands, backend/release results, comparison values and artifact
   locations. Record failures, skips, XFAILs and missing resources with an
   owner and action. Ask for a decision if an actual exception requires a
   change to the agreed scope or acceptance criteria.

## Contract fetch API unit coverage

The working tree based on `2e1248161d23679b652e0dc4f58f237665547a5d` passed
all 14 selected Vulkan unit tests with zero skips. The GPU was an NVIDIA
GeForce RTX 4060 Ti (driver 621.47), using Vulkan SDK 1.4.370.0 and glslang
16.7.0. The [inventory](CONTRACT_FETCH_INTEGRATION_MATRIX.md#contract-fetch-api-unit-coverage)
maps all 80 functions to the tests that exercise them.

```powershell
$env:SCANLINE_VULKAN_TESTS = '1'
$env:SCANLINE_VULKAN_CACHE = Join-Path (Get-Location) 'var/cfetch-api-unit'
& .\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_contract_fetch_api.py' -v
```

The run checked Timing 1015 and 1016 validation, fixed records, exception
counts and indexing, optional Famicom records, and every FrameH state field.
Setup tests checked dimensions and versions, exact record/channel reads,
nonzero tap indices, and beam fitting across a source-height boundary.
Fixtures were synthetic RGBA32F textures. The initial sandboxed run could not
launch the native runner. The focused rerun with Vulkan access and a separate
cache passed. No production shaders changed. Integration tests, full builds,
and runtime compilation and render comparisons were outside this run.

## Kaiser window and RF audit follow-up

The Kaiser window calls evaluate a modified Bessel approximation for each tap
using only the filter design and tap index. The SD and VGA RGB sends now
publish RGB window weights in their 256 x 1 setup textures. The 512 x 1
`DisplaySetupYC` publishes Y and C weights in separate channels using each
filter's own tap count. The three fetch consumers multiply the stored weight
by the sinc term calculated for their actual fractional sample position.
Signed tap offsets preserve the evaluation order used by the previous window
calculation. The YPbPr and historical YBR callers still evaluate their windows
directly through the shared sampling helper.

The RF review confirmed these placements:

| Consumer | Static work placement | Image work |
| --- | --- | --- |
| `sys-iq-filter` | `SystemRFTransmitSetup` selects the filter design and computes the optional Chebyshev advance and interpolation weights from Timing; the FIR taps come from generated tables | Packed IQ convolution and aligned sampling |
| `display-iq-filter` | The vertex stage selects and validates the receiver design; the fragment reads the generated table taps | Packed IQ convolution for the detector output |
| `sys-cv-rf-iq`, `display-cv-rf-iq` | Generated interpolation taps and vertex-computed interpolation gain | Packed CV/IQ indexing, interpolation and image reads |

The professional MD RF run in the initial audit below is evidence for those
RF paths on its recorded snapshot. This follow-up changes the downstream
display setup on those routes. The generated presets show 25 Y/C, 12 SD RGB
and two VGA RGB pair rows affected, along with the four PCE send variants.
The focused checks exercise one preset per setup variant.

The new candidate in `var/cfetch-kaiser-work/candidate` has package SHA-256
`6074216902d8e8e990a499c8d48983204ec1ade4d698f052c926da4734a2f703`, computed
using the method below. Its shader and preset input patch against
`35e85da7549c3fb898f74c5e872f7fc67b36aaed` is stored alongside it as
`shader-source.patch` with SHA-256
`ee4572143e10f72213eff8c0b3001a2baf79d8e73750f24108e6d3b57eb6860d`.
The immediate pre-Kaiser package in `var/cfetch-static-work/candidate`
served as the render reference.

All three modified pipelines passed PresetGen validation, and
`build.py --lint-shaders --strict-structure` passed. Sixteen focused tests
passed across the preset wiring, setup payload and sampling checks. The
VGA producer fixture initially assumed multiple taps. The corrected test
verifies the centered weight and zero padding for its synthetic one-tap
design. The YBR producer test independently checks both edge weights
against the Bessel series. The RGB/YBR presentation and timing-send reference
wrappers also compiled.

RetroArch passed 12 full-preset compilations on stable and nightly across both
drivers. All 24 matched static-fixture comparisons passed the central-10%
mean-sRGB CIEDE2000 threshold of 1. Sidecars and PNGs are under
`var/librashader-test-runs`.

| Matrix row | D3D12 pairs and maximum | Vulkan pairs and maximum | Run |
| --- | --- | --- | --- |
| 10 / Consumer Neo Geo YBR | 3/3, 0.00000000 | 3/3, 0.00000000 | `run-b1x6cmri` |
| 30 / Professional Neo Geo RGB SD | 3/3, 0.00000000 | 3/3, 0.00002147 | `run-0eo5ofim` |
| 4 / Computer PCE RGB VGA | 6/6, 0.00000000 | 6/6, 0.00000000 | `run-455qvs9n` |

```powershell
.\.venv\Scripts\python.exe tests/harness/compile-retroarch.py --backend retroarch --release stable --release nightly --driver d3d12 --driver vulkan --parallel-releases --system neogeo --preset consumer/neogeo.slangp --preset professional/neogeo.slangp --system pce --preset computer/pckd863g.slangp
```

The matched comparison command for each row follows the same form. The RGB SD
route uses `--system neogeo` with `professional/neogeo.slangp`; RGB VGA uses
`--system pce` with `computer/pckd863g.slangp`.

```powershell
.\.venv\Scripts\python.exe tests/harness/compile-retroarch.py --backend librashader --portable-config var/cfetch-kaiser-work/comparison-config.json --system neogeo --preset candidate/presets/consumer/neogeo.slangp --compare-preset reference/presets/consumer/neogeo.slangp --driver d3d12 --driver vulkan
```

## Texel-static computation audit

The audit traced active fetch consumers through their filter, noise, raster and
presentation helpers. The following work can be computed independently of
output position and source signal values.

| Consumer | Precomputed work | Placement |
| --- | --- | --- |
| `sys-ybr` | Gaussian and Butterworth tap weights and convolution normalization | `SystemComponentSetup` |
| `sys-yc-luma-filter`, `sys-yc-chroma-filter` | Luma, chroma and trap tap weights plus trap normalization sums | `SystemYCFilterSetup` |
| `display-cv` | Composite carrier and DC tap weights plus notch normalization sums | `DisplaySetupYC` |
| `display-yc-sharpen-amp` | Symmetric sharpening tap weights and uniform-only dB gain conversions | `DisplaySetupYC` and the consumer vertex stage, respectively |

The setup send aliases stay before FrameH. Their versioned allocations are
64 x 1, 128 x 1 and 256 x 1 RGBA32F, respectively. The image passes still own
sampling, accumulation order, boundary checks and actual source/output fits.
The RGB and YBR sinc terms and bandlimit interpolation depend on fractional
sample positions. The accompanying fixed Kaiser window weights are covered by the
[Kaiser follow-up](#kaiser-window-and-rf-audit-follow-up). Comb processing depends
on the raster line and its input.
RF uses generated tap tables with existing vertex/send designs. Noise, sync,
clamp, FrameH, FrameV, phosphor and beam retain their raster, sample, history
and consumer allocation work. Their existing setup paths already supply the
larger texture-independent designs where applicable.

Generated-preset inspection found the modified setup passes in comparison
rows 6, 8?13, 16?19, 21?22, 24?25, 27?29, 31?33 and 36?39. The four PCE
send variants outside that matrix also select the changed display setup.
Rows 10 and 21 were refreshed as representatives of the component and system
Y/C designs. They both exercise the CV/YC display chain. Other rows' historical
results retain their original package provenance. Full compilation, full
comparison and standalone catalog suites belong to the separate Stage 3 gate.

The tested package was built from `35e85da7549c3fb898f74c5e872f7fc67b36aaed`
with the shader and preset input patch at
`var/cfetch-static-work/shader-source.patch` (SHA-256
`ccb8a3fb16ead377e0bf20256a83e0045c581cde122f1dc9118d2e4d15863ecd`).
The candidate snapshot is under `var/cfetch-static-work/candidate`, with
SHA-256 `ce463d479f89bbc2de3bc450ae85852a9a7e69c57ce6b0bd36c1970e1660c5fa`
over sorted relative paths, each followed by a NUL and the binary SHA-256 of
the file. The comparison used a copy of the historical `legacy` package from
`var/cfetch-display-inplace-merged`.

- PresetGen passed pipeline schema validation for `send/disp/cv-sd.json`,
  `send/sys/rgb-ybr.json` and `send/sys/rgb-yc.json` using
  `external/presetgen/validate_preset.py pipeline`. The strict build and lint
  passed with `build.py --lint-shaders --strict-structure`.
- `scripts/run_unittests.py -j 2 -p test_shader_compilation_presets.py` passed
  all 11 preset tests. With `SCANLINE_VULKAN_TESTS=1` and a fresh
  `SCANLINE_VULKAN_CACHE=var/cfetch-static-work/vulkan-cache`,
  `scripts/run_unittests.py -j 2 -p test_timing_texture_setup.py` passed 15
  of 16 tests. The remaining test reported three old size/version fixtures.
  After updating those fixtures and adding tap fetch assertions, the focused
  rerun passed with
  `scripts/run_unittests.py -j 1 shader_tests.timing_texture.test_timing_texture_setup.VulkanTimingSetupTests.test_setup_fetch_contracts`.
- RetroArch passed all eight selected full-preset compilations, covering
  stable and nightly on D3D12 and Vulkan. The initial sandboxed run could
  not open its local control sockets. The retry with local socket access
  passed.

The validation commands below use the repository's virtual environment.

```powershell
.\.venv\Scripts\python.exe tests/harness/compile-retroarch.py --backend retroarch --release stable --release nightly --driver d3d12 --driver vulkan --parallel-releases --system md --preset professional/md-rf.slangp --system neogeo --preset consumer/neogeo.slangp
.\.venv\Scripts\python.exe tests/harness/compile-retroarch.py --backend librashader --portable-config var/cfetch-static-work/comparison-config.json --system md --preset candidate/presets/professional/md-rf.slangp --compare-preset legacy/presets/professional/md-rf.slangp --driver d3d12 --driver vulkan
.\.venv\Scripts\python.exe tests/harness/compile-retroarch.py --backend librashader --portable-config var/cfetch-static-work/comparison-config.json --system neogeo --preset candidate/presets/consumer/neogeo.slangp --compare-preset legacy/presets/consumer/neogeo.slangp --driver d3d12 --driver vulkan
```

The matched static-fixture gate is central-10% mean-sRGB CIEDE2000 ? 1.
The case counts below are compared PNG pairs, excluding individual render
and compile checks counted by the harness. Measurements and PNGs are under
`var/librashader-test-runs`.

| Route | D3D12 pairs and maximum | Vulkan pairs and maximum | Run |
| --- | --- | --- | --- |
| Professional MD RF | 24/24, 0.014547 | 24/24, 0.000000 | `run-x_q15ije` |
| Consumer Neo Geo | 3/3, 0.001049 | 3/3, 0.000000 | `run-7077fasl` |

## Generated-preset sampler-binding graph

On revision `9bb97037e06e0964dd56d2ebeaf8cf52204ef76d`, with the
uncommitted sampler test at SHA-256
`c4b43d9f4316fffc4d266cec4c4cfc51cd672cd77182334c3d275420b0f3e033`,
the test generated a temporary production package and checked all 43 presets.
The fixture coverage includes pass and texture name resolution, feedback,
collisions, includes, malformed inputs and noncausal references. This is a
symbol-resolution check, not runtime rendering or temporal evidence.

The following commands ran with Python 3.14.2 and the worktree-local pinned
submodules:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_generated_preset_sampler_bindings.py" -v
.\.venv\Scripts\python.exe scripts\lint_py.py
$env:SCANLINE_VULKAN_TESTS = '0'
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```

The focused run passed 7 tests, Python lint passed for 79 files, and full
discovery passed 363 tests with 169 skips. GPU tests were disabled and remain
part of the separate Stage 3 validation gate.

## Display migration in place and verified

The existing CV, YC, RGB SD and VGA production inputs and display graphs now
select fetch consumers. CV system graphs alias the final image `InputSignal`;
YC binds `ClampInput`, RGB retains `RGBFilterInput`, and the RGB SD display
send supplies beam setup. PCE production inputs use their established fetch
system routes and setup sends. FrameV and filter allocations, beam options,
and the presentation consumers' `CRTLinearFeedback` and `Phosphor3Feedback`
bindings remain in place.

This change affects the display and presentation passes on all 39 existing
production routes. The prior 39-pair package and VGA comparisons below do not
test these modified graphs; their results remain attached to their original
packages.

The strict package build passed on commit `59ad678342e05090ed18a90ffdddcde874333bba`
plus the source patch preserved at `var/cfetch-display-inplace-merged/source.patch`
(SHA-256 `64f24152265680f57256dbd9ab0a41b9f4754a49dc1dd71cb6fcf56812c68696`).
The candidate package there has 401 files and SHA-256
`5b74e12d63a718156d34b00474a2cd3b2780cf458f558ee3df83bb572930c2b9`;
the historical reference has 345 files and SHA-256
`1543b1638e879b638b9bf6161fc8359a597cc12a147d385997d697a2e3d462fe`.
Subsequent edits update test inventories, the RetroArch test harness and
documentation, not package inputs.
Build command: `.\.venv\Scripts\python.exe build.py --lint-shaders --strict-structure`.

An initial parallel discovery against the existing Vulkan cache failed on
cache permissions and local socket restrictions. With a fresh cache and the
required environment, discovery ran 355 tests with one failure: the DSP noise
route inventory lacked the migrated shader name. The inventory was corrected,
and that GPU test passed on rerun. Full discovery then passed 355 tests in 262.43 seconds with one MSYS/Cygwin
platform skip and no failed units. It used
`SCANLINE_VULKAN_TESTS=1`, the Vulkan SDK, the documented Windows PATH, a fresh
`SCANLINE_VULKAN_CACHE=var/cfetch-parallel-fresh-cache`, and
`.\.venv\Scripts\python.exe scripts/run_unittests.py`. The matched matrix and
RetroArch results are recorded below. Logs and the matrix runner are under `var/cfetch-display-inplace-merged/` and
`var/cfetch-display-parallel-tests-*.log`.
The first RetroArch run returned 208 passes and 44 errors, all on PSX: the
parallel harness copied the CUE sheet without its referenced BIN track. The
harness was subsequently changed to copy CUE tracks into the isolated case
directory. Its focused suite passed 83 tests with one platform skip; the 44
PSX cases were rerun. The earlier 355-test result predates that harness
change and is not full-suite evidence for the revised harness. The PSX rerun
passed 43/44 cases; the remaining stable Vulkan case errored during temporary
BIN cleanup with `WinError 32` and passed when retried alone. Logs are in
`var/retroarch-test-logs/run-f0v6pbg6`, `run-thy0ed81`, and `run-ctxaltpx`.
The 208 original non-PSX passes and the corrected 44 PSX results cover the
selected 252 RetroArch cases across stable/nightly and D3D12/Vulkan, with the
cleanup error retained above. The complete Vulkan-enabled suite passed again
after the harness edit: 356 tests in 154.90
seconds, zero failed units, and one MSYS/Cygwin platform skip. Its log is
`var/cfetch-display-parallel-tests-after-cue.log`. The validation source patch
is `var/cfetch-display-inplace-merged/validation-source.patch` (SHA-256
`f769a75cc76425d45ebdc6ef31c8bfe5bee672ed7f688b6f1da7bb27fa2c8b3b`).
The identified candidate was compared with the preserved independent legacy
package using the original 39-route manifest, with the PCE entries adjusted to
select the migrated production names. All 1,610 static-fixture comparisons
passed: 805 on each backend. The largest central-10% mean-sRGB CIEDE2000 was
0.018646 on D3D12 and 0.010396 on Vulkan; the threshold is 1.0. The harness
used frame 1 at 1920 x 1080, automatic timing selection and fixture-specific FPS
and region remaps. The per-route command, comparison counts and reference can
be reconstructed from `var/stage3-system-verified/comparison-manifest.json` and
`var/cfetch-display-inplace-merged/run-matrix.py`; the completed run was:

```powershell
$env:PATH = 'C:\msys64\clang64\bin;C:\msys64\mingw64\bin;' + $env:PATH
.\.venv\Scripts\python.exe -u var/cfetch-display-inplace-merged/run-matrix.py
```

`comparison-results.json` in that directory records each candidate, reference,
backend counts, maxima and run directory. The per-pair logs are `pair-NN.log`;
paired PNGs and measurement sidecars are under `var/librashader-test-runs/`.
The rows below report cases / maximum CIEDE2000 for each backend.

| Candidate preset | D3D12 | Vulkan | Run |
| --- | ---: | ---: | --- |
| `arcade/m6.slangp` | 24 / 0.002637 | 24 / 0.000000 | `run-soth_2nt` |
| `arcade/neogeo.slangp` | 3 / 0.000552 | 3 / 0.000000 | `run-aklsger5` |
| `arcade/nss.slangp` | 32 / 0.002714 | 32 / 0.000000 | `run-t573fm41` |
| `computer/pckd863g.slangp` | 6 / 0.000481 | 6 / 0.000000 | `run-s0h_bet2` |
| `computer/teradrive.slangp` | 24 / 0.011045 | 24 / 0.010396 | `run-jneyvbbg` |
| `consumer/aaa-generic-composite.slangp` | 20 / 0.002090 | 20 / 0.000000 | `run-wns1sdvk` |
| `consumer/md-rgb.slangp` | 24 / 0.001885 | 24 / 0.000000 | `run-o48_m11z` |
| `consumer/md.slangp` | 24 / 0.016815 | 24 / 0.000000 | `run-kuq1ec_9` |
| `consumer/md2.slangp` | 24 / 0.016477 | 24 / 0.000000 | `run-ypzdva4k` |
| `consumer/neogeo.slangp` | 3 / 0.001049 | 3 / 0.000000 | `run-3k03ock8` |
| `consumer/pce.slangp` | 6 / 0.007751 | 6 / 0.000000 | `run-ygtl_xpf` |
| `consumer/pceav.slangp` | 6 / 0.003549 | 6 / 0.000000 | `run-wy3xq1pj` |
| `consumer/sfc_snes.slangp` | 32 / 0.018646 | 32 / 0.000000 | `run-03_a_4nf` |
| `hdtv/psx-rgb-ws.slangp` | 30 / 0.001501 | 30 / 0.000000 | `run-k7lk_4xa` |
| `hdtv/psx-rgb.slangp` | 30 / 0.001345 | 30 / 0.000000 | `run-su9oaiey` |
| `hdtv/psx-ws.slangp` | 30 / 0.002762 | 30 / 0.000000 | `run-tpbdz_8v` |
| `hdtv/psx.slangp` | 30 / 0.002641 | 30 / 0.000000 | `run-j5c_tbd4` |
| `professional/aaa-generic-composite.slangp` | 20 / 0.001701 | 20 / 0.000000 | `run-w4a8i65q` |
| `professional/aaa-generic-rf.slangp` | 20 / 0.003655 | 20 / 0.000000 | `run-ksoi_9ox` |
| `professional/aaa-generic-rgb.slangp` | 20 / 0.001661 | 20 / 0.000000 | `run-65qkiyab` |
| `professional/aaa-generic-svideo.slangp` | 20 / 0.000923 | 20 / 0.000000 | `run-wrdzp8uh` |
| `professional/md-rf.slangp` | 24 / 0.014547 | 24 / 0.000000 | `run-yees0fvx` |
| `professional/md-rgb.slangp` | 24 / 0.001800 | 24 / 0.000000 | `run-_343to7u` |
| `professional/md.slangp` | 24 / 0.015647 | 24 / 0.000000 | `run-zqlzwnnl` |
| `professional/md2-rf.slangp` | 24 / 0.014216 | 24 / 0.000000 | `run-alfk_l0a` |
| `professional/md2-rgb.slangp` | 24 / 0.002530 | 24 / 0.000000 | `run-d9gzika2` |
| `professional/md2.slangp` | 24 / 0.015158 | 24 / 0.000000 | `run-lyw2w5yz` |
| `professional/neogeo-composite.slangp` | 3 / 0.000841 | 3 / 0.000000 | `run-us6yutdx` |
| `professional/neogeo-rf.slangp` | 3 / 0.003662 | 3 / 0.000000 | `run-nulkizzs` |
| `professional/neogeo.slangp` | 3 / 0.000359 | 3 / 0.000000 | `run-s2m33fgv` |
| `professional/pce.slangp` | 6 / 0.007005 | 6 / 0.000000 | `run-lkjob56h` |
| `professional/pceav.slangp` | 6 / 0.002232 | 6 / 0.000000 | `run-yyg7ajgq` |
| `professional/psx-svideo.slangp` | 30 / 0.001064 | 30 / 0.000000 | `run-oqs_b8h5` |
| `professional/psx.slangp` | 30 / 0.001614 | 30 / 0.000000 | `run-hsixgyas` |
| `professional/sfc.slangp` | 32 / 0.002196 | 32 / 0.000000 | `run-rx_feuzn` |
| `professional/sfc_snes-composite.slangp` | 32 / 0.017280 | 32 / 0.000000 | `run-84cutu68` |
| `professional/sfc_snes-rf.slangp` | 32 / 0.017516 | 32 / 0.000000 | `run-56fn5oib` |
| `professional/sfc_snes-svideo.slangp` | 32 / 0.017160 | 32 / 0.000000 | `run-5omj67ww` |
| `professional/wmega.slangp` | 24 / 0.015295 | 24 / 0.000000 | `run-r95ojbwp` |

## Snapshot identification

The following SHA-256 values identify the preserved generated candidate
packages, not their source commits. For each package, sort its files by
relative POSIX path and hash the concatenation of each UTF-8 path, a NUL byte,
and the binary SHA-256 digest of that file. The original source revisions and
any uncommitted changes for these historical packages were not recorded; do
not infer a source commit from the package hash.

| Candidate package under `var/` | Files | SHA-256 |
| --- | ---: | --- |
| `stage3-system-comparison/candidate` | 379 | `cc37833a67aeb10a170cdec117eb05d33b8d2d849560b5fa4a169811bf0a5213` |
| `stage3-system-final/candidate` | 379 | `fa170d38ef0f6ed83a8ab4e0a0297e3d009e4150d0bca30a28f0113c678c0556` |
| `stage3-system-verified/candidate` | 379 | `52cdd799f0306b7135c06d23f3e95a5f38d7c0efc71f3a9c4b384d6abe7427c4` |

Other historical results below do not have a retained, identified candidate
snapshot. Their source revision is unknown; rerun them on an identified
revision before using them to close a gate.

On source commit `0cbfdd4026d7ff993eb59d15ac244bdf3015f47b` with a clean
tracked working tree, the five `test_contract_fetch_api` tests passed with
Vulkan enabled using `var/stage3-system-verified/vulkan_discover.py
test_contract_fetch_api`. That runner uses the preserved rename-based cache
publication workaround. `build.py --lint-shaders --strict-structure --jobs 1`
also passed. Discovery of `test_generated_preset_sampler_bindings.py` ran
zero tests: the required generated-preset sampler graph test is not yet
implemented, and this is not a passing gate.

## System and signal route audit

The system candidates for SFC, PSX, MD, Neo Geo, PCE, generic SD, VGA and TTL
select `frameh-fetch` and their Timing-backed image passes. The separate PCE
legacy inputs remain available for comparisons. The route audit matched native
storage to sync, DAC noise, trace noise and VGA bandlimit, DSP storage to SD
bandlimit and Y/C modulation and filters, and half-rate IQ raster geometry
plus packed IQ storage to the RF chain. The CV prefilter follows the converted
signal; system bandlimit reads the immediately preceding trace or Sum image.
Famicom remains source-only.

The RF routes select the new 4 x 1 RGBA32F `SystemRFTransmitSetup` before
`FrameH`. The send precomputes the transmitter design and, when selected,
Chebyshev alignment at half the Timing working rate. The IQ transmit pass
retains its actual source/output allocation checks. Y/C modulator imbalance
and leakage calculations are vertex work. Native and IQ noise compute the same
dyadic LOD with an integer bit operation instead of a fragment loop.

The stable Vulkan full-preset failure was isolated to `frameh-fetch` by
compiling consecutive prefixes of the MD RF graph. The pass now declares its
blanking-color parameters through the shared timing menu and uses an invalid
fit flag for rejected Timing data. Stable Vulkan then compiled the standalone
FrameH harness and five full presets (MD RF, Neo Geo RF, PCE RF send, PSX
S-Video and SFC RF). Logs are in `run-pfj5oph2`, `run-qe7t1uhi` and
`run-xs0w2aru` under `var/retroarch-test-logs`. The retry used the existing
stable system directory in the local test driver configs, which also supplies
the GeoLith BIOS missing from the nightly system directory.

The independent legacy package was generated from `9a0eeb2` with the same
pinned PresetGen. The comparison manifest under
`var/stage3-system-verified/comparison-manifest.json` assigns 39
candidate/reference pairs to 1,610 static-fixture cases across D3D12 and
Vulkan. Canonical presets use the `generic` fixture directory. Famicom is
outside the paired matrix. The following completed comparisons used the
system migration snapshot under `var/stage3-system-final`, before the final
FrameH and unused-uniform cleanup. PNGs and measurement sidecars are under
`var/librashader-test-runs`.

| Route | D3D12 cases and max | Vulkan cases and max | Run |
| --- | --- | --- | --- |
| Professional PCE RF | 6/6, 0.007005 | 6/6, 0.000000 | `run-xp82x8aa` |
| Professional Neo Geo RF | 3/3, 0.003778 | 3/3, 0.000000 | `run-my2ru8jb` |
| Professional MD RF | Pending for this snapshot | 24/24, 0.000000 | `run-e09dheb1` |
| Professional PSX S-Video | Pending | 30/30, 0.000000 | `run-228ejqty` |
| Professional SFC RF | Pending | 32/32, 0.000000 | `run-psaitfaa` |
| Professional generic RF | Pending | 20/20, 0.000000 | `run-7j2xd258` |

The earlier MD RF snapshot at `var/stage3-system-comparison/candidate` also
passed 24/24 D3D12 cases (max 0.004544) and 24/24 Vulkan cases (max
0.000000) in `run-exdmrk6c`.

The final system snapshot at `var/stage3-system-verified/candidate` passed these
matched comparisons against the same pre-fetch reference:

| Route | D3D12 cases and max | Vulkan cases and max | Run |
| --- | --- | --- | --- |
| Consumer PCE RF | 6/6, 0.007751 | 6/6, 0.000000 | `run-l6a_xq_b` |
| Professional PCE RF | 6/6, 0.007005 | 6/6, 0.000000 | `run-fkuj1z_p` |
| Professional Neo Geo RF | 3/3, 0.003778 | 3/3, 0.000000 | `run-vya3aar_` |

## System/signal verification closure

The system/signal-specific runtime and matched comparison set is complete for the identified
candidate snapshot `stage3-system-verified/candidate` (379 files, SHA-256
`52cdd799f0306b7135c06d23f3e95a5f38d7c0efc71f3a9c4b384d6abe7427c4`). The
snapshot was built from source commit `0cbfdd4026d7ff993eb59d15ac244bdf3015f47b`
plus the tracked patch identified above, with PresetGen
`c6e69606f4f3eded603e4626a11d82868b3b6f59`. RetroArch full-preset compilation
passed all 20 selected cases across stable/nightly and D3D12/Vulkan (logs in
`var/retroarch-test-logs/run-sm7dyf6k`). The librashader matched runs below use
static fixtures, automatic timing selection and frame 1 at 1920 x 1080; the
acceptance threshold is central-10% mean-sRGB CIEDE2000 <= 1.

| Route | D3D12 cases / max | Vulkan cases / max | D3D12 run | Vulkan run |
| --- | ---: | ---: | --- | --- |
| Professional MD RF | 24/24, 0.004544 | 24/24, 0.000000 | `run-vki8ytia` | `run-vki8ytia` |
| Professional PSX S-Video | 30/30, 0.001171 | 30/30, 0.000000 | `run-5iu42gou` | `run-nmlhbv0r` |
| Professional SFC RF | 32/32, 0.006379 | 32/32, 0.000000 | `run-7yuv8fek` | `run-65ouev7r` |
| Professional generic RF | 20/20, 0.003843 | 20/20, 0.000000 | `run-w1xqxupj` | `run-uqx4fusb` |

Together with the consumer/professional PCE RF and professional Neo Geo RF
rows above, all seven targeted system/signal route comparisons passed on both
backends. Candidate and reference PNGs, logs and measurement sidecars are
retained under `var/librashader-test-runs/<run-id>/`.

Exact commands for the completed reruns (the librashader DLL directories were
prepended to `PATH`) were:

```powershell
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var/stage3-system-verified/config.json --system md --preset candidate/presets/professional/md-rf.slangp --compare-preset legacy/presets/professional/md-rf.slangp --driver d3d12 --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var/stage3-system-verified/config.json --system psx --preset candidate/presets/professional/psx-svideo.slangp --compare-preset legacy/presets/professional/psx-svideo.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var/stage3-system-verified/config.json --system sfc --preset candidate/presets/professional/sfc_snes-rf.slangp --compare-preset legacy/presets/professional/sfc_snes-rf.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var/stage3-system-verified/config.json --system generic --preset candidate/presets/professional/aaa-generic-rf.slangp --compare-preset legacy/presets/professional/aaa-generic-rf.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var/stage3-system-verified/config.json --system psx --preset candidate/presets/professional/psx-svideo.slangp --compare-preset legacy/presets/professional/psx-svideo.slangp --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var/stage3-system-verified/config.json --system sfc --preset candidate/presets/professional/sfc_snes-rf.slangp --compare-preset legacy/presets/professional/sfc_snes-rf.slangp --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var/stage3-system-verified/config.json --system generic --preset candidate/presets/professional/aaa-generic-rf.slangp --compare-preset legacy/presets/professional/aaa-generic-rf.slangp --driver vulkan
```

The system/signal family gate is closed for this snapshot. An earlier probe of
the broader 39-pair manifest also rendered candidate/legacy `m6` graphs. Its first
eight D3D12 comparison cases failed (maximum CIEDE2000 34.012887), while both
candidate and reference renders completed. That candidate graph also selects
the open RGB SD clamp/filter route, so the result is recorded for the next
display-family checkpoint: isolate that route's output, correct the mismatch
and rerun its applicable comparisons. It does not close the broader 39-pair
Stage 3 matrix. Complete API unit coverage, the generated-preset sampler-
binding test and remaining family matrices also remain tracked separately.

The conclusion above that the broader matrix remained open describes that
earlier probe only and is superseded by this completed rerun:

## Broader 39-pair matched comparison matrix rerun

The candidate package was built from source commit `99d0b34` with PresetGen
`c6e69606f4f3eded603e4626a11d82868b3b6f59`. The strict package build and
shader lint command `build.py --lint-shaders --strict-structure --jobs 1`
passed, linting 248 shader files. The staged candidate contains 383 files
and has SHA-256
`522b85029b8eb056cfe4d4d59855a5f6a0c3462e28077e273ce50d2116580e49`; it
matches `out/`. The independent legacy package contains 345 files and has
SHA-256 `1543b1638e879b638b9bf6161fc8359a597cc12a147d385997d697a2e3d462fe`.
Both packages are preserved under `var/stage3-system-matrix-99d0b34/`.

The manifest at `var/stage3-system-verified/comparison-manifest.json` covers
39 candidate/reference pairs and 1,610 static-fixture comparisons: 805 on
D3D12 and 805 on Vulkan. All comparisons passed the central-10% mean-sRGB
CIEDE2000 threshold of 1.0. The largest differences were 0.011045 on D3D12
and 0.010396 on Vulkan, both from Teradrive.

Pair 14 initially had one candidate D3D12 process exit (`4294967295`) on the
PSX PAL 256x240 fixture; its reference render succeeded. The targeted replay
rendered the candidate and matched the preserved reference at CIEDE2000
0.000864. Pair 14 now has all 60 expected comparisons, with a maximum of
0.001501 on D3D12 and 0.000000 on Vulkan. Retry evidence is in
`var/stage3-system-matrix-99d0b34/pair-14-case-retry/`, including
`0002-d3d12-pal-256x240-comparison.json`.

The matrix used frame 1 at 1920 x 1080, automatic timing selection and each
fixture FPS and region remap. Prepend the librashader runtime DLL directories
to `PATH` before rerunning. Set it with:

`$env:PATH = 'C:\msys64\clang64\bin;C:\msys64\mingw64\bin;' + $env:PATH`

The per-pair logs are `var/stage3-system-matrix-99d0b34/pair-NN-rerun.log`;
the aggregate is `var/stage3-system-matrix-99d0b34/matrix-results-rerun.log`.
Candidate/reference PNGs, logs and measurement sidecars are under
`var/librashader-test-runs/<run-id>/`. The m6 comparison is `run-_3gcm4kw`;
the Teradrive comparison with the matrix maxima is `run-ad_2c80e`.

This earlier 39-pair run closed its matched static-fixture matrix only. At
that snapshot, API unit coverage, the generated-preset sampler-binding test
and remaining applicable runtime and established-test gates were still open.
The final Stage 3 gate below supersedes that status.

The comparison harness rendered frame 1 at 1920 x 1080, with automatic timing
selection and the fixture-specific FPS and region remap. The manifest records
the command for each pair. For example:

```powershell
$env:PATH = 'C:\msys64\clang64\bin;C:\msys64\mingw64\bin;' + $env:PATH
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var/stage3-system-final/config.json --system neogeo --preset candidate/presets/professional/neogeo-rf.slangp --compare-preset legacy/presets/professional/neogeo-rf.slangp --driver d3d12 --driver vulkan
```

The same snapshot's Vulkan VGA comparisons failed on PC-KD863G (6 cases,
max 33.330739) and Teradrive (24 cases, max 33.306482). The PC-KD863G
prefix renders in `var/stage3-system-final/vga-probe` first show the
magenta diagnostic in `display-rgb-vga-filter`, before presentation.
The historical comparison runs are `run-1ff6hz3w` and `run-zxmpf8mr`,
respectively.

The PC-KD863G instrumented copy showed that the fetch filter was mixing native
pixel and SD working domains: setup and frame state used the SD sample width,
while native RGB storage and the VGA clamp use native Timing records. The fix
uses the native header clock width and pixel rate for VGA input geometry,
native `FrameHState` storage and packed width, and only uses
`sample_geometry_from_values()` for the requested output geometry/rate.
`fp32x_sample_position` remains integer-width validation; it is not widened.
The production `display_rgb_vga_filter_setup_uses_native_pixel_geometry`
Vulkan regression passed for the mode 1 and mode 4 native-width cases.

Matched comparisons against the legacy package built from commit
`18100783ef462b5da2a716e812abd852deba2b71` passed on both drivers. The
candidate package was built from source commit
`0cbfdd4026d7ff993eb59d15ac244bdf3015f47b` plus the tracked working-tree
patch whose SHA-256 is
`1c20cfd0398072a9ef1d0a74a9d46a802211ce08b70a1e9250eb39f9540cb5cb`.
Both builds used PresetGen commit `c6e69606f4f3eded603e4626a11d82868b3b6f59`.
The generated packages are preserved under
`var/cfetch-vga-181-comparison/compare/`; their file counts and tree hashes
use the package-hash procedure in [Snapshot identification](#snapshot-identification).

| Package | Files | SHA-256 |
| --- | ---: | --- |
| `compare/candidate` | 382 | `e50af6a21973d7eab537c3d3de348e83c4cc642d5a9bd8b3451383c702dfac9f` |
| `compare/legacy` | 352 | `296a9b58967edcf0f11c01fc14297e368351052840f6454df386fe47612d2a70` |

| Route | D3D12 cases and max CIEDE2000 | Vulkan cases and max CIEDE2000 | Run |
| --- | --- | --- | --- |
| PC-KD863G | 6/6, 0.000481 | 6/6, 0.000000 | `run-j5vizf8p` |
| Teradrive | 24/24, 0.011045 | 24/24, 0.010396 | `run-onq3cd1n` |

All results are below the required threshold of 1.0. The exact commands were:

```powershell
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var\cfetch-vga-181-comparison\compare\config.json --system pce --preset candidate/presets/computer/pckd863g.slangp --compare-preset legacy/presets/computer/pckd863g.slangp --driver d3d12 --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var\cfetch-vga-181-comparison\compare\config.json --system md --preset candidate/presets/computer/teradrive.slangp --compare-preset legacy/presets/computer/teradrive.slangp --driver d3d12 --driver vulkan
```

The result sidecars, logs and paired PNGs are preserved in
`var/librashader-test-runs/run-j5vizf8p` and
`var/librashader-test-runs/run-onq3cd1n`. These matched comparisons close the
previous PC-KD863G/Teradrive display-filter failure for this candidate build;
remaining applicable RGB/VGA family compilation and comparison gates stay
open.

Standalone RetroArch checks passed 36/36 cases for FrameH, trace/pixel/IQ
noise, CV/IQ conversion in both directions, the IQ receiver, the Y/C amp
and Famicom RGB. Each stable/nightly and D3D12/Vulkan combination passed
9/9. Aggregate logs are `var/stage3-system-verified-standalone-*.log`.
The RF setup, IQ transmit and both modulators also passed the four
combinations in the earlier standalone run.

The final system snapshot passed all 20 selected full-preset RetroArch
compilations. Each of the five presets passed D3D12 and Vulkan on stable
`69a4f0e` and nightly `54b6dcd`. Logs are in `run-sm7dyf6k` under
`var/retroarch-test-logs`. The strict package build and 11 shader-preset
tests passed. Eleven focused Vulkan tests also passed on the final shader
sources, covering the fetch API tests and the FrameH, malformed-transport, IQ
geometry, bandlimit, component and Y/C filter cases. The Vulkan retry used a
fresh workspace cache with rename-based publication because the existing
hard-link cache returned permission errors in this environment. Commands and
results are in `var/stage3-system-verified/vulkan_discover.py` and
`var/stage3-system-verified-consumer-vulkan.log`. Full discovery was still
running at this checkpoint (`var/stage3-system-unittest-final.log`).

```powershell
.\.venv\Scripts\python.exe build.py --lint-shaders --strict-structure --jobs 1
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_shader_compilation_presets.py -v
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend retroarch --config var/stage3-system-stable-vulkan/retroarch-bios-config.json --preset professional/md-rf.slangp --preset professional/sfc_snes-rf.slangp --preset professional/neogeo-rf.slangp --preset professional/pce-rf-send.slangp --preset professional/psx-svideo.slangp
```

For the final Famicom RGB source, librashader passed 32/32 on D3D12 in
`run-qmsdzoij` and 32/32 on Vulkan in `run-k4n3h3ez`. The initial Vulkan run
`run-g5oqxa9q` recorded one CLI access violation in its first NTSC case;
the complete Vulkan retry returned zero failures.

## Pre-FrameH send migration and RGB SD

The pre-FrameH layout moved setup sends into granular system/display pipelines
and updated 37 input presets. Migrated routes use `frameh-fetch.slang` and
named Timing data; legacy routes keep `frameh.slang`. System bandlimit image
consumers use adjacent `Source`/`SourceSize`, without the old `SystemInput` or
`Sum` sampler dependency. RGB SD/VGA filter design moved into compact setup
sends; RGB and YBR share `display-raster-timing.inc`. RGB filters still use
the clamped image through `RGBFilterInput`.

The MD RGB preset passed 48/48 librashader D3D12/Vulkan render cases, not a
matched legacy comparison. Logs and PNGs are in
`var/librashader-test-runs/run-5qzsa189/`:

```powershell
$env:PATH = "C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system md --preset consumer/md-rgb.slangp --driver d3d12 --driver vulkan --timings
```

Previous targeted runs passed 11 preset graph tests, four Vulkan contract API
tests, two send-output-length tests, one RGB/YBR presentation-filter comparison
and one YBR send-filter comparison. Strict shader lint/build passed and Python
lint passed. A prior full discovery run with global Python failed to import
`jsonschema` and `matplotlib` and skipped GPU tests; that run is not passing
full-suite evidence. Use the project environment and GPU opt-in for reruns.

## Incremental RF render evidence

`display-cv-rf-iq` and `display-iq-filter` fetch CV working length from Timing
in fragment and derive packed geometry with `rf_frame_from_cv_length`;
`rf_filter_design` remains vertex-precomputed. The GPU
`test_iq_geometry_from_timing_texture` covers shared IQ geometry and fit
boundaries, and the migrated IQ noise consumer reuses that helper. Standalone
SFC presets for both display shaders compiled 2/2 on each of stable/nightly
Vulkan and stable/nightly D3D12 through `tests/harness/compile-retroarch.py`.
Full GPU-enabled unittest discovery previously passed (303 tests).

The dark RF outputs were caused by two independent migration mismatches:

1. `sys/rgb-yc-cv-iq.json` and `sys/rgb-ybr-cv-iq.json` contain DSP noise in
   `noise-cv` before CV-to-IQ and IQ noise in the later `noise-txrx` slot.
   Setup selection checked only `noise-txrx`, so it chose the bandlimit-only
   setup and `noise-txrx-dsp` rejected its missing noise precomputation. Both
   pipelines now select the combined system setup; the selector regression
   checks both noise slots.
2. After that fix, only PAL remained magenta at `noise-txrx-iq`. The consumer
   used half-rate timing width `S.x * 0.5` as its packed texture row width.
   That is the raster line width, not the IQ storage width. The IQ producer
   packs from IQ data length; the consumer now uses
   `rf_frame_from_cv_length(W.x, SourceSize, OutputSize, true, true)` for IQ
   length, packed width and allocation fit, and uses half-rate `S.x` only for
   raster positioning.

After rebuilding, both commands below passed the complete profile-specific
static-fixture matrices (automatic timing selection, 1920x1080 output):
MD `48/48`, SFC `64/64`, with no failed, skipped, timed-out or error cases.
Each command covered both D3D12 and Vulkan. Run logs and PNGs are retained in
`var/librashader-test-runs/run-fjbsitp3/` (MD) and
`var/librashader-test-runs/run-myn7dwuq/` (SFC).
Both production presets select `disp/crt-cv-sd.json`, which retains legacy
display and presentation nodes; the passing runs therefore do not establish
an end-to-end migrated CV display graph or a legacy comparison.

```powershell
$env:PATH = "C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
.\.venv\Scripts\python.exe build.py --lint-shaders --strict-structure
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_shader_compilation_presets.py" -v
$env:SCANLINE_VULKAN_TESTS = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_timing_texture_*.py" -k test_iq_geometry_from_timing_texture -v
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system md --preset professional\md-rf.slangp --driver d3d12 --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system sfc --preset professional\sfc_snes-rf.slangp --driver d3d12 --driver vulkan
```

The preset tests passed 10/10, the focused Vulkan IQ geometry/fit test passed,
and strict shader lint/build passed. These are production-route render checks,
not matched legacy comparisons or evidence for the other system, display and
presentation routes; Stage 3 and Stage 4 family gates remain open.

## PCE composite check and reflection regression

The send presets initially failed all six cases on both librashader backends
with `InvalidInputCount(1)`. Librashader validates exactly two vertex inputs;
the new display clamp and beam setup shaders declared only `Position`.
`send-display-clamp-setup` (pass 15) and `send-display-beam-setup` (pass 27)
were the failing PCE passes. The RGB clamp and VGA beam setup shaders had the
same incomplete interface. Each now forwards `TexCoord` to the fragment stage
and uses it to select the setup record.

Intermediate renders then exposed a separate graph-lifetime issue: placing
the 7x1 clamp setup after `input` made `clamp-y` inherit that setup allocation.
The clamp rejected the undersized output and rendered its magenta invalid-state
marker. The setup now precedes the image-producing prefilter; the prefilter and
input restore the image allocation before the clamp. A focused pipeline test
guards this ordering.

With the documented MSYS2 runtime DLL directories on `PATH`, the updated
source was rebuilt and both consumer/professional send presets were exercised
over the six PCE mode/size cases on D3D12 and Vulkan:

```powershell
$env:PATH = "C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
.\.venv\Scripts\python.exe build.py
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system pce --preset consumer\pceav-send.slangp --compare-preset consumer\pceav.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system pce --preset consumer\pceav-send.slangp --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system pce --preset professional\pceav-send.slangp --compare-preset professional\pceav.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system pce --preset professional\pceav-send.slangp --driver vulkan
```

All rendering cases passed. Both D3D12 comparison runs passed all six matched
center-spot checks (threshold <= 1):

| Preset | 282x242 line262/line263 | 376x242 line262/line263 | 564x242 line262/line263 | Max |
| --- | ---: | ---: | ---: | ---: |
| Consumer | 0.035947 / 0.033142 | 0.034157 / 0.033091 | 0.034299 / 0.032868 | 0.035947 |
| Professional | 0.089052 / 0.088361 | 0.089286 / 0.082315 | 0.088456 / 0.081852 | 0.089286 |

Consumer comparison/render logs are in
`var/librashader-test-runs/run-8ujpes02/` and
`var/librashader-test-runs/run-qvcdijtj/`; professional logs are in
`var/librashader-test-runs/run-2u666smr/` and
`var/librashader-test-runs/run-w5g5njwf/`. This pilot does not close the
remaining applicable tests or broader Stage 4 gates.

## Beam input-size causality and current PCE routes

A recheck of the generated 33-pass consumer PCE graph disproved the assumption
that a send can query the source size of a later image pass. Librashader failed
all 12 D3D12/Vulkan cases at send pass 5 with
`filter chain is non causal: tried to access target 27`. The size-dependent
output-height fit is now performed by the beam consumer using its actual
`SourceSize.y`; pre-`FrameH` `DisplayBeamSetup` v2 carries only
size-independent frame geometry. The producer does not substitute a neighboring
send's `SourceSize` or hardcode the later image dimensions.

The retained PCE RF input was also missing `Timing` even though its existing IQ
consumers require `TimingSize`. Both consumer and professional `pce-rf.json`
inputs now include `send/sys/timing.json` before the legacy system pipeline.
This keeps legacy `FrameH` and image stages as the reference while making that
reference renderable.

Focused validation and the serial package build:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_shader_compilation_presets.py -v
$env:SCANLINE_VULKAN_TESTS = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_timing_texture_*.py' -k display_beam_setup -v
.\.venv\Scripts\python.exe build.py --lint-shaders --strict-structure --jobs 1
```

The graph suite passed 11/11, the focused Vulkan beam setup tests passed 2/2,
and strict lint/build passed (245 shaders). Matched librashader comparisons
then passed all six cases for each tier/backend; each harness command reported
18/18 (candidate render, reference render, comparison). The maximum
center-spot CIEDE2000 values were:

| Route | Tier | D3D12 max | Vulkan max | Logs |
| --- | --- | ---: | ---: | --- |
| PCE composite | Consumer | 0.035947 | 0.035196 | `run-q6dh39g_`, `run-8579khz9` |
| PCE composite | Professional | 0.089286 | 0.089394 | `run-fru37ave`, `run-v9nif1av` |
| PCE RF | Consumer | 0.035664 | 0.034966 | `run-r1ejlc2q`, `run-ejdbzvj_` |
| PCE RF | Professional | 0.087976 | 0.086017 | `run-ja5b_kwk`, `run-agm0ifi8` |

Exact comparison commands:

```powershell
$env:PATH = "C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system pce --preset consumer\pceav-send.slangp --compare-preset consumer\pceav.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system pce --preset consumer\pceav-send.slangp --compare-preset consumer\pceav.slangp --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system pce --preset professional\pceav-send.slangp --compare-preset professional\pceav.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system pce --preset professional\pceav-send.slangp --compare-preset professional\pceav.slangp --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system pce --preset consumer\pce-rf-send.slangp --compare-preset consumer\pce.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system pce --preset consumer\pce-rf-send.slangp --compare-preset consumer\pce.slangp --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system pce --preset professional\pce-rf-send.slangp --compare-preset professional\pce.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system pce --preset professional\pce-rf-send.slangp --compare-preset professional\pce.slangp --driver vulkan
```

These are bounded route checks, not full catalog coverage, RetroArch stable/
nightly compilation, performance evidence, or Stage 4 family closure.

## Beam `Source` binding and VGA feedback verification

The beam stages now read their adjacent phosphor image through RetroArch's
`Source`/`SourceSize` bindings. The explicit `BeamInput` alias was removed from
the phosphor pass, so its `Phosphor3` name remains available to the feedback
lookup. This resolves the earlier `Phosphor3Feedback` missing-input failure on
the tested VGA preset graphs; it does not establish matched visual equivalence.

With the MSYS2 runtime DLL directories on `PATH`, the full Teradrive and
PC-KD863G presets passed their VGA render matrices. Teradrive passed 24/24 cases
on each backend. PC-KD863G passed 6/6 cases on each backend, covering both PCE
line modes at 282, 376 and 564 pixels wide. There were no failed, skipped,
timed-out or error cases. Logs and rendered PNGs are in
`var/librashader-test-runs/run-txa8o1qs/` (Teradrive) and
`var/librashader-test-runs/run-lnokx0mu/` (PC-KD863G).

```powershell
$env:PATH = 'C:\msys64\clang64\bin;C:\msys64\mingw64\bin;' + $env:PATH
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system md --preset computer/teradrive.slangp --driver d3d12 --driver vulkan --timings
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system pce --preset computer/pckd863g.slangp --driver d3d12 --driver vulkan --timings
```

At that earlier checkpoint, these full-preset render/compile checks were not
matched legacy comparisons or RetroArch stable/nightly compilation, and the
RGB SD/VGA family remained in progress. The final Stage 3 gate below closes
those applicable checks for the current candidate snapshot.

## Famicom line-tracked active-left correction

The `famicom-rgb` Timing-backed consumer now applies the dependency-map rule
`A.x + (line_width - H.z)` when the transported placement enables line
tracking. It no longer reselects profile properties in the fragment. The
separate `famicom-special` legacy consumer keeps its original helper. The GPU
test covers both tracked and fixed-left placement, including positive and
negative line-width deltas.

```powershell
$env:SCANLINE_VULKAN_TESTS = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_timing_texture_*.py' -v
.\.venv\Scripts\python.exe build.py --lint-shaders --strict-structure --jobs 1
.\.venv\Scripts\python.exe scripts\lint_py.py
```

The timing/setup suite passed 39/39, strict shader lint/build passed (245
shaders), and Python lint passed (60 files). No production input selects a
Famicom graph, so this is not a render-comparison or family-exit claim.

The standalone `famicom-rgb.slang` harness also rendered all 32 fixture cases
on each stable librashader backend (D3D12 and Vulkan), with no failures,
timeouts or errors. This verifies the actual shader source in the established
single-shader harness, not an end-to-end Famicom production graph. Run logs are
in `var/librashader-test-runs/run-6d6jr3uz/` (D3D12) and
`var/librashader-test-runs/run-3xmudnri/` (Vulkan).

```powershell
.\.venv\Scripts\python.exe tests\harness\build-shader-presets.py --shader famicom-rgb.slang
$env:PATH = "C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config .vscode\retroarch.shaders-stable-d3d12.json --system sfc --release stable --driver d3d12 --preset shaders/aaa-generic-famicom-rgb.slangp
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config .vscode\retroarch.shaders-stable-vulkan.json --system sfc --release stable --driver vulkan --preset shaders/aaa-generic-famicom-rgb.slangp
```

## Final Stage 3 gate: current candidate snapshot

The final gate completed on 2026-12-29 at worktree revision `9d6d0d6`. The
candidate package contains 401 files, matches `out/`, and has package-tree
SHA-256
`6074216902d8e8e990a499c8d48983204ec1ade4d698f052c926da4734a2f703`.
After package generation, the DisplaySetupYC boundary assertion was corrected
to contract version 6.0. The sampler test used serial PresetGen during the
full suite run below, then returned to the default parallel worker count.
`build.py` also gained a bounded retry for transient Windows PresetGen
publication-lock errors. Focused follow-up passed all nine `test_build.py`
tests, including a simulated lock failure, and all seven
`test_generated_preset_sampler_bindings.py` tests with parallel PresetGen.

The previous full 39-pair result was stale because the Kaiser/setup changes
reached all 39 routes. The final run therefore repeated the full matrix. The
preserved legacy package staged at
`var/stage3-final-9d6d0d6/matched-packages/legacy` contains 345 files and has
package-tree SHA-256
`de7f2b87a8e7a50a8cab9ee1c6730dd8f0cc686e6b761ef904057a01ec4a3f97`.
Earlier evidence records a different legacy digest
(`1543b1638e879b638b9bf6161fc8359a597cc12a147d385997d697a2e3d462fe`); the
final results identify the actual staged bytes used and do not attribute the
older digest to this run.

| Gate | Final result | Artifacts |
| --- | --- | --- |
| Established tests | `Ran 372 tests in 196.37s` across 42/42 units; 0 failed, 0 worker errors; one MSYS/Cygwin-only platform check skipped. This includes the full 80-function contract API inventory and generated-preset sampler-binding graph test. | `evidence/cfetch/stage3-final-9d6d0d6-unittest-final.log` |
| RetroArch runtime compilation | 252 passes in total across stable, nightly, D3D12 and Vulkan. Zero XFAIL, fail, timeout or error. | `evidence/cfetch/stage3-final-9d6d0d6-retroarch.log` |
| Matched legacy matrix | 39/39 preset pairs; 805 D3D12 and 805 Vulkan cases; no failures. Maximum central-10% mean-sRGB CIEDE2000 was 0.018646 on D3D12 and 0.010396 on Vulkan, below the 1.0 threshold. | `evidence/cfetch/stage3-final-9d6d0d6/comparison-summary.json`, `comparison-results.json`, and `pair-01.log` through `pair-39.log` |

The 39 matched candidate presets comprise 12 MD/MD2 and related arcade or
computer presets, five Neo Geo, six SFC/NSS, five PCE/PCEAV/PC-KD863G, six
PSX, and five generic composite/RF/RGB/S-Video presets. The manifest's former
`pce-rf-send` and `pceav-send` candidate labels were mapped to the current
in-place `pce.slangp` and `pceav.slangp` names. All candidate presets selected
by the full RetroArch run also compiled on both releases and drivers. No
intentional rendering differences were observed.

Commands used:

```powershell
$env:SCANLINE_VULKAN_TESTS = '1'
$env:SCANLINE_VULKAN_CACHE = Join-Path (Get-Location) 'var/stage3-final-9d6d0d6-escalated-vulkan-cache'
.\.venv\Scripts\python.exe scripts\run_unittests.py -j 2
```

```powershell
$env:PATH = 'C:\msys64\clang64\bin;C:\msys64\mingw64\bin;' + $env:PATH
.\.venv\Scripts\python.exe -u tests\harness\compile-retroarch.py --backend retroarch --release stable --release nightly --driver d3d12 --driver vulkan --parallel-releases
```

```powershell
.\.venv\Scripts\python.exe -u var\stage3-final-9d6d0d6\run-matrix.py
```

The final matrix runner used `var/stage3-system-verified/comparison-manifest.json`
with the staged packages and `matched-packages/config.json`. It rendered frame
1 at 1920 x 1080 using each static fixture's timing, FPS and region remap. The
runner log is preserved as
`evidence/cfetch/stage3-final-9d6d0d6-matrix-runner.log`; the per-pair runs and
measurement sidecars are under `evidence/cfetch/librashader-test-runs/`, and
the manifest under `evidence/cfetch/stage3-system-verified/`.

Famicom remains out of paired production graph coverage because no production
input selects a Famicom graph. The standalone `famicom-rgb` evidence recorded
above covers both RetroArch releases/drivers and both librashader backends.
The final package-affecting work did not add or select a Famicom graph, so
that existing standalone evidence remains applicable. No broader end-to-end
Famicom claim is made.

## Stage 4 evidence reconciliation

### Candidate applicability and common settings

Reconciliation completed on worktree revision `420f253317e2b02f42bfe33e7c67c48c038bcca9`.
The rendered candidate is the 401-file package from the final Stage 3 gate,
SHA-256
`6074216902d8e8e990a499c8d48983204ec1ade4d698f052c926da4734a2f703`; the
legacy reference package has 345 files and SHA-256
`de7f2b87a8e7a50a8cab9ee1c6730dd8f0cc686e6b761ef904057a01ec4a3f97`.
The current `out/` and preserved candidate trees each contain 401 files and
have no differing relative paths or file contents. Changes after the candidate
snapshot affect `build.py`'s transient PresetGen lock retry, tests and these
documents; none change shader or preset inputs. The lock retry and parallel
sampler-test follow-up passed the nine `test_build.py` tests and seven
generated-preset sampler-binding tests. This change-propagation check keeps
the render and runtime results applicable without relabeling their package
revision.

The matched matrix used the selected candidate and legacy presets' complete
preset-defined pipelines, aliases and pass formats. Both packages are
identified above and retained under
`var/stage3-final-9d6d0d6/matched-packages/`. The harness rendered frame 1 at
1920 x 1080, with each mode's average documented field rate (rounded to two
decimals), `TIMING_MODE=0`, and region selections from the profile remaps.
Inputs were static mode-sized PNGs under `tests/share/pixmaps/`; all 115
required profile/mode/size fixtures were present, with no generated fallback
image selected. Candidate and reference output PNGs were compared by the
central-10% mean-sRGB CIEDE2000 metric at threshold <= 1.0. The per-case
comparison JSON stores the RGB means, exact delta and threshold.

| Family / profile | Preset pairs | Valid profile modes, scan and fixture dimensions | Cases per preset/backend |
| --- | ---: | --- | ---: |
| Mega Drive (`md`, profile 4) | 12 | `ntsc_256`, `palm_256`, `pal_256`, `paln_256` at 256x192 and 256x224 progressive, and 256x448 interlaced; `pal_256`, `paln_256` at 256x240 progressive; same mode/scan pattern at 320x224, 320x240 and 320x448 | 24 |
| Neo Geo (profile 5) | 5 | `mvs`, `aes`, `aes_pal`, progressive at 320x224 | 3 |
| PCE (profile 6) | 5 | `line262`, `line263`, progressive at 282x242, 376x242 and 564x242 | 6 |
| PSX (profile 2) | 6 | `ntsc`, `pal`, progressive at widths 256, 320, 368, 512 and 640 x240; both interlaced at those widths x480; `pal` progressive at those widths x288 and interlaced at those widths x576 | 30 |
| SFC (profile 1) | 6 | `ntsc`, `pal`, `palm`, `paln`, progressive at 256x224, 256x239, 512x224 and 512x239; all four interlaced at 256x448, 256x478, 512x448 and 512x478 | 32 |
| Generic canonical (profile 3) | 5 | `ntsc`, `palm`, progressive at 256x224, 256x240 and 320x240, and interlaced at 640x480 and 720x480; `pal`, `paln`, progressive at 256x288, 320x288 and 512x288, and interlaced at 640x576 and 720x576 | 20 |

The profile and fixture domains are expanded from each profile's `output_modes`,
not from menu Cartesian products. Pair counts are per backend: the 39 rows
cover 805 D3D12 and 805 Vulkan cases. The complete established suite passed 372
tests across 42 units with zero failures or worker errors and one
MSYS/Cygwin-only platform skip. It includes direct unit coverage of all 80
public contract-fetch functions and the generated-preset sampler-binding
graph test. All candidate presets in the 39-pair table were selected by the
final RetroArch runtime matrix and compiled on both drivers and releases. The
command ran stable and nightly as separate release lanes, each over D3D12 and
Vulkan. The retained log has one aggregate summary of `PASS=252`, with zero XFAIL,
fail, timeout or error cases. The exact commands and logs remain in the
[final Stage 3 gate](#final-stage-3-gate-current-candidate-snapshot).

### Matched preset assignments

Each preset path below is relative to its package root: candidate on the left,
legacy reference on the right. Counts are per backend. Maximum delta values
are rounded to six decimals here; exact per-case values are in each run's
`*-comparison.json` files.

| # | System | Candidate preset vs legacy reference | Cases/backend | Max CIEDE2000 D3D12 / Vulkan | Artifacts |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | MD | `arcade/m6.slangp` vs `arcade/m6.slangp` | 24 | 0.002637 / 0.000051 | `run-igj69msa` |
| 2 | Neo Geo | `arcade/neogeo.slangp` vs `arcade/neogeo.slangp` | 3 | 0.000552 / 0.000041 | `run-ur1wzw6q` |
| 3 | SFC | `arcade/nss.slangp` vs `arcade/nss.slangp` | 32 | 0.002714 / 0.000052 | `run-i8gmiirt` |
| 4 | PCE | `computer/pckd863g.slangp` vs `computer/pckd863g.slangp` | 6 | 0.000481 / 0.000000 | `run-d8mjvlxx` |
| 5 | MD | `computer/teradrive.slangp` vs `computer/teradrive.slangp` | 24 | 0.011045 / 0.010396 | `run-k32hj1gf` |
| 6 | Generic | `consumer/aaa-generic-composite.slangp` vs `consumer/aaa-generic-composite.slangp` | 20 | 0.002090 / 0.000013 | `run-4v1b5x3i` |
| 7 | MD | `consumer/md-rgb.slangp` vs `consumer/md-rgb.slangp` | 24 | 0.001885 / 0.000037 | `run-v7tdqrza` |
| 8 | MD | `consumer/md.slangp` vs `consumer/md.slangp` | 24 | 0.016815 / 0.000039 | `run-zyikderw` |
| 9 | MD | `consumer/md2.slangp` vs `consumer/md2.slangp` | 24 | 0.016477 / 0.000103 | `run-nq3rl623` |
| 10 | Neo Geo | `consumer/neogeo.slangp` vs `consumer/neogeo.slangp` | 3 | 0.001049 / 0.000000 | `run-b6d61lp9` |
| 11 | PCE | `consumer/pce.slangp` vs `consumer/pce.slangp` | 6 | 0.007751 / 0.000000 | `run-tlzrwfq2` |
| 12 | PCE | `consumer/pceav.slangp` vs `consumer/pceav.slangp` | 6 | 0.003549 / 0.000000 | `run-4_piioft` |
| 13 | SFC | `consumer/sfc_snes.slangp` vs `consumer/sfc_snes.slangp` | 32 | 0.018646 / 0.000013 | `run-_oqpxq99` |
| 14 | PSX | `hdtv/psx-rgb-ws.slangp` vs `hdtv/psx-rgb-ws.slangp` | 30 | 0.001501 / 0.000052 | `run-8o177rwt` |
| 15 | PSX | `hdtv/psx-rgb.slangp` vs `hdtv/psx-rgb.slangp` | 30 | 0.001345 / 0.000036 | `run-87l7dky4` |
| 16 | PSX | `hdtv/psx-ws.slangp` vs `hdtv/psx-ws.slangp` | 30 | 0.002762 / 0.000026 | `run-79i2jfkm` |
| 17 | PSX | `hdtv/psx.slangp` vs `hdtv/psx.slangp` | 30 | 0.002641 / 0.000026 | `run-_5stof3t` |
| 18 | Generic | `professional/aaa-generic-composite.slangp` vs `professional/aaa-generic-composite.slangp` | 20 | 0.001701 / 0.000020 | `run-v81_xbgy` |
| 19 | Generic | `professional/aaa-generic-rf.slangp` vs `professional/aaa-generic-rf.slangp` | 20 | 0.003655 / 0.000013 | `run-jyq_fdzy` |
| 20 | Generic | `professional/aaa-generic-rgb.slangp` vs `professional/aaa-generic-rgb.slangp` | 20 | 0.001661 / 0.000057 | `run-eo41lezx` |
| 21 | Generic | `professional/aaa-generic-svideo.slangp` vs `professional/aaa-generic-svideo.slangp` | 20 | 0.000923 / 0.000036 | `run-lh5h63nn` |
| 22 | MD | `professional/md-rf.slangp` vs `professional/md-rf.slangp` | 24 | 0.014547 / 0.000020 | `run-plqkjmyv` |
| 23 | MD | `professional/md-rgb.slangp` vs `professional/md-rgb.slangp` | 24 | 0.001800 / 0.000034 | `run-l8627uh4` |
| 24 | MD | `professional/md.slangp` vs `professional/md.slangp` | 24 | 0.015647 / 0.000039 | `run-pb4rlh23` |
| 25 | MD | `professional/md2-rf.slangp` vs `professional/md2-rf.slangp` | 24 | 0.014216 / 0.000115 | `run-jshfbiae` |
| 26 | MD | `professional/md2-rgb.slangp` vs `professional/md2-rgb.slangp` | 24 | 0.002530 / 0.000033 | `run-r1di6u5z` |
| 27 | MD | `professional/md2.slangp` vs `professional/md2.slangp` | 24 | 0.015158 / 0.000061 | `run-9rd8mk4t` |
| 28 | Neo Geo | `professional/neogeo-composite.slangp` vs `professional/neogeo-composite.slangp` | 3 | 0.000828 / 0.000012 | `run-i_4r58ey` |
| 29 | Neo Geo | `professional/neogeo-rf.slangp` vs `professional/neogeo-rf.slangp` | 3 | 0.003662 / 0.000020 | `run-f_vhkdm0` |
| 30 | Neo Geo | `professional/neogeo.slangp` vs `professional/neogeo.slangp` | 3 | 0.000359 / 0.000021 | `run-w1try2rp` |
| 31 | PCE | `professional/pce.slangp` vs `professional/pce.slangp` | 6 | 0.007005 / 0.000000 | `run-9264h3yq` |
| 32 | PCE | `professional/pceav.slangp` vs `professional/pceav.slangp` | 6 | 0.002232 / 0.000020 | `run-yq70xsun` |
| 33 | PSX | `professional/psx-svideo.slangp` vs `professional/psx-svideo.slangp` | 30 | 0.001064 / 0.000023 | `run-q7uohoqs` |
| 34 | PSX | `professional/psx.slangp` vs `professional/psx.slangp` | 30 | 0.001614 / 0.000025 | `run-nn8q7viw` |
| 35 | SFC | `professional/sfc.slangp` vs `professional/sfc.slangp` | 32 | 0.002196 / 0.000044 | `run-k586rom2` |
| 36 | SFC | `professional/sfc_snes-composite.slangp` vs `professional/sfc_snes-composite.slangp` | 32 | 0.017280 / 0.000027 | `run-a651mlpy` |
| 37 | SFC | `professional/sfc_snes-rf.slangp` vs `professional/sfc_snes-rf.slangp` | 32 | 0.017508 / 0.000014 | `run-n3yl6ylk` |
| 38 | SFC | `professional/sfc_snes-svideo.slangp` vs `professional/sfc_snes-svideo.slangp` | 32 | 0.017160 / 0.000020 | `run-i_4xuxyx` |
| 39 | MD | `professional/wmega.slangp` vs `professional/wmega.slangp` | 24 | 0.015287 / 0.000020 | `run-ltneb3w2` |

All 39 pairs passed with no failed, skipped, timed-out or error cases. The
aggregate exact maxima are 0.018646093227844218 on D3D12 and
0.010396491550649435 on Vulkan; each is below 1.0. Pair logs are
`evidence/cfetch/stage3-final-9d6d0d6/pair-01.log` through `pair-39.log`;
aggregate data is in
`evidence/cfetch/stage3-final-9d6d0d6/comparison-results.json` and
`evidence/cfetch/stage3-final-9d6d0d6/comparison-summary.json`. The run
directories named above are under `evidence/cfetch/librashader-test-runs/`;
their rendered PNGs are restored from the
[evidence archive](../../evidence/README.md).

Famicom is recorded separately as the sole scope exception: no production
input selects a Famicom graph. Its standalone `famicom-rgb` evidence remains
applicable to the unchanged package and does not claim paired production-graph
coverage. Stage 4 is closed with six reconciled family rows, 39/39 preset-pair
assignments, 805 passing comparisons per backend, and no unresolved in-scope
failure or missing evidence. Performance evaluation remains Stage 5 work.

## Stage 5 performance preparation

Use the preserved Stage 4 candidate and legacy packages for the following
four representative sets. Each preset path is the same in both packages.
All four use the Mega Drive timing profile and can run with the same stable
RetroArch installation, MD core and configured MD content.

| Set | Preset | Stage 4 pair | Performance disposition |
| --- | --- | ---: | --- |
| RF | `professional/md-rf.slangp` | 22 | Pending |
| Composite | `professional/md.slangp` | 24 | Pending |
| RGB | `professional/md-rgb.slangp` | 23 | Pending |
| RGB-VGA | `computer/teradrive.slangp` | 5 | Pending |

Use stable D3D12 for the initial compile spot check. From the repository root,
this PowerShell command previews three rounds of matched launches. Remove
`--dry-run` when collecting the samples.

```powershell
$sets = @(
    'professional/md-rf.slangp',
    'professional/md.slangp',
    'professional/md-rgb.slangp',
    'computer/teradrive.slangp'
)
$presets = @()
foreach ($preset in $sets) {
    $presets += @('--preset', "candidate/presets/$preset", '--preset', "legacy/presets/$preset")
}
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --portable-config var/stage3-final-9d6d0d6/matched-packages/config.json --system md --release stable --driver d3d12 --repeat 3 @presets --dry-run
```

Record the package hashes above, RetroArch and core versions, GPU and driver,
clocks or power settings, display resolution, content and preset settings
with the report. Keep those conditions fixed for both members of each set.
The harness starts each launch with an empty application cache. Record the
host driver cache policy separately and apply it equally to both packages.
Use the first shader to audio interval as a compile-window estimate and
report its median and range alongside the separate startup elapsed figures.

### Librashader compilation and render profiling

Profile the same four matched sets with the stock librashader CLI on D3D12
and Vulkan. Use one MD NTSC 256x224 fixture for each pair at 59.92 FPS.
The runner measures total CLI elapsed time, including startup, compilation,
rendering and PNG output. The CLI provides a combined measurement for these
operations. Use the interval as a compilation and render spot check.

```powershell
$env:PATH = 'C:\msys64\clang64\bin;C:\msys64\mingw64\bin;' + $env:PATH
$packages = 'var/stage3-final-9d6d0d6/matched-packages'
$nativePresets = @()
foreach ($preset in $sets) {
    $nativePresets += @('--preset', $preset)
}
.\.venv\Scripts\python.exe tests\harness\profile-librashader.py --cli external/librashader/target/release/librashader-cli.exe --candidate "$packages/candidate" --legacy "$packages/legacy" --image tests/share/pixmaps/md/ntsc_256x224.png --fps 59.92 --driver d3d12 --driver vulkan --repeat 3 --output var/stage5-librashader @nativePresets --dry-run
```

The command uses the four paths from the RetroArch example. Remove
`--dry-run` to collect samples in a new output directory. The runner keeps
the CLI's normal shared cache and runs one warmup per preset and driver before
measuring alternating rounds serially. Keep other librashader activity idle
and record the initial cache state. Logs retain the exact render command and
elapsed time for each launch. `render-summary.json` records measured samples,
medians and ranges. Record the CLI revision and the same host conditions
used for the RetroArch results.

### Steady-state frame timing and cutover

For steady-state measurements, use a manual PIX timing capture in the same
D3D12 RetroArch setup. PIX 2509.25 is installed locally. Run the same
repeatable MD scene for both presets, settle after startup, and capture equal
windows with the same viewport, refresh and sync settings. Record the measured
frame metric, window size, median and range. Identify whether the selected
metric is GPU duration or presentation interval. Stage 5 performance
dispositions remain pending until reviewed.

The RetroArch dry run resolved all eight package presets and listed 24
launches. The librashader dry run listed 64 launches across D3D12 and Vulkan,
including 16 warmups. The RetroArch harness suite ran 84 tests with one
platform skip when local loopback access was enabled. The librashader runner
test verified round order, warmup exclusion and statistics with simulated
launches. Python lint and `git diff --check` passed. Performance samples
are recorded below. Manual steady-state frame captures remain pending.

### Automated sample results

The focused runs completed 24/24 RetroArch launches and 64/64 librashader
launches without failures. Each preset has three measured samples. The
librashader run also has one unmeasured warmup per preset and backend.

| Set | RetroArch first-shader-to-audio median, candidate vs legacy | RetroArch startup median, candidate vs legacy |
| --- | --- | --- |
| RF | 18.779 s (18.778–18.883) vs 26.614 s (26.510–27.024) | 20.963 s vs 28.270 s |
| Composite | 16.322 s (16.248–16.322) vs 23.455 s (23.359–23.576) | 18.184 s vs 24.905 s |
| RGB | 13.359 s (13.355–13.461) vs 14.725 s (14.626–14.741) | 15.216 s vs 16.064 s |
| RGB-VGA | 12.645 s (12.548–12.746) vs 14.424 s (14.330–14.434) | 14.414 s vs 15.765 s |

The RetroArch interval starts at the first shader-start marker and ends at
audio start. It includes other work between those events. The harness creates
an empty application shader cache for each launch. The host driver cache was
left under NVIDIA's normal management. Candidate and reference launch order
alternated between samples.

| Set | Librashader D3D12 total CLI seconds, candidate vs legacy | Librashader Vulkan total CLI seconds, candidate vs legacy |
| --- | --- | --- |
| RF | 12.381 (12.344–12.406) vs 7.961 (7.956–8.013) | 0.950 (0.938–0.969) vs 0.827 (0.815–0.876) |
| Composite | 12.202 (12.199–12.224) vs 8.046 (7.859–8.085) | 0.831 (0.819–0.833) vs 0.736 (0.720–0.751) |
| RGB | 12.193 (12.125–12.231) vs 7.527 (7.440–7.550) | 0.715 (0.672–0.736) vs 0.602 (0.598–0.660) |
| RGB-VGA | 12.322 (12.194–12.348) vs 7.472 (7.326–7.509) | 0.719 (0.701–0.720) vs 0.616 (0.611–0.627) |

Librashader values include total process startup, preset compilation, rendering
and PNG output. Each preset/backend had one warmup followed by three measured
launches. The user's existing librashader cache was retained. Candidate and
reference order alternated, so both members received the same warmup and
measurement sequence. These values show longer
candidate total CLI times on both runtimes, while the RetroArch compile-window
estimates are lower for all four candidate presets. The combined librashader
interval does not isolate the cause. The manual frame captures must be
reviewed before assigning these sets a nonblocking performance disposition.

The RetroArch report is
`evidence/cfetch/retroarch-test-logs/run-plp3x9vs/repeat-summary.json`.
Librashader logs, PNGs and summaries are under
`evidence/cfetch/stage5-librashader-rerun/` (PNGs are restored from the
[evidence archive](../../evidence/README.md)), with aggregate
samples in `render-summary.json`. Runs used the Stage 4 candidate and reference
packages with SHA-256 values `6074216902d8e8e990a499c8d48983204ec1ade4d698f052c926da4734a2f703`
and `de7f2b87a8e7a50a8cab9ee1c6730dd8f0cc686e6b761ef904057a01ec4a3f97`.
The machine was Windows 10 build 19045, RetroArch stable 1.22.2, librashader
CLI 0.12.1 from submodule `b530857b45d1193c6d5bbfb90e50371cd280964f`, and
an NVIDIA GeForce RTX 4060 Ti with driver 621.47. A post-run idle sample showed
P8 at 390 MHz core and 405 MHz memory. GPU clocks were not locked during the
measurements, and that idle sample does not describe clocks during each run.

The measured RetroArch command was run from the repository root:

```powershell
$sets = @('professional/md-rf.slangp', 'professional/md.slangp', 'professional/md-rgb.slangp', 'computer/teradrive.slangp')
$presets = @()
foreach ($preset in $sets) { $presets += @('--preset', "candidate/presets/$preset", '--preset', "legacy/presets/$preset") }
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --portable-config var/stage3-final-9d6d0d6/matched-packages/config.json --system md --release stable --driver d3d12 --repeat 3 @presets
```

The measured librashader command used the same four presets, fixture and
three-repeat setting on both runtimes:

```powershell
$env:PATH = 'C:\msys64\clang64\bin;C:\msys64\mingw64\bin;' + $env:PATH
$packages = 'var/stage3-final-9d6d0d6/matched-packages'
$nativePresets = @()
foreach ($preset in $sets) { $nativePresets += @('--preset', $preset) }
.\.venv\Scripts\python.exe tests\harness\profile-librashader.py --cli external/librashader/target/release/librashader-cli.exe --candidate "$packages/candidate" --legacy "$packages/legacy" --image tests/share/pixmaps/md/ntsc_256x224.png --fps 59.92 --driver d3d12 --driver vulkan --repeat 3 --output var/stage5-librashader-rerun @nativePresets
```

The full and trimmed build entry points, generated-preset sampler test and
runtime compilation harness cover final build and runtime validation after
cutover. Inspect both built trees for retired shader files and references
from presets and shader includes once the retired paths are known.
