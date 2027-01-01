# Shader guidance

Follow `doc/SHADER_AUTHORING_CHECKLIST.md` for manual shader authoring invariants.
Run the shader lint rules described there before review. Architectural clarity
and efficient execution should reinforce each other.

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
  dependency resolution → rendering procedures → subprocedures → pure
  functions. Procedures coordinate work and encapsulate state changes; pure
  functions implement computations from explicit arguments and return values.
- **Dependency resolution:** Between state construction and rendering, resolve
  validity, partial bypasses, out-of-range samples and diagnostic output.
  Renderers receive resolved state.
- **Fast exits:** A fast exit, such as a full shader bypass, comes first and
  resolves no other dependency. A full bypass is a straight texel passthrough.
  Other bypasses may resolve only the dependencies they need.
- **Separate procedures:** Give clearly different rendering procedures their own
  functions; do not merge them behind flags.
- **Validate on boundaries:** Check and convert values once, where they enter:
  contract reads, texture-fit checks and index calculations. A boundary function
  returns validated values or reports failure; functions that accept them do not
  validate again. Compare `fetch_input_sample` (checks on every call) with
  `get_input_index` and `fetch_input_sample_new` (checked index, trusted fetch).
  A send shader is the boundary for the texture it writes: it validates the
  values, and writes a payload that fails the version check when they are
  invalid. Consumers check size and version only, not the values.
- **Purity:** A pure function's result depends only on its arguments and
  constants. It reads no texture or push constant and writes no global. Anything
  that samples a texture is a procedure or subprocedure.
- **No mutable globals:** Never write a global to hand a value to another
  function; pass it as an argument. If a signature cannot take the value, change
  the signature.
- **Push constants:** Only stage entry points read the push block; pass values on
  as arguments.
- **Diagnostics:** An invalid contract renders the diagnostic colour through the
  `include/diagnostic.inc` helper for the stage's output signal; samples outside
  the stored data render zero. A full bypass shows neither. Alpha is metadata
  (sync level or make-up gain): a diagnostic keeps the value the normal output
  would carry, unless the failed stage is the one that produces it.
- **Placement:** Use send shaders for shared precomputations or values
  dependent on other send textures; use vertex stages for computations needing
  neither texture reads nor per-fragment data; use fragment stages for
  raster-dependent work. Avoid repeated computation across stages.
- Prefer ordinary functions and structured control flow over macro-driven
  implementations. Keep stage entry points in `.slang` files, reusable code in
  `.inc` files, and dependencies explicitly included.

## Shader invariants

- Document globally scoped declarations and preserve the established signal
  representations, pipeline domains, and timing conventions.
- Use the timing/profile contract API and send textures for shared timing and
  raster data. Do not derive timing from `OriginalFPS` or frame-delta uniforms.
  The one exception is the Arcade General send, `send-arcade-timing.slang`, which derives its
  timing from `OriginalFPS` by design (doc/JAMMA_TIMING.md).
- Preserve the established precision and exact-arithmetic requirements of
  timing code. Read `doc/TIMING_PROFILES_PLAN.md` only when modifying timing/profile
  code.
- Generated includes and filter/timing constants are runtime build outputs
  under `out/shaders/include/`. Source includes with generated declarations are
  IDE prototypes; keep them aligned with their generators and never treat them
  as runtime output.
- Preserve RetroArch Slang compatibility. Select focused validation as described
  in `CONTRIBUTING.md`; use Vulkan on stable and nightly and D3D12 on Windows
  when the change requires those compilation targets.

For filter caps and generation see `doc/filter_taps.md`.
