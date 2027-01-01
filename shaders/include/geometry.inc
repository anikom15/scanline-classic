// Filename: geometry.inc
//
// Copyright (C) 2023 W. M. Martinez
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

// ==== CRT Geometry Corrections ====
//
// Pure functions that model CRT deflection distortion and its correction circuits. They act on
// plain coordinates in square space (aspect ratio already applied) and read no texture and no
// push constant. Each takes its strengths as arguments.
//
// Physical correction:
//   - magnetic_correction: partial inverse of the deflection pincushion, from correction magnets
//     on the yoke
//
// Electronic corrections, applied in this order by geometric_correction:
//   - trapezoid: horizontal width varies with vertical position
//   - s_correction: parabolic compensation, independent per axis
//   - corner_correction: localized term that is strongest at the corners
//
// Pincushion deflection and the beam-specific geometry pipeline are in beam-math.inc.
//
// ==== End Documentation ====
// Include guard: the header is included once per compilation unit.
#ifndef GEOMETRY_INC
#define GEOMETRY_INC

// Magnetic pincushion correction (inverse pincushion)
// Simulates correction magnets placed around the CRT deflection yoke
// These generate compensating magnetic fields that partially cancel deflection distortion
//
// Parameters:
//   - `uv`: coordinates in square space (aspect ratio pre-applied)
//   - `strength`: correction strength; 0 is no correction, 1 is the full inverse of THETA
//   - `THETA`: the deflection angle parameter being corrected, in radians
//
// Returns: the corrected coordinates. The y output is computed from the corrected x, so the
// update order is part of the result.
//
// Physics: Real CRTs use permanent magnets or electromagnets to create opposite
// distortion fields. This function applies a partial inverse of pincushion distortion.
// Unlike barrel distortion (which corrects for screen curvature), this specifically
// targets the electromagnetic deflection distortion itself.
vec2 magnetic_correction(vec2 uv, const float strength, const float THETA)
{
    // Apply inverse pincushion at reduced strength
    // This is essentially a scaled version of barrel distortion
    // but applied in the deflection phase rather than for screen curvature
    float effective_theta = THETA * strength;

    if (effective_theta < 0.001) return uv;

    // Apply inverse transformation (same math as barrel, but scaled by correction strength)
    vec2 uv_corrected = uv * effective_theta;
    uv_corrected.x = tan(uv_corrected.x) / cos(uv_corrected.y);
    uv_corrected.y = tan(uv_corrected.y) / cos(uv_corrected.x);

    return uv_corrected / effective_theta;
}

// ==== Geometric Correction Functions ====
// These simulate the correction circuits used in real CRT monitors
// to compensate for residual pincushion distortion

// Trapezoidal correction - adjusts horizontal width based on vertical position
// Simulates dynamic horizontal scan width adjustment used in CRT monitors
// Positive strength expands the top/bottom, negative compresses them
//
// Parameters:
//   - `uv`: coordinates in square space
//   - `strength`: trapezoid strength as a fraction
//
// Returns: the corrected coordinates.
vec2 trapezoid(vec2 uv, const float strength)
{
    // Adjust horizontal scale based on vertical position
    // Uses quadratic relationship to match CRT deflection characteristics
    float scale = 1.0 + strength * uv.y * uv.y;
    uv.x *= scale;
    return uv;
}

// Corner correction - adds localized distortion to square up corners
// Simulates corner magnets or digital corner correction circuits
// Pushes corners outward (positive) or inward (negative) to compensate for pincushion
//
// Parameters:
//   - `uv`: coordinates in square space
//   - `strength`: corner strength as a fraction
//
// Returns: the corrected coordinates.
vec2 corner_correction(vec2 uv, const float strength)
{
    // Calculate squared distance for each axis
    float x2 = uv.x * uv.x;
    float y2 = uv.y * uv.y;

    // Apply correction that's strongest at corners (where both x and y are large)
    // Fourth-order term (x²y²) ensures correction is localized to corners
    float corner_factor = x2 * y2;

    // Push corners outward to counteract pincushion
    uv.x *= 1.0 + strength * corner_factor;
    uv.y *= 1.0 + strength * corner_factor;

    return uv;
}

// S-correction (parabolic correction) - most common in CRT monitors
// Simulates the analog S-correction circuit found in CRT geometry processors
// Each axis can be corrected independently with different strengths
//
// Parameters:
//   - `uv`: coordinates in square space
//   - `h_strength`, `v_strength`: S strengths as fractions
//
// Returns: the corrected coordinates. The y output is scaled by the corrected x, so the update
// order is part of the result.
vec2 s_correction(vec2 uv, const float h_strength, const float v_strength)
{
    // Parabolic correction applied independently to each axis
    // Counteracts the natural parabolic distortion of CRT electron beam deflection
    // Horizontal width varies with vertical position (and vice versa)
    uv.x *= 1.0 + h_strength * uv.y * uv.y;
    uv.y *= 1.0 + v_strength * uv.x * uv.x;
    return uv;
}

// Combined geometric correction - applies multiple correction techniques in sequence
// This is what high-end CRT monitors did with their digital geometry processors
// Order of operations matters due to interaction between corrections
//
// Parameters:
//   - `uv`: coordinates in square space
//   - `trap_strength`, `corner_strength`, `s_h_strength`, `s_v_strength`: strengths as fractions
//
// Returns: the corrected coordinates. Corrections below 0.001 in magnitude are skipped, and
// the order is trapezoid, then S, then corner.
vec2 geometric_correction(vec2 uv,
                          const float trap_strength,
                          const float corner_strength,
                          const float s_h_strength,
                          const float s_v_strength)
{
    // Early exit if no corrections are needed (optimization)
    if (abs(trap_strength) < 0.001 && abs(corner_strength) < 0.001 &&
        abs(s_h_strength) < 0.001 && abs(s_v_strength) < 0.001)
        return uv;

    // Apply corrections in order (mimics real CRT correction pipeline)
    // 1. Trapezoid correction - coarse adjustment of horizontal edges
    if (abs(trap_strength) > 0.001)
        uv = trapezoid(uv, trap_strength);

    // 2. S-correction - fine adjustment for parabolic distortion
    if (abs(s_h_strength) > 0.001 || abs(s_v_strength) > 0.001)
        uv = s_correction(uv, s_h_strength, s_v_strength);

    // 3. Corner correction - final localized adjustment for corners
    if (abs(corner_strength) > 0.001)
        uv = corner_correction(uv, corner_strength);

    return uv;
}

#endif  // GEOMETRY_INC
