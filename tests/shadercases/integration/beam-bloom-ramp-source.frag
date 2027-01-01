#version 450

// Stage-test picture for the beam pass: a 1024 x 512 horizontal ramp with constant alpha 0.5.
// Texel centers hold (x + 0.5) / 1024, so a linear mip chain keeps the ramp exact at every level,
// and bicubic taps reproduce it. The harness uses pixel centers directly.
layout(location = 0) out vec4 color;

void main()
{
    float x = gl_FragCoord.x / 1024.0;
    color = vec4(vec3(x), 0.5);
}
