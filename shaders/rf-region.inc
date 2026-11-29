vec2 rf_region_upper_parameters(float original_fps, float region_select_625)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (!(original_fps > 0.0) || isinf(original_fps))
        return vec2(invalid, invalid);
    if (original_fps > 55.0)
        return vec2(4.2, 0.55);
    float region = region_resolve_625(region_select_625);
    if (region < 0.0 || region > 5.0 || region != floor(region))
        return vec2(invalid, invalid);
    if (region < 0.5)
        return vec2(5.0, 1.066);
    if (region < 1.5)
        return vec2(5.5, 1.25);
    if (region < 3.5)
        return vec2(5.0, 1.066);
    if (region < 4.5)
        return vec2(4.2, 0.55);
    return vec2(6.0, 0.57);
}

vec2 iq_rf_upper_parameters(float original_fps)
{
    if (global.IQ_RF_REGION_MODE > 0.5)
        return vec2(global.IQ_RF_UPPER_BANDWIDTH, global.IQ_RF_UPPER_ROLLOFF);
    vec2 region_values = rf_region_upper_parameters(original_fps, global.REGION_SELECT_625);
    return region_values;
}
