// Filename: texture.inc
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
// Texture sampling helpers (shared)

#ifndef TEXTURE_INC
#define TEXTURE_INC

#define clamp01(uv) clamp((uv), 0.0, 1.0 - EPS)

// x is the tap offset and B/C are the Mitchell-Netravali shape parameters.
// Returns the unnormalized kernel weight; support is limited to |x| < 2.
float bicubic(const float x, const float B, const float C)
{
    float dx = abs(x);

    if (dx < 1.0) {
        float P1 = 2.0 - 3.0 / 2.0 * B - C;
        float P2 = -3.0 + 2.0 * B + C;
        float P3 = 1.0 - 1.0 / 3.0 * B;

        return P1 * dx * dx * dx + P2 * dx * dx + P3;
    } else if ((dx >= 1.0) && (dx < 2.0)) {
        float P1 = -1.0 / 6.0 * B - C;
        float P2 = B + 5.0 * C;
        float P3 = -2.0 * B - 8.0 * C;
        float P4 = 4.0 / 3.0 * B + 4.0 * C;

        return P1 * dx * dx * dx + P2 * dx * dx + P3 * dx + P4;
    } else
        return 0.0;
}

// Evaluates four unnormalized horizontal weights at offsets x-2, x-1, x, x+1.
// B and C are passed through to bicubic; the caller is responsible for normalizing.
vec4 bicubic4(const float x, const float B, const float C)
{
    return vec4(
        bicubic(x - 2.0, B, C),
        bicubic(x - 1.0, B, C),
        bicubic(x, B, C),
        bicubic(x + 1.0, B, C)
    );
}

// f is the fractional distance in [0,1]; B/C select the Mitchell-Netravali kernel.
// Returns four raw weights in the tap order documented below (not normalized).
// Branchless bicubic tap weights for fractional offset f in [0,1].
// The piecewise region each tap falls in is statically known:
//   tap 0 (.r): outer  dx = 1+f
//   tap 1 (.g): inner  dx = f
//   tap 2 (.b): inner  dx = 1-f
//   tap 3 (.a): outer  dx = 2-f
// Eliminates all branches from the weight computation path.
vec4 bicubic_weights(float f, float B, float C)
{
    // Inner-region polynomial coefficients: P1*dx^3 + P2*dx^2 + P3
    float Pi1 = 2.0 - 1.5 * B - C;
    float Pi2 = -3.0 + 2.0 * B + C;
    float Pi3 = 1.0 - (1.0 / 3.0) * B;

    // Outer-region polynomial coefficients: Po1*dx^3 + Po2*dx^2 + Po3*dx + Po4
    float Po1 = -(1.0 / 6.0) * B - C;
    float Po2 = B + 5.0 * C;
    float Po3 = -2.0 * B - 8.0 * C;
    float Po4 = (4.0 / 3.0) * B + 4.0 * C;

    // Evaluate via Horner's method (minimises multiply count)
    float g = 1.0 - f;
    float h = 1.0 + f;
    float k = 2.0 - f;

    float w1 = ((Pi1 * f + Pi2) * f) * f + Pi3;          // inner, dx = f
    float w2 = ((Pi1 * g + Pi2) * g) * g + Pi3;          // inner, dx = 1-f
    float w0 = ((Po1 * h + Po2) * h + Po3) * h + Po4;   // outer, dx = 1+f
    float w3 = ((Po1 * k + Po2) * k + Po3) * k + Po4;   // outer, dx = 2-f

    return vec4(w0, w1, w2, w3);
}

// Clamps normalized uv to [0, 1-EPS] before sampling source, avoiding an exact
// upper-edge coordinate. Returns RGB only; filtering/addressing otherwise follow
// the sampler state.
vec3 sample_clamped(sampler2D source, vec2 uv)
{
    return texture(source, clamp01(uv)).rgb;
}

