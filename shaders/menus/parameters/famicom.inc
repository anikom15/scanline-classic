// Filename: famicom.inc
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

#pragma parameter FAMICOM_HEADER " —— System: Famicom/NES Settings —— " 0.0 0.0 0.0 0.0

#pragma parameter FILTER_BANDWIDTH "Filter bandwidth (MHz)" 7.0 0.0 150.0 0.01
#pragma parameter FILTER_CUTOFF_ATTEN "Filter cutoff attenuation (dB)" 20.0 0.0 30.0 1.0

// DPD defaults target an approximate 2C02E-like strength.
// At NTSC subcarrier (~3.58 MHz), 1 ns delay ~= 1.29 degrees phase lag.
// 2C02E estimate: ~7.5 degrees low->high differential (~6 ns)
// 2C02G estimate: ~15 degrees low->high differential (~12 ns)
// Suggested 2C02G tuning: FILTER_DPD_AMOUNT_NS = 12.0, FILTER_DPD_CURVE = 1.1
// Guidance:
// - Increase FILTER_DPD_AMOUNT_NS for stronger hue rotation at brighter levels.
// - Increase FILTER_DPD_CURVE to concentrate distortion into highlights.
// - FILTER_DPD_IN_MIN / MAX define the voltage window mapped to 0..1 DPD drive.
#pragma parameter FILTER_DPD_AMOUNT_NS "Filter DPD amount (ns)" 6.0 0.0 30.0 0.1
#pragma parameter FILTER_DPD_CURVE "Filter DPD curve" 1.0 0.1 4.0 0.1
#pragma parameter FILTER_DPD_IN_MIN "Filter DPD input min" 0.0 -0.5 1.1 0.01
#pragma parameter FILTER_DPD_IN_MAX "Filter DPD input max" 1.1 -0.5 1.1 0.01
