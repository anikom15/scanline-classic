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
#include "contract.inc"
#include "timing-profiles.inc"

#ifndef SYS_YC_MODULATE_INC
#define SYS_YC_MODULATE_INC

struct SysYCFrame
{
    double width;
    float data_length;
    float phase;
    float fs;
    float fsc;
};

SysYCFrame sys_yc_frame(int mode, vec2 original_size, uint frame_count,
    float field_odd, float phase_zero, bool pixel_domain)
{
    SysYCFrame frame;
    frame.phase = contract_initial_subcarrier_phase_frac(mode, original_size.y, frame_count,
        field_odd, phase_zero + timing_profile_initial_phase(mode, 0.0), vec3(-1.0));
    float working_fs = DSP_SD_WORKING_FS / 1.0e6;
    frame.width = pixel_domain ? contract_frame_width(mode) : contract_working_frame_width(mode, working_fs);
    float height = timing_profile_v_freq(mode, original_size.y, frame_count, field_odd, 59.94);
    frame.data_length = max(timing_profile_storage_length(mode, original_size.y, frame_count,
        field_odd, frame.width, contract_data_length(frame.width, height)), 1.0);
    frame.fs = pixel_domain ? contract_fs_original(mode) : contract_working_sample_rate(mode, working_fs);
    frame.fsc = contract_subcarrier_freq_hz(mode);
    return frame;
}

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
