# Shader guidance

Follow `doc/SHADER_AUTHORING_CHECKLIST.md` for the full structure, formatting,
and lint rules. Make dependencies, processing responsibilities, and outputs
clear; architectural clarity and efficient execution should reinforce each
other.

## Architecture

- **Contracts:** Use contract fetches for shared data in send textures,
  contract functions for values that can be precomputed without texture reads,
  and contract raster functions for work requiring fragment position. Give
  contracts explicit inputs and outputs; they must be independent of call
  order and have no side effects.
- **State:** Collect only relevant dependencies in state structures. Construct
  state from contracts at the appropriate stage and pass it explicitly to
  renderers and subprocedures; do not rely on ambient shader globals.
- **Processing:** Follow the hierarchy contracts → state structures →
  rendering procedures → subprocedures → pure functions. Procedures coordinate
  work and encapsulate state changes; pure functions implement computations
  from explicit arguments and return values.
- **Placement:** Use send shaders for shared precomputations or values
  dependent on other send textures; use vertex stages for computations needing
  neither texture reads nor per-fragment data; use fragment stages for
  raster-dependent work. Avoid repeated computation across stages.
- Prefer ordinary functions and structured control flow over macro-driven
  implementations. Keep stage entry points in `.slang` files, reusable code in
  `.inc` files, and dependencies explicitly included.

## Shader invariants

- A `.slang` file is a complete pass: keep `#version 450` first and define
  exactly one vertex stage and one fragment stage. An `.inc` file is
  include-only; it must not declare stages or `main`.
- Include dependencies before include guards and outside conditional blocks.
- Document globally scoped declarations and preserve the established signal
  representations, pipeline domains, and timing conventions.
- Use the timing/profile contract API and send textures for shared timing and
  raster data. Do not derive timing from `OriginalFPS` or frame-delta uniforms.
- Preserve the established precision and exact-arithmetic requirements of
  timing code. For theory, use
  [the current timing reference](https://www.scanlineclassic.com/theory/timings.html);
  for implementation details, see `doc/TIMING_PROFILES_PLAN.md`.
- Generated includes and filter/timing constants are runtime build outputs
  under `out/shaders/include/`. Source includes with generated declarations are
  IDE prototypes; keep them aligned with their generators and never treat them
  as runtime output.
- Preserve the established stage flow, push/UBO limits, and RetroArch Slang
  compatibility. Target RetroArch Vulkan on stable and nightly; also target
  D3D12 when running on Windows. Validate shader edits with
  `python scripts/lint_shaders.py --strict-structure` or
  `python build.py --lint-shaders --strict-structure`.

For filter caps and generation see `doc/filter_taps.md`.
