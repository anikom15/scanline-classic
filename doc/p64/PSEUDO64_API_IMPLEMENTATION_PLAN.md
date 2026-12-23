# Pseudo64 API Implementation Plan

Status: **in progress; not certified**. The goal is to remove production shader
FP64 barriers to full RetroArch preset compilation, using the lowest supported
Stage 4 priority for each actual caller. P64 is not a general FP64 mandate:
use it only where a documented production requirement warrants it.

The [Stage 4 mapping](PSEUDO64_STAGE4_MAPPING.md) is the caller and priority
crosswalk. [Evaluation acceptance](PSEUDO64_ACCEPTANCE.md) specifies numerical
thresholds and remains a separate decision from migration completion.

## Next steps

Work in family-wide vertical slices: test the actual inputs, migrate shared
interfaces and all callers together, then update registrations and the map.
Preserve real preset domains, diagnostics and invalid-input behavior; do not
justify a P64 fallback with hypothetical domains.

1. **Finish adjusted-width forwarding.** Sweep the remaining RGB, VGA, YBR,
   YPbPr, CV and YC legacy display/frame/filter interfaces and their callers
   using the mapping's occurrence crosswalk. Forward scalar working/output
   widths and effective rates, not independently recomputed values. Check
   storage, filter design, Delta, deskew, allocation and phase consumers.
2. **Close timing-send integration.** Audit every version-1015 producer and
   reader, including beam, clamp, noise, Sys-YC, bandlimit and display setup.
   Test malformed and mixed-version records and the actual PC Engine send
   pipeline, including the fragment-stage YC setup and filter together.
   The VGA pipeline has no timing send and stays on the legacy/profile path.
3. **Resolve raster and storage by demonstrated priority.** Validate the
   adjusted-width split-FP32 uniform raster and integral-line storage
   candidates over their required preset domains, then integrate where proven.
   Investigate generated lookups for fixed nonuniform geometry and other
   storage; reevaluate selectable-rate and mode-zero cases separately.
   Migrate H-sync deskew and clamp windows including fallback and sampled taps.
   Do not assume scalar width makes downstream products or ceilings exact.
4. **Finish sampling and phase.** Check RGB/YBR and bandlimit sampling at
   indices, fractions and nearest decisions through real filters; preserve
   clamps and operation order. Validate catalog phase, receiver overrides,
   fallbacks, contraction and discrete gates; only extend the phase domain
   where a supported caller requires it.
5. **Remove remaining compatibility boundaries.** Audit every production and
   generated FP64 marker and transitive include, migrate or remove it, and
   remove three-float width transport only after its last supported caller is
   verified scalar. Keep independently justified P64 arithmetic where needed.
6. **Close backend and preset gates.** Rebuild, run focused Vulkan numerical
   tests, then compile affected shader families and complete presets on
   stable and Nightly Vulkan and Windows D3D12. Record failures and timeouts
   separately; rerun the matrix after shared parser barriers are removed.

## Migration progress

Snapshot: 2026-12-23. Counts are inventories, not percentages of completed
operations; declarations, repeated cases and callers overlap.

| Metric | Current evidence | Exit target |
| --- | --- | --- |
| FP64 source markers | 56 markers on 41 code lines in 17 `shaders/` files | Zero production markers after semantic disposition |
| Generated runtime markers | 839 markers on 283 lines, all in `timing-presentation.inc`; three other generated includes have zero | Zero production markers |
| Direct P64 registration | 45 records; strict shader lint passed for 205 source files | No missing, stale or invalid direct-consumer records |
| Raster migration | 16 range calls and 14 position calls routed through P64; lower-priority adjusted-width candidates remain test-only | Every required caller migrated and validated |
| Consumer workstreams | Width/forwarding, storage/clamp, sampling, and phase remain open; complete caller totals not yet measured | Zero undispositioned callers in each family |
| Compiler matrix | Stable Vulkan passed selected probes. Nightly Vulkan/D3D12 reject shared `unpackDouble2x32`; some stable D3D12 probes timed out or reject double packing | All affected family and full-preset gates pass; no timeouts treated as passes |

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
the scalar version-1015 timing payload, shared P64 raster/sampling APIs and
catalog-bounded phase. Several width callers now forward scalars, but
compatibility boundaries and end-to-end acceptance remain open. Five focused
GPU presentation, deskew and clamp tests passed on the RTX 4060 Ti;
the deskew/clamp alternatives remain test-only. Adjusted VGA presentation
controls matched direct and rearranged FP32 in 936 sampled transition cases.
These results are not exhaustive or cross-backend acceptance.

## Rate-adjusted width implementation

### Width and rate contract

Fixed SD geometry uses generated binary32 widths for 32/16 MHz, rounded from
the original exact profile clock; validate the half-width relationship for
every mode. Selectable geometry uses the requested binary32 Hz and the
separately rounded nominal-width and clock computation, with minimum width
one. Preserve output-rate selection, mode-zero fallback, profile validation,
invalid/nonfinite handling and diagnostics. Finite intermediate overflow
invalidates geometry; it does not justify a hypothetical P64 fallback.

Above the clamp, width `W`, exact profile clock `C` and nominal width `N`
imply the rational rate `W*C/N`. The transported binary32 Hz is an
approximation, not that exact rational. Under the clamp retain the requested
rate. Verify clamp boundaries, operation ordering, underflow and supported
range; the tested VGA control spans 0-300 MHz. Sampled Vulkan selectable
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
DSP sample rates. Reassess `frame_width_pack`/`unpack` only after a complete
caller and supported-interface audit. API module contracts are in the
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
  Include fixed/generated and selectable widths, adjacent rates, invalid
  inputs, send version mismatches, and the affected real consumers. Test-only
  references must not call the P64 implementation they check.
- Follow [CONTRIBUTING.md](../../CONTRIBUTING.md) for targeted RetroArch
  single-shader and explicit-preset compilation probes. Compilation does
  not substitute for GPU numerical execution.
