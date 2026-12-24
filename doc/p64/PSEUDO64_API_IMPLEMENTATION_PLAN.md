# Pseudo64 API Implementation Plan

Status: **in progress; not certified**. The goal is to remove production shader
FP64 barriers to full RetroArch preset compilation, using the lowest supported
Stage 4 priority for each actual caller. P64 is not a general FP64 mandate:
use it only where a documented production requirement warrants it.

The [Stage 4 mapping](PSEUDO64_STAGE4_MAPPING.md) separates implemented
production paths from the intended priority crosswalk; obsolete proposals are
in [historical notes](PSEUDO64_STAGE4_HISTORICAL_WIDTH_NOTES.md).
[Evaluation acceptance](PSEUDO64_ACCEPTANCE.md) specifies numerical thresholds
and remains a separate decision from migration completion.

## Next steps

Work in family-wide vertical slices: test the actual inputs, migrate shared
interfaces and all callers together, then update registrations and the map.
Preserve real preset domains, diagnostics and invalid-input behavior; do not
justify a P64 fallback with hypothetical domains.

Timing profile 0 is outside the implementation and acceptance scope. Profile
and mode parameters expose shader-system plumbing, not an expectation that
users change a preset's profile or mode manually. Do not
retain an operation or require a replacement solely for that profile. Use
actual preset values and parameter values supported by the UI, including its
declared range and step. Manually supplied values finer than the UI step have
undefined behavior and need no separate resolution; this does not require
runtime quantization. For example, VGA's `0.1 MHz` step is in scope but a
manually specified `0.01 MHz` increment is not.

