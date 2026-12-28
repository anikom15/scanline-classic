#version 450

// Filename: frameh.slang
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
// Horizontal frame storage
// ------------------------
// Maps active raster data into a framed field buffer.
//
// The output is a clock-domain field: line lengths follow the timing profile,
// active source texels are held for `ClockFactor` clock samples, and
// blanking remains at 1-sample clock resolution. The linear stream is packed
// horizontally using the data-length-derived power-of-two width, regardless
// of the physical texture dimensions. RGB stores the sample and A is 1.
// The data grid stays anchored to geometry / line carry; any field-dependent
// timebase phase is reconstructed downstream from the contract API rather than
// baked into the storage placement or a texture-carried metadata payload.

#pragma name FrameH
#pragma format R16G16B16A16_SFLOAT


#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"

#include "include/common.inc"
#include "include/frameh-state.inc"
#include "include/raster-mapping.inc"
#include "include/cfetch-timing.inc"
#include "include/timing-properties.inc"
#include "include/contract-storage-api.inc"
#include "include/timing-selection.inc"

#pragma parameter TIMING_SEND_ENABLE "Use timing send (prototype)" 0.0 0.0 1.0 1.0
#pragma parameter DEBUG_FRAME_HEADER " —— Debug Frame —— " 0.0 0.0 0.0 0.0
#pragma parameter DEBUG_FRAME_ACTIVE "Show active content" 1.0 0.0 1.0 1.0
#pragma parameter DEBUG_FRAME_BLANKING "Show frame blanking (yellow)" 0.0 0.0 1.0 1.0
#pragma parameter DEBUG_FRAME_PADDING "Show padding (magenta)" 0.0 0.0 1.0 1.0

#define TIMING_PROFILE_MODE vTimingProfileMode

#ifdef OPTION_DEBUG
#endif  // OPTION_DEBUG

// Push constants
layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    uint FrameCount;
    float OriginalFPS;
    float PHASE_ZERO;
    float FIELD_ODD;
    float BLANKING_COLOR_R;
    float BLANKING_COLOR_G;
    float BLANKING_COLOR_B;

#ifdef OPTION_DEBUG
    float DEBUG_FRAME_ACTIVE;
    float DEBUG_FRAME_BLANKING;
    float DEBUG_FRAME_PADDING;
#endif  // OPTION_DEBUG

    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float TIMING_MODE;
    float TIMING_PROFILE;
    float TIMING_SEND_ENABLE;
} config;

#define FieldCount config.FrameCount

#ifdef OPTION_DEBUG
#define DEBUG_FRAME_ACTIVE config.DEBUG_FRAME_ACTIVE
#define DEBUG_FRAME_BLANKING config.DEBUG_FRAME_BLANKING
#define DEBUG_FRAME_PADDING config.DEBUG_FRAME_PADDING
#endif  // OPTION_DEBUG

#define V_FREQ timing_profile_v_freq(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, FIELD_ODD, 59.94)
#define PHASE_ZERO (config.PHASE_ZERO + timing_profile_initial_phase(TIMING_PROFILE_MODE, 0.0))
#define FIELD_ODD config.FIELD_ODD

#define BLANKING_COLOR vec3(config.BLANKING_COLOR_R, config.BLANKING_COLOR_G, config.BLANKING_COLOR_B)

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out FrameHState vFrameH;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    if (config.TIMING_SEND_ENABLE > 0.5) {
        vFrameH = frameh_legacy_state(-1, config.OriginalSize.xy, config.FrameCount, FIELD_ODD);
    } else {
        // Legacy path: presets without a timing send select and compute locally.
        int mode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy,
            config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
        vFrameH = frameh_legacy_state(mode, config.OriginalSize.xy, config.FrameCount, FIELD_ODD);
        vFrameH.texture_fits *= contract_pixel_texture_fits(config.OutputSize.xy,
            vFrameH.data_length, vFrameH.packed_width) ? 1.0 : 0.0;
    }
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in FrameHState vFrameH;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;
layout(set = 0, binding = 3) uniform sampler2D Original;

FrameHState frameh;
#define FrameWidth frameh.width
#define FrameHeight frameh.height
#define IsInterlaced frameh.interlaced
#define Field frameh.field
#define ClocksPerLine frameh.clocks
#define ClockFactor frameh.factor
#define PackedWidth frameh.packed_width
#define DataLength frameh.data_length
#define TextureFits frameh.texture_fits
#define ActivePlacement frameh.placement
#define vTimingProfileMode frameh.mode
#define vRasterPattern frameh.pattern
#define vRasterExceptions frameh.exceptions

// The send is the immediately preceding pass; non-prototype presets keep the
// legacy state produced in the vertex shader.
FrameHState frameh_read_state()
{
    FrameHState state = vFrameH;
    if (config.TIMING_SEND_ENABLE <= 0.5)
        return state;
    if (config.SourceSize.x < CFETCH_TIMING_1015_WIDTH
        || config.SourceSize.y != CFETCH_TIMING_HEIGHT) {
        state.texture_fits = 0.0;
        return state;
    }
    vec4 timing_header = texelFetch(Source, ivec2(0, 0), 0);
    vec4 timing_layout = texelFetch(Source, ivec2(5, 0), 0);
    if (!cfetch_timing_valid(config.SourceSize.xy, timing_header.x, timing_layout)) {
        state.texture_fits = 0.0;
        return state;
    }
    vec4 geometry = cfetch_timing_frame_geometry(Source);
    vec4 storage = cfetch_timing_frame_storage(Source);
    vec4 placement = cfetch_timing_active_placement(Source);
    vec4 pattern = cfetch_timing_raster_pattern(Source);
    state = cfetch_timing_frameh_state(timing_header.x, timing_header, geometry,
        storage, placement, pattern, timing_layout);
    if (state.exceptions.y < 0 || state.exceptions.y > 1
        || (state.exceptions.y == 1 && state.exceptions.x < 0)) {
        state.texture_fits = 0.0;
    } else if (state.exceptions.y == 1) {
        TIMING_RASTER_EXCEPTIONS[0] = cfetch_timing_exception(
            Source, timing_header.x, 1,
            timing_header.x == CFETCH_TIMING_VERSION_1015 ? 6 : int(timing_layout.y), 0);
        state.exceptions = ivec2(0, 1);
    }
    state.texture_fits *= contract_pixel_texture_fits(
        config.OutputSize.xy, state.data_length, state.packed_width) ? 1.0 : 0.0;
    return state;
}

