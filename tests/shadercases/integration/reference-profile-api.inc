#include "timing-profile-reference.inc"

// Test-only adapters from generated integer profile data to the FP64 oracle.
double reference_profile_pixel_clock_exact_hz(int mode)
{
    return packDouble2x32(timing_profile_pixel_clock_exact_bits(mode));
}

double reference_profile_subcarrier_ticks(int mode)
{
    uvec2 ticks;
    if (!timing_profile_subcarrier_ticks_parts(mode, ticks))
        return double(uintBitsToFloat(0x7fc00000u));
    return double(ticks.y) * 4294967296.0lf + double(ticks.x);
}

dvec2 reference_profile_pixel_ratio(int mode)
{
    uvec4 components = timing_profile_pixel_ratio_components(mode);
    if (components.x == 0u)
        return dvec2(double(components.y), double(components.z));
    if (components.x == 1u)
        return dvec2(0.0lf, double(components.z));
    if (components.x == 2u)
        return dvec2(-1.0lf, 1.0lf);
    return dvec2(double(uintBitsToFloat(0x7fc00000u)));
}
