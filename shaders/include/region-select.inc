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

// Parameters shared by the helpers below:
//   - `line_standard`: 525.0 or 625.0 from timing_profile_line_standard()
//   - `region_525`, `region_625`: region menu values accepted by
//     region_resolve_525/625

// Returns 1.0 when the system carrier is within 1 kHz of the receiver region's
// nominal carrier, otherwise 0.0. Color lock is approximated this way rather
// than from a sampled color burst.
//
// Parameters:
//   - `system_hz`: non-negative system subcarrier frequency, zero when disabled
//   - `line_standard`: timing line standard
//   - `region_525`: 525-line region menu value
//   - `region_625`: 625-line region menu value
//
// Returns: the lock flag, or NaN for invalid inputs.
float region_color_lock(float system_hz, float line_standard, float region_525, float region_625)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (!(system_hz >= 0.0) || isinf(system_hz))
        return invalid;
    float nominal_hz;
    if (line_standard == 525.0) {
        float region = region_resolve_525(region_525);
        if (!(region >= 0.0 && region <= 2.0 && region == floor(region)))
            return invalid;
        nominal_hz = region == 2.0 ? 3575611.0 : 3579545.0;
    } else if (line_standard == 625.0) {
        float region = region_resolve_625(region_625);
        if (!(region >= 0.0 && region <= 5.0 && region == floor(region)))
            return invalid;
        nominal_hz = region == 4.0 ? 3582056.25 : 4433618.75;
    } else {
        return invalid;
    }
    return system_hz > 0.0 && abs(system_hz - nominal_hz) <= 1000.0 ? 1.0 : 0.0;
}

// Returns the decoder PAL selection, which 525-line region 2 (PAL-M) forces on.
//
// Parameters:
//   - `system_pal`: PAL selection of the system signal
//   - `line_standard`: timing line standard
//   - `region_525`: 525-line region menu value, ignored for 625 lines
//
// Returns: 1.0 for PAL-M, otherwise `system_pal`; NaN for invalid inputs.
float region_display_pal(float system_pal, float line_standard, float region_525)
{
    if (line_standard == 625.0)
        return system_pal;
    float region = region_resolve_525(region_525);
    if (line_standard != 525.0
        || !(region >= 0.0 && region <= 2.0 && region == floor(region)))
        return uintBitsToFloat(0x7fc00000u);
    return region == 2.0 ? 1.0 : system_pal;
}

// Returns the regional setup default. Only NTSC-M uses setup; NTSC-J, PAL-M and
// 625-line regions do not.
//
// Parameters:
//   - `line_standard`: timing line standard
//   - `region_select_525`: 525-line region menu value
//
// Returns: 1.0 with setup, 0.0 without, or NaN for invalid inputs.
float region_default_decoder_setup(float line_standard, float region_select_525)
{
    if (line_standard == 625.0)
        return 0.0;
    float region = region_resolve_525(region_select_525);
    if (line_standard != 525.0
        || !(region >= 0.0 && region <= 2.0 && region == floor(region)))
        return uintBitsToFloat(0x7fc00000u);
    return region == 1.0 ? 1.0 : 0.0;
}

// Resolves the decoder setup menu selection.
//
// Parameters:
//   - `setup`: menu value; zero selects the regional default, positive values
//     map to zero-based IDs without range checking
//   - `line_standard`: timing line standard
//   - `region_select_525`: 525-line region menu value
//
// Returns: the setup ID, or NaN when the regional default is invalid.
float region_resolve_decoder_setup(float setup, float line_standard, float region_select_525)
{
    return setup < 0.5
        ? region_default_decoder_setup(line_standard, region_select_525)
        : setup - 1.0;
}

// Resolves the encoder setup menu selection.
//
// Parameters:
//   - `setup`: menu value; zero selects the regional default, positive values
//     map to zero-based IDs without range checking
//   - `line_standard`: timing line standard
//   - `region_select_525`: 525-line region menu value
//
// Returns: the setup ID, or NaN when the regional default is invalid.
float region_resolve_encoder_setup(float setup, float line_standard, float region_select_525)
{
    return setup < 0.5
        ? region_default_decoder_setup(line_standard, region_select_525)
        : setup - 1.0;
}

// Resolves the colorimetry menu selection.
//
// Parameters:
//   - `preset`: menu value; zero selects the regional default, positive values
//     map to zero-based IDs without range checking
//   - `line_standard`: timing line standard
//   - `region_select_525`: 525-line region menu value
//
// Returns: the colorimetry ID, or NaN when the regional default is invalid.
float region_resolve_colorimetry(float preset, float line_standard, float region_select_525)
{
    if (preset > 0.5)
        return preset - 1.0;
    if (line_standard == 625.0)
        return 3.0;
    float region = region_resolve_525(region_select_525);
    if (line_standard != 525.0
        || !(region >= 0.0 && region <= 2.0 && region == floor(region)))
        return uintBitsToFloat(0x7fc00000u);
    return region == 0.0 ? 2.0 : 1.0;
}

// Selects the display conversion weight for a line standard.
//
// Parameters:
//   - `line_standard`: timing line standard
//   - `weight_525`: weight for 525-line timing
//   - `weight_625`: weight for 625-line timing
//
// Returns: the selected weight, or NaN for an invalid line standard.
float region_resolve_conversion_weight(float line_standard, float weight_525, float weight_625)
{
    if (line_standard == 525.0)
        return weight_525;
    return line_standard == 625.0 ? weight_625 : uintBitsToFloat(0x7fc00000u);
}

#endif  // REGION_SELECT_INC