1. **Eliminate unjustified P64 usage.** Disposition is complete for the
   identified shipped raster, storage, sampling and initial-phase callers.
   The initial-phase contract now uses bounded 32-bit modular arithmetic and
   FP32 composition; no direct P64 registrations remain. Focused numerical
   and Famicom gate evidence is in the
   [phase disposition](PSEUDO64_STAGE4_FIELD_PHASE.md#production-initial-phase-disposition).
   Full rendering and cross-backend numerical acceptance remain open.
   The shared raster uses bounded split-FP32 uniform and compensated
   nonuniform paths. Unsupported working-domain geometry produces the
   existing diagnostic rather than falling back to P64. SD display, SD
   bandlimit and VGA sampling no longer require P64. Unequal-width VGA
   display and SD bandlimit fractions use the bounded filtering exception;
   their discrete sampling decisions remain exact.
   Do not add a wider raster path solely for the current VGA menu range.
   A synthetic 1600x1200/85 Hz timing fits within 4096x4096 at 250 MHz Fs,
   and its tested line ranges and inverse positions now use the uniform FP32
   path throughout the field. This arithmetic check does not certify a
   complete UXGA profile or multi-scan pipeline.
2. **Resolve FP64 compilation barriers.** Remove the remaining production and
   generated FP64 operations by their documented priorities. The
   [barrier map](PSEUDO64_STAGE4_MAPPING.md#remaining-native-fp64-compilation-barriers)
   identifies clamp-window and deskew arithmetic, generated presentation
   fitting including its line-range fallback, and Famicom carrier phase.
   Existing candidates do not require the P64 API, but their current-domain
   adaptation, performance and backend acceptance remain open.
   The stable D3D12 clamp probes fail on `packDouble2x32/unpackDouble2x32`.
   Full compilation is not expected to pass until this step is complete;
   do not repeatedly run backend compilation gates during Step 1.
3. **Close timing-send integration.** Audit every version-1015 producer and
   reader, including beam, clamp, noise, Sys-YC, bandlimit and display setup.
   Test malformed and mixed-version records and the actual PC Engine send
   pipeline, including the fragment-stage YC setup and filter together.
   The VGA pipeline has no timing send and stays on the legacy/profile path.
4. **Complete storage-adjacent precision work.** Shared profile storage is
   dispositioned for shipped domains; cross-backend and full-render acceptance
   remain open. Migrate H-sync deskew and clamp windows including fallback and
   sampled taps. Do not assume scalar width makes downstream products exact.
5. **Finish sampling and phase acceptance.** Both are dispositioned for
   shipped domains, with focused numerical and consumer tests; full rendering
   and backend acceptance remain open. Validate cross-backend phase,
   contraction and discrete gates; only extend the phase domain where a
   supported caller requires it.
6. **Close backend and preset gates.** Rebuild, run focused Vulkan numerical
   tests, then compile affected shader families and complete presets on
   stable and Nightly Vulkan and Windows D3D12. Record failures and timeouts
   separately; rerun the matrix after shared parser barriers are removed.

## Migration progress

Snapshot: 2026-12-23. Counts are inventories, not percentages of completed
operations; declarations, repeated cases and callers overlap.

| Metric | Current evidence | Exit target |
| --- | --- | --- |
| FP64 source markers | 24 markers on 12 code lines in 4 `shaders/` files | Zero production markers after semantic disposition |
| Generated runtime markers | 839 markers on 283 lines, all in `timing-presentation.inc`; three other generated includes have zero | Zero production markers |
| Direct P64 registration | 0 records; the remaining P64 modules are implementation or test references. | No missing, stale or invalid direct-consumer records |
| Raster migration | All identified pixel and working-domain callers use FP32 raster; no production source includes the P64 raster implementation. Preset field endpoints and supported boundaries are checked on Vulkan; cross-backend and full-render acceptance remain open. | Every required caller migrated and validated |
| Consumer workstreams | Scalar forwarding, shared profile storage, sampling and initial phase are migrated across identified shipped callers; clamp, Famicom carrier phase and full-domain acceptance remain open | Zero undispositioned callers in each family |
| Compiler matrix | Isolated YC/composite raster, send YBR, VGA/SD bandlimit, noise, timing send and VGA display probes pass stable Vulkan/D3D12 and Nightly Vulkan; Nightly D3D12 fails with no HLSL tables. PC Engine send preset passes Nightly Vulkan, fails Nightly D3D12 and times out on stable D3D12. | All affected family and full-preset gates pass; no timeouts treated as passes |

Marker counts strip comments and count `double`, `dvec2`/`3`/`4`, and
`packDouble2x32`/`unpackDouble2x32` occurrences; generated counts use
`generate_source_parts` and the timing-profile JSON. Remeasure after each
slice and classify operations, declarations and adapters independently.
Registration is source-review lint, not proof of precision or coverage.
Register each production `.slang` or `.inc` file directly using P64 in
[`pseudo64-registrations.json`](../../config/pseudo64-registrations.json)
with nonempty `reason` and `scope`; include-only files, API internals, tests
and tools are exempt. Document public globals for hover help, including
parameters and returns. Preserve operation ordering and rounding; bounded
paths require a correct fallback for other supported inputs.

Implemented pieces include generated fixed and runtime selectable geometry,
the scalar version-1015 timing payload, checked FP32 raster and P64 sampling APIs and
catalog-bounded phase. RGB/YCC, bandlimit, noise, RF, YC and clamp state now
forward scalars; YC3 pixel rendering no longer carries an unused FP64 width.
P64 promotion remains at arithmetic boundaries and is not, by itself, a
valid justification for retaining that arithmetic. Historical transport
fixtures, tests and unused typed width interfaces were pruned; independent
references for current operations remain. The send YBR filter rejects
inconsistent half-width records before using the fixed SD ratio. End-to-end
acceptance remains open. SD display sampling uses a checked 2:1 mapping;
unshifted equal-width VGA display and bandlimit sampling cancel the ratio.
Unequal-width SD bandlimit and VGA display use compensated FP32 with the
explicit filtering tolerance in [acceptance](PSEUDO64_ACCEPTANCE.md). The
[sampling evidence](PSEUDO64_STAGE4_SAMPLING.md)
records real-preset counterexamples and the coverage limits. Pixel and trace noise use the
pixel-domain raster; DSP/IQ noise, composite and YC modulation/demodulation,
working-domain clamp, and SD RGB/YBR filtering use checked FP32 working
raster. VGA RGB and pixel-domain clamp retain their direct FP32 paths.
Uniform and nonuniform adjusted-width raster use split or compensated
binary32 arithmetic within their respective bounds; out-of-domain working
geometry yields a diagnostic instead of a hypothetical P64 fallback.
This removes nine earlier direct registrations and all production includes of
the P64 raster implementation. Initial phase has since moved to 32-bit modular
arithmetic; native FP64 compiler barriers remain.
Four isolated changed passes (composite display, YC demodulation, Sys-YBR/YC
modulation and FrameH) passed stable and Nightly RetroArch Vulkan compilation
in `run-ozbyl0v_` and `run-o9yyhr_z`, respectively; these probes do not
establish rendered output or D3D12 behavior.
The full PC Engine send preset's Nightly Vulkan, Nightly D3D12 and stable
D3D12 probes are recorded in `run-8370_aab`, `run-zduokilj` and
`run-ufzfmi21`, respectively, under `var/retroarch-test-logs`. The Nightly
D3D12 failure identifies `send-timing.slang`; stable D3D12 timed out while
compiling that shader. These are compilation probes, not rendering tests.
Five focused
GPU presentation, deskew and clamp tests passed on the RTX 4060 Ti;
seven focused RGB/YCC and send-filter regressions also passed. Four further
frame/IQ/clamp and sixteen filter/timing-send GPU regressions passed. The
deskew/clamp alternatives remain test-only. Adjusted VGA presentation
controls matched direct and rearranged FP32 in 936 sampled transition cases.
The uniform-length API and profile-0 storage fallback were removed, including
their unused caller calculations and obsolete fixtures. Generated-profile
storage still used P64 at that checkpoint. Twelve
focused Vulkan storage, frame and presentation tests pass;
unittest discovery passes 200 tests with 106 skips, and the strict shader build
and Python lint pass. Isolated send-timing, VGA display and noise-DAC compile
on stable Vulkan/D3D12 and Nightly Vulkan, but all three fail Nightly D3D12
with `No HLSL with tables`. These checks do not certify rendering or full
caller domains.

The Famicom and bounded phase callers now consume the generated integer
pixel-ratio record directly. The P64 ratio wrapper and its artificial Famicom
registration are removed; the separate Famicom carrier-product arithmetic
remains open. Focused Vulkan catalog, receiver-phase, carrier and packed-waveform
regressions pass, as do the strict shader build and Python lint. The Famicom
waveform harness now loads shader templates rather than embedding shader bodies.
The field-rate contract uses the generated lookup directly for all catalog
modes and the RetroArch UI's 1-16 subframe range; its former P64 fallback and
unused field-clock bit adapter are removed. Generated-mode counts outside that
range return NaN. GPU tests cover all 736 catalog combinations, real preset
integrations and FrameV/phosphor consumers; the contract's remaining P64
registration was then for storage and phase, not field rate. The profile-0 fallback
and its legacy FPS argument were also removed from field-rate and PAL callers.
The VGA raster audit covers all 130,052 combinations of 0.1 MHz UI steps and
actual shipped Mega Drive and PC Engine preset fields. Their uniform raster
width and boundary guards pass even when presentation fit rejects the rate;
widths below 512 reach raster. The shipped 2048-wide intermediate texture
still rejects much of the range, so 250 MHz is not a full-pipeline capability
claim. Uniform
handling now includes widths from 1; nonuniform SFC/PlayStation fixed-rate
fields use compensated boundaries and inverse search. See the
[raster evidence](PSEUDO64_STAGE4_RASTER.md#adjusted-width-uniform-raster-audit).

Shared storage now returns field clocks for nominal width, uses the mapped
split-width method for integral and half-integral line counts, and uses
generated fixed-rate results for other SD fields. No production storage caller
uses P64. The Vulkan audit covers 260,104 shipped VGA field/rate combinations
and actual timing-send storage transport. Invalid inputs, over-bound lengths
and unknown widths on exceptional field totals return NaN; arbitrary manually chosen
widths and future profile geometries are not certified. At that checkpoint the
contract registration remained for phase; it has since been removed.
See the [storage disposition](PSEUDO64_STAGE4_STORAGE_CLAMP.md#production-storage-disposition).

## Rate-adjusted width implementation

### Width and rate contract

Fixed SD geometry uses generated binary32 widths for 32/16 MHz, rounded from
the original exact profile clock; validate the half-width relationship for
every mode. Selectable geometry uses the requested binary32 Hz and the
separately rounded nominal-width and clock computation, with minimum width
one. Preserve output-rate selection, profile validation and diagnostics for
supported callers. Mode-zero behavior is outside scope. Finite intermediate
overflow does not justify a hypothetical P64 fallback.

Above the clamp, width `W`, exact profile clock `C` and nominal width `N`
imply the rational rate `W*C/N`. The transported binary32 Hz is an
approximation, not that exact rational. Under the clamp retain the requested
rate. Verify clamp boundaries, operation ordering, underflow and supported
range; the VGA control spans 0-250 MHz. Sampled Vulkan selectable
widths can differ by one ULP from host correctly-rounded evaluation, so
cross-backend reproducibility and stronger rounding guarantees remain open.
Keep existing priority-3 exact pixel-clock and carrier representations.

The current fixed-width audit found maximum sampled rate adjustment 0.0354
ppm; selectable tests found 0.1448 ppm and up to 0.1312 ppm scalar-rate
approximation error. These are measurements, not universal bounds. The changed
contract can shift discrete boundaries; validate the **new** contract and
visible consequences rather than assuming old exact-rate output is identical.
See the [adjusted-width mapping](PSEUDO64_STAGE4_MAPPING.md#proposed-rate-adjusted-width-contract).

Legacy paths obtain width and rate from contract/profile lookups. Send paths
fetch them from the timing texture: record 8 is `(working_width, output_width,
output_effective_hz, 0)`, record 9 retains working storage, packed storage
width, working effective Hz and horizontal frequency; record 7 remains pixel
rate. The 11-by-1 texture and version 1015 must agree at both ends. YC setup
version 4 carries coefficients computed in its fragment stage; vertex-stage
sampled textures are not viable in RetroArch.

Use scalar widths for transport and promote exactly at a separately justified
P64 boundary. Keep validity distinctions, the IQ unclamped half-width, fixed
SD half-rate relationship, and physical pixel/carrier clocks distinct from
DSP sample rates. The former three-component transport adapters and their
unused P64 API definitions are removed.
API module contracts are in the
[width/profile](PSEUDO64_STAGE4_API.md),
[consumer](PSEUDO64_STAGE4_CONSUMER_API.md), and
[phase](PSEUDO64_STAGE4_PHASE_API.md) references.

## Migration exit criteria

All five are required; a candidate, registration or passing isolated probe is
not sufficient by itself.

1. **Coverage:** every production FP64 operation, generated declaration and
   adapter is removed or replaced; only test references and host tools retain
   FP64. The map records the implementation, caller domain and disposition.
2. **Callers:** every in-scope caller uses the correct contract and every
   direct P64 consumer has a valid registration; no stale entries remain.
3. **Behavior:** independent JSON/rational and test-only FP64 oracles cover
   required boundaries, fallbacks, transport and discrete decisions in each
   family. Apply the exact tolerances and phase/gate rules in
   [acceptance](PSEUDO64_ACCEPTANCE.md), including full caller domains.
4. **Compatibility:** unit/build/lint gates and focused numerical tests pass;
   stable and Nightly Vulkan and Windows D3D12 compile every affected family
   and complete representative presets. Record commands, backends and results.
5. **Handoff:** update the metrics, map and acceptance records with measured
   domains, results and unresolved risks. Full evaluation acceptance requires
   its separate numerical, compatibility and performance criteria.

## Verification

- Run `python -m unittest discover -s tests -p "test_*.py" -v`,
  `python scripts/lint_py.py`, and `python build.py --lint-shaders --strict-structure`.
- For each slice run the smallest relevant GPU tests with Vulkan enabled.
  Include fixed/generated widths, UI-supported selectable rates and the
  affected real consumers, plus applicable invalid or version-mismatch cases.
  Do not require finer manually specified parameter steps or profile 0. Test-only
  references must not call the P64 implementation they check.
- Follow [CONTRIBUTING.md](../../CONTRIBUTING.md) for targeted RetroArch
  single-shader and explicit-preset compilation probes. Compilation does
  not substitute for GPU numerical execution.
