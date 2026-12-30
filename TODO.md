# TODO

This document is not for the discussion of implementation details, nor is it a ChangeLog.  It is simply a place to state work that needs to be done.  New entries should provide enough context to get started, but nothing further.

## Contract Fetch Migration

See the [migration plan](doc/cfetch/CONTRACT_FETCH_MIGRATION_PLAN.md).

  * Remove legacy production selections and close out migration

## Evidence freeze

Audit doc for references to evidence in volatile directories like var/. Direct these references to the tracked directory evidence/. Only evidence directly referenced or depended on by other direct references are stored.

## Clamp simplification

The current clamp code is messy. Only RGB and YBR clamps are necessary, and luma and chroma clamping can occur in one pass together at clamp-ybr. Conform the clamp shaders to the General Architecture below for ease of maintenance and simpler profiling.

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

  * Work deemed complete; do not reopen, but create a new plan instead

## Pseudo64 Migration

  * Evaluate whether native FP64 improves runtime or compile-time performance over production FP32X, using production use cases only; see [the evaluation plan](doc/p64/PSEUDO64_EVALUATION_PLAN.md).
  * Pseudo64 Migration is otherwise deemed complete.