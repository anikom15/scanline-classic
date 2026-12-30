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
// Outputs a Famicom video output waveform

#pragma name FamicomSpecial
#pragma format R16_SFLOAT

#pragma include_optional "../config/options.cfg"

#include "menus/parameters/daa-factory-region.inc"
#include "menus/parameters/maa-sys-timing.inc"
#include "menus/parameters/zzz-famicom.inc"

#include "include/famicom-raster.inc"
#include "include/signal-standard.inc"
#include "include/timing-properties.inc"
#include "include/contract-timing.inc"
#include "include/contract-phase.inc"
#include "include/timing-selection.inc"
#include "include/timing-carrier-data.inc"
#include "include/timing-field-rate.inc"
#define TIMING_PROFILE_MODE vTimingProfileMode

#pragma parameter DEBUG_PAL "Force PAL phase alternation (off, on)" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif

layout(push_constant) uniform Push
{
    vec4 OriginalSize;
    vec4 SourceSize;
    vec4 OutputSize;
    float OriginalFPS;
    uint FrameCount;
    float FIELD_ODD;
    float PHASE_ZERO;
    float TIMING_MODE;
    float REGION_SELECT_525;
    float REGION_SELECT_625;
    float TIMING_PROFILE;
#ifdef OPTION_DEBUG
    float DEBUG_PAL;
#endif
} config;

#ifdef OPTION_DEBUG
#define DEBUG_PAL_VALUE config.DEBUG_PAL
#else
#define DEBUG_PAL_VALUE 0.0
#endif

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
layout(location = 5) flat out float InitialPhase;
layout(location = 6) flat out uvec2 CarrierPerClockOperands;
layout(location = 8) flat out float PalMode;
layout(location = 9) flat out vec4 ActivePlacement;
layout(location = 10) flat out float ClockFactor;
layout(location = 11) flat out int vTimingProfileMode;
layout(location = 12) flat out vec4 vRasterPattern;
layout(location = 13) flat out ivec2 vRasterExceptions;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
    vTimingProfileMode = timing_profile_select(config.TIMING_PROFILE, config.OriginalSize.xy, config.OriginalFPS, config.REGION_SELECT_525, config.REGION_SELECT_625, config.TIMING_MODE);
    PalMode = signal_pal(TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount,
        config.FIELD_ODD, DEBUG_PAL_VALUE);
    if (TIMING_PROFILE_MODE < 0) {
        TextureFits = 0.0;
        return;
    }

    FamicomRaster raster = famicom_raster_state(TIMING_PROFILE_MODE, config.OriginalSize.xy, config.SourceSize.xy,
        config.OutputSize.xy, config.FrameCount, config.FIELD_ODD);
    FrameWidth = raster.frame_width;
    DataLength = raster.data_length;
    StorageWidth = raster.storage_width;
    TextureFits = raster.texture_fits;
    ClockFactor = raster.clock_factor;
    ActivePlacement = raster.active_placement;
    vRasterPattern = raster.pattern;
    vRasterExceptions = raster.exceptions;

    float fsc = contract_subcarrier_freq_hz(TIMING_PROFILE_MODE);
    float fs = contract_fs_original(TIMING_PROFILE_MODE);
    uvec4 ratio = timing_profile_pixel_ratio_components(TIMING_PROFILE_MODE);
    CarrierPerClockOperands = fsc == 0.0 ? uvec2(0u, 1u)
        : ratio.x == TIMING_PIXEL_RATIO_RELATIVE
            ? uvec2(ratio.z, ratio.y)
            : uvec2(floatBitsToUint(fsc), floatBitsToUint(max(fs, EPS)));
    InitialPhase = contract_initial_subcarrier_phase_frac(
        TIMING_PROFILE_MODE, config.OriginalSize.y, config.FrameCount, config.FIELD_ODD,
        config.PHASE_ZERO + timing_profile_initial_phase(TIMING_PROFILE_MODE, 0.0), vec3(-1.0));
}

#pragma stage fragment

// IRE table
struct FamicomIRE {
    float sync;
    float burst_low;
    float burst_high;
    float x0d;
    float x1d;
    float x2d;
    float x3d;
    float x00;
    float x10;
    float x20;
    float x30;
    float x0d_emph;
    float x1d_emph;
    float x2d_emph;
    float x3d_emph;
    float x00_emph;
    float x10_emph;
    float x20_emph;
    float x30_emph;
};