float current_field_parity()
{
    return (IsInterlaced > 0.5) ? Field : 0.0;
}

// Map output clock/line coordinates to source texel coordinates. Return false
// and (-1,-1) outside active video; interlaced lines select the current field.
bool sample_maps_to_active_time(
    float output_x,
    float output_y,
    out vec2 source_sample_pos)
{
    float field_parity = current_field_parity();

    float line_index = floor(output_y);
    int line_index_int = int(line_index);
    int clock_factor_int = max(int(floor(ClockFactor + 0.5)), 1);
    float clock_factor = float(clock_factor_int);
    float active_left = ActivePlacement.x;
    if (ActivePlacement.w > 0.5) {
        float line_width = raster_pixel_line_range(
            FrameWidth, vRasterPattern, vRasterExceptions, line_index).y;
        active_left = timing_profile_active_left(TIMING_PROFILE_MODE, line_width, config.OriginalSize.x,
            clock_factor, active_left);
    }

    // Keep the wrapped line-carry in integer clock space so the storage grid
    // stays field-stable and does not drift across wrap boundaries when
    // `line_index` grows. Field/timebase phase is reconstructed downstream via
    // the contract helpers and is intentionally not baked into `source_x`.
    int phase_step_clocks_int = int(floor(ClocksPerLine + 0.5)) % clock_factor_int;
    int row_phase_clocks_int = (line_index_int * phase_step_clocks_int) % clock_factor_int;
    float phase_clocks = TIMING_PROFILE_MODE == 0 ? float(row_phase_clocks_int) : 0.0;

    // Output samples live directly in the pixel-clock domain. Active source
    // texels are held for `ClockFactor` clocks, while blanking remains at the
    // native 1-clock resolution.
    float source_x = (output_x - active_left - phase_clocks) / clock_factor;

    bool in_active_y = line_index >= ActivePlacement.y && line_index < ActivePlacement.y + ActivePlacement.z;
    if (!in_active_y) {
        source_sample_pos = vec2(-1.0);
        return false;
    }

    bool in_active_x = source_x >= 0.0 && source_x < config.OriginalSize.x;
    if (!in_active_x) {
        source_sample_pos = vec2(-1.0);
        return false;
    }

    float active_y = line_index - ActivePlacement.y;
    float source_y = (IsInterlaced > 0.5) ? (active_y * 2.0 + field_parity) : active_y;
    source_sample_pos = vec2(source_x, source_y);
    return true;
}

// Fetch source texel coordinates, returning BLANKING_COLOR outside the image.
vec3 fetch_source_sample(float source_x, float source_y)
{
    if (source_x < 0.0 || source_x >= config.OriginalSize.x ||
        source_y < 0.0 || source_y >= config.OriginalSize.y) {
        return BLANKING_COLOR;
    }

    vec2 texel = vec2(source_x + 0.5, source_y + 0.5) * config.OriginalSize.zw;
    return texture(Original, texel).rgb;
}

vec3 sample_active_content(vec2 source_sample_pos)
{
    float source_x = floor(source_sample_pos.x);
    float source_y = floor(source_sample_pos.y);
    return fetch_source_sample(source_x, source_y);
}

void main()
{
    frameh = frameh_read_state();
    float output_x = floor(vTexCoord.x * config.OutputSize.x);
    float output_y = floor(vTexCoord.y * config.OutputSize.y);

    if (TextureFits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    float sample_index = output_y * PackedWidth + output_x;
    bool in_frame = output_x < PackedWidth && sample_index < DataLength;
    if (!in_frame) {
#ifdef OPTION_DEBUG
        if (DEBUG_FRAME_PADDING > 0.5) {
            FragColor = vec4(vec3(1.0, 0.0, 1.0) * 0.5, 0.0);
        } else {
            FragColor = vec4(0.0);
        }
#else
        FragColor = vec4(0.0);
#endif  // OPTION_DEBUG
        return;
    }

    vec2 raster = raster_pixel_position(
        FrameWidth, vRasterPattern, vRasterExceptions, sample_index);
    vec2 source_sample_pos;
    bool in_active = sample_maps_to_active_time(raster.x, raster.y, source_sample_pos);

    vec3 color = in_active ? sample_active_content(source_sample_pos) : BLANKING_COLOR;

#ifdef OPTION_DEBUG
    if (!in_active && in_frame && DEBUG_FRAME_BLANKING > 0.5) {
        color = vec3(1.0, 1.0, 0.0) * 0.5;
    } else if (!in_frame && DEBUG_FRAME_PADDING > 0.5) {
        color = vec3(1.0, 0.0, 1.0) * 0.5;
    }
#endif  // OPTION_DEBUG

    FragColor = vec4(color, 1.0);
}
