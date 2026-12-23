// Test-only copy of the pre-migration FP64 phase contract.
bool timing_valid_parts(vec3 parts, float max_whole)
{
    return parts.x >= 0.0 && parts.x <= max_whole && parts.x == floor(parts.x)
        && parts.y >= 0.0 && parts.y <= 999999.0 && parts.y == floor(parts.y)
        && parts.z >= 0.0 && parts.z <= 99999.0 && parts.z == floor(parts.z);
}

double timing_decimal_ticks(vec3 parts)
{
    return double(parts.x) * 100000000000.0lf
        + double(parts.y) * 100000.0lf + double(parts.z);
}

double timing_add_mod(double a, double b, double modulus)
{
    return a >= modulus - b ? a - (modulus - b) : a + b;
}

double timing_remainder(double value, double modulus)
{
    double remainder = value - floor(value / modulus) * modulus;
    if (remainder < 0.0lf)
        remainder += modulus;
    if (remainder >= modulus)
        remainder -= modulus;
    return remainder;
}

double timing_gcd(double a, double b)
{
    for (int i = 0; i < 80 && b > 0.0lf; ++i) {
        double remainder = timing_remainder(a, b);
        a = b;
        b = remainder;
    }
    return a;
}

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

float reference_contract_initial_subcarrier_phase_frac(
    int mode, float source_height, uint frame_count, float field_odd,
    float phase_zero, vec3 receiver_carrier_parts)
{
    if (mode == 0)
        return float(fract(double(phase_zero) / 360.0lf));
    float v_mode = timing_profile_v_mode(mode, source_height, 5.0);
    if (!(v_mode == 5.0 || v_mode == 6.0))
        return uintBitsToFloat(0x7fc00000u);
    dvec2 ratio = reference_profile_pixel_ratio(mode);
    return timing_initial_subcarrier_phase_frac(
        frame_count, v_mode > 5.5, field_odd, ratio.x == 0.0lf, ratio, phase_zero,
        dvec4(timing_profile_field_clock_numerators(mode)),
        dvec4(timing_profile_field_clock_denominators(mode)),
        timing_profile_first_field_odd(mode, 0.0),
        reference_profile_subcarrier_ticks(mode), receiver_carrier_parts);
}
