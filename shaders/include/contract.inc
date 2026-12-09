// Filename: contract.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

// Contract-oriented timing getters.
// Public API rule: each getter is independent and can be called directly.
// `contract_*` helpers must not call other `contract_*` helpers; use profile
// values or derive the result directly.
// Shader timing calculations must use these profile-based operations instead
// of interpreting frontend frame-rate or frame-delta uniforms themselves.
// `contract_field()` intentionally returns the unbounded frame count as float.
// `contract_initial_subcarrier_phase_frac()` describes field-dependent carrier
// phase for downstream reconstruction only; it must not be
// used to shift the packed storage grid in `frameh.slang`, which should remain
// anchored to geometry and integer line carry.
// A preset may explicitly disable the color subcarrier; in that case the
// underlying timing helpers return `sc_freq_hz == 0.0`, and callers must either
// tolerate that directly or clamp only to a minimum safe value when a positive
// frequency is mathematically required.

#include "common.inc"
#include "timing-profiles.inc"

#ifndef CONTRACT_INC
#define CONTRACT_INC

// Returns the total number of stored clock samples in one line.
float contract_clocks_per_line(int mode)
{
    return timing_profile_clocks_per_line(mode);
}

// Returns the total number of stored samples in a framed 2D raster.
float contract_data_length(double frame_width, float frame_height)
{
    return float(ceil(double(frame_width) * double(frame_height)));
}

// Pack the field in either pixel or working samples into a nearly square
// power-of-two grid, independently of allocation size.
float contract_pixel_packed_width(float data_length)
{
    return exp2(ceil(log2(sqrt(max(ceil(data_length), 1.0)))));
}

// texture_size is the allocated 2D extent; data_length is the number of packed
// samples and width is the positive chosen row width. Returns whether the
// allocation can hold ceil(ceil(data_length) / width) rows at that width.
bool contract_pixel_texture_fits(vec2 texture_size, float data_length, float width)
{
    return texture_size.x >= width && texture_size.y >= ceil(ceil(data_length) / width);
}

// Returns the current field index as an unbounded float.
float contract_field(uint frame_count)
{
    return float(frame_count);
}

// Field zero follows the selected profile; FIELD_ODD reverses it.
float contract_field_parity(int mode, uint frame_count, float field_odd)
{
    float profile_first_odd = timing_profile_first_field_odd(mode, 0.0);
    if (!(profile_first_odd == 0.0 || profile_first_odd == 1.0))
        return uintBitsToFloat(0x7fc00000u);
    uint reversed = (field_odd > 0.5) ? 1u : 0u;
    return float((frame_count % 2u + uint(profile_first_odd) + reversed) % 2u);
}

// Returns the current field's storage height in lines.
float contract_frame_height(int mode, float source_height, uint frame_count, float field_odd)
{
    return timing_profile_v_freq(mode, source_height, frame_count, field_odd, 59.94);
}

// Returns the current field rate multiplied by the number of shader subframes.
// Mode 0 uses the supplied legacy field rate; invalid modes or subframe counts
// return NaN.
float contract_subframe_field_rate(
    int mode, float source_height, uint frame_count, float field_odd,
    uint total_subframes, float legacy_field_rate)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (total_subframes == 0u)
        return invalid;
    if (mode == 0)
        return legacy_field_rate > 0.0 && !isinf(legacy_field_rate)
            ? legacy_field_rate * float(total_subframes) : invalid;
    if (mode < 0)
        return invalid;

    float scan_mode = timing_profile_v_mode(mode, source_height, 5.0);
    float first_odd = timing_profile_first_field_odd(mode, 0.0);
    if (!(scan_mode == 5.0 || scan_mode == 6.0)
        || !(first_odd == 0.0 || first_odd == 1.0))
        return invalid;

    uint odd = (frame_count % 2u + uint(first_odd)
        + (field_odd > 0.5 ? 1u : 0u)) % 2u;
    dvec4 numerators = timing_profile_field_clock_numerators(mode);
    dvec4 denominators = timing_profile_field_clock_denominators(mode);
    double field_clocks = scan_mode > 5.5
        ? (odd != 0u ? numerators.w / denominators.w : numerators.z / denominators.z)
        : (odd != 0u ? numerators.y / denominators.y : numerators.x / denominators.x);
    double pixel_clock = timing_profile_pixel_clock_exact_hz(mode);
    if (!(field_clocks > 0.0lf && pixel_clock > 0.0lf))
        return invalid;

    return float(pixel_clock / field_clocks * double(total_subframes));
}

