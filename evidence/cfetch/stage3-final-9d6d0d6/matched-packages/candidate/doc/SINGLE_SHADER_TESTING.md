# Single-shader compilation

This optional harness isolates shader compilation with structural stubs, not
functional signal chains or rendering tests. Use ordinary preset compilation
for integration. Configure RetroArch as described in
[RetroArch compilation testing](RETROARCH_COMPILATION_TESTING.md) first.

Generate and select a single shader, for example:

```bash
python tests/harness/build-shader-presets.py --shader display-ybr-filter.slang
python tests/harness/compile-retroarch.py --portable-config .vscode/retroarch.shaders-stable-vulkan.json --system sfc --release stable --driver vulkan --preset shaders/aaa-generic-display-ybr-filter.slangp --dry-run
python tests/harness/compile-retroarch.py --portable-config .vscode/retroarch.shaders-nightly-vulkan.json --system sfc --release nightly --driver vulkan --preset shaders/aaa-generic-display-ybr-filter.slangp --dry-run
```

Remove `--dry-run` to compile. Use a configured local system; select releases
and drivers relevant to the change, including D3D12 on Windows when needed.
Preset selectors use `/` separators even on Windows.

The generator uses four configs in `tests/presetdata/shader-config/`, one per
release and driver. Stable variants define `OPTION_STABLE_HDR 0`; nightly uses
the `EnableHDR` runtime semantic. Stable Vulkan and both nightly variants
define `ENABLE_MIPMAPPING`; stable D3D12 leaves it undefined. Each target has
its own output tree and `retroarch.shaders-<release>-<driver>.json` portable
config. Match that file to both `--release` and `--driver`: the compilation
harness does not check for mismatches.

The shader path is relative to `shaders/` and includes `.slang`. Replace `/`
with `--` in generated preset names for subdirectories, e.g.
`menus/menu-base.slang` becomes `shaders/aaa-generic-menus--menu-base.slangp`.
Repeat `--shader` for selected shaders or omit it to generate all. Repeat
`--release` and `--driver` to select targets; omitting either selects all its
values. Generation writes inputs, includes, shaders, and presets under
`var/shader-compilation/<release>-<driver>/`, not `out/`. It replaces each
target's `config/options.cfg` with the explicit test config; a one-off edit to
the generated config is reset by regeneration.

Maintain one entry per source `.slang` in `tests/presetdata/shaders.json`.
List named samplers as stock placeholder pass aliases, self-feedback samplers
by their full `*Feedback` name, or `BORDER` for the bezel texture. A prior
pass's feedback uses the prior alias, for example `CRTLinear`. PresetGen
prepends its menu pass; the menu-base harness tests that generated pass itself.
Add shaders and their structural dependencies to the catalog as introduced.
