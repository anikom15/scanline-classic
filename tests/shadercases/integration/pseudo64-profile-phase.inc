// Test-only integer profile phase; generated profile values must be below 2^53.
#include "pseudo64-field-phase.inc"
#include "pseudo64-profile-data.inc"

const uvec2 EXPERIMENT_LIMIT = uvec2(0u, 2097152u);

uvec2 experiment_shift_right(uvec2 value)
{
    return uvec2((value.x >> 1u) | (value.y << 31u), value.y >> 1u);
}

uvec2 experiment_divide(uvec2 value, uvec2 divisor, out uvec2 remainder)
{
    uvec2 quotient = uvec2(0u);
    remainder = uvec2(0u);
    for (int bit = 52; bit >= 0; --bit) {
        remainder = experiment_sum(remainder, remainder);
        remainder.x |= uint(experiment_bit(value, uint(bit)));
        if (experiment_ge(remainder, divisor)) {
            remainder = experiment_sub(remainder, divisor);
            if (bit < 32)
                quotient.x |= 1u << uint(bit);
            else
                quotient.y |= 1u << uint(bit - 32);
        }
    }
    return quotient;
}

uvec2 experiment_gcd(uvec2 a, uvec2 b)
{
    for (int i = 0; i < 80 && b != uvec2(0u); ++i) {
        uvec2 remainder;
        experiment_divide(a, b, remainder);
        a = b;
        b = remainder;
    }
    return a;
}

bool experiment_multiply_checked(uvec2 a, uvec2 b, out uvec2 result)
{
    result = uvec2(0u);
    for (int bit = 0; bit < 53 && b != uvec2(0u); ++bit) {
        if ((b.x & 1u) != 0u) {
            result = experiment_sum(result, a);
            if (experiment_ge(result, EXPERIMENT_LIMIT))
                return false;
        }
        b = experiment_shift_right(b);
        if (b != uvec2(0u)) {
            if (experiment_ge(a, uvec2(0u, 1048576u)))
                return false;
            a = experiment_sum(a, a);
        }
    }
    return true;
}

bool experiment_receiver_ticks(vec3 parts, out uvec2 ticks)
{
    if (!(parts.x >= 0.0 && parts.x <= 10.0 && parts.x == floor(parts.x)
          && parts.y >= 0.0 && parts.y <= 999999.0 && parts.y == floor(parts.y)
          && parts.z >= 0.0 && parts.z <= 99999.0 && parts.z == floor(parts.z)))
        return false;
    uvec2 whole;
    uvec2 fraction;
    if (!experiment_multiply_checked(uvec2(uint(parts.x), 0u), uvec2(1215752192u, 23u), whole)
        || !experiment_multiply_checked(uvec2(uint(parts.y), 0u), uvec2(100000u, 0u), fraction))
        return false;
    ticks = experiment_sum(experiment_sum(whole, fraction), uvec2(uint(parts.z), 0u));
    return ticks != uvec2(0u);
}

void experiment_cancel(inout uvec2 a, inout uvec2 b)
{
    uvec2 divisor = experiment_gcd(a, b);
    uvec2 remainder;
    a = experiment_divide(a, divisor, remainder);
    b = experiment_divide(b, divisor, remainder);
}

bool experiment_carrier_ratio(ExperimentProfile profile, vec3 receiver,
                              out uvec2 numerator, out uvec2 denominator)
{
    bool override_carrier = !(receiver.x < 0.0);
    if (profile.fixed_clock) {
        if (profile.pixel_numerator == uvec2(0u)
            || experiment_ge(profile.pixel_numerator, uvec2(500000001u, 0u)))
            return false;
        numerator = profile.carrier_ticks;
        if (!experiment_multiply_checked(profile.pixel_numerator, uvec2(100000u, 0u), denominator))
            return false;
    } else {
        if (profile.pixel_numerator == uvec2(0u) || profile.pixel_denominator == uvec2(0u)
            || experiment_ge(profile.pixel_numerator, uvec2(16777217u, 0u))
            || experiment_ge(profile.pixel_denominator, uvec2(16777217u, 0u)))
            return false;
        uvec2 ratio_limit;
        if (!experiment_multiply_checked(profile.pixel_denominator, uvec2(500u, 0u), ratio_limit)
            || (experiment_ge(profile.pixel_numerator, ratio_limit)
                && profile.pixel_numerator != ratio_limit))
            return false;
        numerator = profile.pixel_denominator;
        denominator = profile.pixel_numerator;
    }
    if (profile.carrier_ticks == uvec2(0u) && !override_carrier) {
        numerator = uvec2(0u);
        denominator = uvec2(1u, 0u);
        return true;
    }
    if (profile.carrier_ticks == uvec2(0u) && !(profile.fixed_clock && override_carrier))
        return false;
    if (!override_carrier)
        return true;
    uvec2 receiver_ticks;
    if (!experiment_receiver_ticks(receiver, receiver_ticks))
        return false;
    if (profile.fixed_clock) {
        numerator = receiver_ticks;
        return true;
    }
    if (receiver_ticks == profile.carrier_ticks)
        return true;
    uvec2 a = receiver_ticks;
    uvec2 b = numerator;
    uvec2 c = profile.carrier_ticks;
    uvec2 d = denominator;
    experiment_cancel(a, c);
    experiment_cancel(a, d);
    experiment_cancel(b, c);
    experiment_cancel(b, d);
    return experiment_multiply_checked(a, b, numerator)
        && experiment_multiply_checked(c, d, denominator);
}

float experiment_profile_phase(int mode, float height, uint frame_count, float field_odd,
                               float offset, vec3 receiver)
{
    if (mode == 0)
        return experiment_field_phase_offset(uvec2(0u), uvec2(0u), uvec2(0u), uvec2(1u, 0u),
                                             0u, false, offset);
    ExperimentProfile profile;
    if (!experiment_profile(mode, height, profile))
        return uintBitsToFloat(0x7fc00000u);
    uvec2 numerator;
    uvec2 denominator;
    if (!experiment_carrier_ratio(profile, receiver, numerator, denominator))
        return uintBitsToFloat(0x7fc00000u);
    bool first_odd = profile.first_odd != (field_odd > 0.5);
    return experiment_field_phase_offset(profile.even_clocks, profile.odd_clocks,
                                         numerator, denominator, frame_count, first_odd, offset);
}
