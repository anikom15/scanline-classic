#version 450

// Stage-test picture for the debug passthrough: red and green hold the pixel's integer texel
// index, blue and alpha are constants. The passthrough copies texels, so each output pixel must
// report the texel under its own coordinate.
layout(location = 0) out vec4 color;

void main()
{
    color = vec4(floor(gl_FragCoord.x), floor(gl_FragCoord.y), 0.25, 0.5);
}
