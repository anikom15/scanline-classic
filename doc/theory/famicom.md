# Famicom/NES Video Synthesis Theory

Copyright (c)  2026  W. M. Martinez.

Copying and distribution of this file, with or without modification,
are permitted in any medium without royalty provided the copyright
notice and this notice are preserved.  This file is offered as-is,
without any warranty.

## Overview

This document explains the Famicom-specific shader path in Scanline Classic, primarily implemented by:

- `famicom-special.slang` (waveform-domain composite/RF source synthesis)
- `famicom-rgb.slang` (palette-index-to-RGB path using RP2C03/2C03-era palette data)

The Famicom waveform and RGB shaders operate after `frameh`, in its packed
pixel-clock raster. Older waveform composite/RF pipelines are archived in
`presetdata_legacy/`. The dedicated Famicom timing profile (ID 7) provides
NTSC, PAL-M and PAL timing for the waveform and RGB paths.

Unlike generic RGB pipelines, these shaders model behavior closer to the console’s internal color code generation and analog output characteristics. The intent is to start from encoded palette/state information and reconstruct either:

1. a voltage-like waveform for downstream composite/RF decode stages, or
2. an RGB monitor path for arcade/Sharp-style use cases.

## Historical Background

The Famicom/NES Picture Processing Unit (PPU) does not operate like a modern framebuffer with arbitrary 24-bit RGB. Instead, it outputs color information through phase-related color codes and discrete luminance levels, with additional emphasis bits altering output.

Consumer systems then route this through RF/composite encoding and TV decoding, introducing characteristic artifacts (dot crawl, hue shifts, chroma blur, decoder-dependent color differences). Professional or modified paths (e.g., arcade RP2C03 families, RGB monitor setups, Sharp C1 class workflows) can bypass parts of that chain.

A key design choice in Scanline Classic is to represent these as separate pipelines:

- **Famicom RF/composite path**: synthesize waveform first, then run composite-domain filters and demodulation.
- **Famicom RGB path**: decode palette index directly to RGB while preserving packed emphasis behavior.

## `famicom-special.slang`: Waveform Reconstruction

### Packed Input Interpretation

The shader expects source RGB channels to carry packed logical fields:

- `R`: color code (0–15)
- `G`: luminance level (0–3)
- `B`: emphasis bits (0–7)

This packed representation is unpacked per pixel and transformed into voltage-domain states.

### IRE-Level Tables

The shader contains explicit low/high voltage tables (in IRE units) for each color/level combination, including separate emphasized variants. Values include sync-adjacent and active-image ranges and are normalized for downstream processing.

Conceptually, each pixel emits a two-level waveform, with phase-gated high/low switching:

$$
V(t) \in \{V_{\text{low}}(c,\ell,e),\;V_{\text{high}}(c,\ell,e)\}
$$

where $c$ is color code, $\ell$ is luminance level, and $e$ is emphasis state.

### Sampling and Color Phase

Timing profile 7 runs at twelve times the subcarrier (twice the console's
master clock), so each sample is one 30 degree step of the PPU color generator.
The shader is written for this profile only, and its output has two levels per
pixel, as on the console.

### Simulated Lock

There is no color burst. The generator's phase is fixed to the field clocks, and
lock is simulated on the display side through the decoder's initial phase. The
NTSC modes set `initial_phase_degrees` to 15, which puts color `c` at a U/V angle
of `30c - 60` degrees and so color 8, the console's burst color, at 180. PAL and
PAL-M need no offset and decode color `c` at `30c - 75` degrees.

`PHASE_ZERO` adds to the profile phase to imitate a lock error. On NTSC it
rotates hue. On PAL it turns the two line types in opposite directions, which
delay-line decoding shows mainly as lost saturation.

### Composite Sync

