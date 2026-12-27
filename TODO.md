# TODO

This document is not for the discussion of implementation details, nor is it a ChangeLog.  It is simply a place to state work that needs to be done.  New entries should provide enough context to get started, but nothing further.

## Fix MVS loss of green channel

  * Neo Geo: using MVS mode causes loss of green channel
  * This is independent of platform and video driver: it appears to be a genuine shader bug
  * This happens at legacy-noise-txrx-dsp, though may not be exclusive to this shader

## Librashader compatibility work

  * Evaluate [librashader](https://github.com/SnowflakePowered/librashader) as an additional check in the existing compilation harness:
    - [x] Identify the pinned submodule revision, build prerequisites, licensing, and CLI paths; see [the evaluation report](doc/LIBRASHADER_COMPATIBILITY.md).
    - [x] Investigate the reported black viewport despite an intact bezel in librashader output; the HLSL binding fix has been submitted upstream, and a local candidate passes the Neo Geo D3D12 center-spot matrix. Wait for the upstream outcome before implementing a workaround; see [the evaluation report](doc/LIBRASHADER_COMPATIBILITY.md).
    - [ ] **Next:** Investigate the native Vulkan GPU allocation failure and verify output sizing with a viewport distinct from the input; see [the evaluation report](doc/LIBRASHADER_COMPATIBILITY.md).
    - [x] Verify that a deliberately invalid shader produces a visible frontend compilation error; driver-level failure detection remains unverified.
    - [x] Compare native librashader D3D12 outcomes with the RetroArch D3D12 baselines; selected cases pass in both, but pixel equivalence is not measured by the compilation harness.
    - [x] Record the decision: defer adoption until native backend compilation and compatibility checks pass; see the report for blockers.
    - [x] Integrate selectable RetroArch and librashader checks using existing preset selection and reporting; see [the testing guide](doc/LIBRASHADER_COMPATIBILITY_TESTING.md).

## Pseudo64 Migration

  * Deferred pending D3D compatibility updates

## Embedded Source Refactoring

  * Whenever source code is encountered inside string literals, refactor it into maintained source files and have tools/tests load or include those files. Apply this to existing code encountered during other work as well as new work; do not introduce new embedded source.

## Contract Fetch Migration

  * Define contract fetch API for standardized access to send textures
  * Deprecate all legacy* shaders by migrating to contract fetch system (send texture shaders)

## Structural Alignment to General Archictecture

  * Align all shader code to general architecture:
    1. Contract functions for precomputations in vertex shaders (for precomputations done by only a few shaders in full preset pipeline)
    2. Contract fetches for precomputations in fragment shaders (for precomputations in many shaders, e.g. timing)
    3. Dependency resolution for fragment render procedures and subprocedures (e.g. raster function calls, bypasses, exceptions, state setup etc.)
    4. Rendering procedures and subprocedures (call pure functions)
    4. Clear separation of pure functions from procedures and subprocedures

## Arcade General Timing System

  * Timing profile 0 becomes Arcade General
  * RGB only, no subcarrier by definition
  * Derive timing purely from source size and original FPS
  * Estimate monitor type (low res, med res, hi res)
  * Handle interlace cases (progressive-only preset, interlace-allow preset)

## 3rd Generation Timing Profiles

  * Blocked until scanlineclassic.com reference is updated

## VESA GTF Timing System

  * Timing derived using VESA GTF calculations
  * Deemed RGB only
  * Interlace availability TBD, but low priority