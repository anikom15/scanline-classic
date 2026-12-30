# Filter Loop Optimization and Design

Copyright (c)  2025  W. M. Martinez.

Copying and distribution of this file, with or without modification,
are permitted in any medium without royalty provided the copyright
notice and this notice are preserved.  This file is offered as-is,
without any warranty.

## Overview

The scanline-classic shader suite uses optimized filter loops with early-exit logic to balance performance and compile time while meeting strict frequency response constraints. All filters use symmetric tap pairs (left + right per iteration) for bandwidth efficiency.

## Filter Specifications

| Constraint | Requirement |
|-----------|-------------|
| Composite, Luminance, RF-IQ filtering on RGB inputs | 3 MHz minimum, cutoff attenuation 2 dB |
| Chrominance, U/V, Notch filters, bandpass filters | 0.6 MHz minimum with cutoff attenuation 2 dB |

## Loop Caps by Filter Type

The table includes historical composite and RF stages archived under
`shaders_legacy/`; it is not an inventory of the current build.

| Shader | Loop Cap | Taps/Iteration | Effective Radius | Signal Type | Notes |
|--------|----------|---|---|---|---|
| `bandlimit.inc` | 8 | 2 (n=1..8) | 16 total taps | RGB bandlimit (3 MHz) | Compounded (Sys+Display) requires worst case 6 iter for 3 MHz |
| `cv-prefilter.slang` | 32 | 2 (n=1..32) | 64 total taps | CV pre-demod filter (0.6 MHz) | Notch + bandpass for Y/C separation worst case 28 taps; safety margin |
| `cv-demod.slang` | 32 | 2 (n=1..32) | 64 total taps | CV demodulation | Dual-path: Y at 3 MHz (early exit ~4 iter), C at 0.6 MHz (~28 iter) |
| `sys-ybr.slang` | 16 | 2 (n=1..16) | 32 total taps | System RGB → YBR component filter | Per-component Gaussian: Y at 3 MHz, U/V at 0.6 MHz; 14 covers worst-case; 16 for safety margin |
| `composite-iq.slang` | 31 (odd) | 2 (n=1,3,5..31) | 31 taps (Type III FIR) | Legacy Hilbert transform (broadband) | **Broadband, not bandwidth-limited**; fixed Type III odd-length FIR with early exit, 31 good enough |
| `iq-filter.slang` | 44 | 2 (n=1..44) | 88 total taps | IQ sinc lowpass | Asymmetric I/Q: I channel 4.2 MHz, Q channel 0.75 MHz; sinc 1/n decay requires deep tail |
| `iq-demod.slang` | 44 | 2 (n=1..44) | 88 total taps | IQ demodulation | Matched to iq-filter.slang; sinc-based product demod; deep tail for precision |

## Design Rationale

### Gaussian Filters (3–24 loops)

For Gaussian bandlimit filters, the loop cap is determined by the worst-case cutoff frequency:

- **3 MHz signals** (luma, RF-IQ): Gaussian σ ≈ 7 px at 1440 px width
  - Significant taps extend to ~3σ ≈ 21 px = ~10–11 pairs → 16 lobes sufficient
  - Loop cap: **16–24** (16 for display-RGB, 20–24 for composite/component)

- **0.6 MHz signals** (chroma, U/V): Gaussian σ ≈ 14 px at 1440 px width
  - Significant taps extend to ~3σ ≈ 42 px = ~21 pairs → 24 lobes covers generously
  - Loop cap: **20–24** (composite-demod uses 20 with per-component sigmas; sys-component uses 24)

**Why symmetric pairs:** Each loop iteration fetches left+right samples and applies weights. This halves the loop count vs. single-tap convolution while maintaining the same tap span.

### Sinc Filters (44 loops)

For windowed-sinc lowpass (used in IQ modulation/demodulation):

- Sinc decays as $\sim 1/n$, much slower than Gaussian
- 0.6 MHz cutoff at ~14 px radius, but sinc tail extends significantly
- 44 iterations = 88 total taps, ensuring:
  - ~40 dB stopband rejection (Hamming window)
  - Negligible Q-channel leakage into I path (VSB recovery)
  - Early exit via `FILTER_THRESHOLD = 1/255` saves iterations in practice

### Hilbert Transform (31 taps)

- **Not bandwidth-limited** (broadband for full I/Q analytic signal extraction)
- Fixed odd-length Type III FIR (31 taps) with Hann windowing
- Early exit when tap magnitude < `FILTER_THRESHOLD` (typically ~20–25 iterations)
- Single pass; no per-channel differentiation

## Early-Exit Logic

All loops implement early termination when filter weights fall below `FILTER_THRESHOLD = 1.0 / 255.0` (~3.92e-3), chosen as one 8-bit LSB:

- Numerically insignificant for 8-bit video sources
- Prevents compiling excessive dead code
- Typical savings: 20–40% fewer iterations depending on sigma/bandwidth

## Performance Impact at 1440 px Width (Worst Case)

With the `sfc-rf_sfc-jr-rf.slangp` preset at 1440 px output width:

- **Composite path:** 20 iterations × 2 taps = 40 taps per Y/C channel
- **IQ path:** up to 44 iterations × 2 taps = 88 taps per I/Q channel
- **Early exit saves:** ~5–15 iterations typical (depending on sigma/content)

Total render passes: 19 shaders (per preset). Loop optimization targets high-frequency passes: `composite-demod`, `composite-prefilter`, `sys-component`, `iq-filter`, `iq-demod`.

## Constants

All thresholds are unified in `shaders/include/common.inc`:

```glsl
const float FILTER_THRESHOLD = 1.0 / 255.0;  // 8-bit LSB threshold for early loop exit
```

This single constant is used across all filter passes, simplifying maintenance and ensuring consistent numerical behavior.
