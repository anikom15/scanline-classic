# Contract Fetch Migration: Handoff Discussion

The [plan](CONTRACT_FETCH_MIGRATION_PLAN.md) is authoritative for checkboxes
and exit criteria. This discussion records why they remain open, what to do
next, and what a future handoff must explain.

Supporting evidence: [source inventory](CONTRACT_FETCH_INVENTORY.md),
[send and payload inventory](CONTRACT_FETCH_SENDS.md), and
[baseline evidence](CONTRACT_FETCH_BASELINE.md). Initial inventory evidence
dates to `91641dc047c2eae506f8357107f1f9f8768d0d38`; reconciliation and
measurements used `9a0eeb2dc72f575136673b6c7f9e4365022bfb00`. The subsequent
Stage 1 commit `c366d7f` changed these documents only. Recheck source and
generated outputs when using the snapshots.

## Stage 2 review blockers

Stage 2 exit is open; resolve and verify all five before Stage 3. The review
respects the documented UI/catalog/preset domain and does not require the
deferred Stage 4 visual matrix or frame-time evaluation.

1. **Exception state in FrameH.** Version 1016 normalizes the exception span
   to `(0, count)`, but `frameh.slang` does not load the transported pair into
   the array it uses for raster mapping. SFC PAL interlaced odd fields can
   therefore use the NTSC line-259/-4 exception instead of line-18/+4.
   Update the compatibility path to use the transported exceptions with the
   correct local state, preserving 1015 behavior. Explicitly reject counts a
   retained consumer cannot handle rather than silently truncating. Add a GPU
   regression exercising the actual FrameH read and raster mapping around
   the SFC PAL exception, with an independent catalog reference; include the
   SFC NTSC exception and a no-exception case.
2. **Independent fetches.** `cfetch_timing_raster_exception`,
   `cfetch_timing_exception_count`, `cfetch_timing_exception_offset`,
   `cfetch_timing_exception` and `cfetch_timing_frameh_state` call other
   fetches. Make each public fetch independent, including through helpers;
   use direct reads or fetch-free leaf helpers and caller-provided state.
   Preserve fragment-only execution and the documented validation
   preconditions. Audit the fetch call graph and test the changed accessors.
3. **Existing GPU regressions.** Three PCE transport-dependent tests still
   expect 1015 from the now-1016 producer: `test_send_preset_presentation_full_filter`,
   `test_send_preset_filter_texture_states`, and
   `test_send_clamp_physical_porch_and_texture_reads`. Update their producer,
   fixtures and assertions for 1016 and its allocation, while retaining a
   separate real 1015 compatibility case. Verify the copied timing texture
   includes all records the tested case requires. Rerun the tests and retain
   their existing rendering, precision and safety assertions; changing the
   expected version alone is not proof.
4. **Short texture validation.** Both timing validators read texel 5 of a
   1016 texture before checking its width. Reject insufficient actual
   dimensions before any out-of-bounds read, then validate version and
   exception count/offset against the allocation. Add GPU cases for short
   1016 textures, valid 1015 and 1016 dimensions, and malformed or truncated
   exception headers. Failed validation must remain explicit.
5. **Exception-tail proof.** The stated 1016 contract covers multiple
   exception records, but the new public-fetch test exercises only zero or one
   and calls index zero even for count zero. Add a synthetic multi-exception
   payload with independent expected pairs and verify count, offset and each
   in-range accessor result, including capacity/truncation rejection. Test
   zero exceptions without an out-of-range fetch and verify 1015 compatibility.
   Exercise producer construction with a synthetic descriptor as needed to
   prove the complete tail; do not broaden the production profile catalog.

Review validation:

- `$env:SCANLINE_VULKAN_TESTS='1'; python -m unittest discover -s tests -p 'test_vulkan_timing_texture.py' -v`:
  **14 passed**, limited to that suite.
