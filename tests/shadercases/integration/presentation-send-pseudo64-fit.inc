experiment_send_presentation_fits(texelFetch(Timing, ivec2(8, 0), 0).xyz,
    timing.height, timing.width, timing.pattern, timing.exceptions,
    timing_send_raster_exception(Timing), config.OutputSize.xy)