const FamicomIRE IRE_TABLE = FamicomIRE(
    -37.0, // sync
    -23.0, // burst low
    30.0,  // burst high
    -12.0, // x0d
    0.0,   // x1d
    34.0,  // x2d
    80.0,  // x3d
    43.0,  // x00
    74.0,  // x10
    110.0, // x20
    110.0, // x30
    -17.0, // x0d emph
    -8.0,  // x1d emph
    19.0,  // x2d emph
    56.0,  // x3d emph
    26.0,  // x00 emph
    51.0,  // x10 emph
    82.0,  // x20 emph
    82.0   // x30 emph
);

const vec4 IRE_LOW_TABLE[] = vec4[](
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x1d, IRE_TABLE.x1d, IRE_TABLE.x1d, IRE_TABLE.x1d),
    vec4(IRE_TABLE.x1d, IRE_TABLE.x1d, IRE_TABLE.x1d, IRE_TABLE.x1d)
);

const vec4 IRE_HIGH_TABLE[] = vec4[](
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x00, IRE_TABLE.x10, IRE_TABLE.x20, IRE_TABLE.x30),
    vec4(IRE_TABLE.x0d, IRE_TABLE.x1d, IRE_TABLE.x2d, IRE_TABLE.x3d),
    vec4(IRE_TABLE.x1d, IRE_TABLE.x1d, IRE_TABLE.x1d, IRE_TABLE.x1d),
    vec4(IRE_TABLE.x1d, IRE_TABLE.x1d, IRE_TABLE.x1d, IRE_TABLE.x1d)
);

const vec4 IRE_LOW_TABLE_EMPH[] = vec4[](
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph),
    vec4(IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph)
);

const vec4 IRE_HIGH_TABLE_EMPH[] = vec4[](
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x00_emph, IRE_TABLE.x10_emph, IRE_TABLE.x20_emph, IRE_TABLE.x30_emph),
    vec4(IRE_TABLE.x0d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x2d_emph, IRE_TABLE.x3d_emph),
    vec4(IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph),
    vec4(IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph, IRE_TABLE.x1d_emph)
);

bool phase_gate_high(const int color_phase, const int phase_index)
{
    return int(mod(float(color_phase + phase_index), 12.0)) < 6;
}

float famicom_monochrome_voltage(int color, int emphasis,
    float voltage_low, float voltage_high, float voltage_low_emph, float voltage_high_emph)
{
    float voltage_sum = 0.0;
    for (int phase = 0; phase < 12; ++phase) {
        bool emph = color < 14 &&
            ((((emphasis & 0x1) != 0) && phase_gate_high(0xC, phase)) ||
             (((emphasis & 0x2) != 0) && phase_gate_high(0x4, phase)) ||
             (((emphasis & 0x4) != 0) && phase_gate_high(0x8, phase)));
        bool high = phase_gate_high(color, phase);
        voltage_sum += emph ? (high ? voltage_high_emph : voltage_low_emph)
                            : (high ? voltage_high : voltage_low);
    }
    return voltage_sum / 12.0;
}

bool famicom_integer_gate(int mode, float height, uint frame, float field_odd,
    int ui_offset, uint sample_index, uint line, float pal_mode,
    out uint phase, out uint gate)
{
    if (mode < 1 || mode > 4 || sample_index >= 16777216u
            || ui_offset < -180 || ui_offset > 180)
        return false;

    uvec4 ratio = timing_profile_pixel_ratio_components(mode);
    uint denominator = ratio.y;
    uint numerator = ratio.z;
    if (ratio.x != TIMING_PIXEL_RATIO_RELATIVE
            || !((numerator == 1u && denominator == 6u)
                || (numerator == 5u && denominator == 24u)))
        return false;

    uint scan = timing_profile_v_mode(mode, height, 5.0) > 5.5 ? 2u : 0u;
    uvec4 clocks = timing_profile_field_clock_numerators(mode);
    uvec4 divisors = timing_profile_field_clock_denominators(mode);
    if (divisors[scan] != 1u || divisors[scan + 1u] != 1u)
        return false;

    uint even = clocks[scan] % denominator;
    uint odd = clocks[scan + 1u] % denominator;
    uint elapsed = (((frame / 2u) % denominator)
        * ((even + odd) % denominator)) % denominator;
    bool first_odd = (timing_profile_first_field_odd(mode, 0.0) > 0.5)
        != (field_odd > 0.5);
    if ((frame & 1u) != 0u)
        elapsed = (elapsed + (first_odd ? odd : even)) % denominator;

    uint step = (360u / denominator) * numerator;
    int degrees = int(((elapsed + sample_index % denominator) % denominator) * step)
        + ui_offset - (pal_mode > 0.5 ? 75 : 60) + 720;
    phase = uint(degrees % 360);
    if (pal_mode > 0.5 && (line & 1u) != 0u)
        phase = (360u - phase) % 360u;
    gate = phase / 30u;
    return true;
}

