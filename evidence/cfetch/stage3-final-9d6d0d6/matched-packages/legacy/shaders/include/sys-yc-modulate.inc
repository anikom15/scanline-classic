// Filename: sys-yc-modulate.inc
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

#include "common.inc"
#include "dsp.inc"

#ifndef SYS_YC_MODULATE_INC
#define SYS_YC_MODULATE_INC

vec2 sys_yc_carrier(float sample_index, float fsc, float fs, float initial_phase,
    float iq_phase, float differential_phase, float carrier_shape)
{
    float phase = 2.0 * PI * carrier_phase(sample_index, fsc, fs, initial_phase);
    vec2 carrier = vec2(sin(phase + iq_phase + differential_phase), cos(phase + differential_phase));
    if (carrier_shape > 0.5) {
        const int MAX_I = 49;
        for (int i = 1; i < MAX_I; ++i) {
            float n = float(2 * i + 1);
            if (n * fsc > fs * 0.5)
                break;
            carrier += vec2(
                sin(2.0 * PI * carrier_phase(sample_index, n * fsc, fs, initial_phase)
                    + iq_phase + differential_phase) / n,
                cos(2.0 * PI * carrier_phase(sample_index, n * fsc, fs, initial_phase)
                    + differential_phase) / n);
        }
    }
    return carrier;
}

vec2 modulate_sys_component_yc(vec3 component, float sample_index, float sample_y,
    float fsc, float fs, float initial_phase, float carrier_leakage, float iq_gain,
    float iq_phase, float dgain, float dphase, float pal, float encoder_setup,
    float svideo, float carrier_shape)
{
    float luma = mix(component.r, 0.925 * (component.r + 0.075), encoder_setup);
    if (fsc == 0.0)
        return vec2(luma, 0.0);

    const float U_SCALE = 0.492111;
    const float V_SCALE = 0.877283;
    float gdiff = svideo > 0.5 ? 1.0 : 1.0 - dgain * pow(component.r, 2.0);
    float pdiff = svideo > 0.5 ? 0.0 : (PI / 180.0) * dphase * pow(component.r, 2.0);
    vec2 carrier = sys_yc_carrier(sample_index, fsc, fs, initial_phase, iq_phase, pdiff, carrier_shape);
    float pal_v_sign = 1.0 - 2.0 * floor(mod(sample_y, 2.0)) * pal;
    float leakage = carrier_leakage / sqrt(U_SCALE * U_SCALE + V_SCALE * V_SCALE);
    component.g += leakage;
    component.b += leakage;
    component.g /= sqrt(iq_gain);
    component.b *= sqrt(iq_gain);
    component.g *= U_SCALE;
    component.b *= V_SCALE;
    float chroma = gdiff * dot(mix(1.0, 0.925, encoder_setup) * component.gb,
        vec2(carrier.x, pal_v_sign * carrier.y));
    return vec2(luma, chroma);
}

// Digital YC3 uses unscaled color differences, not analog U/V coefficients.
vec3 modulate_sys_component_yc3(vec3 component, float sample_index, float sample_y,
    float fsc, float fs, float initial_phase, float pal, float encoder_setup, float carrier_shape)
{
    float luma = mix(component.r, 0.925 * (component.r + 0.075), encoder_setup);
    if (fsc == 0.0)
        return vec3(luma, 0.0, 0.0);

    vec2 carrier = sys_yc_carrier(sample_index, fsc, fs, initial_phase, 0.0, 0.0, carrier_shape);
    float pal_v_sign = 1.0 - 2.0 * floor(mod(sample_y, 2.0)) * pal;
    float chroma_scale = mix(1.0, 0.925, encoder_setup);
    return vec3(luma, chroma_scale * component.g * carrier.x,
        chroma_scale * component.b * pal_v_sign * carrier.y);
}

#endif  // SYS_YC_MODULATE_INC