// Samples a 4x4 Mitchell-Netravali neighborhood around normalized uv using
// texel-size stepxy and shape parameters B/C. Axis weights are normalized before
// accumulation; returns RGB, with out-of-range behavior determined by sampler state.
vec3 sample_bicubic(sampler2D source, vec2 uv, vec2 stepxy, float B, float C)
{
    vec2 pos = uv + stepxy / 2.0;
    vec2 f = fract(pos / stepxy);

    vec4 xtaps = bicubic_weights(f.x, B, C);
    vec4 ytaps = bicubic_weights(f.y, B, C);
    xtaps /= (xtaps.r + xtaps.g + xtaps.b + xtaps.a);
    ytaps /= (ytaps.r + ytaps.g + ytaps.b + ytaps.a);

    vec2 xystart = (-1.5 - f) * stepxy + pos;

    vec4 xpos = vec4(xystart.x,
        xystart.x + stepxy.x,
        xystart.x + stepxy.x * 2.0,
        xystart.x + stepxy.x * 3.0);

    vec3 col = vec3(0.0);

    float y0 = xystart.y;
    col += (texture(source, vec2(xpos.r, y0)).rgb * xtaps.r +
        texture(source, vec2(xpos.g, y0)).rgb * xtaps.g +
        texture(source, vec2(xpos.b, y0)).rgb * xtaps.b +
        texture(source, vec2(xpos.a, y0)).rgb * xtaps.a) * ytaps.r;

    float y1 = xystart.y + stepxy.y;
    col += (texture(source, vec2(xpos.r, y1)).rgb * xtaps.r +
        texture(source, vec2(xpos.g, y1)).rgb * xtaps.g +
        texture(source, vec2(xpos.b, y1)).rgb * xtaps.b +
        texture(source, vec2(xpos.a, y1)).rgb * xtaps.a) * ytaps.g;

    float y2 = xystart.y + stepxy.y * 2.0;
    col += (texture(source, vec2(xpos.r, y2)).rgb * xtaps.r +
        texture(source, vec2(xpos.g, y2)).rgb * xtaps.g +
        texture(source, vec2(xpos.b, y2)).rgb * xtaps.b +
        texture(source, vec2(xpos.a, y2)).rgb * xtaps.a) * ytaps.b;

    float y3 = xystart.y + stepxy.y * 3.0;
    col += (texture(source, vec2(xpos.r, y3)).rgb * xtaps.r +
        texture(source, vec2(xpos.g, y3)).rgb * xtaps.g +
        texture(source, vec2(xpos.b, y3)).rgb * xtaps.b +
        texture(source, vec2(xpos.a, y3)).rgb * xtaps.a) * ytaps.a;

    return col;
}

// Level-zero variant for compatibility with backends that have mipmapped
// sampler artifacts. Retains the same tap geometry and bilinear addressing.
vec3 sample_bicubic_lod0(sampler2D source, vec2 uv, vec2 stepxy, float B, float C)
{
    vec2 pos = uv + stepxy / 2.0;
    vec2 f = fract(pos / stepxy);

    vec4 xtaps = bicubic_weights(f.x, B, C);
    vec4 ytaps = bicubic_weights(f.y, B, C);
    xtaps /= (xtaps.r + xtaps.g + xtaps.b + xtaps.a);
    ytaps /= (ytaps.r + ytaps.g + ytaps.b + ytaps.a);

    vec2 xystart = (-1.5 - f) * stepxy + pos;

    vec4 xpos = vec4(xystart.x,
        xystart.x + stepxy.x,
        xystart.x + stepxy.x * 2.0,
        xystart.x + stepxy.x * 3.0);

    vec3 col = vec3(0.0);

    float y0 = xystart.y;
    col += (textureLod(source, vec2(xpos.r, y0), 0.0).rgb * xtaps.r +
        textureLod(source, vec2(xpos.g, y0), 0.0).rgb * xtaps.g +
        textureLod(source, vec2(xpos.b, y0), 0.0).rgb * xtaps.b +
        textureLod(source, vec2(xpos.a, y0), 0.0).rgb * xtaps.a) * ytaps.r;

    float y1 = xystart.y + stepxy.y;
    col += (textureLod(source, vec2(xpos.r, y1), 0.0).rgb * xtaps.r +
        textureLod(source, vec2(xpos.g, y1), 0.0).rgb * xtaps.g +
        textureLod(source, vec2(xpos.b, y1), 0.0).rgb * xtaps.b +
        textureLod(source, vec2(xpos.a, y1), 0.0).rgb * xtaps.a) * ytaps.g;

    float y2 = xystart.y + stepxy.y * 2.0;
    col += (textureLod(source, vec2(xpos.r, y2), 0.0).rgb * xtaps.r +
        textureLod(source, vec2(xpos.g, y2), 0.0).rgb * xtaps.g +
        textureLod(source, vec2(xpos.b, y2), 0.0).rgb * xtaps.b +
        textureLod(source, vec2(xpos.a, y2), 0.0).rgb * xtaps.a) * ytaps.b;

    float y3 = xystart.y + stepxy.y * 3.0;
    col += (textureLod(source, vec2(xpos.r, y3), 0.0).rgb * xtaps.r +
        textureLod(source, vec2(xpos.g, y3), 0.0).rgb * xtaps.g +
        textureLod(source, vec2(xpos.b, y3), 0.0).rgb * xtaps.b +
        textureLod(source, vec2(xpos.a, y3), 0.0).rgb * xtaps.a) * ytaps.a;

    return col;
}

