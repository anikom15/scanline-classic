# Contract Fetch Migration: Handoff Discussion

The [plan](CONTRACT_FETCH_MIGRATION_PLAN.md) is authoritative for checkboxes
and exit criteria. This discussion records why they remain open, what to do
next, and what a future handoff must explain.

Supporting evidence: [source inventory](CONTRACT_FETCH_INVENTORY.md),
[send and payload inventory](CONTRACT_FETCH_SENDS.md), and
[baseline evidence](CONTRACT_FETCH_BASELINE.md). These are snapshots of
revision `91641dc047c2eae506f8357107f1f9f8768d0d38`, not a substitute for
checking the current source and generated outputs.

## Stage 1 checkbox rejection gaps

Stage 1 has 4/4 checkboxes complete:

1. **Caller and package mapping.** Complete. The 15 legacy shader names,
   FrameH fallback, 42 direct `timing_profile_select()` consumers, source
   callers, 41 preset inputs, and full/trimmed generated graphs have been
   reconciled at current HEAD `9a0eeb2dc72f575136673b6c7f9e4365022bfb00`.
   Representative S-Video, IQ and Famicom cases remain validation owners in
   later checkboxes; Famicom pipelines exist but are not selected by a current
   preset input.
2. **Existing sends and domains.** Complete as a current-source inventory.
   The three prototype sends, version 1015 timing layout, setup sends,
   consumer dependencies, profile/mode domains, raster exceptions and
   profile-0 behavior are reconciled at HEAD
   `9a0eeb2dc72f575136673b6c7f9e4365022bfb00`. Defining and implementing the
   final generalized API remains Stage 2. The unresolved prototype
   one-exception limit and direct texel-layout dependencies are recorded as
   limitations, not silently resolved.
3. **Reproducible baseline.** Complete for the preserved source and
   representative baseline matrix. Current HEAD, submodule revisions, build
   environment, generated graphs, static fixtures and PCE consumer/professional
   D3D12 spot evidence are recorded. Remaining family-specific captures and
   settings are comparison-matrix gaps rather than missing baseline
   reproducibility; they remain outside this checkbox.
4. **Comparison matrix.** Complete as a recorded matrix and settings contract.
   The harness uses matched static PNG inputs, automatic profile mode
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

- **Stage 1:** Complete. Each inventory class has an owner or a recorded
  validation owner, and the reproducible baseline/matrix gaps are explicit.
- **Stage 2:** Define and prove the fetch API, including supported domains,
  producer ordering, payload validation and raster exceptions. The prototype
  carries one actual exception; do not silently narrow supported behavior.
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
automated by the existing harness, it is not considered a gate to this migration.

## Next steps

1. Specify and test the generalized contract in Stage 2.
2. Generalize the timing and setup sends only as needed, preserve raster
   exceptions and profile semantics, and define ordering/invalid-data behavior.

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
