/* Filename: modulation.inc

   Copyright (C) 2025 W. M. Martinez

   This program is free software: you can redistribute it and/or modify
   it under the terms of the GNU General Public License as published by
   the Free Software Foundation, either version 3 of the License, or
   (at your option) any later version.

   This program is distributed in the hope that it will be useful,
   but WITHOUT ANY WARRANTY; without even the implied warranty of
   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
   GNU General Public License for more details.

   You should have received a copy of the GNU General Public License
   along with this program.  If not, see <https://www.gnu.org/licenses/>. */

// Shared modulation and demodulation functions for composite and S-Video processing

#ifndef MODULATION_INC
#define MODULATION_INC

const float NTSC_FSC = 3.579545e6;
const float PAL_FSC = 4.433618750e6;
const float PAL_M_FSC = 3.575611e6;
const float PAL_N_FSC = 3.58205625e6;
const vec3 PAL_M_FSC_PARTS = vec3(3.0, 575611.0, 0.0);
const vec3 PAL_N_FSC_PARTS = vec3(3.0, 582056.0, 25000.0);

#define NTSC_H_FREQ (NTSC_FSC / 227.5) // ≈15.734 kHz
const float PAL_H_FREQ = 15.625e3;
#define PAL_M_H_FREQ (PAL_M_FSC / 227.25) // ≈15.734 kHz

const float NTSC_V_FREQ = 59.94;
const float PAL_V_FREQ = 50.0;
const float PAL_M_V_FREQ = 59.94;

float timing_decimal_value(vec3 parts)
{
    return parts.x + parts.y * 1.0e-6 + parts.z * 1.0e-11;
}

// Timebase and subcarrier configuration
struct TimebaseConfig {
    float field;
    float field_phase;
    float h_freq_hz;
    float sc_freq_hz;
    float pixel_time;
    float pixel_time_px;
    float h_pixels;
    float v_lines_per_field;
    float v_lines_per_frame;
    float is_interlaced;
};

// Phase normalization helper. Keeps phase bounded in [-PI, PI].
// Prefer calling this at the call site right before trig for best optimizer behavior.
float normalize_phase(float phase) {
    return mod(phase + PI, 2.0 * PI) - PI;
}

// Optimized sincos helper - computes both sin and cos in one call
// Returns vec2(sin(phase), cos(phase))
// NOTE: During migration, call sites should pre-normalize using normalize_phase()
// and use sincos_phase_raw(). This function is kept for backward compatibility
// and will be simplified to the raw form after all call sites are updated.
vec2 sincos_phase(float phase) {
    return vec2(sin(phase), cos(phase));
}

// Raw variant without internal normalization. Caller must ensure phase is bounded.
vec2 sincos_phase_raw(float phase) {
    return vec2(sin(phase), cos(phase));
}

// Vec2 overloads. The convention in this codebase uses phase.x for sin and phase.y for cos.
vec2 sincos_phase(vec2 phase) {
    return vec2(sin(phase.x), cos(phase.y));
}

vec2 sincos_phase_raw(vec2 phase) {
    return vec2(sin(phase.x), cos(phase.y));
}

// Compute carrier phase with precision-preserving normalization
// Uses fract() to keep phase bounded and prevent floating-point drift
// over long runtimes or high line numbers
float compute_carrier_phase(float t, float sc_freq_hz, float field_phase) {
    // Use fract to keep phase bounded and preserve precision
    // Normalize by extracting only fractional cycles to keep values small
    float cycles = sc_freq_hz * t;
    float fractional_cycles = fract(cycles);
    float phase = 2.0 * PI * fractional_cycles + field_phase;
    // Ensure phase is in [-PI, PI] so downstream callers may safely use raw trig
    return normalize_phase(phase);
}

// Compute odd-field time adjustment for precise t00 incorporation
// This centralizes the odd-field logic so t00 can fully encapsulate all timing
float compute_odd_field_time_adjustment(
    float field, float shorten_odd_field_time,
    float pixel_time, float original_width,
    bool is_ntsc, bool is_interlaced)
{
    if (shorten_odd_field_time < 0.5)
        return 0.0;

    float odd_time_adjust = original_width / 256.0 * pixel_time;
    float adjustment = 0.0;

    if (is_ntsc) {
        // NTSC: Apply shortening only for progressive scan
        if (!is_interlaced) {
            adjustment = -odd_time_adjust;
        }
    } else {
        // PAL: Different behavior based on scan type
        if (is_interlaced) {
            // Interlaced PAL: lengthen odd field
            adjustment = odd_time_adjust;
        }
    }

    return ceil(field / 2.0) * adjustment;
}

