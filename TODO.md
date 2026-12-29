# TODO

This document is not for the discussion of implementation details, nor is it a ChangeLog.  It is simply a place to state work that needs to be done.  New entries should provide enough context to get started, but nothing further.

## Contract Fetch Migration

See the [migration plan](doc/cfetch/CONTRACT_FETCH_MIGRATION_PLAN.md).

  * Complete Stage 3 migration of remaining system/signal/display and presentation consumers
  * Add and record focused Vulkan regressions for each migrated consumer family
  * Complete Stage 4 stable/nightly Vulkan and Windows D3D12 compilation and librashader visual evidence
  * Complete the deferred performance evaluation before production cutover
  * Remove legacy production selections and comparison transport after Stage 4 and performance acceptance

## Embedded Source Refactoring

  * Whenever source code is encountered inside string literals, refactor it into maintained source files and have tools/tests load or include those files. Apply this to existing code encountered during other work as well as new work; do not introduce new embedded source.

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

## Librashader compatibility work

  * Work deemed complete; will reopen if fix PRs are denied

## Local Test Parallelization

  * Implement and profile local test concurrency following the [plan](doc/test/TEST_PARALLELIZATION_PLAN.md); CI changes are deferred.

## Pseudo64 Migration

  * Evaluate whether native FP64 improves runtime or compile-time performance over production FP32X, using production use cases only; see [the evaluation plan](doc/p64/PSEUDO64_EVALUATION_PLAN.md).
  * Pseudo64 Migration is otherwise deemed complete.