// Fast 4x4 Mitchell-Netravali sampling: merges each adjacent tap pair into one hardware bilinear fetch,
// reducing 16 point samples to 4 bilinear samples with identical kernel shape.
// REQUIRES the source sampler to use linear (bilinear) filtering.
// uv is normalized, stepxy is one texel, and B/C are kernel shape parameters.
// Returns RGB; edge addressing follows sampler state. Set filter_linearN = true
// for this pass in the .slangp preset.
vec3 sample_bicubic_fast(sampler2D source, vec2 uv, vec2 stepxy, float B, float C)
{
    vec2 pos = uv + stepxy / 2.0;
    vec2 f = fract(pos / stepxy);

    vec4 wx = bicubic_weights(f.x, B, C);
    vec4 wy = bicubic_weights(f.y, B, C);
    wx /= (wx.r + wx.g + wx.b + wx.a);
    wy /= (wy.r + wy.g + wy.b + wy.a);

    vec2 xystart = (-1.5 - f) * stepxy + pos;

    // Merged pair weights along each axis
    float wx01 = wx.r + wx.g;
    float wx23 = wx.b + wx.a;
    float wy01 = wy.r + wy.g;
    float wy23 = wy.b + wy.a;

    // Bilinear sample positions: tap_i position + (w_{i+1}/w_pair) * step
    // Guard against degenerate cases (e.g. Catmull-Rom at f=0 where wx23->0)
    float xA = xystart.x + (wx.g / max(wx01, EPS)) * stepxy.x;
    float xB = xystart.x + (2.0 + wx.a / max(wx23, EPS)) * stepxy.x;
    float yA = xystart.y + (wy.g / max(wy01, EPS)) * stepxy.y;
    float yB = xystart.y + (2.0 + wy.a / max(wy23, EPS)) * stepxy.y;

    return
        texture(source, vec2(xA, yA)).rgb * (wx01 * wy01) +
        texture(source, vec2(xB, yA)).rgb * (wx23 * wy01) +
        texture(source, vec2(xA, yB)).rgb * (wx01 * wy23) +
        texture(source, vec2(xB, yB)).rgb * (wx23 * wy23);
}

// Fast 4x4 variant that explicitly uses level zero for compatibility.
vec3 sample_bicubic_fast_lod0(sampler2D source, vec2 uv, vec2 stepxy, float B, float C)
{
    vec2 pos = uv + stepxy / 2.0;
    vec2 f = fract(pos / stepxy);

    vec4 wx = bicubic_weights(f.x, B, C);
    vec4 wy = bicubic_weights(f.y, B, C);
    wx /= (wx.r + wx.g + wx.b + wx.a);
    wy /= (wy.r + wy.g + wy.b + wy.a);

    vec2 xystart = (-1.5 - f) * stepxy + pos;

    float wx01 = wx.r + wx.g;
    float wx23 = wx.b + wx.a;
    float wy01 = wy.r + wy.g;
    float wy23 = wy.b + wy.a;

    float xA = xystart.x + (wx.g / max(wx01, EPS)) * stepxy.x;
    float xB = xystart.x + (2.0 + wx.a / max(wx23, EPS)) * stepxy.x;
    float yA = xystart.y + (wy.g / max(wy01, EPS)) * stepxy.y;
    float yB = xystart.y + (2.0 + wy.a / max(wy23, EPS)) * stepxy.y;

    return
        textureLod(source, vec2(xA, yA), 0.0).rgb * (wx01 * wy01) +
        textureLod(source, vec2(xB, yA), 0.0).rgb * (wx23 * wy01) +
        textureLod(source, vec2(xA, yB), 0.0).rgb * (wx01 * wy23) +
        textureLod(source, vec2(xB, yB), 0.0).rgb * (wx23 * wy23);
}

#endif
