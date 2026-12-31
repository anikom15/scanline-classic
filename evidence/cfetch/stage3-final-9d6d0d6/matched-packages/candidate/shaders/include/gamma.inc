// Filename: gamma.inc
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

#ifndef GAMMA_INC
#define GAMMA_INC

// Transfer-function helpers map normalized nonnegative signal values pointwise.
// crt_linear decodes with x^2.4; crt_gamma encodes with the inverse exponent.
float crt_linear(const float x)
{
    return pow(x, 2.4);
}

vec3 crt_linear(const vec3 x)
{
    return pow(x, vec3(2.4));
}

float crt_gamma(const float x)
{
    return pow(x, 1.0 / 2.4);
}

vec3 crt_gamma(const vec3 x)
{
    return pow(x, vec3(1.0 / 2.4));
}

vec3 bt1886_linear(const vec3 x, const float a, const float b)
{
    return pow(a * max(x + b, vec3(0.0)), vec3(2.4));
}

// SDR transfer functions use the BT.709-style piecewise breakpoint at 0.018.
float sdr_linear(const float x)
{
    return x < 0.018 ? x / 4.5 : pow((x + 0.099) / 1.099, 1.0 / 0.45);
}

vec3 sdr_linear(const vec3 x)
{
    return vec3(lessThanEqual(x, vec3(0.018))) * (x / 4.5)
        + vec3(greaterThan(x, vec3(0.018))) * pow((x + 0.099) / 1.099, vec3(1.0 / 0.45));
}

float sdr_gamma(const float x)
{
    return x < 0.018 ? 4.5 * x : 1.099 * pow(x, 0.45) - 0.099;
}

vec3 sdr_gamma(const vec3 x)
{
    return vec3(lessThanEqual(x, vec3(0.018))) * (4.5 * x)
        + vec3(greaterThan(x, vec3(0.018))) * (1.099 * pow(x, vec3(0.45)) - 0.099);
}

// sRGB and DCI-P3 use the standard piecewise sRGB transfer curves.
float srgb_linear(const float x)
{
    return x <= 0.04045 ? x / 12.92 : pow((x + 0.055) / 1.055, 2.4);
}

vec3 srgb_linear(const vec3 x)
{
    return vec3(lessThanEqual(x, vec3(0.04045))) * (x / 12.92)
        + vec3(greaterThan(x, vec3(0.04045))) * pow((x + 0.055) / 1.055, vec3(2.4));
}

float srgb_gamma(const float x)
{
    return x <= 0.0031308 ? 12.92 * x : 1.055 * pow(x, 1.0 / 2.4) - 0.055;
}

vec3 srgb_gamma(const vec3 x)
{
    return vec3(lessThanEqual(x, vec3(0.0031308))) * (12.92 * x)
        + vec3(greaterThan(x, vec3(0.0031308))) * (1.055 * pow(x, vec3(1.0 / 2.4)) - 0.055);
}

// Adobe RGB uses a pure 563/256 power law in both directions.
float adobe_linear(const float x)
{
    return pow(x, 563.0 / 256.0);
}

vec3 adobe_linear(const vec3 x)
{
    return pow(x, vec3(563.0 / 256.0));
}

float adobe_gamma(const float x)
{
    return pow(x, 256.0 / 563.0);
}

vec3 adobe_gamma(const vec3 x)
{
    return pow(x, vec3(256.0 / 563.0));
}

#endif  // GAMMA_INC
