# Contract Fetch Migration: Historical Handoff and Rationale

The [plan](CONTRACT_FETCH_MIGRATION_PLAN.md) owns progress and exit criteria.
This reference retains historical handoff evidence and rationale, plus the
deferred performance policy, not additional gates. Stage 3 is now closed; the
[closure record](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#stage-3-closure-and-rerun-guide)
supersedes earlier implementation and verification status below.
Read the [API](CONTRACT_FETCH_API.md), [dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md)
and [source-route matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md) before implementing.

## Historical Stage 2 readiness and handoff

Stages 1 and 2 are closed (4/4 and 5/5). The map covers 36 active consumers,
three producers and 14 timing-independent passes. Every target has fetched
inputs, stage placement, pure-state adaptations, image bindings and allocations.
No additional payload layout or user mapping decision is needed.

At that handoff, the PCE prototype had been standardized first, with
consumer/professional legacy references to preserve. The then-remaining
actions were:

1. Apply the mapped pure-helper and graph changes to remaining families.
2. Audit and complete passing unit test coverage for the entire fetch API;
   pass established tests and full RetroArch and librashader compilation tests
   on D3D12 and Vulkan.
3. Run accepted legacy PNG spot comparisons on D3D12 and Vulkan as the graph
   integration tests. Complete Stage 4 coverage before production cutover.
4. Keep comparison paths outside production until visual verification and the
   deferred performance evaluation are complete.

Particular implementation risks are active-left line tracking, native/DSP/IQ/
requested-VGA domains, pixel-clamp guards and output storage fitting. Inserting
a send displaces Source: restore **both** image binding and source-relative
allocation, and retain Original and feedback aliases. The dependency map owns
the exact rules; do not duplicate or infer them from send dimensions.

## Accepted validation scope

- Existing librashader tests compile **and render actual presets**. Matched
  legacy PNG spot comparisons on D3D12 and Vulkan at central-10% mean-sRGB
  CIEDE2000 <= 1 are the graph integration tests. Existing results cover their
  tested revision; rerun the same mechanism after migration.
- Spot averages do not prove full-image or temporal equivalence. This is an
  accepted limitation, not a reason to impose stronger visual gates. Live
  RetroArch progressive/interlaced captures are not required.
- Vulkan adapters invoke production fragments/procedures with reconstructed
  vertex state. They provide bounded payload, accessor and boundary evidence,
  not native full-pass or persistent multi-frame execution. The custom real-pass
  runner proposal was discarded; its absence is not a Stage 2 blocker.
- Pass established tests and unit tests covering the entire contract fetch API.
  Add the single sampler-binding source graph test specified in the plan;
  other consumer-procedure or graph-regression gates are out of scope.
- Cases follow profile `output_modes`, not a Cartesian product of menu values.
  Neo Geo and PCE are progressive-only; duplicated Neo Geo interlaced catalog
  rates do not create a hardware mode. Profile 0 is unused but must not crash.
- Inactive `agc`, `display-ypbpr`, `famicom-special` and `sys-clamp` are excluded.
  Exact Famicom gate tests concern an inactive consumer, not production
  `famicom-rgb` coverage. Hypothetical multi-exception renderers are not required;
  current valid descriptors contain zero or one exception.

## Resolved Stage 2 blockers

| Concern | Resolution and evidence |
| --- | --- |
| FrameH exception state | Reader restores the actual pair for 1015/1016 and rejects counts beyond its single-exception capacity; SFC boundaries and no-exception PCE are probed. |
| Fetch composition | Public fetches take caller-provided metadata; FrameH aggregate construction is fetch-free. |
| PCE regression | Four existing transport/rendering tests pass under 1016; timing-copy fixture requires its 64 copied texels. |
| Unsafe validation reads | FrameH/setup check dimensions before reads; SystemSetup checks the actual count/offset. Short/malformed production-body cases are tested. |
| Exception transport | Synthetic two-entry producer tail and short-allocation rejection are tested; first-exception reads cover both versions and 11-wide zero-exception 1016. |
| Catalog coverage | Producer records/public readers pass for all 41 valid profile/mode/scan pairs, derived from `output_modes`. |
| Non-PCE mapping | Exact consumer data/helper/stage/alias/allocation map is complete; implementing it belongs to Stage 3. |

## Recorded validation

These results describe the reviewed worktree, not later migrated revisions.
Commands using system Python below succeeded in the recorded environment;
the repository `.venv` is the dependency-complete environment for reruns.

- `.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v`:
  **286 run, 136 passed, 150 skipped**; GPU opt-in was disabled.
- `$env:SCANLINE_VULKAN_TESTS='1'; $env:PYTHONPATH='tests'; .\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_timing_texture_*.py' -v`:
  **28 passed**, including all 41 valid catalog pairs.
- `python scripts\lint_shaders.py --strict-structure`: **224 files passed**.
- `.venv\Scripts\python.exe scripts/lint_py.py`: **49 files passed**.

The texture suite covers setup/FrameH records, all four SFC exception
descriptors, profile 0, selected subframe/mode boundaries, exact Famicom
operands, selected VGA rates and all CV/IQ source/output geometry-fit domains.

Additional focused commands (all with Vulkan opt-in and `PYTHONPATH=tests`):

```powershell
$env:SCANLINE_VULKAN_TESTS='1'; $env:PYTHONPATH='tests'
python -m unittest -v shader_tests.consumer_precision.test_consumer_storage_raster.VulkanConsumerPrecisionTests.test_timing_send_storage_transport shader_tests.consumer_precision.test_consumer_presentation.VulkanPresentationPrecisionTests.test_send_preset_presentation_full_filter shader_tests.consumer_precision.test_consumer_presentation.VulkanPresentationPrecisionTests.test_send_preset_filter_texture_states shader_tests.consumer_precision.test_consumer_deskew_clamp.VulkanDeskewClampPrecisionTests.test_send_clamp_physical_porch_and_texture_reads
python -m unittest -v shader_tests.consumer_precision.test_consumer_storage_raster.VulkanConsumerPrecisionTests.test_vga_storage_ui_domain_and_bounds shader_tests.consumer_precision.test_consumer_presentation.VulkanPresentationPrecisionTests.test_vga_presentation_float_fit_boundaries shader_tests.consumer_precision.test_consumer_sampling.VulkanSamplingPrecisionTests.test_vga_display_sampling_priorities shader_tests.consumer_precision.test_consumer_famicom.VulkanFamicomPrecisionTests.test_famicom_integer_gate_rational_oracle shader_tests.consumer_precision.test_consumer_storage_raster.VulkanConsumerPrecisionTests.test_timing_send_storage_transport test_vulkan_pseudo64_width.VulkanPseudo64WidthTests.test_production_adjusted_sample_geometry
python -m unittest -v shader_tests.consumer_precision.test_consumer_field_rate.VulkanFieldRatePrecisionTests.test_field_rate_precomputed_lookup shader_tests.consumer_precision.test_consumer_presentation.VulkanPresentationPrecisionTests.test_all_preset_automatic_presentation_fitting test_vulkan_pseudo64_api.VulkanPseudo64ApiTests.test_subframe_field_rate_matches_production_reference
python -m unittest -v shader_tests.consumer_precision.test_consumer_storage_raster.VulkanConsumerPrecisionTests.test_preset_noise_rf_yc_frame_states shader_tests.consumer_precision.test_consumer_famicom.VulkanFamicomPrecisionTests.test_famicom_profile_phase_and_gates shader_tests.consumer_precision.test_consumer_presentation.VulkanPresentationPrecisionTests.test_send_preset_presentation_fitting test_vulkan_pseudo64_field_phase.VulkanFieldPhaseTests.test_production_phase_offset_boundaries
```

Results, respectively: **4, 6, 3 and 4 passed**. The six-test group includes a
936-case VGA fit audit with zero direct/rearranged FP32 mismatches. The latter
two groups exercise underlying field-rate/selector/RF/YC/phase procedures,
not complete texture transport.

Standalone compilation commands:

```powershell
python tests\harness\build-shader-presets.py --shader send-timing.slang --shader frameh.slang --shader sys-iq-filter.slang --shader beam-vga.slang --shader display-rgb-vga-filter.slang --release stable --driver vulkan
$names=@('send-timing','frameh','sys-iq-filter','beam-vga','display-rgb-vga-filter'); foreach ($name in $names) { python tests\harness\compile-retroarch.py --portable-config .vscode\retroarch.shaders-stable-vulkan.json --system sfc --release stable --driver vulkan --preset "shaders\aaa-generic-$name.slangp" }
python tests\harness\build-shader-presets.py --shader send-timing.slang --release stable --driver d3d12
python tests\harness\compile-retroarch.py --portable-config .vscode\retroarch.shaders-stable-d3d12.json --system sfc --release stable --driver d3d12 --preset shaders\aaa-generic-send-timing.slangp
```

Builds passed; each compile reported **PASS=1, XFAIL=0**. A separate FrameH
stable Vulkan smoke check also passed. This RetroArch path stops at audio
startup; unlike librashader rendering, it does not prove output or later errors.

## Historical baseline and deferred work

Initial inventory used `91641dc047c2eae506f8357107f1f9f8768d0d38`;
reconciliation/measurements used `9a0eeb2dc72f575136673b6c7f9e4365022bfb00`.
The later `c366d7f` Stage 1 commit changed documentation only.
See [baseline evidence](CONTRACT_FETCH_BASELINE.md), [source inventory](CONTRACT_FETCH_INVENTORY.md)
and [prototype sends](CONTRACT_FETCH_SENDS.md) for snapshots and reproduction.

Historical Stage 1 review questions about API completeness, mapping and
exception transport are resolved above. Its proposed custom-runner gate was
superseded. At that point, non-PCE migrated capture selection remained Stage 4
work, not an unclosed baseline self-comparison. Six consumer and six
professional PCE comparisons had passed; those were not all-family results.
Later results are recorded in the Stage 3 evidence.

Performance comparison is deferred. PCE/send was essentially a wash, with
the bottleneck traced to timing-independent `mask.slang`; this is preliminary,
not every-pipeline evidence. Compile-time benchmarking can be automated;
frame-time analysis will be done manually and is sufficient without automated
frame-time tooling. Record the method, cache conditions, environment, samples
and median separately from startup-inclusive harness timings. Do not
interpret compile markers as GPU frame times.

### Deferred performance evaluation

This is not a Stage 3 or Stage 4 gate, but is required before final cutover and
comparison cleanup. Define and record:

- representative production graphs and one or more stable system presets;
- cold versus warm cache state, with the cache environment cleared consistently;
- unchanged clock, resolution, backend, driver, preset settings and input fixture;
- compile-time benchmarks when automation is available, and manual frame-time
  analysis of steady-state rendering; automated frame-time tooling is not required;
- enough repeated samples to report median and spread, plus environment,
  cache, GPU, driver, revision and startup-inclusive versus steady-state timing;
- no pass/fail threshold from startup or compile-marker timings alone.

A performance result is acceptable for cutover only when it has a disposition:
no meaningful regression, a measured bounded regression accepted as intentional,
or a blocking regression with a named owner and follow-up. The existing harness
cannot automate frame-time comparison; manual analysis is sufficient.
Preliminary PCE observations are not all-family evidence and do not settle
later graphs.

For each handoff update, record evidence scope, exact commands/results, missing
artifacts or skipped/expected failures, accepted limitations, and the next
owner/action. Do not reopen closed design gates merely because later migration
or comparison results have not yet been collected.