// Returns the stored clock-domain line width in samples.
float contract_frame_width(int mode)
{
    return timing_profile_clocks_per_line(mode);
}

// Returns the stored line width that corresponds to a given sample rate.
double contract_frame_width_at_sample_rate(
    float base_frame_width,
    float sample_rate,
    float fs_original)
{
    float safe_fs_original = max(fs_original, EPS);
    float safe_base_frame_width = max(base_frame_width, 1.0);

    return max(1.0lf, double(safe_base_frame_width) * double(max(sample_rate, EPS)) / double(safe_fs_original));
}

// Offset from the first stored sample to the exact physical line boundary.
float contract_hsync_sample_offset(
    float clock_line_start, float base_width, double output_width, float stored_line_start)
{
    return float(double(clock_line_start) * double(output_width) / double(base_width)
        - double(stored_line_start));
}

// Convert a row's wrapped integer-clock carry to samples at the output rate.
float contract_row_carry_sample_offset(int row, float line_carry_clocks,
    float clock_factor, float sample_ratio)
{
    int carry = int(line_carry_clocks);
    int factor = int(clock_factor);
    int row_carry = (factor > 0) ? (row * carry) % factor : 0;
    return float(row_carry) * sample_ratio;
}

// Returns the framed-signal sample rate emitted by `frameh.slang`.
float contract_fs_original(int mode)
{
    return timing_profile_pixel_clock_hz(mode);
}

// Returns the full frame height, including both fields when interlaced.
float contract_full_frame_height(int mode, float source_height, uint frame_count, float field_odd)
{
    float height = timing_profile_v_freq(mode, source_height, frame_count, field_odd, 59.94);
    return timing_profile_full_frame_height(mode, source_height, height);
}

// Returns the horizontal line frequency in Hz.
float contract_h_frequency(int mode)
{
    return timing_profile_horizontal_frequency_hz(mode);
}

// The components encode an exact decimal value with eleven fractional digits.
bool timing_valid_parts(vec3 parts, float max_whole)
{
    return parts.x >= 0.0 && parts.x <= max_whole && parts.x == floor(parts.x)
        && parts.y >= 0.0 && parts.y <= 999999.0 && parts.y == floor(parts.y)
        && parts.z >= 0.0 && parts.z <= 99999.0 && parts.z == floor(parts.z);
}

// parts encodes whole units, six fractional digits, and five more fractional
// digits in x/y/z (validated separately by timing_valid_parts). Converts this
// decimal representation to an integer tick count without float accumulation.
double timing_decimal_ticks(vec3 parts)
{
    return double(parts.x) * 100000000000.0lf
        + double(parts.y) * 100000.0lf + double(parts.z);
}

// Adds residues a and b modulo positive modulus without forming a+b, which may
// exceed the exact integer range of double. Requires 0 <= a,b < modulus.
double timing_add_mod(double a, double b, double modulus)
{
    return a >= modulus - b ? a - (modulus - b) : a + b;
}

// Return a nonnegative remainder below a positive modulus, correcting
// floating-point rounding at either boundary.
double timing_remainder(double value, double modulus)
{
    double remainder = value - floor(value / modulus) * modulus;
    if (remainder < 0.0lf)
        remainder += modulus;
    if (remainder >= modulus)
        remainder -= modulus;
    return remainder;
}

// Euclidean GCD for nonnegative integer-valued doubles; bounded to 80 steps.
double timing_gcd(double a, double b)
{
    for (int i = 0; i < 80 && b > 0.0lf; ++i) {
        double remainder = timing_remainder(a, b);
        a = b;
        b = remainder;
    }
    return a;
}

