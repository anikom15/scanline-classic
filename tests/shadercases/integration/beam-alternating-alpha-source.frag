#version 450

// Stage-test picture for the diagnostic alpha path: a 1024 x 512 picture with constant colour and
// alpha that alternates per texel column (0 on even columns, 1 on odd). Level-zero bilinear
// samples follow the alternation; a heavily averaged mip level sits near 0.5. The stage test
// uses this to tell a level-zero read from an implicit-derivative read.
layout(location = 0) out vec4 color;

void main()
{
    float parity = mod(floor(gl_FragCoord.x), 2.0);
    color = vec4(0.5, 0.5, 0.5, parity);
}
