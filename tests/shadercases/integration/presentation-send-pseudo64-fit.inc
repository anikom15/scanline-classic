experiment_send_presentation_fits(texelFetch(Timing, ivec2(8, 0), 0).xyz,
    timing.height, timing.width, timing.pattern, timing.exception,
    ivec2(cfetch_timing_raster_record(Timing).xy), config.OutputSize.xy)