Blanking carries the PPU's composite sync at -37 IRE, following the
[NTSC](https://www.nesdev.org/wiki/NTSC_video) and
[PAL](https://www.nesdev.org/wiki/PAL_video) descriptions. Each line starts
with a 25-dot horizontal sync pulse. During the three vertical sync lines the
pulse lasts 318 dots (320 on PAL) and the rest of the line is a serration at
blanking level. PAL-M uses the NTSC widths. Color burst is intentionally
omitted: it would disrupt the clamp, and there is no real subcarrier lock.

### Emphasis Bit Gating

Emphasis bits are modeled as phase-selective attenuation behavior (except protected colors E/F path), reflecting hardware-era observations that emphasis is not a simple per-channel multiply in composite space.

In practical terms, emphasis modifies waveform level tables before final high/low output selection, which later affects decoded hue and saturation.

### PAL Phase Alternation

PAL and PAL-M reverse the color generator on alternate lines. After the
decoder's V switch those lines sit 30 degrees behind the others, as on the
2C07.

### Differential Gain and Phase

`CV_DIFFERENTIAL_PHASE` and `CV_DIFFERENTIAL_GAIN` are applied while the
waveform is generated, where the luminance of each sample is known. Both give
the value at 100 IRE and scale with the luminance of the color.

The phase term models the output slumping behind large voltage swings. Each
sample is blended with the one before it, which delays the subcarrier by up to
one 30 degree sample; negative values lag and positive values lead. The gain
term scales the swing about the luminance, so it changes saturation without
moving brightness or hue. On PAL the lag turns the two line types in opposite
directions, as with any delay in the signal.

### Bandwidth

`sys-bandlimit-cv` converts the waveform to the working sample rate. Its
`SYS_FILTER_ATTEN` response sets how much subcarrier, and so saturation,
survives.

### Timing Modes

`TIMING_MODE` 4 selects NTSC with rendering disabled, where line 17 keeps its
full length on every frame. It is never selected automatically.

## `famicom-rgb.slang`: Palette Decode Path

`famicom-rgb.slang` is designed for RGB-output scenarios, using an embedded 64-color table (`PALETTE_2C03`) consistent with RP2C03/2C03-family style output.

Pipeline behavior:

1. unpack color/level/emphasis from packed source channels,
2. compute palette index as `level * 16 + color`,
3. fetch RGB triplet from the static table,
4. apply emphasis modifier (`apply_emphasis_max`) and output normalized RGB.

This path bypasses composite synthesis/demod artifacts and is suitable for arcade/monitor interpretations (for example, PlayChoice/Nintendo VS/Sharp RGB-oriented configurations in preset definitions).

## Pipeline Integration in Scanline Classic

### Composite/RF-oriented presets

Consumer and professional Famicom RF and FDS/NES composite presets use
`famicom-special`, followed by composite bandlimiting and, for RF, modulation
and reception. The Titler composite and RF presets use `famicom-rgb` instead,
through the `ftitler-yc` and `ftitler-yc-iq` pipelines.

### RGB-oriented presets

`famicom-rgb` appears in:

- `presetdata/pipelines/sys/famicom-rgb.json`
- `presetdata/pipelines/sys/famicom-rgb-ttl.json`
- `presetdata/pipelines/sys/ftitler-yc.json`
- `presetdata/pipelines/sys/ftitler-yc-iq.json`

These keep palette decoding after `frameh` and pass its blanking through.
The Nintendo VS. System uses the RGB route; the Famicom Titler also provides
S-Video, composite and RF variants with a -3 dB system chroma gain.

## What These Shaders Attempt to Accomplish

1. **Preserve source-domain logic**: start from console-like color code and level semantics instead of assuming pre-decoded linear RGB.
2. **Model output-path differences**: separate waveform/composite behavior from RGB monitor behavior.
3. **Expose meaningful controls**: allow timing, bandwidth, and differential phase distortion tuning in ways that map to known hardware-era phenomena.
4. **Support regional behavior**: include PAL/NTSC phase handling where relevant.

## Limits and Tradeoffs

- The waveform model is intentionally compact and deterministic; it cannot capture every revision-specific analog nuance across all PPU variants.
- The RGB table path represents one hardware-family interpretation (2C03 style), not a universal “true NES palette.”
- Real-world output depends strongly on downstream decoder, display calibration, and cabling path; presets should be tuned as complete chains.

## References

1. NESdev Wiki (hardware behavior and community measurements):
   - https://www.nesdev.org/wiki/PPU_palettes
   - https://www.nesdev.org/wiki/Colour_emphasis
   - https://www.nesdev.org/wiki/NTSC_video
2. FirebrandX NES palette notes and comparisons:
   - http://www.firebrandx.com/nespalette.html
3. Wikipedia, “Nintendo Entertainment System” (regional hardware/video context):
   - https://en.wikipedia.org/wiki/Nintendo_Entertainment_System
4. Scanline Classic source:
   - `shaders/famicom-special.slang`
   - `shaders/famicom-rgb.slang`
   - `shaders/menus/parameters/fbe-sys-encode-noise-cv.inc`
   - `presetdata/pipelines/sys/famicom-cv.json`
   - `presetdata/pipelines/sys/famicom-cv-iq.json`
   - `presetdata/pipelines/sys/famicom-rgb.json`
