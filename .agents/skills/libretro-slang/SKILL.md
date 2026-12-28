---
name: libretro-slang
description: Use when authoring, editing, reviewing, or debugging RetroArch .slang shader source and need Libretro Slang frontend semantics or differences and traps compared with ordinary GLSL.
---

# Libretro Slang

Use this skill only for shader-language behavior in RetroArch `.slang` source:
frontend preprocessing, stage splitting, reflection semantics, and other
differences or traps compared with ordinary GLSL. For preset, pipeline,
parameter-set, or PresetGen configuration JSON, use the separate
`presetgen-json` skill.

## Guidance

- Use the official Libretro Slang specification for documented frontend
  behavior. Keep documented behavior distinct from observations of a
  particular RetroArch or librashader implementation.
- Do not infer support from ordinary GLSL, an editor, or a standalone GLSL
  compiler. Do not invent directives or host semantics; identify uncertainty
  and validate against the target frontend.
- A standalone GLSL compile does not validate RetroArch's Slang preprocessing,
  reflection, or preset wiring. After changing Slang source or semantics,
  compile an affected preset with the RetroArch harness. Use
  `doc/RETROARCH_COMPILATION_TESTING.md` for setup and command details; a dry
  run or a passing compile alone does not prove correct rendering.

## References

- `references/preprocessing.md` — Slang preprocessing and stage-splitting
  differences from ordinary GLSL.
- `references/interfaces.md` — reflection, special resource names, history,
  and parameter semantics.
