// Filename: display-colorimetry.inc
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
//

#include "region-select.inc"
#include "timing-selection.inc"
#include "timing-line-standard.inc"

#ifndef DISPLAY_COLORIMETRY_INC
#define DISPLAY_COLORIMETRY_INC

// Colorimetry selection for display passes that do not read the Timing send.
// `line_standard` is 525.0 or 625.0; `preset` is the zero-based colorimetry ID.
// Either is NaN when the timing or region selection is invalid.
struct DisplayColorimetry {
    float line_standard;
    float preset;
};

// Selects the timing mode and resolves the colorimetry that follows from it.
//
// Parameters:
//   - `preset_menu`: colorimetry menu value; zero selects the regional default
//   - `profile_id`: TIMING_PROFILE menu value
//   - `original_size`: source image dimensions
//   - `original_fps`: source frame rate, read only by timing selection
//   - `region_525`: 525-line region menu value
//   - `region_625`: 625-line region menu value
//   - `timing_mode`: TIMING_MODE menu value
//
// Returns: the line standard and colorimetry ID.
DisplayColorimetry display_colorimetry(float preset_menu, float profile_id,
    vec2 original_size, float original_fps, float region_525, float region_625,
    float timing_mode)
{
    int mode = timing_profile_select(profile_id, original_size, original_fps,
        region_525, region_625, timing_mode);
    DisplayColorimetry result;
    result.line_standard = timing_profile_line_standard(mode);
    result.preset = region_resolve_colorimetry(preset_menu, result.line_standard, region_525);
    return result;
}

#endif  // DISPLAY_COLORIMETRY_INC