// Discrete carrier phase: start from a precomputed base fractional cycle at t00
// (top-left pixel center within the field), then step by per-pixel and per-line
// cycle increments. Field progression and phase offset handled via field_phase parameter.
float compute_carrier_phase_discrete(
    float base_cycles,        // fract(sc_freq_hz * t00) where t00 is within-field time only
    float cycles_per_pixel,   // sc_freq_hz * pixel_time_px
    float cycles_per_line,    // sc_freq_hz / h_freq_hz
    float pixel_x,            // pixel index (use center: n + 0.5)
    float line,               // line index in output space
    float field_phase)        // field progression and timing adjustments as phase
{
    float fractional_cycles = fract(base_cycles + pixel_x * cycles_per_pixel + line * cycles_per_line);
    float phase = 2.0 * PI * fractional_cycles + field_phase;
    return normalize_phase(phase);
}

// ============================================================================
// Helper functions for modular compute_timebase
// ============================================================================

// Compute subcarrier frequency and identify video standard.
// Returns standard: 0=NTSC, 1=PAL, 2=PAL-M, 3=custom, 4=off, 5=PAL-N.
void compute_subcarrier_freq(
    float sc_freq_mode, float sc_freq_custom_mhz,
    float core_refresh_hz,
    out float sc_freq_hz, out int standard)
{
    if (sc_freq_mode < 0.5) {
        // Auto mode: choose based on refresh rate
        if (core_refresh_hz > 55.0) {
            sc_freq_hz = NTSC_FSC;
            standard = 0;
        } else {
            sc_freq_hz = PAL_FSC;
            standard = 1;
        }
    } else if (sc_freq_mode < 1.5) {
        sc_freq_hz = NTSC_FSC;
        standard = 0;
    } else if (sc_freq_mode < 2.5) {
        sc_freq_hz = PAL_FSC;
        standard = 1;
    } else if (sc_freq_mode < 3.5) {
        sc_freq_hz = PAL_M_FSC;
        standard = 2;
    } else if (sc_freq_mode < 4.5) {
        sc_freq_hz = max(sc_freq_custom_mhz, 0.0) * 1.0e6;
        standard = 3;
    } else if (sc_freq_mode < 5.5) {
        sc_freq_hz = 0.0;
        standard = 4;
    } else {
        sc_freq_hz = PAL_N_FSC;
        standard = 5;
    }
}

// Negative mode follows the system carrier; modes 3 and 6 select fixed receiver
// standards. Unsupported modes return NaN so invalid configuration propagates.
float compute_receiver_subcarrier_freq(float receiver_mode, float system_freq_hz, float core_refresh_hz)
{
    if (receiver_mode < 0.0)
        return system_freq_hz;
    if (!(receiver_mode == 3.0 || receiver_mode == 6.0))
        return uintBitsToFloat(0x7fc00000u);
    float receiver_hz;
    int standard;
    compute_subcarrier_freq(receiver_mode, 0.0, core_refresh_hz, receiver_hz, standard);
    return receiver_hz;
}

// Compute pixel clock frequency from mode and parameters.
// If the pixel clock is defined as a multiple of a disabled subcarrier, return
// the smallest safe positive value so downstream timing code fails explicitly
// rather than silently substituting an NTSC/PAL carrier.
float compute_pixel_clock(
    float pixel_clock_mode, float pixel_clock_mhz,
    float sc_freq_hz)
{
    if (pixel_clock_mode < 0.5) {
        return max(pixel_clock_mhz * 1.0e6, EPS);
    } else {
        return max(max(sc_freq_hz, EPS) * pixel_clock_mhz, EPS);
    }
}

// Compute horizontal frequency from mode, standard, and parameters
float compute_h_freq(
    float h_freq_mode, int standard, float h_freq_custom_khz,
    float pixel_clock_hz, float core_refresh_hz)
{
    if (h_freq_mode < 0.5) {
        // Standard
        if (standard == 0) {
            return NTSC_H_FREQ;
        } else if (standard == 1 || standard == 5) {
            return PAL_H_FREQ;
        } else if (standard == 2) {
            return PAL_M_H_FREQ;
        } else {
            // Guess from core refresh rate
            if (core_refresh_hz > 55.0)
                return NTSC_H_FREQ;
            else
                return PAL_H_FREQ;
        }
    } else if (h_freq_mode < 1.5 || h_freq_mode > 2.5) {
        // From pixel clock
        return pixel_clock_hz / h_freq_custom_khz;
    } else {
        // Custom
        return h_freq_custom_khz * 1.0e3;
    }
}

