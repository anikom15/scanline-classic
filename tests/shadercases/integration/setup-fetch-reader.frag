#version 450
#extension GL_GOOGLE_include_directive : require
#include "cfetch-system-setup.inc"
#include "cfetch-system-component-setup.inc"
#include "cfetch-system-yc-filter-setup.inc"
#include "cfetch-display-setup-yc.inc"
#include "cfetch-display-beam-setup.inc"
#include "beam-math.inc"
#include "cfetch-display-clamp-setup.inc"

layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 1) uniform sampler2D Setup;
layout(location = 0) out vec4 result;

void main()
{
    int record = int(gl_FragCoord.x);
    vec2 size = vec2(
        uintBitsToFloat(input_data.words[41]),
        uintBitsToFloat(input_data.words[42]));
    bool system = input_data.words[43] == 1u;
    bool component = input_data.words[43] == 2u;
    bool yc_filter = input_data.words[43] == 3u;
    bool beam_setup = input_data.words[43] == 4u;
    bool clamp_setup = input_data.words[43] == 5u;
    bool valid = clamp_setup ? cfetch_display_clamp_setup_valid(Setup, size)
        : beam_setup ? cfetch_display_beam_setup_valid(Setup, size)
        : yc_filter ? cfetch_system_yc_filter_setup_valid(Setup, size)
        : component ? cfetch_system_component_setup_valid(Setup, size)
        : system ? cfetch_system_setup_valid(Setup, size)
        : cfetch_display_setup_yc_valid(Setup, size);
    result = vec4(0.0);
    if (!valid)
        return;
    if (record == 0)
        result.x = 1.0;
    else if (beam_setup && record == 1) {
        BeamFrame frame = cfetch_display_beam_setup(Setup);
        result = vec4(frame.mask_aspect, frame.output_width, frame.presentation_height,
            frame.field_height);
    } else if (beam_setup && record == 2) {
        BeamFrame frame = cfetch_display_beam_setup(Setup);
        result = vec4(frame.reference_scale, frame.active_center);
    }
    else if (beam_setup && record == 4)
        result.x = beam_fitted_output_height(cfetch_display_beam_setup(Setup).presentation_height,
            uintBitsToFloat(input_data.words[40]));
    else if (clamp_setup && record == 1)
        result = cfetch_display_clamp_setup_frame(Setup);
    else if (clamp_setup && record == 2)
        result = cfetch_display_clamp_setup_dimensions(Setup);
    else if (clamp_setup && record == 3)
        result = cfetch_display_clamp_setup_active(Setup);
    else if (clamp_setup && record == 4)
        result = cfetch_display_clamp_setup_limits(Setup);
    else if (clamp_setup && record == 5)
        result = cfetch_display_clamp_setup_pattern(Setup);
    else if (clamp_setup && record == 6)
        result = cfetch_display_clamp_setup_raster(Setup);
    else if (clamp_setup && record == 7)
        result = cfetch_display_clamp_setup_horizontal_phase(Setup);
    else if (system && record == 1)
        result = cfetch_system_setup_bandlimit(Setup);
    else if (system && record == 2)
        result.x = cfetch_system_setup_noise_valid(Setup, size)
            ? cfetch_system_setup_noise_max_lod(Setup) : 0.0;
    else if (system && record == 3)
        result = cfetch_system_setup_bandlimit_vga(Setup);
    else if (system && record == 4)
        result = vec4(
            cfetch_system_setup_sd_bandlimit_valid(Setup, size) ? 1.0 : 0.0,
            cfetch_system_setup_vga_bandlimit_valid(Setup, size) ? 1.0 : 0.0,
            cfetch_system_setup_noise_valid(Setup, size) ? 1.0 : 0.0,
            cfetch_system_setup_filter_type(Setup));
    else if (component && record == 1)
        result = cfetch_system_component_filter_design(Setup);
    else if (component && record == 2)
        result = vec4(cfetch_system_component_filter_gain(Setup), 0.0);
    else if (component && record == 3)
        result = vec4(cfetch_system_component_filter_type(Setup), 0.0, 0.0, 0.0);
    else if (component && record == 4)
        result = vec4(cfetch_system_component_filter_normalization(Setup), 0.0);
    else if (component && record == 5)
        result = vec4(cfetch_system_component_filter_tap(Setup, 0), 0.0);
    else if (yc_filter && record == 1)
        result = cfetch_system_yc_luma_filter_design(Setup);
    else if (yc_filter && record == 2)
        result = cfetch_system_yc_chroma_filter_design(Setup);
    else if (yc_filter && record == 3)
        result = cfetch_system_yc_chroma_filter_timing(Setup);
    else if (yc_filter && record == 4)
        result = vec4(cfetch_system_yc_filter_type(Setup), 0.0, 0.0, 0.0);
    else if (yc_filter && record == 5)
        result = vec4(cfetch_system_yc_trap_normalization(Setup), 0.0);
    else if (yc_filter && record == 6)
        result = cfetch_system_yc_filter_tap(Setup, 0);
    else if (!system && record == 1)
        result = cfetch_display_setup_yc_cv_filter(Setup);
    else if (!system && record == 2)
        result = cfetch_display_setup_yc_cv_receiver(Setup);
    else if (!system && record == 3)
        result = cfetch_display_setup_yc_sharpen_filters(Setup);
    else if (!system && record == 4)
        result = cfetch_display_setup_yc_sharpen_params(Setup);
    else if (!system && record == 5)
        result = cfetch_display_setup_yc_decoder(Setup);
    else if (!system && record == 6)
        result = cfetch_display_setup_yc_y_filter(Setup);
    else if (!system && record == 7)
        result = cfetch_display_setup_yc_c_filter(Setup);
    else if (!system && record == 8)
        result = vec4(cfetch_display_setup_yc_cv_notch_normalization(Setup), 0.0);
    else if (!system && record == 9)
        result = cfetch_display_setup_yc_cv_tap(Setup, 0);
    else if (!system && record == 10)
        result = vec4(cfetch_display_setup_yc_sharpen_tap(Setup, 0), 0.0, 0.0);
}
