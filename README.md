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

Generated presets are written to `out/presets/` (for example `out/presets/arcade`, `out/presets/consumer`, and `out/presets/professional`).
The build generates `out/shaders/include/timing-profiles.inc`,
`out/shaders/include/filter-taps.inc`, `out/shaders/include/rf-taps.inc`, and
`out/shaders/include/rf-cheb-taps.inc`.
The generated timing API is split across `timing-profiles.inc`,
`timing-raster-position.inc`, and `timing-presentation.inc`; shaders include
only the parts they use.
The matching source includes are IDE-only
prototypes, not runtime output; update their declarations when the generators'
interfaces change.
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

From the repository root, run all tests with:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

Tests are organized into `tests/timing`, `tests/unit`, and `tests/integration`.
Timing tests use the timing profile JSON as the source of truth; unit tests are
named for their source file and function, while integration tests cover
relationships between functions.

To run each suite separately in PowerShell:

```powershell
python -m unittest discover -s tests\timing -t tests -v
python -m unittest discover -s tests\unit -t tests -v
python -m unittest discover -s tests\integration -t tests -v
```

Use the platform's path separator in other shells. Shader-derived tests use
`g++` and a C++17 compatibility harness, not a GPU. The timing suite fails
when `g++` is unavailable; other shader-derived tests are skipped. Harnesses
compile without optimizations because they verify behavior, not performance.
See [the testing plan](doc/TESTING_PLAN.md) for remaining coverage priorities.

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