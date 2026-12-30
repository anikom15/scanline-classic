// Filename: contract-sampling.inc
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

#include "sample-geometry.inc"

#ifndef CONTRACT_SAMPLING_INC
#define CONTRACT_SAMPLING_INC

// Contract getters are independently callable; derive values from profile or
// leaf APIs rather than calling another `contract_*` getter.

// Returns the adjusted output-stage width in binary32 samples.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `dsp_working_fs`: working sample rate in MHz; non-positive values select the profile rate
//   - `dsp_output_fs`: output sample rate in MHz; non-positive values select the working rate
//
// Returns: the selected scalar width, or NaN for invalid geometry
float contract_output_frame_width_f32(int mode, float dsp_working_fs, float dsp_output_fs)
{
    float selected = dsp_output_fs > 0.0 ? dsp_output_fs : dsp_working_fs;
    return sample_geometry(mode, selected).x;
}

// Returns the output-stage sample rate in Hz.
float contract_output_sample_rate(int mode, float dsp_working_fs, float dsp_output_fs)
{
    float selected = dsp_output_fs > 0.0 ? dsp_output_fs : dsp_working_fs;
    return sample_geometry(mode, selected).y;
}

// Returns the adjusted working-stage width in binary32 samples.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `dsp_working_fs`: working sample rate in MHz; non-positive values select the profile rate
//
// Returns: the scalar width, or NaN for invalid geometry
float contract_working_frame_width_f32(int mode, float dsp_working_fs)
{
    return sample_geometry(mode, dsp_working_fs).x;
}

// Returns the working-stage sample rate in Hz.
float contract_working_sample_rate(int mode, float dsp_working_fs)
{
    return sample_geometry(mode, dsp_working_fs).y;
}

#endif  // CONTRACT_SAMPLING_INC
