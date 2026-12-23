# TODO

This document is not for the discussion of implementation details, nor is it a ChangeLog.  It is simply a place to state work that needs to be done.  New entries should provide enough context to get started, but nothing further.

## Pseudo64 Migration

  * Complete the FP64 migration, using the registered P64 API where appropriate, per
    [doc/p64/PSEUDO64_API_IMPLEMENTATION_PLAN.md](doc/p64/PSEUDO64_API_IMPLEMENTATION_PLAN.md)
  * See doc/p64 for the evaluation, operation mapping and acceptance evidence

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