- `python scripts\lint_shaders.py --strict-structure`: **passed**, 223 files.
- The following focused existing regressions produced **1 pass and 3
  failures**, all three failures at the old 1015 version assertion:

  ```powershell
  $env:SCANLINE_VULKAN_TESTS='1'; $env:PYTHONPATH='tests'
  python -m unittest -v test_vulkan_pseudo64_consumers.VulkanConsumerPrecisionTests.test_timing_send_storage_transport test_vulkan_pseudo64_consumers.VulkanConsumerPrecisionTests.test_send_preset_presentation_full_filter test_vulkan_pseudo64_consumers.VulkanConsumerPrecisionTests.test_send_preset_filter_texture_states test_vulkan_pseudo64_consumers.VulkanConsumerPrecisionTests.test_send_clamp_physical_porch_and_texture_reads
  ```

After fixes, rerun these regressions, the timing suite and strict shader lint;
record exact results and any skips before closing the Stage 2 checkboxes.

## Stage 1 design-readiness review (historical)

**Verdict:** Enough information exists to begin designing the complete fetch
API, but the Stage 1 inventory alone does not establish a complete API surface
or prove that the prototype can represent every consumer. The source,
generated-profile inputs, existing function API and precision acceptance
provide the remaining design evidence. Stage 2 must resolve the gaps below
before freezing or declaring the API complete; this review does not implement
that work.

- **Stage 2, consumer requirements:** Map each affected consumer's transitive
  contract values, domains and use site to a fetch accessor or an intentionally
  retained vertex/local function. The 42 direct selector names are not a
  field-by-field dependency map. For example, `sys-iq-filter` derives IQ
  geometry and sample rate in its vertex stage; `beam-vga` has a distinct VGA
  rate domain; and `famicom-special` uses pixel-ratio components for phase
  decisions. Do not assume the prototype's SD fields or rounded rates suffice,
  or force vertex computations into texture fetches.
- **Stage 2, dependency structure:** Apply the plan's independent-fetch and
  stage-ordering rules. The prototype currently composes send-read accessors,
  such as `timing_send_working_width()` calling
  `timing_send_sample_geometry()`; classify and adapt such paths rather than
  assuming they already satisfy the final API. Use helper guarantees to avoid
  repeated validation, select coordinate and bounds handling for speed, and
  limit repeated fetches without moving them to the vertex shader. Prefer
  repeated fetches to expensive computation or branching. Define validation
  boundaries and vertex-to-fragment precision during design.
- **Stage 2, payload and correctness:** Define complete accessor semantics,
  domains, precision and invalid-data behavior, including raster exception
  representation, field/subframe/phase behavior, setup payload ownership and
  versioning. The current catalog has at most one override per scan/field,
  but the prototype's one-pair transport is not a general contract. Preserve
  the applicable [P64 acceptance](../p64/PSEUDO64_ACCEPTANCE.md), including
  its explicit exceptions.
- **Stages 2-3, graphs and proof:** Resolve producer order and lifetime,
  aliases, image allocation, scaling and feedback for each affected graph.
  Add production-producer/accessor tests and migrate consumers by family;
  the existing Vulkan texture test extracts the producer fragment and supplies
  vertex inputs rather than executing the full production pass.
- **Stage 4, visual matrix:** Select representative non-PCE cases and settings
  and compare migrated output against the corresponding legacy output.
  Existing legacy test output images are baseline references; they do not
  need a comparison against themselves. Rebuild the pinned reference outside
  production when an appropriate capture is unavailable. S-Video, IQ,
  Famicom and VGA cases need particular attention; Famicom has no currently
  selected input preset.
- **Stage 5, performance:** Frame-time comparison is deferred and not a Stage
  1 or 4 gate; completion of the deferred evaluation remains a prerequisite
  for deleting retained comparison paths, as the plan requires.

## Stage 1 checkbox rejection gaps

Stage 1 has 4/4 checkboxes complete:

1. **Caller and package mapping.** Complete. The 15 legacy shader names,
   FrameH fallback, 42 direct `timing_profile_select()` consumers, source
   callers, 41 preset inputs, and full/trimmed generated graphs have been
   reconciled at source revision `9a0eeb2dc72f575136673b6c7f9e4365022bfb00`.
   Representative S-Video, IQ and Famicom cases remain validation owners in
   later checkboxes; Famicom pipelines exist but are not selected by a current
   preset input.