layout(location = 0) in vec2 vTexCoord;
layout(location = 1) flat in float FrameWidth;
layout(location = 2) flat in float DataLength;
layout(location = 3) flat in float StorageWidth;
layout(location = 4) flat in float TextureFits;
layout(location = 5) flat in float InitialPhase;
layout(location = 6) flat in uvec2 CarrierPerClockOperands;
layout(location = 8) flat in float PalMode;
layout(location = 9) flat in vec4 ActivePlacement;
layout(location = 10) flat in float ClockFactor;
layout(location = 11) flat in int vTimingProfileMode;
layout(location = 12) flat in vec4 vRasterPattern;
layout(location = 13) flat in ivec2 vRasterExceptions;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    if (TextureFits < 0.5 || isnan(InitialPhase) || isinf(InitialPhase)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }

    vec2 output_pos = floor(vTexCoord * config.OutputSize.xy);
    float sample_index = output_pos.y * StorageWidth + output_pos.x;
    if (output_pos.x >= StorageWidth || sample_index >= DataLength) {
        FragColor = vec4(0.0);
        return;
    }

    vec2 raster = raster_pixel_position(
        FrameWidth, vRasterPattern, vRasterExceptions, sample_index);
    if (!famicom_raster_active(raster, config.OriginalSize.x, FrameWidth, ClockFactor, ActivePlacement,
        TIMING_PROFILE_MODE, vRasterPattern, vRasterExceptions)) {
        FragColor = vec4(texelFetch(Source, ivec2(output_pos), 0).r, 0.0, 0.0, 1.0);
        return;
    }

    vec3 rgb = texelFetch(Source, ivec2(output_pos), 0).rgb;

    // Extract the chroma, level, and emphasis from the normalized RGB triplet
    int color = int(floor((rgb.r * 15.0) + 0.5));
    int level = int(floor((rgb.g * 3.0) + 0.5));
    int emphasis = int(floor((rgb.b * 7.0) + 0.5));

    // Reconstruct the raw video waveform from the color, level, and emphasis values
    // Get voltage high and voltage low for the current color
    int color_index = clamp(color, 0, 15);
    int level_index = clamp(level, 0, 3);
    float voltage_low = IRE_LOW_TABLE[color_index][level_index] / 100.0;
    float voltage_high = IRE_HIGH_TABLE[color_index][level_index] / 100.0;
    float voltage_low_emph = IRE_LOW_TABLE_EMPH[color_index][level_index] / 100.0;
    float voltage_high_emph = IRE_HIGH_TABLE_EMPH[color_index][level_index] / 100.0;

    if (CarrierPerClockOperands.x == 0u) {
        float voltage = famicom_monochrome_voltage(color, emphasis,
            voltage_low, voltage_high, voltage_low_emph, voltage_high_emph);
        FragColor = vec4(voltage, 0.0, 0.0, 1.0);
        return;
    }

    uint integer_phase;
    uint integer_gate;
    int ui_offset = int(floor(config.PHASE_ZERO + 0.5));
    if (!famicom_integer_gate(TIMING_PROFILE_MODE, config.OriginalSize.y,
            config.FrameCount, config.FIELD_ODD, ui_offset, uint(sample_index),
            uint(raster.y), PalMode, integer_phase, integer_gate)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    int phase_index = int(integer_gate);
    int wave_phase = int(mod(float(color + phase_index), 12.0));

    // NES emphasis bits gate one shared attenuator by carrier phase:
    // bit0 -> phase C, bit1 -> phase 4, bit2 -> phase 8.
    // Colors E/F are not affected.
    bool emph_active = false;
    if (color < 14) {
        emph_active =
            (((emphasis & 0x1) != 0) && phase_gate_high(0xC, phase_index)) ||
            (((emphasis & 0x2) != 0) && phase_gate_high(0x4, phase_index)) ||
            (((emphasis & 0x4) != 0) && phase_gate_high(0x8, phase_index));
    }

    if (emph_active) {
        voltage_low = voltage_low_emph;
        voltage_high = voltage_high_emph;
    }

    // NES color gate: high when (color phase + sample phase) wraps into first half-cycle
    float voltage = (wave_phase < 6) ? voltage_high : voltage_low;

    // Shift voltage amount to match real-world contrast better
    //voltage = (voltage - 0.075) / 0.925;

    FragColor = vec4(voltage, 0.0, 0.0, 1.0);
}
