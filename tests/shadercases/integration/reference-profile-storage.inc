// Test-only binary64 oracle for profile storage arithmetic.
float reference_profile_storage_length(
    int mode, float height, uint frame_count, float field_odd,
    double width, float legacy)
{
    if (mode == 0)
        return ceil(legacy);

    uvec2 clock_bits;
    uvec2 scale_bits;
    if (!timing_profile_storage_factors_bits(
            mode, height, frame_count, field_odd, clock_bits, scale_bits))
        return uintBitsToFloat(0x7fc00000u);

    double clocks = packDouble2x32(clock_bits);
    double scale = packDouble2x32(scale_bits);
    precise double samples = clocks * width / scale;
    return float(ceil(samples));
}