float compute_stored_line_width(float h_freq_mode, float h_freq_custom_khz, float total_cycles)
{
    return max(1.0, h_freq_mode > 2.5 ? ceil(h_freq_custom_khz) : round(total_cycles));
}

// Compute vertical geometry and interlace-adjusted field lines.
void compute_v_lines_per_field(
    float v_freq_mode, float h_freq_hz,
    float core_refresh_hz, float custom_v_freq,
    float original_height,
    out float v_lines_per_field,
    out float v_lines_per_frame,
    out bool is_interlaced)
{
    if (v_freq_mode > 4.5) {
        is_interlaced = v_freq_mode > 5.5;
        v_lines_per_field = custom_v_freq;
        v_lines_per_frame = custom_v_freq * 2.0;
        return;
    }

    float raw_v_lines_per_field;
    if (v_freq_mode < 2.5 || v_freq_mode > 3.5) {
        raw_v_lines_per_field = round(h_freq_hz / core_refresh_hz);
    } else {
        raw_v_lines_per_field = custom_v_freq;
    }

    // A source taller than the total lines in one field cannot fit in a
    // progressive field at the configured horizontal and vertical rates.
    is_interlaced = (original_height > raw_v_lines_per_field);

    float adjusted_v_lines_per_field = raw_v_lines_per_field;
    if (is_interlaced) {
        if (raw_v_lines_per_field < 262.5) {
            adjusted_v_lines_per_field += 0.5;
        } else if (raw_v_lines_per_field > 262.5) {
            adjusted_v_lines_per_field -= 0.5;
        }
    }

    v_lines_per_field = adjusted_v_lines_per_field;
    v_lines_per_frame = adjusted_v_lines_per_field * 2.0;
}

// Detect interlacing and video standard type
// If both is_ntsc and is_pal are false, it's something else, like VGA
void detect_scan_mode(
    float original_height, float v_lines_per_field,
    float core_refresh_hz,
    out bool is_interlaced, out bool is_ntsc, out bool is_pal)
{
    is_interlaced = (original_height > v_lines_per_field);

    // Detect NTSC vs PAL based on vertical frequency
    is_ntsc = (core_refresh_hz > 55.0 && v_lines_per_field < 350.0);
    is_pal = (!is_ntsc && v_lines_per_field < 350.0);
}

// Compute vertical frequency from mode and parameters
float compute_v_freq(
    float v_freq_mode, float h_freq_hz, float v_lines_per_field,
    float custom_v_freq)
{
    if (v_freq_mode > 4.5 || v_freq_mode < 0.5) {
        return h_freq_hz / v_lines_per_field;
    } else if (v_freq_mode < 1.5) {
        return NTSC_V_FREQ;
    } else if (v_freq_mode < 2.5) {
        return PAL_V_FREQ;
    } else if (v_freq_mode < 3.5) {
        return h_freq_hz / custom_v_freq;
    } else {
        return custom_v_freq;
    }
}

// Compute horizontal pixel count and pixel timing
void compute_h_timing(
    float pixel_clock_hz, float h_freq_hz, float h_blank_fuzz,
    float original_width,
    out float total_pixels, out float pixel_time)
{
    float safe_pixel_clock_hz = max(pixel_clock_hz, EPS);
    float safe_h_freq_hz = max(h_freq_hz, EPS);
    float total_cycles = safe_pixel_clock_hz / safe_h_freq_hz;
    float fuzz_frac = h_blank_fuzz / 100.0;
    float clock_factor = max(1.0, round(total_cycles * fuzz_frac / max(original_width, 1.0)));
    total_pixels = total_cycles / clock_factor;
    // Simplify: pixel_time = 1.0 / (h_freq_hz * total_pixels) = clock_factor / pixel_clock_hz
    pixel_time = clock_factor / safe_pixel_clock_hz;
}

