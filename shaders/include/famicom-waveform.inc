// Filename: famicom-waveform.inc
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
// Famicom composite waveform for timing profile 7, whose samples run at twelve
// times the subcarrier: one sample per phase step of the PPU color generator.
//
// Composite sync follows the 2C02 and 2C07 PPU output described at
// https://www.nesdev.org/wiki/NTSC_video and
// https://www.nesdev.org/wiki/PAL_video. Color burst is omitted: it would
// disrupt the clamp, and there is no real subcarrier lock.
//
// The generator's phase is fixed to the field clocks. Lock is simulated on the
// display side: the profile's initial phase, plus PHASE_ZERO, sets the decoder
// carrier against it.

#include "famicom-raster.inc"
#include "timing-properties.inc"

#ifndef FAMICOM_WAVEFORM_INC
#define FAMICOM_WAVEFORM_INC

// Output levels in IRE for luminance levels 0 to 3.
const vec4 FAMICOM_IRE_HIGH = vec4(43.0, 74.0, 110.0, 110.0);
const vec4 FAMICOM_IRE_LOW = vec4(-12.0, 0.0, 34.0, 80.0);
const vec4 FAMICOM_IRE_HIGH_EMPH = vec4(26.0, 51.0, 82.0, 82.0);
const vec4 FAMICOM_IRE_LOW_EMPH = vec4(-17.0, -8.0, 19.0, 56.0);
const float FAMICOM_IRE_SYNC = -37.0;

struct FamicomFrame {
    // Active left and right in clocks; active top and bottom in lines.
    vec4 active_rect;
    // Horizontal sync clocks, vertical sync pulse clocks, vertical sync lines.
    vec3 sync_pattern;
    // Color generator phase step (0 to 11) at the first sample of the field.
    uint field_step;
    bool pal;
};

// Returns the phase step at the start of the field.
uint famicom_field_step(int mode, uint frame, float field_odd)
{
    uvec2 clocks = timing_profile_field_clock_numerators(mode).xy % 12u;
    bool first_odd = (timing_profile_first_field_odd(mode, 0.0) > 0.5) != (field_odd > 0.5);
    uint elapsed = ((frame / 2u) % 12u) * (clocks.x + clocks.y);
    if ((frame & 1u) != 0u)
        elapsed += first_odd ? clocks.y : clocks.x;
    return elapsed % 12u;
}

FamicomFrame famicom_frame(int mode, float source_width, FamicomRaster raster,
    uint frame, float field_odd)
{
    FamicomFrame state;
    state.active_rect = vec4(raster.active_placement.x,
        raster.active_placement.x + source_width * raster.clock_factor,
        raster.active_placement.y,
        raster.active_placement.y + raster.active_placement.z);
    // The vertical pulse lasts 320 PPU dots on the 2C07 (10 clocks per dot) and
    // 318 otherwise (8 clocks per dot); the serration fills the rest of the line.
    float vsync_dots = raster.clock_factor > 9.0 ? 320.0 : 318.0;
    state.sync_pattern = vec3(timing_profile_horizontal_sync_cycles(mode, 0.0),
        vsync_dots * raster.clock_factor, timing_profile_vertical_sync_lines(mode, 0.0));
    state.field_step = famicom_field_step(mode, frame, field_odd);
    state.pal = timing_profile_pal(mode, 0.0) > 0.5;
    return state;
}

// position is the clock offset and line, with horizontal sync starting each line.
bool famicom_sync_active(vec2 position, vec3 sync_pattern)
{
    return position.x < (position.y < sync_pattern.z ? sync_pattern.y : sync_pattern.x);
}

// Returns the level in IRE while the color generator is at the given step.
float famicom_step_ire(int color, int level, int emphasis, uint step_index)
{
    // Colors E and F are blank level and ignore emphasis.
    if (color >= 14)
        return 0.0;
    // Each emphasis bit attenuates during the half cycle of color C, 4 or 8.
    bool attenuate = ((emphasis & 1) != 0 && step_index < 6u)
        || ((emphasis & 2) != 0 && (step_index + 4u) % 12u < 6u)
        || ((emphasis & 4) != 0 && (step_index + 8u) % 12u < 6u);
    bool high = color == 0 || (color != 13 && (uint(color) + step_index) % 12u < 6u);
    if (attenuate)
        return high ? FAMICOM_IRE_HIGH_EMPH[level] : FAMICOM_IRE_LOW_EMPH[level];
    return high ? FAMICOM_IRE_HIGH[level] : FAMICOM_IRE_LOW[level];
}

