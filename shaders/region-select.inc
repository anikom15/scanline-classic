float region_resolve_525(float region_override)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (region_override < 0.0 || region_override > 3.0
        || region_override != floor(region_override))
        return invalid;
    if (region_override > 0.5)
        return region_override - 1.0;
#ifdef OPTION_DEFAULT_REGION_525
    if (OPTION_DEFAULT_REGION_525 < 0 || OPTION_DEFAULT_REGION_525 > 2)
        return invalid;
    return float(OPTION_DEFAULT_REGION_525);
#else
    return 0.0;
#endif
}

float region_resolve_625(float region_override)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (region_override < 0.0 || region_override > 6.0
        || region_override != floor(region_override))
        return invalid;
    if (region_override > 0.5)
        return region_override - 1.0;
#ifdef OPTION_DEFAULT_REGION_625
    if (OPTION_DEFAULT_REGION_625 < 0 || OPTION_DEFAULT_REGION_625 > 5)
        return invalid;
    return float(OPTION_DEFAULT_REGION_625);
#else
    return 0.0;
#endif
}

// A negative mode means that the display follows the system carrier.
float region_display_carrier_mode(float original_fps, float region_525, float region_625)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (!(original_fps > 0.0) || isinf(original_fps))
        return invalid;
    if (original_fps > 55.0) {
        float region = region_resolve_525(region_525);
        if (!(region >= 0.0 && region <= 2.0 && region == floor(region)))
            return invalid;
        return region == 2.0 ? 3.0 : -1.0;
    }
    float region = region_resolve_625(region_625);
    if (!(region >= 0.0 && region <= 5.0 && region == floor(region)))
        return invalid;
    return region == 4.0 ? 6.0 : -1.0;
}

float region_display_pal(float system_pal, float original_fps, float region_525)
{
    if (original_fps > 55.0) {
        float region = region_resolve_525(region_525);
        if (!(region >= 0.0 && region <= 2.0 && region == floor(region)))
            return uintBitsToFloat(0x7fc00000u);
        if (region == 2.0)
            return 1.0;
    }
    return system_pal;
}

float region_default_decoder_setup(float original_fps, float region_select_525)
{
    if (!(original_fps > 0.0) || isinf(original_fps))
        return uintBitsToFloat(0x7fc00000u);
    if (original_fps > 55.0) {
        float region = region_resolve_525(region_select_525);
        if (region < 0.0 || region > 2.0 || region != floor(region))
            return uintBitsToFloat(0x7fc00000u);
        return region < 0.5 ? 0.0 : 1.0;
    }
    return 0.0;
}

float region_resolve_decoder_setup(float setup, float original_fps, float region_select_525)
{
    return setup < 0.5
        ? region_default_decoder_setup(original_fps, region_select_525)
        : setup - 1.0;
}

float region_resolve_encoder_setup(float setup, float original_fps, float region_select_525)
{
    return setup < 0.5
        ? region_default_decoder_setup(original_fps, region_select_525)
        : setup - 1.0;
}

float region_resolve_colorimetry(float preset, float original_fps, float region_select_525)
{
    if (preset > 0.5)
        return preset - 1.0;
    if (!(original_fps > 0.0) || isinf(original_fps))
        return uintBitsToFloat(0x7fc00000u);
    if (original_fps > 55.0) {
        float region = region_resolve_525(region_select_525);
        if (region < 0.0 || region > 2.0 || region != floor(region))
            return uintBitsToFloat(0x7fc00000u);
        return region < 0.5 ? 2.0 : 1.0;
    }
    return 3.0;
}
