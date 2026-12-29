    KaiserFilter yfilt, cfilt;
    vec3 gain, bias;
    display_ycc_frame(mode, original_size, source_size, output_size, frame, field,
        word_float(base + 3u), word_float(base + 4u), word_float(base + 5u),
        word_float(base + 14u), word_float(base + 15u), word_float(base + 16u), word_float(base + 17u),
        0.0, 0.0, 0.0, 0.0, false, yfilt, cfilt, frame_height, input_length, output_length,
        input_width, output_width, gain, bias, deskew, carry, factor, packed_width, fits, base_width,
        pattern, exceptions);
    result = display_ycc_sample(Source, Source, false, source_size.xy, pixel, yfilt, cfilt,
        frame_height, input_length, output_length, input_width, output_width, vec3(1.0), vec3(0.0),
        deskew, carry, factor, packed_width, fits, base_width, pattern, exceptions, RGB_TO_Y_601,
        false, true, word_float(base + 18u), 0.0, 0.0, 0.0);
