# FP32X API Implementation Plan

Status: **Step 2 implementation and compilation complete; Step 3 acceptance
in progress and not certified**. This is the implementation
handoff for the frozen [Stage 4 map](PSEUDO64_STAGE4_MAPPING.md) and
[Pseudo64 plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md#next-steps). The deskew,
clamp and Famicom candidates are integrated but not certified. Historical
evidence is linked below. The milestone exits below remain required in Step 3
where not yet established; moving them does not mark them as passed.

## Production policy

- Remove **all native FP64 and FP64 emulation** from production shaders,
  generated runtime code and packaged shaders. This includes general or
  bounded software implementations, binary64 rounding or operations
  reproduced with limbs, renamed helpers, FP32X wrappers, dispatch branches
  and fallbacks. Avoiding `P64Real` or `double` alone is not sufficient.
- Ordinary bounded integer arithmetic, exact multiword integer carrier ticks,
  precomputed data, FP32 expansions and compensated FP32 are permitted when
  they implement the accepted domain contract rather than emulate binary64.
  Host tooling and independent test-only FP64/emulation references may remain,
  but must not be included in the production shader package.
- Follow the selected frozen candidates; do not reopen the Stage 4 priority
  search. If a candidate cannot cover a supported real-preset/UI case, or
  requires substantial redesign, document the concrete case and request a
  user decision before deviating. Do not silently drop behavior, use an
  emulation fallback, or justify one with hypothetical inputs.
- Timing profile 0 and manual values finer than the UI step are out of scope.
  Preserve actual presets, valid UI values, reachable runtime states,
  diagnostics and defined invalid-input behavior; do not quantize input just
  to enforce the evaluation boundary. Famicom has no shipped preset: its
  defined evaluation domain is SFC modes 1-4 and integer UI offsets.

## Milestone 1: establish the caller inventory

1. Trace deskew, clamp, Famicom and presentation through direct and
   transitive source, generated code, timing sends, texture consumers and
   packaged shaders. Record supported domains, failure propagation and tests.
2. Audit P64 includes and `fp32x-scaling.inc` for existing emulation; the
   absence of direct P64 registrations is not evidence that it is absent.
   Record the test/reference dependencies before replacing helpers.

**Exit:** each replacement has identified production callers, bounds and
independent tests; uncovered supported cases are escalated, not worked around.

## Milestone 2: integrate deskew

Validate the integrated [priority-2 bounded-offset candidate](PSEUDO64_STAGE4_LENGTH_DESKEW.md#post-handoff-bounded-offset-candidate)
through `contract_hsync_sample_offset` and its RGB/YBR display and YCC
frame callers. Retain the Kaiser FIR. Handle zero, field edges, exceptional
and alternating lines, debug bypass, malformed states and timing transport.
Propagate failures explicitly; do not return a success-shaped zero.

Compare production sampling with the same sampler using an independent
binary64/rational deskew reference. Additional fraction error must be at most
`2^-20` input samples; tap origins, nearest selections, field bounds,
validity and bypass must match exactly. Cover real SD presets and fitting VGA
UI rates, texture taps and filtered output. Preserve the separate `2^-24`
SD-bandlimit and VGA display fraction allowances; deskew does not replace them.

**Exit:** production-caller GPU regressions pass these conditions and supported
bounds and diagnostics are established. The existing RN64 limb residual is
neither an oracle nor an acceptable production fallback.

## Milestone 3: integrate clamp

Implement the provisional [priority-0 FP32 candidate](PSEUDO64_STAGE4_STORAGE_CLAMP.md#frozen-clamp-disposition)
in the shared clamp path. Preserve field/line intersections, bypass, valid
windows and diagnostics. AGC remains a consumer, but is out of scope for
choosing or evaluating the clamp disposition.

Use an independent physical safety oracle on real preset/UI states. Every
averaging tap must be in the appropriate non-sync blanking region, outside
active video and border; valid supported cases must not produce empty
windows. Check normal and vertical-sync regions, current and previous lines,
alternating/exceptional lines, shortened windows and data-length bounds.
Exercise actual sampled textures and timing-send input. FP64 endpoints may
differ; use them to characterize differences, not as the acceptance target.

**Exit:** production-path GPU tests establish porch safety and the required
window/diagnostic behavior. Replace obsolete exact-endpoint assertions with
contract tests without dropping in-scope coverage.

## Milestone 4: integrate Famicom integer phase and gate

Integrate the [accepted integer candidate](PSEUDO64_STAGE4_FIELD_PHASE.md#accepted-integer-famicom-gate)
in `famicom-special`, replacing the local binary64-emulating phase path.
Its target is exact rational phase and discrete waveform decisions for SFC
modes 1-4 and integer UI offsets, not legacy FP64 bits or gate equivalence.
Keep supported PAL inversion, forced PAL, monochrome and field selection.

The test-only probe passed 702,720 records against an independent JSON-derived
rational oracle, including all 360 phase degrees and 1,536 color/emphasis/gate
combinations. It does not exercise the complete production shader. Carry
its modulo-period and 30-degree gate semantics into the actual raster and
texture path; validate vertex/fragment transport, active boundaries, field
parity, large frame counts and rendered waveform against the oracle.

**Exit:** production-path GPU and texture/render tests pass for the defined
domain, and the old Famicom FP64-emulating helpers have no runtime callers.

### Famicom carrier correction

The former limb implementation's PAL correction and earlier isolated compiler
observations are recorded in the
[field-phase evidence](PSEUDO64_STAGE4_FIELD_PHASE.md#migration-checkpoint);
they are not certification of the integrated replacement.

On 2026-12-24, the nightly D3D12 Famicom probe failed because
`phase_receiver_quarters` did not initialize its output on failure. Initializing
the phase helper outputs cleared that isolated compilation failure. After the
raster-domain guard restoration, the isolated Famicom shader passed stable
and nightly Vulkan and D3D12 in `var/retroarch-test-logs/run-wn30iv67`.
Production profile/receiver and phase offset Vulkan tests also passed. This
does not certify full-preset compilation.

## Milestone 5: validate presentation and dependent contracts

Validate generated presentation fitting, its fallback scan and IDE
declarations with actual RGB/YCC callers, fields, descriptors, fit
thresholds and invalid inputs. Verify timing-send producers/readers,
version-1015 payloads, mixed/malformed records and the PC Engine send
pipeline. Preserve other established sampling, raster, storage and phase
contracts and their explicit tolerances.

Retain `fp32x_ceil_product`, `fp32x_ceil_scaled`, expansions and compensated
sampling while their source or generated callers need them. `ceil_scaled`
computes a mathematical ratio ceiling, not separately rounded FP64; do not
remove it merely because RN64 emulation is prohibited.

**Exit:** relevant focused GPU, generator and caller tests pass, including
exact threshold and invalid-input decisions, without regressing existing
consumer contracts.

### Low-width fit regression

The shared scaled-ceiling helper previously rejected widths below 512, so a
valid 0.1 MHz VGA setting for mode 11 returned a failed fit despite a
6.3695244789123535-sample output width. Its lower bound is now one, matching
the width contract. On the RTX 4060 Ti, restored independent fit assertions
pass for the shipped VGA UI-rate sweep, 936 adjacent fit-boundary records,
and uniform, alternating and exceptional send descriptors. The UI sweep also
checks 100,194 raster positions. Full caller and backend acceptance remain
open; this is not proof for every representable width or descriptor.

## Milestone 6: remove emulation and prevent packaging

After replacing their last callers, remove the deskew/clamp RN64 helpers and
Famicom-only emulation primitives; specifically reassess
`fp32x_scaled_residual_rn64` and `fp32x_ceil_sum_scaled_rn64`. Trace their
shared limb primitives and Famicom callers before removing those dependencies.
Preserve independent FP64 oracles and P64 references in test/host scope.
Relocate them or change the build copy rules so emulation modules and
generated emulation are absent from the production package, including unused
packaged includes.

Audit source, generated output, direct and transitive imports and the actual
built package for native FP64 and emulation, including renamed equivalents.
Update lint/tests to catch identifiable reintroductions and verify packaging;
the existing P64-name/registration check cannot prove semantic absence. A
manual semantic audit remains required; no naming convention is an exemption.

The generated binary64 clock and storage-factor lookups are now emitted only
when the Vulkan test harness requests its separate reference include. Runtime
generation omits those lookups from newly built packages; the test oracles and
historical P64 reference modules continue to use them in test scope.

**Exit:** no production or packaged FP64 emulation or native FP64 remains;
test/host references still work, legitimate integer and FP32 callers remain
intact, and enforcement plus the semantic audit are documented.

## Milestone 7: final validation and handoff

Run focused independent GPU regressions for every changed family, full
relevant test discovery (`python -m unittest discover -s tests -p "test_*.py" -v`),
`python scripts\lint_py.py`, and
`python build.py --lint-shaders --strict-structure`. Test generated code and
the resulting package, not only shader source. Record reference hardware,
coverage, bounds and observed maxima; skipped tests are not passes.
For Vulkan tests on Windows, configure the Vulkan SDK and its `Bin` on `PATH`,
and set `SCANLINE_VULKAN_TESTS=1` and `PYTHONPATH=tests`. The existing
`test_preset_bounded_offset_deskew_sampling` and
`test_all_preset_automatic_presentation_fitting` are starting points, not
substitutes for the production-path coverage specified above.

Compile affected shader families **and representative complete presets**
on each of stable Vulkan, stable Windows D3D12, nightly Vulkan and nightly
Windows D3D12. Compile the packaged Famicom shader separately because no
current preset uses it. Record exact targets and outcomes; failures and
timeouts are not passes, and isolated compilation is not full-preset success.
The Step 2 compilation exit requires all four full-preset targets to pass.
GPU numerical testing and full rendered-output/performance acceptance remain
separate from compilation.

**Acceptance exit (Step 3):** all outstanding milestone exits pass; update
the frozen map with actual implementations, evidence and remaining
certification. The four-target compilation gate has passed. If blocked,
report the concrete supported case, failed command or backend and its outcome;
do not declare overall certification.

### Compilation checkpoint

On 2026-12-24, the complete `consumer/sfc_snes.slangp` passed stable Vulkan
(with `OPTION_STABLE_HDR 0`) and nightly Vulkan. Stable D3D12 timed out after
300 seconds while compiling `legacy-display-ybr-filter.slang`. Nightly D3D12
exited with Windows stack overflow `0xc00000fd` after reaching
`legacy-noise-txrx-dsp.slang`. The full-preset results are in
`var/retroarch-test-logs/run-vcwabb6o`. Neither D3D12 result is a pass, and
other representative presets and affected isolated shaders remain to be tested.
The isolated nightly D3D12 noise shader reproduced the stack overflow
(`var/retroarch-test-logs/run-1o925mvc`); isolated RGB and legacy YBR filters
each timed out after 120 seconds
(`var/retroarch-test-logs/run-wn30iv67`).

#### D3D12 isolation and candidate directions

On the same machine, fresh-cache isolated probes used nightly RetroArch 1.22.2
(`cf752cc`), D3D12, and a 45-second per-case limit. Stable was 1.22.2
(`69a4f0e`) for the complete-preset result above. Times below are elapsed to
the harness stop, not compiler-stage measurements. The per-case logs and
observation-time JSON sidecars are in
`var/retroarch-test-logs/timed-d3d-fuvs32ux`. RetroArch logs were polled and
may be buffered; all three original failures had logged RSLC completion and
the direct-HLSL message before the timeout or crash. The specific component
that hangs or overflows has not been established.

| Nightly isolated probe | D3D12 outcome |
| --- | --- |
| Original `legacy-noise-txrx-dsp.slang` | Windows stack overflow `0xc00000fd`, 4.88 s |
| Original `display-rgb-filter.slang` | Timeout at 45.07 s |
| Original `legacy-display-ybr-filter.slang` | Timeout at 45.07 s |

Both original filters reached the audio-start marker on nightly Vulkan (6.40 s
and 1.14 s respectively). The following are diagnostic shader copies, **not**
production fixes or numerical/rendering acceptance:

- Noise: replacing the fragment with a constant passed in 2.36 s. Keeping the
  fragment but bypassing `noise_render_line_start` passed in 2.36 s; removing
  noise magnitude accumulation or the noise-combine step still overflowed.
  Setting `OPTION_XTALK_SAMPLE_COUNT` to 1 also overflowed. Restricting the
  working-position calculation to the scaled branch passed in 2.67 s, whereas
  restricting it to the uniform branch overflowed. Replacing
  `fp32x_ceil_product` with an unchecked rounded multiply passed in 2.57 s.
  These substitutions change behavior and do not prove that unrolling is the
  cause; they identify the uniform-raster/corrected-product compilation path
  as a promising reduction target. Explicit `[[dont_unroll]]` attributes on the
  correction loops were rejected by RSLC as an unexpected `[` token, so that
  experiment did not test the downstream compiler's unrolling behavior.
- Filters: replacing either fragment with a constant still timed out; replacing
  vertex calculations with constant outputs passed in 1.45 s and 1.55 s.
  Removing fragment convolution loops or replacing the vertex Kaiser-gain
  calculation did not prevent the timeouts. Replacing generated
  `timing_profile_presentation_fits` with `true` passed in 5.59 s and 5.70 s,
  identifying that vertex path, but removing the check is not a valid fix.
- The generated fit fallback calls `timing_profile_line_range` inside a loop;
  that function has 92 generated branches, each with a pair of scaled-ceiling
  calls. The fit fast path has another 92 calls. A temporary prototype hoisted
  only the fit fast-path calls, or only the line-range calls, and both variants
  still timed out. Hoisting **both** sets into shared calls while retaining the
  fallback loop passed the RGB and YBR probes in 7.20 s and 7.52 s. The
  prototype selected the original clock expressions and nominal value before
  the shared line-range calls, and the original maximum line clocks before the
  shared fast-path call. Its subsequent validation is recorded below.

Candidate follow-up: generate the shared dispatch/call structure rather than
duplicating the expensive helpers, while preserving all branch, failure, and
fallback semantics. Separately investigate whether the uniform raster search
can share corrected-product work or use a smaller *equivalent* bounded
algorithm. Either change requires the existing exact/bounded GPU acceptance
tests and all four full-preset compilation targets; an unchecked product,
disabled fit check, or unsupported loop attribute is not an acceptable fix.

#### Investigation plan

1. **Filters first:** inventory generated presentation-fit and line-range
   callers and supported fast/fallback inputs. Turn the combined dispatch
   prototype into a reproducible generator-level candidate, retaining the
   original checks and formulas. Compare original and candidate on GPU against
   independent timing-profile expectations, including all real profiles,
   fields, fit boundaries, fallback scans and invalid/failure propagation.
   Measure fresh-cache isolated compilation on stable and nightly Vulkan and
   D3D12, then test representative complete presets when other blockers permit.
2. If exact dispatch restructuring is insufficient, investigate lower-cost
   bounded arithmetic and explicitly measure its maximum error and any
   changed fit or failure decisions over supported preset/UI domains. A
   relaxed tolerance is a candidate for user decision, not an automatic
   change to the exact fit contract. Identify real affected presets, visual
   or allocation consequences, and edge cases before proposing a bound.
3. **Noise:** isolate the
   uniform-raster search and corrected-product expansion, then test equivalent
   shared-work or bounded-algorithm candidates. Compare raster line and
   sample decisions, bounds and failure behavior with independent references
   before measuring all four isolated compilation targets. If equivalent
   approaches are insufficient, characterize any proposed tolerance relaxation
   and its impact on real presets before asking for a decision.
4. Report each candidate's measured correctness, compilation outcomes,
   unsupported cases and remaining risks separately. Neither isolated shader
   compilation nor an audio-start marker establishes rendered correctness.
   Full-preset compilation and numerical acceptance remain separate gates;
   closing Step 2 does not close the numerical acceptance work in Step 3.

#### Filter investigation results

The implemented generator-level **shared dispatch** moves the 92 generated
line-range branches to one pair of checked scaled-ceiling calls, and the 92
fit fast paths to one checked call. It retains the original fallback scan and
the original checked arithmetic. The built `timing-profile-data.inc` is
byte-identical to the include used for the compilation prototype below.

On the RTX 4060 Ti, Vulkan comparisons covered all 23 catalog modes, including
both fields and available scan types. An independent rational oracle checked
3,264 profile-derived and synthetic records: 544 fast-path records and 2,720
fallback or unsupported-denominator records. Line ranges and fit decisions
matched the original and the oracle in every record. Another 24 invalid-input
records matched the original, including NaN classification. These are sampled
cases, not a proof over all binary32 inputs. The existing realized-preset,
all-preset automatic-selection, 936 adjacent VGA fit-boundary, and complete
RGB/YBR filter GPU tests also passed with the candidate include. Five existing
timing-generator tests passed against the candidate generator.

Fresh-cache isolated RGB, VGA RGB and legacy YBR filter probes passed on all
four stable/nightly Vulkan/D3D12 targets. Nightly D3D12 took 7.10-8.21 seconds
per case, and stable D3D12 took 8.51-9.72 seconds. With the candidate include
substituted into a copy of the complete SFC package, stable Vulkan passed in
7.99 seconds, stable D3D12 passed in 72.52 seconds, and nightly Vulkan passed
in 1.79 seconds. Nightly D3D12 still exited with `0xc00000fd` after reaching
the deferred noise shader; this is not a full-preset pass. The stable copy used
`OPTION_STABLE_HDR 0`. Logs and timing observations are in
`var/retroarch-test-logs/filter-candidate-y5aofm4s`.

An exploratory **direct-FP32 control**, retaining the original duplicated
dispatch but replacing checked scaled ceilings with a guarded rounded
multiply/divide, passed the two original nightly D3D12 filter probes in 44.68
and 44.27 seconds. It also passed the existing realized-preset, automatic
preset and adjacent-VGA-boundary fit tests. However, on the 3,264 synthetic
and profile-derived GPU records it produced 304 line-value differences of up
to one sample and 156 fit-decision differences, representing 52 distinct
fallback states; all observed fit changes were false negatives. These fallback
cases are synthetic and are not established as reachable shipped-preset
states. The sample does not establish a universal error bound or prove that
false positives cannot occur. Under the current exact line/fit contract this
control is not acceptable. A tolerance relaxation would require a separately
defined semantic allowance and evidence for actual affected callers, and
appears unnecessary for this compilation barrier given the shared-dispatch
candidate.

The shared dispatch is now in the generator. A durable Vulkan regression
exercises generated line ranges and presentation fits against independent
JSON-derived rational expectations, including fast and fallback paths,
boundaries and selected invalid inputs. Five focused presentation/filter GPU
tests, all 16 generator tests, Python lint and the strict shader-lint build
passed. Full GPU-enabled unittest discovery passed 229 tests on the integrated
tree. A fresh-cache complete SFC probe using a copy of the integrated build
passed stable D3D12 in 72.42 seconds with `OPTION_STABLE_HDR 0`; its log is in
`var/retroarch-test-logs/noise-investigation-vpjbx5rw`. The direct-FP32 control
has not been adopted. Full supported-domain failure behavior,
numerical/rendering acceptance and representative complete presets remain
gates; the prototype SFC compilation results above are not a substitute for
rerunning all four targets with the final noise resolution.

#### Noise investigation results

Fresh-cache isolated probes compared the production baseline with an
experimental bounded-product helper used only by the uniform-position search.
The baseline passed stable Vulkan, stable D3D12 and nightly Vulkan, but nightly
D3D12 again exited with `0xc00000fd` after reaching the noise shader. The
bounded-product copy reached audio startup on all four targets; nightly D3D12
took 2.45 seconds. A separate shared-boundary search retaining the checked
product still overflowed on nightly D3D12. Logs and timing observations are in
`var/retroarch-test-logs/noise-investigation-vpjbx5rw`. Stable probes used
`OPTION_STABLE_HDR 0`. These observations isolate a useful reduction, not a
confirmed compiler root cause or rendered-output acceptance.

With the experimental helper substituted into a copy of the integrated full
SFC package, nightly D3D12 passed the noise shader but the full preset failed:
`legacy-beam.slang` produced D3DCompile error X3013, `rslc_levels`: no matching
2 parameter function. The harness reported failure after 67.27 seconds; the
error is a separate downstream compilation blocker, not evidence that the
noise candidate completes the four-target gate. The source-to-generated-HLSL
relationship and resolution have not yet been established.

The bounded-product experiment rounds `line * width` once, computes the
`fma` residual, takes the ceiling, and increments it only when the rounded
product is integral and the residual is positive. It retains the search's
support checks and both correction loops. It is now integrated in
`raster_uniform_split_position`, with support checked before computing each
boundary; the general line-range helper remains unchanged. Six focused Vulkan
raster tests passed on the integrated code, covering representable and
shipped-preset boundaries, unsupported geometry and 100,194 VGA positions.
A direct GPU comparison with the previous position search matched 12,060
sampled records, including invalid inputs and large widths. The focused
rounding regression detected four position errors when the residual correction
was disabled in a control copy. Full GPU-enabled unittest discovery passed
229 tests after integration.
A separate CPU binary32 model matched the exact product ceiling for 1,186,995
sampled supported boundaries, including positive, negative and zero residuals
at integral rounded products. Neither comparison is exhaustive.

For a supported boundary, `width` is finite and at least one, `line` is an
integer, and the exact product is at most `2^24`. Under correctly rounded
binary32 multiplication and fused `fma`, a nonintegral rounded product cannot
straddle an integer without rounding to that integer; at an integral rounded
product, the residual's sign distinguishes an exact product just above it
from one at or below it. The product and residual are multiples of at least
`2^-23` in this domain, so the small residual is representable. This explains
why the candidate can preserve the ceiling, including at `2^24`, rather than
relaxing the discrete raster contract. Backend rounding and contraction
assumptions and actual rendered output still require validation. In particular,
the inspected RSLC HLSL emitter translates `fma` to `mad`; successful D3D12
compilation alone does not establish fused numerical behavior on that backend.

The integrated noise harness passed stable and nightly Vulkan and D3D12.
The integrated complete SFC preset passed stable Vulkan (8.92 s), stable
D3D12 (71.50 s) and nightly Vulkan (2.62 s); nightly D3D12 failed after
65.67 s at the same beam compiler error. The stable copy used
`OPTION_STABLE_HDR 0`. Per-case logs are in
`var/retroarch-test-logs/fp32x-noise-beam`. Audio-start success is compilation
evidence, not rendered-output acceptance.

#### Nightly D3D12 beam blocker

The integrated isolated `legacy-beam` and `beam` harnesses both pass stable
Vulkan/D3D12 and nightly Vulkan, but both fail nightly D3D12 with X3013.
Both call `textureQueryLevels(source)` in the shared beam renderer. Moving the
query to each fragment entry point and passing its result into the renderer
did **not** fix nightly D3D12; those copied shaders still passed nightly Vulkan.

The inspected RetroArch RSLC HLSL emitter sends `textureQueryLevels` through
generic sampler argument printing, which emits both texture and sampler,
while its generated `rslc_levels` helper takes only the texture. A minimal
standalone reproduction emitted `rslc_levels(Source, _Source_sampler)` with
the inspected emitter. An isolated emitter change that prints only the texture,
as its `textureSize` lowering already does, emitted `rslc_levels(Source)` and
passed the RetroArch `rslc_test` suite. For that minimal fragment, Windows
`D3DCompile` rejected the original HLSL and accepted the corrected HLSL. This
is a candidate upstream compiler fix, not a change to the installed nightly.

The shared beam renderer now temporarily derives the count from the maximum
base-level texture dimension. This is equivalent only for a complete mip
chain: partial and non-mipmapped views are not supported by the workaround.
All five shipped pipelines using `legacy-beam`, `beam`, or `beam-vga` request
`mipmap_input`; a build regression enforces this, and a Vulkan compute test
checks mip counts for square, non-square and non-power-of-two sizes. The
source marks both the query and helper for restoration/removal once the RSLC
bug is fixed. A local RetroArch TODO contains the issue draft and fix direction.

Fresh-cache isolated compilation passed for all three beam variants on all
four targets. The complete SFC preset reached audio startup on all four:
stable Vulkan 8.19 s, stable D3D12 72.02 s, nightly Vulkan 1.78 s and nightly
D3D12 66.58 s. A nightly D3D12 VGA preset (`computer/pckd863g.slangp`) also
passed, using the configured SFC core solely as the compilation fixture.
The timing-send PCE preset still exited with stack overflow `0xc00000fd` at
`display-ybr-filter.slang` before reaching beam; the isolated timing-send
filter reproduced it. Logs are in `var/retroarch-test-logs/beam-mip-workaround`.
These compilation checks do not certify rendered output; numerical and other
representative-preset gates remain open.

#### Timing-send filter stack overflow

The nightly D3D12 timing-send filter also overflowed in an isolated harness.
Diagnostic copies identified the uniform branch of `raster_working_line_range`:
bypassing raster sampling or forcing the scaled branch compiled, while
removing the fitting or length calculation did not. Replacing the general
checked-product boundary calculation in that uniform branch with the bounded
product/residual calculation also compiled. These diagnostic substitutions
were isolation probes, not numerical evidence.

The production uniform branch now checks both existing support predicates and
uses the same bounded boundary calculation as uniform position mapping. The
nonuniform branch and general split-line API are unchanged. An independent
exact-rational Vulkan test checked 1,514 working-range cases, including
invalid inputs, fractional widths, residual signs and the `2^24` boundary;
focused raster and timing-send filter tests passed as well. This does not
establish fused `mad` behavior on D3D12 or exhaust the supported domain.

After integration, isolated timing-send YBR, legacy YBR, RGB, VGA RGB, noise
and Famicom shader harnesses passed all four targets. Complete presets reached
audio startup with the following fresh-runtime timings in seconds:

| Preset | Stable Vulkan | Stable D3D12 | Nightly Vulkan | Nightly D3D12 |
| --- | ---: | ---: | ---: | ---: |
| `consumer/pceav-send.slangp` | 10.55 | 39.10 | 2.90 | 32.92 |
| `consumer/sfc_snes.slangp` | 8.82 | 72.22 | 2.29 | 65.89 |
| `computer/pckd863g.slangp` | 4.81 | 40.97 | 1.87 | 37.95 |

Stable used a package copy with `OPTION_STABLE_HDR 0`; the VGA case used the
SFC core as a compilation fixture. Isolated and full-preset logs and timing
sidecars are in `var/retroarch-test-logs/send-filter-integrated` and
`var/retroarch-test-logs/full-integrated-raster`, respectively. These results
resolve the observed compilation blockers, not rendered-output acceptance or
the remaining numerical and physical clamp safety gates.

#### Full preset compilation matrix

The 2026-12-24 full build contained 41 presets. All 244 assigned
preset/system/target cases passed on the RTX 4060 Ti: each system-specific
preset used its configured core, and each generic preset was tested with all
five configured systems. Each process used an empty RetroArch shader cache.
The slowest measured startup per target was:

| Target | Slowest preset | System | Time to audio startup |
| --- | --- | --- | ---: |
| Stable Vulkan | `professional/md-rf.slangp` | MD | 11.67 s |
| Stable D3D12 | `professional/md2-rf.slangp` | MD | 79.22 s |
| Nightly Vulkan | `consumer/pce.slangp` | PCE | 2.29 s |
| Nightly D3D12 | `professional/md2-rf.slangp` | MD | 71.35 s |

These are observed elapsed times, including startup overhead, rather than
isolated compiler times or guaranteed upper bounds. Stable used a package copy
with `OPTION_STABLE_HDR 0`. The initial nightly Neo Geo cases failed before
shader loading because that installation could not find its BIOS. All 20
affected cases passed when retried with temporary driver configurations
pointing to the existing stable system directory; the original failures are
retained. A separate audit confirmed that each successful log's shader sequence
matched the selected preset and that the requested GPU driver and audio-start
markers were present. Logs and timing sidecars are in
`var/retroarch-test-logs/all-presets-20261224` and
`var/retroarch-test-logs/all-presets-20261224-retry`.
These compilation checks do not certify rendered output or D3D numerical
behavior.

After this change, GPU-enabled unittest discovery passed all 232 tests on the
RTX 4060 Ti. Python lint and the shader-lint strict-structure build also passed.

#### First Step 3 check: timing-send clamp safety

The retained [PCE clamp regression](../../tests/test_vulkan_pseudo64_consumers.py)
checks shipped `consumer/pce-cv-send.json` modes 22 and 23 at 282x242 source
and 1024x1024 texture size. It covers every 262/263-line field line, frame
and field settings `(0, 0)`, `(1, 0)`, `(0, 1)` and `(257, 1)`, and tap
counts 1, 16 and 32. On the RTX 4060 Ti, Vulkan API 1.4.357, it checked
**12,600** current/previous-line windows and **205,800** selected taps.
The minimum observed distance to a physical safe boundary was **2.130640
clocks**, not a universal bound.

The test runs the real timing-send producer, reads back its 11 RGBA32F
texels and repopulates them in a synthetic signal image. The GPU copies those
texels to a separate 11x1 timing texture for the production timing reader
and clamp routines. An independent JSON-based rational clock oracle checks
window endpoints, field bounds and selected taps; it also checks sampled
chroma output and bypass against the synthetic signal. Invalid timing version,
undersized output and a deliberately corrupted sync boundary provide negative
controls. The focused tests passed with Vulkan validation layers enabled.
GPU-enabled `.\.venv\Scripts\python.exe -m unittest discover -s tests -p
"test_*.py" -v` passed all **233** tests with `SCANLINE_VULKAN_TESTS=1`,
`PYTHONPATH=tests` and the Vulkan SDK configured. Python lint also passed.

This is not the unmodified clamp pass or an uninterrupted full render.
Alternating and exceptional rasters, other presets and UI settings, actual
filtered waveforms, full production rendering and D3D numerical behavior
remain open. Neither clamp nor Step 3 is certified by this check.

On the RTX 4060 Ti, the previous full unittest discovery with
`SCANLINE_VULKAN_TESTS=1`,
`PYTHONPATH=tests`, and the Vulkan SDK configured passed all 225 tests.
`python scripts\lint_py.py` and
`python build.py --lint-shaders --strict-structure` also passed. Passing
discovery does not close the remaining clamp or other acceptance exits.