// All operands are integers below 2^53. Avoid an overflowing product.
double timing_multiply_mod(double a, double b, double modulus)
{
    a = timing_remainder(a, modulus);
    double result = 0.0lf;
    for (int bit = 0; bit < 53 && b > 0.0lf; ++bit) {
        if (timing_remainder(b, 2.0lf) != 0.0lf)
            result = timing_add_mod(result, a, modulus);
        b = floor(b * 0.5lf);
        a = timing_add_mod(a, a, modulus);
    }
    return result;
}

// Compute the phase of a rational fraction of one clock without large products.
double timing_rational_clock_phase(double fraction, double scale, double numerator, double denominator)
{
    if (fraction == 0.0lf)
        return 0.0lf;

    double carrier_remainder = timing_remainder(numerator, denominator);
    double carrier_integer = (numerator - carrier_remainder) / denominator;
    double remaining = fraction;
    double quotient = 0.0lf;
    double remainder = 0.0lf;
    double term_quotient = 0.0lf;
    double term_remainder = carrier_remainder;
    for (int bit = 0; bit < 53 && remaining > 0.0lf; ++bit) {
        if (timing_remainder(remaining, 2.0lf) != 0.0lf) {
            if (remainder >= denominator - term_remainder)
                quotient += 1.0lf;
            quotient += term_quotient;
            remainder = timing_add_mod(remainder, term_remainder, denominator);
        }
        remaining = floor(remaining * 0.5lf);
        if (remaining > 0.0lf) {
            term_quotient *= 2.0lf;
            if (term_remainder >= denominator - term_remainder)
                term_quotient += 1.0lf;
            term_remainder = timing_add_mod(term_remainder, term_remainder, denominator);
        }
    }
    double whole = timing_multiply_mod(fraction, carrier_integer, scale);
    whole = timing_add_mod(whole, timing_remainder(quotient, scale), scale);
    return (whole + remainder / denominator) / scale;
}

// Reduce a binary fractional clock before applying the field count.
double timing_fractional_clock_phase(double fraction, double numerator, double denominator)
{
    if (fraction == 0.0lf)
        return 0.0lf;
    double scale = 1.0lf;
    for (int bit = 0; bit < 53 && fract(fraction) != 0.0lf; ++bit) {
        fraction *= 2.0lf;
        scale *= 2.0lf;
    }
    if (fract(fraction) != 0.0lf)
        return double(uintBitsToFloat(0x7fc00000u));
    return timing_rational_clock_phase(fraction, scale, numerator, denominator);
}

