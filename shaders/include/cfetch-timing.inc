// Filename: cfetch-timing.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.

// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#include "frameh-state.inc"

#ifndef CFETCH_TIMING_INC
#define CFETCH_TIMING_INC

// Exact compatibility texture width required by a version-1015 timing send.
#define CFETCH_TIMING_1015_WIDTH 11.0
// Fixed payload record count before the variable exception tail in version 1016.
#define CFETCH_TIMING_1016_RECORD_COUNT 11.0
// Exact texture height required by a valid timing send.
#define CFETCH_TIMING_HEIGHT 1.0
// Compatibility timing payload version accepted by the public fetch API.
#define CFETCH_TIMING_VERSION_1015 1015.0
// Canonical timing payload version produced by the migrated fetch API.
#define CFETCH_TIMING_VERSION_1016 1016.0

// Returns true only for a valid version-1015 or version-1016 timing texture.
// Callers may skip this check only at a documented boundary that already
// validated the texture and guarantee the precondition in its contract.
//
// Parameters:
//   - `size`: actual timing texture dimensions
//   - `version`: version read after checking the minimum texture dimensions
//   - `exception_header`: record 5 for version 1016
//
// Returns: true for a valid timing texture, false otherwise.
bool cfetch_timing_valid(vec2 size, float version, vec4 exception_header)
{
    if (size.x < CFETCH_TIMING_1015_WIDTH || size.y != CFETCH_TIMING_HEIGHT)
        return false;
    if (version == CFETCH_TIMING_VERSION_1015)
        return size.x == CFETCH_TIMING_1015_WIDTH;
    if (version != CFETCH_TIMING_VERSION_1016)
        return false;
    float count = exception_header.x;
    float offset = exception_header.y;
    return count >= 0.0
        && floor(count) == count
        && offset == CFETCH_TIMING_1016_RECORD_COUNT
        && size.x >= CFETCH_TIMING_1016_RECORD_COUNT + count;
}

// Returns the payload version for a caller-validated timing texture.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: 1015.0 for the compatibility payload or 1016.0 for the canonical
//   payload.
float cfetch_timing_version(sampler2D timing)
{
    return texelFetch(timing, ivec2(0, 0), 0).x;
}

// Returns version, mode, frame width and field height from a validated texture.
vec4 cfetch_timing_header(sampler2D timing)
{
    return texelFetch(timing, ivec2(0, 0), 0);
}

// Returns interlace, field, clock width and clock factor from a validated texture.
vec4 cfetch_timing_frame_geometry(sampler2D timing)
{
    return texelFetch(timing, ivec2(1, 0), 0);
}

// Returns packed width, data length, fit flag and full height.
vec4 cfetch_timing_frame_storage(sampler2D timing)
{
    return texelFetch(timing, ivec2(2, 0), 0);
}

// Returns active left, top, height and line-tracking state.
vec4 cfetch_timing_active_placement(sampler2D timing)
{
    return texelFetch(timing, ivec2(3, 0), 0);
}

// Returns the raster line pattern and field-line count.
vec4 cfetch_timing_raster_pattern(sampler2D timing)
{
    return texelFetch(timing, ivec2(4, 0), 0);
}

// Returns version-specific exception metadata and horizontal/vertical sync.
vec4 cfetch_timing_exception_layout(sampler2D timing)
{
    return texelFetch(timing, ivec2(5, 0), 0);
}

// Returns horizontal and vertical sync dimensions.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: horizontal sync in x and vertical sync in y.
vec2 cfetch_timing_sync_dimensions(sampler2D timing)
{
    return texelFetch(timing, ivec2(5, 0), 0).zw;
}

// Returns the first raster exception pair in the timing payload.
//
// Parameters:
//   - `timing`: validated timing texture
//   - `version`: version from that validated texture
//
// Returns: exception line in x and clock delta in y, or zero when absent.
ivec2 cfetch_timing_raster_exception(sampler2D timing, float version)
{
    if (version == CFETCH_TIMING_VERSION_1015 && texelFetch(timing, ivec2(5, 0), 0).y >= 1.0)
        return ivec2(texelFetch(timing, ivec2(6, 0), 0).xy);
    if (version == CFETCH_TIMING_VERSION_1016 && texelFetch(timing, ivec2(5, 0), 0).x >= 1.0)
        return ivec2(texelFetch(timing, ivec2(11, 0), 0).xy);
    return ivec2(0);
}

// Returns the number of actual raster exceptions in the timing payload.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: number of raster exception records. Version 1015 supplies at most
//   one; version 1016 supplies the complete selected-descriptor catalog.
int cfetch_timing_exception_count(sampler2D timing, float version)
{
    if (version == CFETCH_TIMING_VERSION_1015)
        return int(texelFetch(timing, ivec2(5, 0), 0).y);
    if (version == CFETCH_TIMING_VERSION_1016)
        return int(texelFetch(timing, ivec2(5, 0), 0).x);
    return 0;
}

// Returns the texel offset of the first raster exception record.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: first exception texel offset, 6 for version 1015 or 11 for
//   version 1016. Invalid payloads return -1.
int cfetch_timing_exception_offset(float version)
{
    if (version == CFETCH_TIMING_VERSION_1015)
        return 6;
    if (version == CFETCH_TIMING_VERSION_1016)
        return 11;
    return -1;
}