// Unpacks color, level and emphasis from normalized red, green and blue.
ivec3 famicom_unpack(vec3 source)
{
    return ivec3(clamp(floor(source * vec3(15.0, 3.0, 7.0) + 0.5),
        vec3(0.0), vec3(15.0, 3.0, 7.0)));
}

// Returns the luminance of a color in IRE: its mean level without emphasis.
float famicom_luma_ire(vec3 source)
{
    ivec3 packed_color = famicom_unpack(source);
    int color = packed_color.x;
    int level = packed_color.y;
    if (color >= 14)
        return 0.0;
    if (color == 0)
        return FAMICOM_IRE_HIGH[level];
    if (color == 13)
        return FAMICOM_IRE_LOW[level];
    return 0.5 * (FAMICOM_IRE_HIGH[level] + FAMICOM_IRE_LOW[level]);
}

// Returns the picture level in IRE for one sample of a packed color.
//
// Against an unshifted decoder carrier, color c sits at 30c - 45 degrees on NTSC
// and 30c - 75 degrees on PAL. The NTSC profile phase of 15 degrees brings color
// 8 to the burst axis at 180 degrees. The 2C07 reverses the generator on
// alternate lines, which leaves those lines 30 degrees from the others after the
// decoder's V switch.
float famicom_picture_ire(vec3 source, uint step_index, bool pal, bool alternate_line)
{
    ivec3 packed_color = famicom_unpack(source);
    uint generator = !pal ? (step_index + 10u) % 12u
        : alternate_line ? (14u - step_index) % 12u : (step_index + 9u) % 12u;
    return famicom_step_ire(packed_color.x, packed_color.y, packed_color.z, generator);
}

// Returns the offset of the sample that differential phase blends in: the
// previous sample for a lag (negative), the next one for a lead.
int famicom_neighbor_offset(float differential_phase)
{
    return differential_phase > 0.0 ? 1 : -1;
}

// Returns the output voltage (IRE / 100) of one packed sample. Blanking passes
// through the red channel of the source outside the sync pulses. neighbor is
// the packed sample at famicom_neighbor_offset() from this one.
//
// Differential phase (degrees, negative lags) and differential gain (fraction,
// positive attenuates) are their values at 100 IRE and scale with luminance.
// The lag models the output slumping behind large swings: blending with the
// previous sample delays the subcarrier by up to one 30 degree step. The gain
// applies to the swing about the luminance, and also restores the amplitude
// the blend removes, so the two settings stay independent.
float famicom_sample_voltage(FamicomFrame state, vec2 position, uint sample_index, vec3 source,
    vec3 neighbor, float differential_gain, float differential_phase)
{
    bool in_active = position.x >= state.active_rect.x && position.x < state.active_rect.y
        && position.y >= state.active_rect.z && position.y < state.active_rect.w;
    if (!in_active)
        return famicom_sync_active(position, state.sync_pattern)
            ? FAMICOM_IRE_SYNC / 100.0 : source.r;
    uint step_index = (state.field_step + sample_index % 12u) % 12u;
    bool alternate_line = (uint(position.y) & 1u) != 0u;
    float ire = famicom_picture_ire(source, step_index, state.pal, alternate_line);
    float luma = famicom_luma_ire(source);
    float drive = clamp(luma / 100.0, 0.0, 1.0);

    float sample_step = radians(30.0);
    float lag = min(radians(abs(differential_phase)) * drive, sample_step);
    float weight = sin(lag) / (sin(lag) + sin(sample_step - lag));
    int offset = famicom_neighbor_offset(differential_phase);
    float neighbor_x = position.x + float(offset);
    // Outside the picture the neighbor is at blanking level.
    float neighbor_ire = neighbor_x >= state.active_rect.x && neighbor_x < state.active_rect.y
        ? famicom_picture_ire(neighbor, (step_index + uint(offset + 12)) % 12u,
            state.pal, alternate_line)
        : 0.0;
    float blend_amplitude = length(vec2(1.0 - weight + weight * cos(sample_step),
        weight * sin(sample_step)));
    float gain = (1.0 - differential_gain * drive) / blend_amplitude;
    return (luma + (mix(ire, neighbor_ire, weight) - luma) * gain) / 100.0;
}

#endif  // FAMICOM_WAVEFORM_INC
