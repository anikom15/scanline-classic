# Generated Preset Sampler-Binding Test

This implements the single source graph check required by the
[migration plan](CONTRACT_FETCH_MIGRATION_PLAN.md). It checks symbol
resolution only; it does not add allocation, rendering, visual, or
temporal-behavior gates.

1. Add a unittest-discoverable test, for example
   `tests/test_generated_preset_sampler_bindings.py`. Generate a fresh
   production package once per test class in a `TemporaryDirectory`, not in
   the shared `out/` directory. Reuse the production steps in `build.py`:
   temporarily redirect both `OUT` and `PRESETS_OUT` to that directory, stage
   the shader tree, generate filter and timing includes, run PresetGen for
   all `presetdata/input` JSON files, and normalize the generated presets.
   Restore the build globals afterward. Ensure the redirected output is inside
   the temporary directory before calling `prepare_out_folder`, which deletes
   its output directory. Fail if generation fails or produces no presets.
   This also lets unittest discovery run before the normal build, as in CI.
2. Discover every generated `.slangp` recursively, without filtering by
   family or backend. Read each flat preset's `shaders` count, `shaderN`
   paths, optional `aliasN` values and semicolon-separated `textures` list
   with their corresponding texture entries. Resolve shader paths relative
   to the preset, accepting quoted and unquoted values and either path
   separator. Reject malformed or missing required entries and unreadable
   shader files; explicitly fail on `#reference` rather than silently
   skipping a referenced graph. The flat-preset parsing in
   `tests/harness/compile-retroarch.py` is prior art, but its stage-name
   helper discards paths needed here.
3. For each pass, collect its preset alias and shader `#pragma name`, when
   present, as distinct case-sensitive names for that pass. Collect declared
   preset texture names such as `BORDER` separately. Scan the referenced
   shader and its included sources for actual `uniform sampler2D`
   declarations in both shader stages, not function parameters or comments;
   allow declaration formatting and layout qualifiers used by the shaders.
   Resolve includes against the staged package, including generated includes,
   and report missing required includes. Follow optional-include behavior for
   optional includes. A source scan may conservatively inspect declarations
   across conditional branches; do not silently omit a branch or an included
   declaration. If conditional declarations make that check ambiguous, use
   the applicable shader preprocessing semantics rather than suppressing
   unresolved symbols.
4. Resolve each sampler against the preset's actual graph. `Source` and
   `Original` are built-ins; recognize the indexed built-ins
   `OriginalHistoryN`, `PassOutputN` and `PassFeedbackN` as such, with
   decimal indices. An ordinary named pass output, including `PassOutputN`,
   must refer to an earlier pass. A named `NameFeedback` or `PassFeedbackN`
   refers to a previous-frame pass output and may refer to the current or a
   later pass, but its target must exist in the preset. Both a pass alias and
   its pragma name provide their corresponding output and feedback names.
   Preset texture names resolve independently of pass order. Check exact
   declared names before interpreting a `Feedback` suffix; do not accept an
   arbitrary suffix as a built-in. If names collide, follow runtime semantic
   lookup and overwrite order rather than assuming any matching pass wins.
   The pinned librashader's
   `librashader-reflect/src/reflect/presets.rs` and `cross/mod.rs` document
   these pass-name and causality semantics.
5. Report every unresolved sampler with the preset path, pass index, shader
   path and sampler name. Fail on malformed or unsupported input rather than
   accepting an incomplete graph. Add focused fixtures for alias and pragma
   names, a preset texture, built-ins and feedback (including self-feedback),
   and failures for a missing name and a forward current-frame reference.
   Cover comment/function-parameter handling, includes and quoted paths where
   needed to exercise the parser. The existing standalone sampler catalog
   test is useful prior art, but its stub presets do not test production
   graphs and do not replace this check.

Run the new test, then include it in the established unittest discovery run:

```powershell
python -m unittest discover -s tests -p "test_generated_preset_sampler_bindings.py" -v
```
