    uvec2 experiment_clock;
    vec3 experiment_parts;
    uvec2 experiment_width = experiment_profile_width(mode, @WIDTH_RATES@,
        experiment_clock, experiment_parts);
