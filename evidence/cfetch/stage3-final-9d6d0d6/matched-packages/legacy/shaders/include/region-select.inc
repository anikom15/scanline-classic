// Filename: region-select.inc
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

#ifndef REGION_SELECT_INC
#define REGION_SELECT_INC

// region_override is a one-based menu value; zero requests the configured default.
// Returns the zero-based 525-line region, or NaN for an invalid override/default.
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

// region_override is a one-based menu value; zero requests the configured default.
// Returns the zero-based 625-line region, or NaN for an invalid override/default.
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

// original_fps selects the 525/625 family; region arguments use the menu encoding
// accepted by region_resolve_525/625. Returns -1 to follow the system carrier;
// invalid timing or region selections return NaN.
float region_display_carrier_mode(float original_fps, float region_525, float region_625)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (!(original_fps > 0.0) || isinf(original_fps))
        return invalid;
    if (original_fps > 55.0) {
        float region = region_resolve_525(region_525);
        if (!(region >= 0.0 && region <= 2.0 && region == floor(region)))
            return invalid;
        return -1.0;
    }
    float region = region_resolve_625(region_625);
    if (!(region >= 0.0 && region <= 5.0 && region == floor(region)))
        return invalid;
    return -1.0;
}

// Color lock is approximated from the source frequency and the receiver's
// nominal regional carrier, rather than a sampled color burst.
float region_color_lock(float system_hz, float original_fps, float region_525, float region_625)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (!(system_hz >= 0.0) || isinf(system_hz) ||
        !(original_fps > 0.0) || isinf(original_fps))
        return invalid;
    float nominal_hz;
    if (original_fps > 55.0) {
        float region = region_resolve_525(region_525);
        if (!(region >= 0.0 && region <= 2.0 && region == floor(region)))
            return invalid;
        nominal_hz = region == 2.0 ? 3575611.0 : 3579545.0;
    } else {
        float region = region_resolve_625(region_625);
        if (!(region >= 0.0 && region <= 5.0 && region == floor(region)))
            return invalid;
        nominal_hz = region == 4.0 ? 3582056.25 : 4433618.75;
    }
    return system_hz > 0.0 && abs(system_hz - nominal_hz) <= 1000.0 ? 1.0 : 0.0;
}

// Returns system_pal unchanged except for 525-line region 2, which forces PAL.
// Invalid 525-line region selections return NaN; 625-line timing ignores the override.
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

// Only NTSC-M uses setup; NTSC-J, PAL-M, and 625-line regions do not.
// Invalid timing/region selections return NaN.
float region_default_decoder_setup(float original_fps, float region_select_525)
{
    if (!(original_fps > 0.0) || isinf(original_fps))
        return uintBitsToFloat(0x7fc00000u);
    if (original_fps > 55.0) {
        float region = region_resolve_525(region_select_525);
        if (region < 0.0 || region > 2.0 || region != floor(region))
            return uintBitsToFloat(0x7fc00000u);
        return region > 0.5 && region < 1.5 ? 1.0 : 0.0;
    }
    return 0.0;
}

// setup is an integer menu value: zero selects the regional default, and positive
// values map to zero-based IDs by subtracting one. Explicit values are not range-
// checked; automatic selection propagates NaN from invalid timing/region inputs.
float region_resolve_decoder_setup(float setup, float original_fps, float region_select_525)
{
    return setup < 0.5
        ? region_default_decoder_setup(original_fps, region_select_525)
        : setup - 1.0;
}

// setup is an integer menu value: zero selects the regional default, and positive
// values map to zero-based IDs by subtracting one. Explicit values are not range-
// checked; automatic selection propagates NaN from invalid timing/region inputs.
float region_resolve_encoder_setup(float setup, float original_fps, float region_select_525)
{
    return setup < 0.5
        ? region_default_decoder_setup(original_fps, region_select_525)
        : setup - 1.0;
}

// preset is an integer menu value: zero requests an automatic choice; positive
// values are one-based explicit choices mapped to zero-based IDs without range
// checking. Automatic mode returns the regional default or NaN for invalid inputs.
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

// Selects the display conversion weight for the source's 525/625-line family.
float region_resolve_conversion_weight(float original_fps, float weight_525, float weight_625)
{
    if (!(original_fps > 0.0) || isinf(original_fps))
        return uintBitsToFloat(0x7fc00000u);
    return original_fps > 55.0 ? weight_525 : weight_625;
}

#endif  // REGION_SELECT_INC
