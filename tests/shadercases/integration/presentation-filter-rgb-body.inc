    KaiserFilter filt;
    bool vga = input_data.words[base + 19u] != 0u;
    display_rgb_frame(mode, original_size, source_size, output_size, frame, field,
        vga ? 0.0 : 32.0, output_rate, vga, word_float(base + 14u), word_float(base + 15u),
        filt, frame_height, input_length, output_length, input_width, output_width, packed_width,
        fits, base_width, deskew, carry, factor, pattern, exceptions, sample_ratio);
    result = display_rgb_sample(Source, Source, false, source_size.xy, pixel, filt, frame_height, input_length,
        output_length, input_width, output_width, packed_width, fits, base_width, deskew, carry,
        factor, pattern, exceptions, sample_ratio, vga, 0.0, 0.0);
