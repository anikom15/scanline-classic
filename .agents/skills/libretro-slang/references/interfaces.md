# Slang reflection and interface semantics

These host contracts are attached to otherwise GLSL-like declarations. Do not
assume ordinary GLSL compilation supplies the same resources or meaning.

Source: [Libretro Slang specification](https://docs.libretro.com/development/shader/slang-shaders/#deduce-shader-inputs-by-reflection).

## Combined stages are frontend syntax

- Every `.slang` file needs vertex and fragment stages, delimited by
  `#pragma stage vertex` and `#pragma stage fragment`. This is not GLSL syntax
  for separating shader stages; it is RetroArch's single-file stage mechanism.
- Vertex inputs use location `0` for position and `1` for texture coordinates.
  The fragment output is a single location-`0` value.
- The position input is not guaranteed to be clip-space. The frontend expects
  the `MVP` semantic to transform the location-`0` position:
  `gl_Position = MVP * Position`.

## Names are reflection semantics

- A sampler named `Source` reads the prior pass output, or the original input
  in the first pass. `Original` reads the filter chain's original input.
- `OriginalHistoryN` reads the original input from `N` frames ago:
  `OriginalHistory0` aliases `Original`, and `OriginalHistory1` is the prior
  frame. `PassFeedbackN` reads pass `N`'s output from the prior frame;
  `PassOutputN` reads its current-frame output and must refer to an earlier
  pass. These names are frontend semantics, not ordinary sampler names.
- A member named `<TextureName>Size` is a `vec4` carrying texture width,
  height, reciprocal width, and reciprocal height. Built-in uniforms such as
  `MVP`, `OutputSize`, `FrameCount`, and `OriginalAspect` are also identified
  by their names and documented types.
- `#pragma name NAME` gives a pass an alias. The frontend derives sampler and
  size aliases from it, including `NAME`, `NAMESize`, `NAMEFeedback`, and
  `NAMEFeedbackSize`.
- `#pragma parameter ID "Description" INITIAL MINIMUM MAXIMUM [STEP]` exposes a
  user parameter. `ID` must match a member in the UBO or push-constant block.
  Duplicate declarations of one parameter must match exactly.

## Resource restrictions are part of the contract

- UBOs and samplers require explicit `binding` values and must use descriptor
  set `0` or omit the set. A shader may declare at most one UBO and one
  push-constant block; `sampler2D` is fragment-stage only.
- The frontend reflects SPIR-V to connect resource names and layouts to the
  filter chain. A GLSL-valid declaration can still be unusable if it violates
  these Slang resource rules or lacks a recognized semantic.
- Checked-in examples declare `Source` at binding `1` in
  `shaders/display-input-rgb.slang` and binding `2` in
  `shaders/crt-linear.slang`. `Source` supplies its texture meaning; its
  descriptor binding is separately declared and is not implied by that name.

Use the linked specification for the complete, versioned contract. Do not
generalize implementation-specific behavior to all GLSL compilers or
frontends.
