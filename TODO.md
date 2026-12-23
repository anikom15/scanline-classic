# TODO

This document is not for the discussion of implementation details, nor is it a ChangeLog.  It is simply a place to state work that needs to be done.  New entries should provide enough context to get started, but nothing further.

## Pseudo64 Migration

  * Next step is finalization of Pseudo64 API design
  * See doc/p64 for more information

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