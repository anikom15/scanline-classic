    uvec2 raster_value = experiment_geometry_position(width, geometry, uint(sample_index));
    vec2 raster = vec2(raster_value);
    if (!(raster.x >= ActivePlacement.x && raster.x < ActivePlacement.x + config.OriginalSize.x * ClockFactor
        && raster.y >= ActivePlacement.y && raster.y < ActivePlacement.y + ActivePlacement.z)) {
