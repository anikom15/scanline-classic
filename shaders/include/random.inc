// Filename: random.inc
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

#ifndef RANDOM_INC
#define RANDOM_INC

// Hash helpers (integer-based to avoid trig cost).
uint hash_u32(uint x)
{
    x ^= x >> 17; x *= 0xED5AD4BBu;
    x ^= x >> 11; x *= 0xAC4C1B51u;
    x ^= x >> 15; x *= 0x31848BABu;
    x ^= x >> 14; return x;
}

float hash_float(uvec2 v)
{
    // Unsigned arithmetic intentionally wraps modulo 2^32; the integer hash is
    // then scaled to a deterministic float in [0, 1] for the input coordinate.
    return float(hash_u32(v.x * 0x9E3779B9u ^ v.y)) * (1.0 / 4294967295.0);
}

// Box-Muller from two uniforms.
vec2 box_muller(vec2 u)
{
    u = max(u, vec2(1e-6));
    float r = sqrt(-2.0 * log(u.x));
    float th = 6.28318530718 * u.y;
    return vec2(r * cos(th), r * sin(th));
}

// Gaussian noise seeded by integer pixel and frame.
vec2 gaussian_noise2(uvec2 coord, uint frame, uint salt)
{
    uint s0 = hash_u32(frame ^ salt ^ 0x9E3779B9u);
    vec2 u = vec2(
        hash_float(uvec2(coord.x ^ s0, coord.y ^ 0xA511E9B3u)),
        hash_float(uvec2(coord.x ^ 0x63D83595u, coord.y ^ s0))
    );
    return box_muller(u);
}

// Gaussian noise seeded by integer pixel and frame.
vec3 gaussian_noise3(uvec2 coord, uint frame, uint salt)
{
    uint s0 = hash_u32(frame ^ salt ^ 0x9E3779B9u);
    uint s1 = hash_u32(frame ^ salt ^ 0x85EBCA6Bu);
    vec2 u0 = vec2(
        hash_float(uvec2(coord.x ^ s0, coord.y ^ 0xA511E9B3u)),
        hash_float(uvec2(coord.x ^ 0x63D83595u, coord.y ^ s0))
    );
    vec2 u1 = vec2(
        hash_float(uvec2(coord.x ^ s1, coord.y ^ 0xC2B2AE35u)),
        hash_float(uvec2(coord.x ^ 0x27D4EB2Fu, coord.y ^ s1))
    );
    vec2 g0 = box_muller(u0);
    vec2 g1 = box_muller(u1);
    return vec3(g0.x, g0.y, g1.x);
}

// Gaussian noise seeded by integer pixel and frame.
vec4 gaussian_noise4(uvec2 coord, uint frame, uint salt)
{
    uint s0 = hash_u32(frame ^ salt ^ 0x9E3779B9u);
    uint s1 = hash_u32(frame ^ salt ^ 0x85EBCA6Bu);
    vec2 u0 = vec2(
        hash_float(uvec2(coord.x ^ s0, coord.y ^ 0xA511E9B3u)),
        hash_float(uvec2(coord.x ^ 0x63D83595u, coord.y ^ s0))
    );
    vec2 u1 = vec2(
        hash_float(uvec2(coord.x ^ s1, coord.y ^ 0xC2B2AE35u)),
        hash_float(uvec2(coord.x ^ 0x27D4EB2Fu, coord.y ^ s1))
    );
    vec2 g0 = box_muller(u0);
    vec2 g1 = box_muller(u1);
    return vec4(g0.x, g0.y, g1.x, g1.y);
}

// Triangular PDF dither noise in [-0.5, 0.5], seeded by pixel, frame and stream.
float tpdf_noise(vec2 coord, uint frame, uint salt)
{
    uvec2 p = uvec2(ivec2(floor(coord)));
    uint t = hash_u32(hash_u32(frame ^ 0x6D2B79F5u) ^ salt);
    uint h1 = hash_u32((p.x * 0x9E3779B9u) ^ (p.y * 0x85EBCA6Bu) ^ t ^ 0xA511E9B3u);
    uint h2 = hash_u32((p.x * 0xC2B2AE35u) ^ (p.y * 0x27D4EB2Fu) ^ t ^ 0x165667B1u);
    float u1 = float(h1) * (1.0 / 4294967295.0);
    float u2 = float(h2) * (1.0 / 4294967295.0);
    return 0.5 * (u1 - u2);
}

// Lightweight blue-noise-like TPDF dither from spatial and temporal high-pass filtering.
float tpdf_blue_noise(vec2 coord, uint frame, uint salt)
{
    uvec2 p = uvec2(ivec2(floor(coord)));
    uvec2 pL = uvec2((p.x > 0u) ? (p.x - 1u) : 0u, p.y);
    uvec2 pU = uvec2(p.x, (p.y > 0u) ? (p.y - 1u) : 0u);

    uint f0 = frame;
    uint f1 = (frame > 0u) ? (frame - 1u) : 0u;
    uint t0 = hash_u32(hash_u32(f0 ^ 0x6D2B79F5u) ^ salt);
    uint t1 = hash_u32(hash_u32(f1 ^ 0x6D2B79F5u) ^ salt);

    uint h  = hash_u32((p.x  * 0x9E3779B9u) ^ (p.y  * 0x85EBCA6Bu) ^ t0 ^ 0xA511E9B3u);
    uint hL = hash_u32((pL.x * 0x9E3779B9u) ^ (pL.y * 0x85EBCA6Bu) ^ t0 ^ 0xA511E9B3u);
    uint hU = hash_u32((pU.x * 0x9E3779B9u) ^ (pU.y * 0x85EBCA6Bu) ^ t0 ^ 0xA511E9B3u);
    uint hT = hash_u32((p.x  * 0x9E3779B9u) ^ (p.y  * 0x85EBCA6Bu) ^ t1 ^ 0xA511E9B3u);

    float u  = float(h)  * (1.0 / 4294967295.0);
    float uL = float(hL) * (1.0 / 4294967295.0);
    float uU = float(hU) * (1.0 / 4294967295.0);
    float uT = float(hT) * (1.0 / 4294967295.0);

    float d = u - (uL + uU + uT) * (1.0 / 3.0);
    bool even = (((p.x + p.y + f0) & 1u) == 0u);
    return 0.5 * (even ? d : -d);
}

// Lightweight 1D blue-noise-like TPDF dither from a left-neighbor high-pass filter.
float tpdf_blue_noise_1x(vec2 coord, uint frame, uint salt)
{
    uvec2 p = uvec2(ivec2(floor(coord)));
    uvec2 pL = uvec2((p.x > 0u) ? (p.x - 1u) : 0u, p.y);
    uint t = hash_u32(hash_u32(frame ^ 0x6D2B79F5u) ^ salt);
    uint h  = hash_u32((p.x  * 0x9E3779B9u) ^ (p.y  * 0x85EBCA6Bu) ^ t ^ 0xA511E9B3u);
    uint hL = hash_u32((pL.x * 0x9E3779B9u) ^ (pL.y * 0x85EBCA6Bu) ^ t ^ 0xA511E9B3u);
    float u  = float(h)  * (1.0 / 4294967295.0);
    float uL = float(hL) * (1.0 / 4294967295.0);
    float d = u - uL;
    bool even = ((p.x & 1u) == 0u);
    return 0.5 * (even ? d : -d);
}

#endif  // RANDOM_INC