// Returns one raster exception record.
//
// Parameters:
//   - `timing`: validated timing texture
//   - `index`: zero-based exception index
//
// Returns: exception line in x and clock delta in y.
//
// Precondition: `index` is within `[0, cfetch_timing_exception_count(timing))`.
ivec2 cfetch_timing_exception(sampler2D timing, float version, int count, int offset, int index)
{
    if (version == CFETCH_TIMING_VERSION_1015)
        return index == 0 ? ivec2(texelFetch(timing, ivec2(6, 0), 0).xy) : ivec2(0);
    if (version == CFETCH_TIMING_VERSION_1016) {
        if (index < 0 || index >= count || offset != int(CFETCH_TIMING_1016_RECORD_COUNT))
            return ivec2(0);
        return ivec2(texelFetch(timing, ivec2(offset + index, 0), 0).xy);
    }
    return ivec2(0);
}

// Checks whether a validated 1016 texture has room for the optional Famicom
// state immediately after its exception tail. This checks capacity only.
bool cfetch_timing_famicom_available(vec2 size, float version, int count)
{
    return version == CFETCH_TIMING_VERSION_1016 && count >= 0
        && size.y == CFETCH_TIMING_HEIGHT
        && size.x >= CFETCH_TIMING_1016_RECORD_COUNT + float(count) + 1.0;
}

// Returns exact carrier numerator, denominator and even/odd field clocks.
// The caller must establish cfetch_timing_famicom_available first and reject
// zero numerator or denominator before using this state.
uvec4 cfetch_timing_famicom_state(sampler2D timing, int count)
{
    return uvec4(texelFetch(timing, ivec2(int(CFETCH_TIMING_1016_RECORD_COUNT) + count, 0), 0));
}

// Returns the horizontal clamp porch end in the timing payload.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: clamp porch end in clock units.
float cfetch_timing_clamp_porch_end(sampler2D timing)
{
    return texelFetch(timing, ivec2(6, 0), 0).z;
}

// Returns the active beam top line in the timing payload.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: active beam top in field-line units.
float cfetch_timing_beam_active_top(sampler2D timing)
{
    return texelFetch(timing, ivec2(6, 0), 0).w;
}

// Returns the YC signal state.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: phase fraction in x, pixel rate in y Hz, subcarrier rate in z Hz,
//   and PAL selection in w.
vec4 cfetch_timing_yc_signal(sampler2D timing)
{
    return texelFetch(timing, ivec2(7, 0), 0);
}

// Returns the working/output sample geometry.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: working width in x, output width in y, output sample rate in z Hz,
//   and reserved zero in w.
vec4 cfetch_timing_sample_geometry(sampler2D timing)
{
    return texelFetch(timing, ivec2(8, 0), 0);
}

// Returns the working-domain frame width.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: working frame width in samples.
float cfetch_timing_working_width(sampler2D timing)
{
    return texelFetch(timing, ivec2(8, 0), 0).x;
}

// Returns the output-domain frame width.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: output frame width in samples.
float cfetch_timing_output_width(sampler2D timing)
{
    return texelFetch(timing, ivec2(8, 0), 0).y;
}

// Returns the output-domain sample rate.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: output sample rate in Hz.
float cfetch_timing_output_sample_rate(sampler2D timing)
{
    return texelFetch(timing, ivec2(8, 0), 0).z;
}

// Returns storage and working sample geometry.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: data length in x, packed width in y, working sample rate in z Hz,
//   and horizontal frequency in w Hz.
vec4 cfetch_timing_working_geometry(sampler2D timing)
{
    return texelFetch(timing, ivec2(9, 0), 0);
}

// Returns the horizontal line frequency.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: horizontal frequency in Hz.
float cfetch_timing_horizontal_frequency(sampler2D timing)
{
    return texelFetch(timing, ivec2(9, 0), 0).w;
}

// Returns field and subframe rates with validity flags.
//
// Parameters:
//   - `timing`: validated timing texture
//
// Returns: field rate in x Hz, subframe rate in y Hz, field validity in z,
//   and subframe validity in w.
vec4 cfetch_timing_field_rates(sampler2D timing)
{
    return texelFetch(timing, ivec2(10, 0), 0);
}

// Builds FrameH state from caller-fetched records. This function performs no
// texelFetch and does not call another cfetch function.
FrameHState cfetch_timing_frameh_state(float version, vec4 header, vec4 geometry,
    vec4 storage, vec4 placement, vec4 pattern, vec4 exception_header)
{
    FrameHState state;
    state.mode = int(header.y);
    state.width = header.z;
    state.height = header.w;
    state.interlaced = geometry.x;
    state.field = geometry.y;
    state.clocks = geometry.z;
    state.factor = geometry.w;
    state.packed_width = storage.x;
    state.data_length = storage.y;
    state.texture_fits = storage.z;
    state.full_height = storage.w;
    state.placement = placement;
    state.pattern = pattern;
    if (version == CFETCH_TIMING_VERSION_1015)
        state.exceptions = ivec2(exception_header.xy);
    else if (version == CFETCH_TIMING_VERSION_1016)
        state.exceptions = ivec2(0, int(exception_header.x));
    else
        state.exceptions = ivec2(-2, 0);
    return state;
}

#endif  // CFETCH_TIMING_INC
