#include "pseudo64-profile-raster.inc"

bool experiment_profile_presentation_fits(int mode, float height, uint frame_count, float field_odd,
    uvec2 width, vec2 texture_size)
{
    ExperimentGeometry geometry;
    if (mode < 0 || !experiment_geometry_profile(mode, height, frame_count, field_odd, geometry)
        || isnan(height) || isinf(height) || height <= 0.0
        || isnan(texture_size.x) || isinf(texture_size.x) || texture_size.x <= 0.0
        || width.y >= 0x7ff00000u)
        return false;
    uint lines = uint(ceil(geometry.lines));
    if (!(texture_size.y >= float(lines)))
        return false;
    for (uint line = 0u; line < lines; ++line) {
        uvec2 current = uvec2(experiment_geometry_clock_start(line, geometry), 0u);
        uvec2 next = uvec2(experiment_geometry_clock_start(line + 1u, geometry), 0u);
        uint line_width = experiment_geometry_boundary(width, next.x - current.x, geometry.nominal);
        if (line_width == 0xffffffffu || line_width == 0u || texture_size.x < float(line_width))
            return false;
    }
    return true;
}
