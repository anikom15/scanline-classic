# Mipmapping Compatibility Handoff

**Completed; this handoff is closed**

## Goal and scope

Work around the verified RetroArch stable D3D mipmapping artifact by default.
Bypass shader operations that require mipmaps, but leave the existing preset
mipmap options unchanged. Users can opt back into the existing behavior with
the global `ENABLE_MIPMAPPING` configuration define.

Recommend enabling the define when using Vulkan or a RetroArch version greater
than 1.22.2. Do not attempt automatic driver or version detection. This work
does not address the separate `EnableHDR` compatibility task.

## Required behavior

| Configuration | Behavior |
| --- | --- |
| `ENABLE_MIPMAPPING` absent | Default compatibility mode: no beam bloom or bezel glow; reads of the mipmapped beam source, bezel source, and bezel artwork use level zero. |
| `#define ENABLE_MIPMAPPING` | Restore current mipmapped bloom, glow, and implicit sampling behavior. |

Keep the option independent of `OPTION_DEBUG`; it applies to every preset and
all three beam variants. Existing `OPTION_NOBEZEL` and `OPTION_NOGLOW` options
still take precedence. Do not remove parameters, change preset defaults, or
turn off mipmap generation in pipeline JSON. In compatibility mode, the
associated bloom and glow parameters have no visible effect. Level-zero
sampling can also reduce minification quality.

## Implementation

1. In [`beam-render.inc`](../shaders/include/beam-render.inc), conditionally
   exclude the entire mip-chain bloom calculation when the define is absent.
   Keep the rest of the coordinate mapping, geometry, focus filtering, and
   alpha behavior. Do not merely multiply bloom by zero: that leaves the
   mip-level reads in the path. Preserve the existing calculation unchanged
   when enabled.
2. The beam input still has mipmaps enabled by the preset. In compatibility
   mode, use explicit level-zero sampling for the alpha read, the normal fast
   bicubic filter, and both debug filter paths. The bicubic helpers in
   [`texture.inc`](../shaders/include/texture.inc) use implicit `texture`
   sampling and are shared with `crt-curve.slang`; add a targeted way to select
   level zero without changing the existing behavior of other callers or the
   mipmapping-enabled beam. Retain the sampler's linear filtering and address
   behavior.
3. In [`bezel.slang`](../shaders/bezel.slang), route compatibility mode through
   the existing no-glow behavior, including skipping glow sampling and color
   processing. Keep bezel compositing and output conversion. Explicitly sample
   level zero for both `Source` and `BORDER` in compatibility mode: both are
   mipmapped in [`post.json`](../presetdata/pipelines/misc/post.json), and
   implicit `texture` sampling can select lower-resolution levels even when
   glow is bypassed. Preserve the current sampling and glow path when enabled.
4. Add a commented `#define ENABLE_MIPMAPPING` entry to
   [`options.skel.cfg`](../config/options.skel.cfg), explaining the default,
   how to opt in, and the recommended Vulkan or RetroArch > 1.22.2 use.
   Update the global-options section of [`README.md`](../README.md) with the
   same instructions and effects. Users edit their installed
   `config/options.cfg`, not the skeleton.

The three beam entry points already include the optional global config before
the shared renderer: [`beam.slang`](../shaders/beam.slang),
[`legacy-beam.slang`](../shaders/legacy-beam.slang), and
[`beam-vga.slang`](../shaders/beam-vga.slang). Verify this remains true.
Keep the existing beam mip-chain helper and its
[`test_build.py`](../tests/test_build.py) invariant: the opt-in path still
requires the complete mip chains specified by the pipelines.

## Validation and handoff

Use only per-shader compilation tests, not full preset compilation suites.
Run the normal strict shader lint:

```powershell
python scripts\lint_shaders.py --strict-structure
```

Generate isolated harnesses and compile **each** of `beam`, `legacy-beam`,
`beam-vga`, and `bezel`, with the define absent and present, on stable and
nightly Vulkan and Windows D3D12. If the shared bicubic helpers change, also
compile `crt-curve` in both configurations to cover its unchanged caller.
Exercise the `OPTION_DEBUG` beam filter branches in a further per-shader
compile with that option defined.

Use the local RetroArch setup described in
[`CONTRIBUTING.md`](../CONTRIBUTING.md#single-shader-compilation); replace
`sfc` with a configured local system as needed. For example, generate the
affected harnesses with:

```powershell
python tests\harness\build-shader-presets.py --shader beam.slang --shader legacy-beam.slang --shader beam-vga.slang --shader bezel.slang --shader crt-curve.slang
```

The generator copies four explicit configurations from
[`shader-config`](../tests/presetdata/shader-config) into separate trees under
`var\shader-compilation\<release>-<driver>`. Stable D3D12 leaves
`ENABLE_MIPMAPPING` undefined; stable Vulkan and both nightly targets define
it. Both stable targets also define `OPTION_STABLE_HDR 0`.

Compile those four configurations first. To cover both mipmapping modes on
each target, change `ENABLE_MIPMAPPING` in that **generated tree's**
`config\options.cfg` and repeat, preserving the stable HDR definition. For
debug coverage, also define `OPTION_DEBUG` in the generated configurations and
compile the beam variants. Do not change the user's installed or source
`config\options.cfg` to switch test configurations. Regeneration resets the
generated files from the four explicit configurations.

For each tree, driver, and named shader, run the matching portable config,
for example:

```powershell
$preset = "shaders{0}aaa-generic-beam.slangp" -f [char]47
python tests\harness\compile-retroarch.py --portable-config .vscode\retroarch.shaders-stable-d3d12.json --system sfc --release stable --driver d3d12 --preset $preset
```

Change the shader selector and use the matching release-and-driver portable
config, release, and `vulkan` or `d3d12` driver for the remaining cases. The selector
uses a forward slash even on Windows; it is a preset identifier, not a local
filesystem path. Do not use `--dry-run` for the actual compile. Report each
outcome, including missing prerequisites, failures, or expected failures.
These isolated harnesses validate compilation only: they do not prove the
visual workaround, mip generation, functional pipeline behavior, or D3D
numerical correctness. In particular, level-zero reads avoid depending on
lower mip levels but do not prove that the stable bug cannot affect base
level data or mip generation itself.
