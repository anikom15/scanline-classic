    float phase_cycles;
    float phase_initial;
    if (!experiment_famicom_phase(vTimingProfileMode, config.OriginalSize.y, frame, field,
        offset, uint(sample_index), uint(raster.y), PalMode > 0.5, phase_initial, phase_cycles)) {
        FragColor = vec4(-2.0);
        return;
    }
    int phase_index = int(mod(floor(fma(12.0, phase_cycles, 1e-4)), 12.0));
