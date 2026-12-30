// Filename: gaussian.inc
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

#ifndef GAUSSIAN_INC
#define GAUSSIAN_INC

const float GAUSSIAN_EPS = 1.19209289551e-7;
const float GAUSSIAN_PI = 3.14159265359;

struct GaussianFilter {
    float sigma;
    float t_limit;
    float gain;
    float taps;
};

// Evaluate an unnormalized Gaussian at sample offset x. A nonpositive sigma
// becomes a unit impulse over [-0.5, 0.5); gaussian3 applies this per channel.
float gaussian(float x, float sigma)
{
    if (sigma <= 0.0)
        return (x >= -0.5 && x < 0.5) ? 1.0 : 0.0;

    float s = max(sigma, GAUSSIAN_EPS);
    return exp(-(x * x) / (2.0 * s * s));
}

// Each nonpositive sigma selects a unit impulse on [-0.5, 0.5); positive
// values return the unnormalized Gaussian weight for that channel.
vec3 gaussian3(float x, vec3 sigma)
{
    float inSpan = (x >= -0.5 && x < 0.5) ? 1.0 : 0.0;
    vec3 impulseMask = vec3(
        sigma.r <= 0.0 ? 1.0 : 0.0,
        sigma.g <= 0.0 ? 1.0 : 0.0,
        sigma.b <= 0.0 ? 1.0 : 0.0
    );
    vec3 impulseVal = impulseMask * inSpan;
    vec3 s = max(sigma, vec3(GAUSSIAN_EPS));
    vec3 k = -0.5 / (s * s);
    vec3 gaussVal = exp(k * x * x);
    return impulseVal + (vec3(1.0) - impulseMask) * gaussVal;
}

// Compute Gaussian low-pass sigma (in seconds) from cutoff frequency and attenuation.
float gaussian_sigma(float cutoff_freq_hz, float cutoff_atten_db)
{
    if (cutoff_freq_hz <= 0.0 || cutoff_atten_db <= 0.0)
        return 0.0;

    return sqrt(0.1 * cutoff_atten_db * log(10.0))
        / (2.0 * GAUSSIAN_PI * cutoff_freq_hz);
}

// Compute time needed for Gaussian response to decay below threshold.
float gaussian_decay_time(float sigma, float threshold)
{
    if (sigma <= 0.0 && threshold >= 1.0)
        return 0.0;

    return sigma * sqrt(-2.0 * log(threshold));
}

// Error function (erf), approximated with Abramowitz & Stegun 7.1.26.
float erf(float x)
{
    const float a1 = 0.254829592;
    const float a2 = -0.284496736;
    const float a3 = 1.421413741;
    const float a4 = -1.453152027;
    const float a5 = 1.061405429;
    const float p = 0.3275911;

    float sign_value = x < 0.0 ? -1.0 : 1.0;
    float absx = abs(x);
    float t = 1.0 / (1.0 + p * absx);
    float y = 1.0 - (((((a5 * t + a4) * t) + a3) * t + a2) * t + a1) * t * exp(-absx * absx);
    return sign_value * y;
}

#endif  // GAUSSIAN_INC