// Compute output scaling factors for both horizontal and vertical dimensions
void compute_scale_factors(
    float frame_width,
    float output_width, float output_height,
    float total_pixels, float v_lines_per_field,
    out float h_scale)
{
    float h_scale1 = floor(frame_width / total_pixels);

    float h_scale2 = floor(output_width / (total_pixels * h_scale1));

    h_scale = max(h_scale1 * h_scale2, 1.0);
}

// Compute field phase with intelligent odd-field timing adjustment
float compute_field_phase(
    float field, float h_freq_hz, float v_lines_per_field,
    float v_freq, float sc_freq_hz, bool is_ntsc,
    bool is_interlaced, float pixel_time, float original_width,
    float shorten_odd_field_time)
{
    // Derive field phase from discrete carrier cycles per line/field.
    // This avoids long-term drift caused by reciprocal frequency accumulation.
    float cycles_per_line = sc_freq_hz / h_freq_hz;
    float cycles_per_field = v_lines_per_field * cycles_per_line;

    // Convert odd-field timing adjustment (seconds) into carrier cycles.
    float odd_field_adjust = compute_odd_field_time_adjustment(
        field, shorten_odd_field_time,
        pixel_time, original_width,
        is_ntsc, is_interlaced);
    float odd_cycles = odd_field_adjust * sc_freq_hz;

    // Progressive NTSC console path: stabilize phase against tiny floating-point drift.
    // Quantize to 12-step cycle space, matching the field counter range used by timebase (0..11).
    float frac_cycles_per_field = fract(cycles_per_field);
    float frac_odd_cycles = fract(odd_cycles);

    float cycles_per_field_q = floor(frac_cycles_per_field * 12.0 + 0.5) / 12.0;
    float odd_cycles_q = floor(frac_odd_cycles * 12.0 + 0.5) / 12.0;

    float phase_cycles_q = fract(field * cycles_per_field_q + odd_cycles_q);
    return normalize_phase(2.0 * PI * phase_cycles_q);
}

// Specialized timebase structs for different shader purposes
// ============================================================================

// Frame geometry only (for frame.slang, beam-mask.slang)
// Contains: h_pixels, v_lines_per_field, v_lines_per_frame, is_interlaced, field
struct FrameGeometry {
    float h_pixels;
    float v_lines_per_field;
    float v_lines_per_frame;
    float is_interlaced;
    float field;
};

// Carrier phase and modulation (for composite/S-Video modulators and demodulators)
// Contains: h_freq_hz, sc_freq_hz, pixel_time_px, field_phase, field
struct CarrierPhaseConfig {
    float h_freq_hz;
    float sc_freq_hz;
    float pixel_time_px;
    float field_phase;
    float field;
};

// Filter design (for bandlimit and IQ processing)
// Contains: pixel_time_px, pixel_time, field
struct FilterDesignConfig {
    float pixel_time_px;
    float pixel_time;
    float field;
};

// ============================================================================
// Extraction helpers for specialized timebase structs
// ============================================================================

// Extract carrier phase configuration from full timebase
CarrierPhaseConfig extract_carrier_phase(TimebaseConfig tb) {
    return CarrierPhaseConfig(
        tb.h_freq_hz,
        tb.sc_freq_hz,
        tb.pixel_time_px,
        tb.field_phase,
        tb.field);
}

// Extract filter design configuration from full timebase
FilterDesignConfig extract_filter_design(TimebaseConfig tb) {
    return FilterDesignConfig(
        tb.pixel_time_px,
        tb.pixel_time,
        tb.field);
}