float timing_initial_subcarrier_phase_frac(
    uint frame_count, bool is_interlaced, float field_odd, bool fixed_clock,
    dvec2 profile_pixel_ratio, float phase_zero, dvec4 profile_clock_numerators,
    dvec4 profile_clock_denominators, float profile_first_odd,
    double carrier_ticks, vec3 receiver_carrier_parts)
{
    double even_numerator = is_interlaced ? profile_clock_numerators.z : profile_clock_numerators.x;
    double odd_numerator = is_interlaced ? profile_clock_numerators.w : profile_clock_numerators.y;
    double even_scale = is_interlaced ? profile_clock_denominators.z : profile_clock_denominators.x;
    double odd_scale = is_interlaced ? profile_clock_denominators.w : profile_clock_denominators.y;
    if (!(even_numerator > 0.0lf && even_numerator < 4503599627370496.0lf
          && odd_numerator > 0.0lf && odd_numerator < 4503599627370496.0lf
          && even_scale >= 1.0lf && even_scale <= 1048576.0lf
          && odd_scale >= 1.0lf && odd_scale <= 1048576.0lf
          && even_numerator == floor(even_numerator) && odd_numerator == floor(odd_numerator)
          && even_scale == floor(even_scale) && odd_scale == floor(odd_scale)))
        return uintBitsToFloat(0x7fc00000u);
    double even_length = floor(even_numerator / even_scale);
    double odd_length = floor(odd_numerator / odd_scale);
    double even_remainder = timing_remainder(even_numerator, even_scale);
    double odd_remainder = timing_remainder(odd_numerator, odd_scale);

    if (!(profile_first_odd == 0.0 || profile_first_odd == 1.0))
        return uintBitsToFloat(0x7fc00000u);
    bool first_odd = (profile_first_odd > 0.5) != (field_odd > 0.5);

    double numerator;
    double denominator;
    if (fixed_clock) {
        // A zero numerator tags an exact fixed pixel clock in Hz.
        if (!(profile_pixel_ratio.x == 0.0lf
              && profile_pixel_ratio.y >= 1.0lf && profile_pixel_ratio.y <= 500000000.0lf
              && profile_pixel_ratio.y == floor(profile_pixel_ratio.y)))
            return uintBitsToFloat(0x7fc00000u);
        denominator = profile_pixel_ratio.y * 100000.0lf;
        numerator = carrier_ticks;
    } else {
        if (!(profile_pixel_ratio.x > 0.0lf && profile_pixel_ratio.x <= 16777216.0lf
              && profile_pixel_ratio.y > 0.0lf && profile_pixel_ratio.y <= 16777216.0lf
              && profile_pixel_ratio.x == floor(profile_pixel_ratio.x)
              && profile_pixel_ratio.y == floor(profile_pixel_ratio.y)
              && profile_pixel_ratio.x <= 500.0lf * profile_pixel_ratio.y))
            return uintBitsToFloat(0x7fc00000u);
        numerator = profile_pixel_ratio.y;
        denominator = profile_pixel_ratio.x;
    }
    bool receiver_override = !(receiver_carrier_parts.x < 0.0);
    if (carrier_ticks == 0.0lf && !receiver_override)
        return float(fract(double(phase_zero) / 360.0lf));
    if (!(carrier_ticks > 0.0lf) && !(carrier_ticks == 0.0lf && fixed_clock && receiver_override))
        return uintBitsToFloat(0x7fc00000u);

    if (receiver_override) {
        if (!timing_valid_parts(receiver_carrier_parts, 10.0))
            return uintBitsToFloat(0x7fc00000u);
        double receiver_ticks = timing_decimal_ticks(receiver_carrier_parts);
        if (receiver_ticks <= 0.0lf)
            return uintBitsToFloat(0x7fc00000u);
        if (fixed_clock) {
            numerator = receiver_ticks;
        } else if (receiver_ticks != carrier_ticks) {
            // Cancel across the products before multiplying to keep integers exact.
            double a = receiver_ticks;
            double b = numerator;
            double c = carrier_ticks;
            double d = denominator;
            double divisor = timing_gcd(a, c);
            a /= divisor;
            c /= divisor;
            divisor = timing_gcd(a, d);
            a /= divisor;
            d /= divisor;
            divisor = timing_gcd(b, c);
            b /= divisor;
            c /= divisor;
            divisor = timing_gcd(b, d);
            b /= divisor;
            d /= divisor;
            if (!(a < 9007199254740992.0lf / b && c < 9007199254740992.0lf / d))
                return uintBitsToFloat(0x7fc00000u);
            numerator = a * b;
            denominator = c * d;
        }
    }

    double even_integer = floor(even_length);
    double odd_integer = floor(odd_length);
    double even_ticks = timing_multiply_mod(even_integer, numerator, denominator);
    double odd_ticks = timing_multiply_mod(odd_integer, numerator, denominator);
    double first_ticks = first_odd ? odd_ticks : even_ticks;
    double pair_ticks = timing_add_mod(even_ticks, odd_ticks, denominator);
    double result_ticks = timing_multiply_mod(pair_ticks, double(frame_count / 2u), denominator);
    if (frame_count % 2u != 0u)
        result_ticks = timing_add_mod(result_ticks, first_ticks, denominator);

    double even_fraction = timing_rational_clock_phase(even_remainder, even_scale, numerator, denominator);
    double odd_fraction = timing_rational_clock_phase(odd_remainder, odd_scale, numerator, denominator);
    double fractional_phase = fract(double(frame_count / 2u) * fract(even_fraction + odd_fraction));
    if (frame_count % 2u != 0u)
        fractional_phase += first_odd ? odd_fraction : even_fraction;
    return float(fract(result_ticks / denominator + fractional_phase + double(phase_zero) / 360.0lf));
}

