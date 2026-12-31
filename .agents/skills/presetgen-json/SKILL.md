---
name: presetgen-json
description: Use when authoring, editing, reviewing, or validating Scanline Classic preset, pipeline, parameter-set, or PresetGen configuration JSON.
---

# Scanline Classic PresetGen JSON

Use this skill for the JSON input language consumed by the vendored
`external/presetgen` generator. This is not generic JSON editing: consult the
schemas and generator behavior in `references/data-model.md`. For `.slang`
source-language behavior, use the separate `libretro-slang` skill.

## Rules

- Treat `external/presetgen` as the authority for accepted input structures
  and behavior. Keep schema validation separate from generator behavior:
  permissive schemas do not guarantee that a field is consumed.
- Edit source inputs under `presetdata/`, not generated presets or shaders in
  `out/` or `out-trim/`. Preserve the pinned PresetGen dependency; coordinate
  dependency/schema changes with its upstream project.
- Trace the ordered preset inputs through pipeline and parameter-set files.
  Do not infer merge, override, or precedence behavior from JSON key names;
  verify it in the current generator implementation.
- Validate the changed JSON type with PresetGen's validator and run the
  repository build. For changes that alter shader or pass wiring, also compile
  an affected generated preset through RetroArch; see
  `doc/RETROARCH_COMPILATION_TESTING.md`.

## Reference

- `references/data-model.md` — input types, verified generation semantics,
  traps, and validation commands.