// ============================================================================
// Lightweight frame geometry computation (for frame.slang, beam-mask.slang)
FrameGeometry compute_frame_geometry(
    uint frame_count,
    vec2 original_size,
    float core_refresh_hz,
    float sc_freq_mode,
    float sc_freq_custom_mhz,
    float pixel_clock_mhz,
    float pixel_clock_mode,
    float h_freq_mode,
    float h_freq_custom_khz,
    float v_freq_mode,
    float custom_v_freq,
    float h_blank_fuzz)
{
    FrameGeometry geom;
    geom.field = float(frame_count % 12u);

    // Frequency derivation
    int standard;
    float sc_freq_hz;
    compute_subcarrier_freq(
        sc_freq_mode, sc_freq_custom_mhz, core_refresh_hz,
        sc_freq_hz, standard
    );

    float pixel_clock_hz = compute_pixel_clock(pixel_clock_mode, pixel_clock_mhz, sc_freq_hz);

    float h_freq_hz = compute_h_freq(
        h_freq_mode, standard, h_freq_custom_khz, pixel_clock_hz,
        core_refresh_hz
    );

    // Vertical line derivation
    bool is_interlaced;
    compute_v_lines_per_field(
        v_freq_mode, h_freq_hz,
        core_refresh_hz, custom_v_freq,
        original_size.y,
        geom.v_lines_per_field,
        geom.v_lines_per_frame,
        is_interlaced
    );

    // Video standard detection
    bool detected_interlaced, is_ntsc, is_pal;
    detect_scan_mode(
        original_size.y, geom.v_lines_per_field, core_refresh_hz,
        detected_interlaced, is_ntsc, is_pal
    );
    geom.is_interlaced = is_interlaced ? 1.0 : 0.0;

    // Calculate horizontal pixels
    float total_cycles = pixel_clock_hz / h_freq_hz;
    float fuzz_frac = h_blank_fuzz / 100.0;
    float clock_factor = max(1.0, round(total_cycles * fuzz_frac / original_size.x));
    geom.h_pixels = total_cycles / clock_factor;

    return geom;
}

// ============================================================================
// Compute complete timebase configuration for composite/S-Video processing
// Assumptions:
//   - Vertical line index derived from v_lines_per_field (includes blanking as needed).
//   - tex_coord.y ∈ [0,1] spans the field; floor(tex_coord.y * v_lines_per_field) gives line number.
// If you need active-only line indexing, reintroduce an original_height parameter or scale.
TimebaseConfig compute_timebase(
    uint frame_count,
    vec2 tex_coord,
    vec2 original_size,
    vec2 output_size,
    float frame_width,
    float core_refresh_hz,
    float sc_freq_mode,
    float sc_freq_custom_mhz,
    float pixel_clock_mhz,
    float pixel_clock_mode,
    float h_freq_mode,
    float h_freq_custom_khz,
    float v_freq_mode,
    float custom_v_freq,
    float h_blank_fuzz,
    float shorten_odd_field_time)
{
    TimebaseConfig config;

    // Field number cycling (retain existing modulus behavior)
    config.field = float(frame_count % 12u);

    // === Frequency derivation ===
    int standard;
    compute_subcarrier_freq(
        sc_freq_mode, sc_freq_custom_mhz, core_refresh_hz,
        config.sc_freq_hz, standard);

    float pixel_clock_hz = compute_pixel_clock(
        pixel_clock_mode, pixel_clock_mhz,
        config.sc_freq_hz);

    config.h_freq_hz = compute_h_freq(
        h_freq_mode, standard, h_freq_custom_khz, pixel_clock_hz,
        core_refresh_hz);

    // === Vertical line and scan mode derivation ===
    bool is_interlaced;
    compute_v_lines_per_field(
        v_freq_mode, config.h_freq_hz,
        core_refresh_hz, custom_v_freq,
        original_size.y,
        config.v_lines_per_field,
        config.v_lines_per_frame,
        is_interlaced);

    bool detected_interlaced, is_ntsc, is_pal;
    detect_scan_mode(
        original_size.y, config.v_lines_per_field, core_refresh_hz,
        detected_interlaced, is_ntsc, is_pal);
    config.is_interlaced = is_interlaced ? 1.0 : 0.0;

    // === Timing derivation ===
    float v_freq = compute_v_freq(
        v_freq_mode, config.h_freq_hz,
        config.v_lines_per_field, custom_v_freq);

    float total_pixels;
    compute_h_timing(
        pixel_clock_hz, config.h_freq_hz, h_blank_fuzz,
        original_size.x, total_pixels, config.pixel_time);

    // === Field phase computation ===
    config.field_phase = compute_field_phase(
        config.field, config.h_freq_hz,
        config.v_lines_per_field, v_freq,
        config.sc_freq_hz, is_ntsc, is_interlaced,
        config.pixel_time, original_size.x,
        shorten_odd_field_time);

    // === Scale factor derivation ===
    float h_scale;
    compute_scale_factors(
        frame_width, output_size.x, output_size.y,
        total_pixels, config.v_lines_per_field, h_scale);

    // Per-output-pixel time (cycles-per-pixel scaling)
    config.pixel_time_px = config.pixel_time / h_scale;

    // Total horizontal pixels (active + blanking)
    config.h_pixels = total_pixels;

    return config;
}

#endif  // MODULATION_INC

