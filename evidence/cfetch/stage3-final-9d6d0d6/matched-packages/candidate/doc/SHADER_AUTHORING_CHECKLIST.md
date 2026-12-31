# Shader Authoring Checklist

Use this checklist for both human edits and Copilot-generated edits.

## Source and licensing
- [ ] Include the full GPLv3 copyright and license boilerplate in substantial source files; an SPDX identifier alone is not a substitute.
- [ ] Keep includes near the top of the file, before its own declarations.
- [ ] Keep parameter-only includes under `menus/parameters/` when they provide menu metadata, even if the shader does not directly reference their parameters.

## Include and macro dependencies
- [ ] Explicitly `#include` an include file's dependencies outside its include guard and all preprocessor conditional blocks.
- [ ] Pass shader state to shared procedures explicitly; procedures may compose included helpers.
- [ ] Place variant macros before the includes that consume them and preserve helper dependency order.
- [ ] Strict lint does not infer include dependencies or reorder headers; include and macro ordering requires a manual review.

## Shared APIs and numerical data
- [ ] Use generated filter-tap caps and coefficient arrays from `include/filter-taps.inc` and the relevant filter-design helpers for runtime tap counts; do not hardcode filter tap counts or loop limits.
- [ ] Update the generator and IDE prototype together when their API changes.
- [ ] Use fixed standard luma weights from `include/color.inc` rather than hardcoding them; define any additional standard there.
- [ ] Give independent noise and dither effects distinct stream salts; coordinate offsets alone reuse another pixel's random values.
- [ ] Use one salt for neighboring samples of a spatially filtered field. Hashes are deterministic pseudorandom values, not guarantees of independence or collision-free values.

## Documentation
- [ ] Keep documentation accurate to the implementation; avoid boilerplate for trivial conversions and self-explanatory functions.

## Validation commands
- [ ] Run `python scripts/lint_shaders.py` for shader formatting and enforceable structure checks.
- [ ] Run `python scripts/lint_shaders.py --strict-structure` for header, stage-flow, universal-declaration, include, and push/UBO checks.
- [ ] Run focused tests for changed behavior; use the build gate when the change requires build validation.
- [ ] See [CONTRIBUTING.md](../CONTRIBUTING.md) for the complete validation matrix.
