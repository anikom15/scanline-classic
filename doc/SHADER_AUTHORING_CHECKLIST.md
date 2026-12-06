# Shader Authoring Checklist

Use this checklist for both human edits and Copilot-generated edits.

## Scope and file type
- [ ] `.slang` files are full shaders and must define exactly one vertex stage and one fragment stage.
- [ ] Keep `#version 450` as the first line of full shader files.
- [ ] Include the full GPLv3 copyright and license boilerplate in substantial source files; an SPDX identifier alone is not a substitute.
- [ ] `.inc` files are include-only and must not declare shader stages or `main` functions. Each shader owns its stages and entry points.
- [ ] Keep includes near the top of the file, before its own declarations.
- [ ] Explicitly `#include` an include file's dependencies outside its include guard and all other preprocessor conditional blocks. Pass shader state to shared procedures explicitly; procedures may compose included helpers.
- [ ] Keep parameter-only includes under `menus/parameters/` when they provide menu metadata, even if the shader does not directly reference their parameters.
- [ ] Load global options before `OPTION_*` checks, including checks in nested includes.
- [ ] Place variant macros before the includes that consume them and preserve helper dependency order. Strict lint does not infer these dependencies or reorder headers.
- [ ] Use generated filter-tap caps and coefficient arrays from `include/filter-taps.inc` and the relevant filter-design helpers for runtime tap counts; do not hardcode filter tap counts or loop limits. Update the generator and IDE prototype together when their API changes.
- [ ] Use fixed standard luma weights from `include/color.inc` rather than hardcoding them; define any additional standard there.

## Required section flow in `.slang`
- [ ] Universal declarations appear first.
- [ ] Vertex shader section appears next.
- [ ] Fragment shader section appears last.
- [ ] Exactly one `#pragma stage vertex` exists.
- [ ] Exactly one `#pragma stage fragment` exists.

## Push/UBO ordering and sizing
- [ ] Block order follows: parameter pragmas -> push block definition -> push semantic defines -> UBO definition -> UBO semantic defines.
- [ ] Push block maximum possible size (across conditional compilation paths) is <= 128 bytes.
- [ ] If push block max size is < 128 bytes and UBO has non-`MVP` semantics, move suitable semantics toward push constants to approach 128 bytes.

## Universal declaration placement
- [ ] Universal functions/variables are genuinely shared by both vertex and fragment stages.
- [ ] Declarations used by only one stage are moved into that stage section.
- [ ] If moving a declaration is impractical (for example, large shared helper blocks where a subset is stage-local), add `// lint: allow-stage-local` immediately above the declaration to explicitly allow stage-local placement.
- [ ] Use `// lint: allow-stage-local` sparingly and only for intentional exceptions.

## Formatting and style
- [ ] K&R brace style for control-flow blocks (`if/else/for/while/switch/do`).
- [ ] Document nontrivial script functions and shader helpers with concise docstrings/comments that explain purpose, meaningful parameters, return values, required invariants, and any non-obvious side effects.
- [ ] Keep documentation accurate to the implementation; avoid boilerplate for trivial conversions and self-explanatory functions.
- [ ] No trailing whitespace.
- [ ] No mixed tabs/spaces in the same indentation run.
- [ ] No excessive blank-line runs.
- [ ] File ends with a newline.

## Validation commands
- [ ] Run `python scripts/lint_shaders.py`.
- [ ] For build validation, run `python build.py` (or `python build.py --lint-shaders` when shader lint gating is desired).
