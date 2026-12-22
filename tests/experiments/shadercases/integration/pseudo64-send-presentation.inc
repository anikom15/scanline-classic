#include "pseudo64-profile-raster.inc"
#include "pseudo64-scale.inc"

uvec2 experiment_send_half_width(uvec2 width)
{
    if (width.y < 0x40000000u)
        return uvec2(0u, 0x3ff00000u);
    return experiment_pseudo64_half(width);
}

bool experiment_send_presentation_fits(vec3 parts, float height, float nominal, vec4 pattern,
    ivec2 exceptions, ivec2 exception, vec2 texture_size)
{
    if (!(height > 0.0) || !(nominal > 0.0) || !(texture_size.y >= ceil(height))
        || !(parts.x >= 1.0))
        return false;
    uvec2 width = experiment_send_half_width(experiment_geometry_unpack_width(parts));
    float maximum = nominal;
    if (exceptions.x != -1) {
        float lines = ceil(height);
        float odd_count = ceil(lines * 0.5);
        float even_count = floor(lines * 0.5);
        float exception_width = 0.0;
        if (exceptions.y == 1 && exception.x >= 1 && float(exception.x) <= lines) {
            bool odd = (exception.x % 2) != 0;
            exception_width = (odd ? pattern.x : pattern.y) + float(exception.y);
            if (odd)
                odd_count -= 1.0;
            else
                even_count -= 1.0;
        }
        maximum = max(exception_width, max(odd_count > 0.0 ? pattern.x : 0.0,
                                          even_count > 0.0 ? pattern.y : 0.0));
    }
    if (!(maximum > 0.0) || maximum >= 16777216.0 || nominal >= 16777216.0
        || ceil(height) * maximum > 16777216.0)
        return false;
    uint required = experiment_geometry_boundary(width, uint(maximum), uint(nominal));
    return required != 0xffffffffu && texture_size.x >= float(required);
}