2. **Existing sends and domains.** Complete as a current-source inventory.
   The three prototype sends, version 1015 timing layout, setup sends,
   consumer dependencies, profile/mode domains, raster exceptions and
   profile-0 behavior are reconciled at source revision
   `9a0eeb2dc72f575136673b6c7f9e4365022bfb00`. Defining and implementing the
   final generalized API remains Stage 2. The unresolved prototype
   one-exception limit and direct texel-layout dependencies are recorded as
   limitations, not silently resolved.
3. **Reproducible baseline.** Complete for the recorded source reference and
   existing test outputs. The source revision, submodules, build environment,
   generated graphs, static inputs and PCE output images are recorded. An
   output from a legacy test is itself a visual baseline; a paired migrated
   image is needed only for a later comparison. Family-specific case selection,
   settings and migration comparisons remain Stage 4 work.
4. **Comparison matrix.** Complete for the comparisons performed, with a
   common protocol and planned family entries. The harness uses matched static
   PNG inputs, automatic profile mode
   selection, 1920 x 1080 D3D12 render size and a central-10% mean-sRGB
   CIEDE2000 threshold of 1. Completed PCE matrix entries, planned family
   entries and explicit remaining gaps are recorded in the baseline evidence.
   Existing PCE comparisons do not close visual coverage for every family.

Six consumer PCE and six professional PCE D3D12 spot comparisons passed.
The maxima were CIEDE2000 0.003549 for consumer and 0.002232 for professional.
Representative presets compiled on stable RetroArch Vulkan and 12
texture-backed Vulkan tests passed. These are scoped baseline evidence, not
completion of the broader visual, compilation or behavioral matrix.

## Exit gaps

- **Stage 1:** Complete for source inventory and baseline preservation.
  Family-specific migrated-output comparisons remain in Stage 4.
- **Stage 2:** Resolve the review blockers above and prove the documented
  fetch API, including payload validation and raster exceptions.
- **Stage 3:** Migrate all affected consumers and graphs, including FrameH's
  fallback and non-legacy profile readers. Verify behavior and preserve image
  inputs, sizing, feedback and accepted precision.
- **Stage 4:** Complete the Vulkan behavioral, compilation and D3D12 visual
  matrices. Librashader PNG spot comparisons suffice for visual coverage;
  live RetroArch progressive/interlaced captures are not required. D3D12 does
  not require Vulkan-only unit or integration tests.
- **Stage 5:** Remove legacy paths from full and trimmed production packages.
  Keep reproducible comparison paths outside production until visual
  verification **and** the deferred performance evaluation are complete;
  only then remove the retained references and complete cleanup.

Performance comparison is deferred, not a Stage 1 or Stage 4 blocker. The
reported PCE/legacy runtime comparison was essentially a wash, with the
bottleneck in `mask.slang`; this is not evidence for every pipeline.
Compile-time benchmarking can be automated; frame-time benchmarking cannot be
automated by the existing harness. The evaluation remains a Stage 5 cleanup
prerequisite, not a Stage 1 or Stage 4 gate.

## Next steps

1. Resolve the five Stage 2 review blockers and rerun their focused checks.
2. Once Stage 2 exit is met, migrate the PCE prototype and remaining families.
3. In Stage 4, compare family-specific migrated outputs with their legacy
   baselines; retain comparison paths until the Stage 5 performance evaluation
   is also complete.

## Required progress commentary

For each checkbox or exit decision, state the evidence and its scope, the
specific remaining gap, its owner/next action, and any accepted limitation.
Record exact commands and results; report skips, expected failures, missing
artifacts and unverified package provenance rather than treating them as
passes. Keep detailed inventories and measurements in the supporting files.

The agreed visual comparison is CIEDE2000 <= 1 between the average sRGB colors
in the central 10% of matched PNGs. It is not a full-image or temporal test.
Profile 0 is unused and may be ignored, but must not crash the shader.
Do not treat the prototype, a smoke test, compilation alone, or deferred
performance observations as proof of production migration completion.
