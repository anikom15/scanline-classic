#include "pseudo64-profile-raster.inc"

bool experiment_profile_storage_length(ExperimentGeometry geometry, uvec2 width,
                                       out float length)
{
    float pairs = floor(geometry.lines * 0.5);
    float clocks = pairs * float(geometry.odd + geometry.even)
        + (geometry.lines - pairs * 2.0) * float(geometry.odd);
    if (geometry.exception_line != 0u && geometry.lines >= float(geometry.exception_line))
        clocks += float(geometry.exception_delta);
    if (!(clocks > 0.0 && clocks < 16777216.0 && floor(clocks) == clocks))
        return false;
    uint exact = experiment_geometry_boundary(width, uint(clocks), geometry.nominal);
    if (exact == 0xffffffffu)
        return false;
    length = max(float(exact), 1.0);
    return true;
}
