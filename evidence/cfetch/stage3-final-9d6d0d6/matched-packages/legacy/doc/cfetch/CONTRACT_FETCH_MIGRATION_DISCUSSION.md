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

All four Stage 1 checkboxes remain open:

1. **Caller and package mapping.** The 15 legacy shader names and major source
   families are inventoried, but the other profile-reading consumers are not
   mapped completely to callers and production presets. Verify generated
   graphs and package provenance, including indirect assets. Identify
   representative S-Video, IQ and Famicom cases; Famicom pipelines exist but
   are not selected by a current preset input.
2. **Existing sends and domains.** The three prototype sends, version 1015
   timing layout, consumers and key domains are documented. Complete the
   per-consumer and payload dependency inventory, including validation and
   limits, against the current sources. Defining and implementing the final
   generalized API is Stage 2, not a prerequisite for recording this baseline.
3. **Reproducible baseline.** The revision, representative graphs and some
   evidence are recorded, but preserve reproducible baseline paths outside
   production and record build dependencies, options and representative
   settings. Capture the professional PCE and remaining family baselines;
   paired migrated outputs can follow as those paths become available.
4. **Comparison matrix.** The center-spot metric and threshold are defined,
   but complete the representative preset/mode/parameter matrix, including
   progressive/interlaced and VGA cases where applicable. Record matching
   settings, remaining coverage gaps and dispositions before comparisons.

Six consumer PCE D3D12 spot comparisons passed, with maximum CIEDE2000
0.003549; nine representative presets compiled on stable RetroArch Vulkan,
and 12 texture-backed Vulkan tests passed. These are scoped baseline evidence,
not completion of the broader visual, compilation or behavioral matrix.

## Exit gaps

- **Stage 1:** Assign each affected path an actionable migration owner and a
  planned validation case; establish the reproducible baseline and explicitly
  record gaps. The evidence above alone does not satisfy this exit.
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

1. Reconcile the inventory with current source, caller/preset relationships,
   generated graph/package provenance and the supporting documents.
2. Preserve a reproducible baseline and expand the representative case matrix;
   capture missing reference images and document exact settings.
3. Close each Stage 1 checkbox and its exit only after the missing evidence is
   recorded. Then specify and test the generalized contract before rolling it
   through the prototype and remaining pipeline families.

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
