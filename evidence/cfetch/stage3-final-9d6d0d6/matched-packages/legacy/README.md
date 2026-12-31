# Scanline Classic

Copyright (c)  2025-2026  W. M. Martinez.

Copying and distribution of this file, with or without modification,
are permitted in any medium without royalty provided the copyright
notice and this notice are preserved.  This file is offered as-is,
without any warranty.

Full, up-to-date source code is available at
https://github.com/anikom15/scanline-classic

A general-purpose RetroArch Slang shader suite with an emphasis on realism
while maintaining a high degree of flexibility and aesthetic quality.

Version 11.0 beta

## Quick Start

### Users

1. Copy the contents of the latest EXTRAS release or built `out/` directory, including `presets/` and `shaders/`, to your RetroArch Slang shader path (typically `shaders/shaders_slang/bezel/scanline-classic`).
2. In RetroArch, load a preset, then run **Quick Menu > Shaders > Apply Changes**.
3. Recommended RetroArch scaling defaults: **Aspect Ratio = Full**, **Integer Scale = Off**.

### Developers

1. Build presets: `python build.py`
2. Build with shader lint gate: `python build.py --lint-shaders`
3. Build with strict shader-structure gate: `python build.py --lint-shaders --strict-structure`
4. Test compilation in RetroArch: see [RetroArch compilation testing](#retroarch-compilation-testing).

Generated presets are written to `out/presets/` (for example `out/presets/arcade`, `out/presets/consumer`, and `out/presets/professional`).
The build generates the split timing modules under `out/shaders/include/`:
selection, raster, properties, fast/general presentation, sample, storage,
carrier, and field-rate. It also generates `filter-taps.inc`, `rf-taps.inc`,
and `rf-cheb-taps.inc`. Shaders include only the timing modules they use.
Matching source includes are IDE-only prototypes, not runtime output; update
their declarations when the generators' interfaces change.
It also reports the reference-domain tap caps used by the packaged filters;
see `doc/filter_taps.md` for details. Run shaders from the built output rather
than directly from the source tree.

Retired preset data and shaders are kept in `presetdata_legacy/` and
`shaders_legacy/`. They are not built or packaged and may require migration
before use; `3do-interpolation.slang` remains in the active shader set.

### Global Options

Scanline Classic ships with a global options skeleton at `config/options.skel.cfg`.
To use it, copy it to `config/options.cfg` in your Scanline Classic install, then uncomment the `#define` lines you want to enable.
This lets you turn on global compile-time options such as disabling bezel rendering and forcing flat geometry.

## Prerequisites

- RetroArch with Slang shader support.
- Python 3 for local builds (`python build.py`).

## Performance Guidance (Estimated)

| Guidance Tier | GPU Target | Target Resolution |
| --- | --- | --- |
| Minimum | NVIDIA GeForce GTX 1050 (or equivalent) | 1280x800 |
| Recommended | NVIDIA GeForce RTX 3060 | 3840x2160 (4K) |

These are rough targets, not minimum compatibility guarantees or results from a
standardized benchmark. Performance varies with the preset, output resolution,
driver, RetroArch settings, and emulator/core load. RF and multi-stage analog
pipelines, glow, and bezel effects generally cost more than lighter pipelines.
4K renders about **8.1x** as many pixels as 1280x800; test the presets and effects
you plan to use on your own hardware.

## Preset Overview

Scanline Classic's build inputs currently cover arcade, computer, consumer,
HDTV, and professional systems. The build writes presets to
`out/presets/<type>/<filename>.slangp`; `<type>` and `<filename>` come from each
input definition in `presetdata/input/`. Examples include
`consumer/aaa-generic-composite.slangp`, `consumer/md-rgb.slangp`,
`consumer/sfc_snes.slangp`, `professional/aaa-generic-composite.slangp`,
`professional/aaa-generic-rf.slangp`, `professional/famicom-c1.slangp`,
`professional/sfc_snes-composite.slangp`, and `hdtv/psx-rgb.slangp`.
Generic system sets use the canonical 525/60 and 625/50 timing profile with
lower-noise parameter defaults; the consumer generic set is composite-only.
The input directory is
the authoritative inventory of current presets.

Region selection replaces region-only display variants: the same system and signal-path preset adapts its display and RF behavior to the selected region. Separate presets remain for systems and signal paths with genuinely different hardware behavior.

Each preset is designed to closely match the characteristics of the original hardware and signal path, including colorimetry, geometry, and signal artifacts. Use these as starting points for your own customizations or as reference-quality emulation targets.

For each preset's intended use, see its corresponding JSON definition under
`presetdata/input/` in the source distribution.

## RetroArch Usage Guidance

For best results with Scanline Classic presets in RetroArch:

- Set **Aspect Ratio** to **Full** in Video > Scaling so the shader pipeline can control the final presentation geometry.
- Set **Integer Scale** to **Off**. This allows the shader's geometry and curvature controls to work as intended and avoids unwanted cropping or pillarboxing.
- After loading a preset, go to **Quick Menu > Shaders > Apply Changes** to activate it.
- To save your configuration for future sessions, use **Quick Menu > Shaders > Save > Save Game Preset** (for per-game) or **Save Core Preset** (for all games on the current core).

These settings help ensure the presets display as designed and make it easy to recall your preferred look.

The VGA output sample-rate control ranges from 0 to 250 MHz in 0.1 MHz
steps; 0 selects the pixel clock. The shipped VGA presets' intermediate
texture dimensions limit the usable rate well below 250 MHz.

D3D12 compatibility has not been verified for all presets. Its HLSL compiler
can narrow double-precision rounding operations to float, so successful
compilation does not guarantee accurate timing. Use Vulkan when timing
accuracy is required.

## Global configuration options

The distribution includes `config/options.skel.cfg` as a template for optional global shader defines.
To use global options:

1. Copy `config/options.skel.cfg` to `config/options.cfg`.
2. Uncomment the `#define` lines you want to enable.
3. Keep `options.skel.cfg` unchanged; keep your customizations in `options.cfg`.

Global options are compile-time toggles, so they affect shader behavior globally rather than per-preset.

`REGION_SELECT_525` and `REGION_SELECT_625` select the region for each line
standard; their defaults can be set with `OPTION_DEFAULT_REGION_525` and
`OPTION_DEFAULT_REGION_625` in `config/options.cfg`.

Mipmapping compatibility is enabled by default: leave `ENABLE_MIPMAPPING`
undefined to disable beam bloom and bezel glow and to sample the mipmapped beam
source, bezel source, and border artwork at level zero. Uncomment
`#define ENABLE_MIPMAPPING` in `config/options.cfg` to restore mipmapped bloom,
glow, and implicit sampling. Enable it for Vulkan or RetroArch versions greater
than 1.22.2. Level-zero compatibility sampling can reduce minification quality.
The associated bloom and glow parameters have no visible effect in compatibility
mode. This option is independent of debug options and is not a recommendation
to change preset mipmap settings.

For RetroArch versions without the `EnableHDR` shader uniform, leave
`ENABLEHDR_PRESENT` undefined, uncomment `OPTION_STABLE_HDR`, and set it to
`0` for SDR or `1` for HDR. Keep it consistent with RetroArch's HDR setting and
reload the preset after changing it. For RetroArch versions newer than 1.22.2,
define `ENABLEHDR_PRESENT`; the runtime uniform is then used and
`OPTION_STABLE_HDR` is ignored. With no config defines, the shader defaults to
HDR disabled compatibility mode.

Users of wide gamut color displays and HDR displays should review the config file
and configure options appropriate for their viewing environments.

## Installing additional presets

Download the latest EXTRAS release from GitHub and copy the files to your installation folder. For RetroArch, this is typically `shaders/shaders_slang/bezel/scanline-classic`.

## Building the Shader Presets

The presets are built dynamically from a Python script, `build.py`. The
`presetdata/presetgen.json` configuration sets up PresetGen's stock `Menu` pass,
including its format and debug header. See `external/presetgen` for dependency
information.
After building, the shaders can be found in the `out` directory.

## Running Tests

From the repository root, run Python `unittest` discovery with:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

Install the test dependencies listed in [CONTRIBUTING.md](CONTRIBUTING.md#2-local-environment)
before running the suite. These unit tests do not validate shaders on a GPU.

### RetroArch compilation testing

The compilation tester runs built presets in stable and nightly RetroArch with
Vulkan and, on Windows, D3D12. It is a separate, local test; the Python unit
suite does not launch RetroArch. From a source checkout:

1. Install the build dependencies in [CONTRIBUTING.md](CONTRIBUTING.md#2-local-environment)
   and run `python build.py`.
2. Copy [`.vscode/retroarch.example.json`](.vscode/retroarch.example.json) to
   `.vscode/retroarch.local.json`. Replace the example paths with the stable and
   nightly RetroArch executables, a Vulkan cfg, and on Windows a D3D12 cfg.
   Provide a compatible core and content file for each system; both RetroArch
   versions use the same core and content paths.
3. The shared [`.vscode/retroarch.json`](.vscode/retroarch.json) contains the
   portable preset directory, timeout, and system-specific `presets` patterns.
   Patterns are case-sensitive and match paths relative to `preset_dir`; `*`
   also matches directory separators. An unmapped preset produces a warning
   and is skipped. A preset mapped to a system without a local core and content
   also warns and is skipped. Generic presets named `aaa-generic-*.slangp`
   automatically run on every locally configured system, including systems
   without portable mappings. Relative paths in each JSON file are resolved
   from that file's directory.
   If upgrading an existing local configuration, move its `preset_dir`,
   `timeout_seconds`, and system `presets` patterns into the shared file;
   the local file should contain only executable, cfg, core, and content paths.
4. For rapid development, run a focused test from the repository root:

   ```bash
   python tests/harness/compile-retroarch.py --system sfc --release stable --driver vulkan
   ```

   To test one preset, select it by its exact path relative to `preset_dir`:

   ```bash
   python tests/harness/compile-retroarch.py --release stable --driver vulkan --system sfc --preset consumer/sfc_snes.slangp
   ```

   An unmapped preset can also be tested by specifying both `--preset` and
   `--system`. Selectors can be repeated. Both releases, the platform's
   required cfg files, and every configured system are validated even for a
   subset. Use `--config PATH` to select a different local JSON file or
   `--portable-config PATH` for a different portable JSON file. Set
   `timeout_seconds` in the portable file to change the per-case timeout.

   Add `--dry-run` to preview the selected cases without launching RetroArch or
   creating logs. For example:

   ```bash
   python tests/harness/compile-retroarch.py --system sfc --release stable --driver vulkan --dry-run
   ```

   The dry run still validates the configuration and reports mapping warnings;
   it does not compile shaders. A successful dry run exits with code 0.

Before committing, consider running the full matrix with
`python tests/harness/compile-retroarch.py` or the **Compile Scanline Classic
presets** VS Code task. Resolve mapping warnings first for complete preset
coverage. A system-specific preset matching multiple systems is an error.

Each case uses a separate RetroArch process and an empty temporary shader
cache. Use dedicated test cfg files and content: although configuration saves
are disabled, RetroArch and cores may still write saves or other data. The log
checks require English RetroArch messages and an enabled audio driver that
emits the debug startup marker. The tester stops at that marker and checks for
Slang, Vulkan, D3DCompile, and GLCore error markers; it does not positively
confirm that the requested shader or driver loaded. Errors outside those
patterns and errors occurring after the process is stopped are not detected.

Results and per-case log paths are printed to the console; logs are stored in
`var/retroarch-test-logs/` and are preserved across builds. The `var/` directory
is for internal development output and is not included in user-facing builds.
Exit codes are 0 when all cases reach audio startup without a matching failure,
1 for matching video errors, 2 for timeouts, and 3 for configuration or process
errors. This is a compilation smoke test, not proof that the requested preset
loaded or that rendering is visually correct.
See [CONTRIBUTING.md](CONTRIBUTING.md#retroarch-preset-compilation) for details.

### Single-shader compilation

For development, generate just the shader under investigation and select its
test preset:

```bash
python tests/harness/build-shader-presets.py --shader display-ybr-filter.slang
python tests/harness/compile-retroarch.py --portable-config .vscode/retroarch.shaders-stable-vulkan.json --system sfc --release stable --driver vulkan --preset shaders/aaa-generic-display-ybr-filter.slangp --dry-run
python tests/harness/compile-retroarch.py --portable-config .vscode/retroarch.shaders-nightly-vulkan.json --system sfc --release nightly --driver vulkan --preset shaders/aaa-generic-display-ybr-filter.slangp --dry-run
```

Remove `--dry-run` to compile. On Windows, repeat for D3D12 using the matching
release-and-driver portable configurations.
These harnesses use structural stubs, not real signal chains, and are not
rendering tests. Preset compilation remains the integration test. See
[CONTRIBUTING.md](CONTRIBUTING.md#single-shader-compilation) for details.

## Linting shader formatting

To keep `.slang` and `.inc` formatting consistent in `shaders/`, run:

- `python scripts/lint_shaders.py`

For stricter structural checks (stage flow, universal declaration placement, and push/UBO structure checks), run:

- `python scripts/lint_shaders.py --strict-structure`

For safe automatic cleanup (trailing whitespace, excessive blank lines, EOF newline):

- `python scripts/lint_shaders.py --fix`

To gate builds on shader lint, run:

- `python build.py --lint-shaders`

To gate builds on strict structural shader lint, run:

- `python build.py --lint-shaders --strict-structure`

To enable local pre-commit shader lint in this repo, run once:

- `git config core.hooksPath .githooks`

For day-to-day authoring guidance, see `doc/SHADER_AUTHORING_CHECKLIST.md`.

Continuous integration runs build-path lint gating via `.github/workflows/shader-lint.yml`.
CI executes `python build.py --lint-shaders --jobs 1` by default, and uses `python build.py --lint-shaders --strict-structure --jobs 1` for `master` pushes and pull requests targeting `master`.

## Linting Python sources

To enforce module, class, and function docstrings plus Python syntax:

- `python scripts/lint_py.py`

The linter includes tests and repository scripts while excluding virtual
environments, generated output, and the `external/` submodule tree.

To gate a build on both shader and Python lint:

- `python build.py --lint-shaders --lint-python`

## Usage

### Shaders

The shader pipeline is modular and grouped by function (system signal path, encoding/decoding, CRT simulation, output transform, and bezel/glow composition).
See the `shaders/` directory for the complete and current pass set.

### Parameters

For a quick reference to common preset and shader parameters, see
[doc/PARAMETERS.md](doc/PARAMETERS.md).

## Bugs

Report bugs to [anikom15](mailto:anikom15@outlook.com).

## Credits

Design and Programming
* W. M. Martinez

Original Mitchell-Netravali Shader Authors
* [Team XBMC](http://www.xbmc.org)
* [Stefanos A.](http://www.opentk.com)

## License

Unless a file states otherwise, Scanline Classic source code is licensed under
the GNU General Public License, version 3 or (at your option) any later
version. See [COPYING](COPYING) for the full license text. The
[HDR test shader](./shaders/tools/hdr-test.slang) and vendored
[PresetGen](./external/presetgen/README.md) retain their separate Apache 2.0
notices.