// Physical field durations are independent of stored raster geometry.
float contract_initial_subcarrier_phase_frac(
    int mode, float source_height, uint frame_count, float field_odd,
    float phase_zero, vec3 receiver_carrier_parts)
{
    if (mode == 0)
        return float(fract(double(phase_zero) / 360.0lf));
    float v_mode = timing_profile_v_mode(mode, source_height, 5.0);
    if (!(v_mode == 5.0 || v_mode == 6.0))
        return uintBitsToFloat(0x7fc00000u);
    dvec2 ratio = timing_profile_pixel_ratio(mode);
    return timing_initial_subcarrier_phase_frac(
        frame_count, v_mode > 5.5, field_odd, ratio.x == 0.0lf,
        ratio, phase_zero, timing_profile_field_clock_numerators(mode),
        timing_profile_field_clock_denominators(mode), timing_profile_first_field_odd(mode, 0.0),
        timing_profile_subcarrier_ticks(mode), receiver_carrier_parts);
}

// Returns 1.0 for interlaced timings and 0.0 otherwise.
float contract_is_interlaced(int mode, float source_height)
{
    float v_mode = timing_profile_v_mode(mode, source_height, 5.0);
    if (!(v_mode == 5.0 || v_mode == 6.0))
        return uintBitsToFloat(0x7fc00000u);
    return v_mode > 5.5 ? 1.0 : 0.0;
}

// Returns the nominal output-stage line duration in samples.
double contract_output_frame_width(int mode, float dsp_working_fs, float dsp_output_fs)
{
    double width = double(timing_profile_clocks_per_line(mode));
    double clock = timing_profile_pixel_clock_exact_hz(mode);
    if (!(clock > 0.0lf))
        return double(uintBitsToFloat(0x7fc00000u));
    float requested = dsp_output_fs > 0.0 ? dsp_output_fs : dsp_working_fs;
    return requested > 0.0 ? max(1.0lf, width * double(requested * 1.0e6) / clock) : width;
}

// Returns the output-stage sample rate in Hz.
float contract_output_sample_rate(int mode, float dsp_working_fs, float dsp_output_fs)
{
    float clock = timing_profile_pixel_clock_hz(mode);
    if (!(clock > 0.0))
        return uintBitsToFloat(0x7fc00000u);
    if (dsp_output_fs > 0.0)
        return dsp_output_fs * 1.0e6;
    if (dsp_working_fs > 0.0)
        return dsp_working_fs * 1.0e6;
    return clock;
}

// Returns the pixel clock in Hz for the selected timing configuration.
float contract_pixel_clock(int mode)
{
    return timing_profile_pixel_clock_hz(mode);
}

// Returns the subcarrier frequency in Hz or 0.0 if the subcarrier is disabled.
float contract_subcarrier_freq_hz(int mode)
{
    return timing_profile_subcarrier_hz(mode);
}

// Returns the nominal working-stage line duration in samples.
double contract_working_frame_width(int mode, float dsp_working_fs)
{
    double width = double(timing_profile_clocks_per_line(mode));
    double clock = timing_profile_pixel_clock_exact_hz(mode);
    if (!(clock > 0.0lf))
        return double(uintBitsToFloat(0x7fc00000u));
    return dsp_working_fs > 0.0
        ? max(1.0lf, width * double(dsp_working_fs * 1.0e6) / clock) : width;
}

// Returns the working-stage sample rate in Hz.
float contract_working_sample_rate(int mode, float dsp_working_fs)
{
    float clock = timing_profile_pixel_clock_hz(mode);
    if (!(clock > 0.0))
        return uintBitsToFloat(0x7fc00000u);
    if (dsp_working_fs > 0.0)
        return dsp_working_fs * 1.0e6;
    return clock;
}

#endif  // CONTRACT_INC
