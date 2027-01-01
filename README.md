# Scanline Classic

Copyright (c) 2025-2026 W. M. Martinez.

Copying and distribution of this file, with or without modification,
are permitted in any medium without royalty provided the copyright
notice and this notice are preserved. This file is offered as-is,
without any warranty.

Full, up-to-date source code is available at
https://github.com/anikom15/scanline-classic

A general-purpose RetroArch Slang shader suite emphasizing realism,
flexibility, and aesthetic quality. Version 11.0 beta.

## Installation and use

1. Copy the contents of the latest EXTRAS release or built `out/` directory,
   including `presets/` and `shaders/`, to your RetroArch Slang shader path,
   typically `shaders/shaders_slang/bezel/scanline-classic`.
2. Set **Aspect Ratio = Full** and **Integer Scale = Off** in Video > Scaling.
3. Load a preset and select **Quick Menu > Shaders > Apply Changes**.
4. To retain your settings, use **Quick Menu > Shaders > Save > Save Game
   Preset** or **Save Core Preset**.

RetroArch with Slang shader support is required. Presets cover arcade,
computer, consumer, HDTV, and professional systems. The definitions under
[`presetdata/input/`](presetdata/input/) are the current inventory. Region
selection adapts display and RF behavior; separate presets remain for distinct
systems and signal paths. See [parameters](doc/PARAMETERS.md) for common
controls.

### Arcade General (JAMMA) presets

The `arcade/jamma-*` presets derive their timing from the source size, the
rotated aspect and the frame rate, with no board profile. Choose the preset by
the monitor you want to emulate; the content's class is detected:

| Preset | Monitor | Classes shown | Interlacing |
| --- | --- | --- | --- |
| `jamma-sd` | 15 kHz SD | low | always, by source height |
| `jamma-med` | medium | low, medium | progressive only |
| `jamma-med-interlace` | medium | low, medium | by source height |
| `jamma-hi` | high | low, medium, high | progressive only |
| `jamma-hi-interlace` | high | low, medium, high | by source height |

Content above the monitor's class shows the diagnostic color. Known limits:

- Progressive sources above about 40 kHz line rate (for example 1024x768 at 60 Hz)
  show the diagnostic, because the clamp has no room for the blanking.
- Progressive sources above 600 lines draw without scanline gaps on the high preset.
- Very tall progressive sources, such as 1280x1024, have fewer working samples per line
  than pixels, so they are accepted but blurred.
- Timing is estimated: the board's dot clock is not known, and its sync and blanking
  are estimates. A board that needs exact timing needs a catalog profile.

The VGA output sample-rate control ranges from 0 to 250 MHz in 0.1 MHz steps;
0 selects the pixel clock. Shipped presets' intermediate texture dimensions
limit the usable rate well below 250 MHz.

D3D12 compatibility is not verified for all presets. Its HLSL compiler can
narrow double-precision rounding to float, so compilation does not guarantee
accurate timing. Use Vulkan when timing accuracy is required.

## Global configuration

Copy `config/options.skel.cfg` to `config/options.cfg` in the installation and
uncomment the desired defines. Keep the skeleton unchanged. These options are
compile-time, global settings; review them for wide-gamut and HDR displays.

The deprecated MVP compatibility workaround is enabled by default for RetroArch
stable D3D12. It keeps the vertex transform in a uniform buffer. Define
`OPTION_UBO_NONCOMPATIBLE` to disable it and restore push constants in shaders
that previously used them for MVP. The workaround is planned for removal once
a new RetroArch stable release and the relevant librashader fixes are available.

`REGION_SELECT_525` and `REGION_SELECT_625` select the region for each line
standard; their defaults are `OPTION_DEFAULT_REGION_525` and
`OPTION_DEFAULT_REGION_625`.

By default, `ENABLE_MIPMAPPING` is undefined for compatibility: beam bloom and
bezel glow are disabled and the beam, bezel, and border artwork are sampled at
level zero. This can reduce minification quality; bloom and glow parameters
have no visible effect. Define `ENABLE_MIPMAPPING` for Vulkan or RetroArch
versions newer than 1.22.2 to restore mipmapped effects and implicit sampling
of the bezel and border artwork; the beam image is always sampled at level zero.
This option is independent of debug options and does not change preset mipmap
settings.

For RetroArch without the `EnableHDR` shader uniform, leave
`ENABLEHDR_PRESENT` undefined and set `OPTION_STABLE_HDR` to `0` for SDR or
`1` for HDR, consistent with RetroArch's HDR setting; reload the preset after
changing it. For versions newer than 1.22.2, define `ENABLEHDR_PRESENT` to use
the runtime uniform instead. Without config defines, HDR defaults to disabled.

## Performance guidance

| Estimated tier | GPU target | Resolution |
| --- | --- | --- |
| Minimum | NVIDIA GeForce GTX 1050 or equivalent | 1280x800 |
| Recommended | NVIDIA GeForce RTX 3060 | 3840x2160 (4K) |

These are rough targets, not compatibility guarantees or standardized
benchmarks. Cost varies with presets, effects, resolution, drivers, RetroArch,
and core load. RF, multi-stage analog pipelines, glow, and bezels cost more
than lighter effects; test your intended configuration.

## Building and contributing

Build from source with `python build.py`; run presets from `out/`, not the
shader source tree. Python 3 and the build dependencies are required. See
[CONTRIBUTING.md](CONTRIBUTING.md) for setup, focused validation, and
contribution guidance.

Retired presets and shaders have been removed from the source tree; recover
them from Git history. They may require migration. `3do-interpolation.slang`
remains active.

## Bugs

Report bugs to [anikom15](mailto:anikom15@outlook.com).

## Credits

Design and programming: W. M. Martinez.

Original Mitchell-Netravali shader authors:
[Team XBMC](http://www.xbmc.org) and [Stefanos A.](http://www.opentk.com).

## License

Unless a file states otherwise, Scanline Classic source code is licensed under
the GNU General Public License, version 3 or (at your option) any later
version. See [COPYING](COPYING). The
[HDR test shader](shaders/tools/hdr-test.slang) and vendored
[PresetGen](external/presetgen/README.md) retain separate Apache 2.0 notices.
