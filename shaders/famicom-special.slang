#version 450

// Filename: famicom-special.slang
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
//
// Outputs a Famicom video output waveform for timing profile 7

#pragma name FamicomSpecial
#pragma format R16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/fbe-sys-encode-noise-cv.inc"

#include "include/famicom-waveform.inc"
#include "include/timing-selection.inc"
#include "include/diagnostic.inc"

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    float OriginalFPS;
    uint FrameCount;
    float FIELD_ODD;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float TIMING_PROFILE;
    float CV_DIFFERENTIAL_GAIN;
    float CV_DIFFERENTIAL_PHASE;
} config;

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
layout(location = 1) flat out float FrameWidth;
layout(location = 2) flat out float DataLength;
layout(location = 3) flat out float StorageWidth;
layout(location = 4) flat out float TextureFits;
layout(location = 5) flat out vec4 ActiveRect;
layout(location = 6) flat out vec3 SyncPattern;
layout(location = 7) flat out uvec2 PhaseState;
layout(location = 8) flat out vec4 vRasterPattern;
layout(location = 9) flat out ivec2 vRasterException;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    int mode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy,
        config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    if (mode < 0) {
        TextureFits = 0.0;
        return;
    }
    FamicomRaster raster = famicom_raster_state(mode, config.OriginalSize.xy, config.SourceSize.xy,
        config.OutputSize.xy, config.FrameCount, config.FIELD_ODD);
    FamicomFrame frame = famicom_frame(mode, config.OriginalSize.x, raster,
        config.FrameCount, config.FIELD_ODD);
    FrameWidth = raster.frame_width;
    DataLength = raster.data_length;
    StorageWidth = raster.storage_width;
    TextureFits = raster.texture_fits;
    ActiveRect = frame.active_rect;
    SyncPattern = frame.sync_pattern;
    PhaseState = uvec2(frame.field_step, frame.pal ? 1u : 0u);
    vRasterPattern = raster.pattern;
    vRasterException = raster.exception;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float FrameWidth;
layout(location = 2) flat in float DataLength;
layout(location = 3) flat in float StorageWidth;
layout(location = 4) flat in float TextureFits;
layout(location = 5) flat in vec4 ActiveRect;
layout(location = 6) flat in vec3 SyncPattern;
layout(location = 7) flat in uvec2 PhaseState;
layout(location = 8) flat in vec4 vRasterPattern;
layout(location = 9) flat in ivec2 vRasterException;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    if (TextureFits < 0.5) {
        FragColor = diagnostic_luma(1.0);
        return;
    }

    vec2 output_pos = floor(vTexCoord * config.OutputSize.xy);
    float sample_index = output_pos.y * StorageWidth + output_pos.x;
    if (output_pos.x >= StorageWidth || sample_index >= DataLength) {
        FragColor = vec4(0.0);
        return;
    }

    vec2 position = raster_pixel_position(
        FrameWidth, vRasterPattern, vRasterException, sample_index);
    FamicomFrame frame = FamicomFrame(ActiveRect, SyncPattern, PhaseState.x, PhaseState.y != 0u);
    // Samples are packed in line order, so neighbors in time have adjacent indices.
    float neighbor_index = max(sample_index
        + float(famicom_neighbor_offset(config.CV_DIFFERENTIAL_PHASE)), 0.0);
    vec2 neighbor_pos = vec2(mod(neighbor_index, StorageWidth), floor(neighbor_index / StorageWidth));
    float voltage = famicom_sample_voltage(frame, position, uint(sample_index),
        texelFetch(Source, ivec2(output_pos), 0).rgb,
        texelFetch(Source, ivec2(neighbor_pos), 0).rgb,
        config.CV_DIFFERENTIAL_GAIN / 100.0, config.CV_DIFFERENTIAL_PHASE);
    FragColor = vec4(voltage, 0.0, 0.0, 1.0);
}
