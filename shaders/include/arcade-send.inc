// Filename: arcade-send.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#include "arcade-timing.inc"
#include "frameh-state.inc"
#include "timing-send.inc"

#ifndef ARCADE_SEND_INC
#define ARCADE_SEND_INC

// Arcade General timing for one frame, in the values of the 1016 Timing layout.
//
// Fields:
//   - `frame`: FrameH state with mode 0; records 0 to 4 and the record 6 raster exception
//   - `working_length`: working-domain storage length in samples
//   - `porch_top`: record 6 extras, the clamp porch end and the beam active top
//   - `sync`: record 5, horizontal sync clocks and vertical sync lines
//   - `yc`: record 7, phase, pixel rate, subcarrier rate and PAL selection
//   - `sample_geometry`: record 8, working width, output width, output rate and zero
//   - `working_geometry`: record 9, working length, packed width, working rate and horizontal frequency
//   - `field_rate`: record 10, modeled field rate and modeled field rate times the subframe count
struct ArcadeSend {
    FrameHState frame;
    float working_length;
    vec2 porch_top;
    vec2 sync;
    vec4 yc;
    vec4 sample_geometry;
    vec4 working_geometry;
    vec2 field_rate;
};

// Derive Arcade General timing for one frame and apply the shared verdict.
//
// The order follows doc/JAMMA_TIMING.md and doc/jamma/timing-refinement-plan.md: the scan, the
// field height, the content class, the estimated line count, the dot clock, the clock factor, the
// refinement of the pixel clock, the horizontal frequency and the line count, the modeled field
// rate, the sample geometry and the field fit. The geometry uses the refined values. Any rule in
// the Send contract that fails returns false, and the caller writes zero to every texel.
//
// Parameters:
//   - `source`: source width and height, OriginalSize.xy
//   - `aspect`: OriginalAspect, the displayed width to height ratio
//   - `fps`: OriginalFPS, the frame rate that sets the estimated line count and the refinement target
//   - `frame_count`: FrameCount
//   - `field_odd`: FIELD_ODD; above 0.5 makes the first field odd
//   - `total_subframes`: TotalSubFrames, at least 1
//   - `monitor`: ARCADE_MONITOR, 0 SD, 1 medium or 2 high
//   - `interlace`: ARCADE_INTERLACE, 0 never or 1 by source height
//   - `timing_mode`: TIMING_MODE, 0 detects the class and 1 to 3 force low, medium or high
//   - `profile`: TIMING_PROFILE, which must be 0 for Arcade General
//   - `send`: out, the derived values
//
// Returns: true when the Timing texture may be published
bool arcade_send_derive(vec2 source, float aspect, float fps, uint frame_count, float field_odd,
    uint total_subframes, float monitor, float interlace, float timing_mode, float profile,
    out ArcadeSend send)
{
    if (profile != 0.0 || !timing_send_positive(source.x) || !timing_send_positive(source.y)
        || !timing_send_positive(aspect) || !timing_send_positive(fps) || total_subframes == 0u
        || !timing_send_positive(fps * float(total_subframes)))
        return false;
    if (!arcade_source_height_accepted(source.y))
        return false;
    if (monitor != floor(monitor) || monitor < 0.0 || monitor > 2.0)
        return false;
    if (interlace != 0.0 && interlace != 1.0)
        return false;
    if (timing_mode != floor(timing_mode) || timing_mode < 0.0 || timing_mode > 3.0)
        return false;
    int monitor_index = int(monitor);

    bool interlaced = arcade_scan_interlaced(source.y, monitor_index, interlace == 1.0);
    float h = arcade_field_height(source.y, interlaced);
    int content = arcade_content_class(h, int(timing_mode));
    if (content < 0 || !arcade_monitor_accepts(content, h, monitor_index))
        return false;

    float lines_estimate = arcade_lines_per_field(fps, content, h, interlaced);
    if (!(lines_estimate > 0.0))
        return false;
    float estimate_h_frequency = lines_estimate * fps;
    float pixel_aspect = arcade_pixel_aspect(aspect, source.x, h);
    float working_rate = arcade_working_rate(content);
    float dot = arcade_dot_clock(pixel_aspect, arcade_ref_hz(content), source.x,
        estimate_h_frequency);
    float dots = arcade_dots_per_line(dot, estimate_h_frequency);
    bool half_lines = mod(2.0 * lines_estimate, 2.0) == 1.0;
    float clocks;
    int factor = arcade_clock_factor(working_rate, dot, dots, half_lines, clocks);
    if (factor == 0)
        return false;

    // The refinement makes the pixel clock exact, then derives the line rate and the line count.
    float pixel_clock;
    float h_frequency;
    float lines = arcade_refine_timing(dot, factor, clocks, fps, h, interlaced, pixel_clock,
        h_frequency);
    if (!(lines > 0.0))
        return false;
    float field_rate = h_frequency / lines;
    if (!timing_send_positive(field_rate)
        || !timing_send_positive(field_rate * float(total_subframes)))
        return false;

    float output_rate = arcade_output_rate(monitor_index);
    float working_width = arcade_working_width(working_rate, h_frequency);
    float output_width = arcade_output_width(output_rate, h_frequency);
    float native_samples = arcade_field_samples(clocks, lines);
    // The working field is ceil(working_rate * lines / h_frequency), computed exactly; a rounded
    // width times lines can land just below a whole sample and drop the last one.
    float working_samples;
    if (!arcade_ceil_ratio(working_rate, lines, h_frequency, working_samples))
        return false;
    if (native_samples > float(ARCADE_NATIVE_TEXTURE_WIDTH * ARCADE_NATIVE_TEXTURE_HEIGHT)
        || working_samples > float(ARCADE_WORKING_TEXTURE_WIDTH * ARCADE_WORKING_TEXTURE_HEIGHT))
        return false;
    uint native_packed;
    uint native_rows;
    uint working_packed;
    uint working_rows;
    if (!arcade_field_fits(uint(native_samples), ARCADE_NATIVE_TEXTURE_WIDTH,
            ARCADE_NATIVE_TEXTURE_HEIGHT, native_packed, native_rows)
        || !arcade_field_fits(uint(working_samples), ARCADE_WORKING_TEXTURE_WIDTH,
            ARCADE_WORKING_TEXTURE_HEIGHT, working_packed, working_rows))
        return false;

    int parity = arcade_field_parity(float(frame_count % 2u), field_odd > 0.5 ? 1 : 0, interlaced);
    float active_lines = arcade_active_lines(source.y, parity, interlaced);
    float blanking = arcade_blanking(clocks, source.x, float(factor));
    float hsync = arcade_horizontal_sync(blanking, clocks);
    float hback = arcade_horizontal_back_porch(blanking);
    // Centered placement, as get_frameh_state() places a mode without its own top blanking.
    float top = floor((ceil(lines) - active_lines) * 0.5);

    send.frame.mode = 0;
    send.frame.width = clocks;
    send.frame.height = lines;
    send.frame.full_height = interlaced ? 2.0 * lines : lines;
    send.frame.interlaced = interlaced ? 1.0 : 0.0;
    send.frame.field = float(parity);
    send.frame.clocks = clocks;
    send.frame.factor = float(factor);
    send.frame.packed_width = float(native_packed);
    send.frame.data_length = native_samples;
    send.frame.texture_fits = 1.0;
    send.frame.placement = vec4(blanking * 0.5, top, active_lines, 0.0);
    send.frame.pattern = vec4(clocks, clocks, clocks, lines);
    send.frame.exception = ivec2(0);
    send.working_length = working_samples;
    send.porch_top = vec2(hsync + hback, top);
    send.sync = vec2(hsync, ARCADE_VSYNC_LINES);
    send.yc = vec4(0.0, pixel_clock, 0.0, 0.0);
    send.sample_geometry = vec4(working_width, output_width, output_rate, 0.0);
    send.working_geometry = vec4(working_samples, float(working_packed), working_rate, h_frequency);
    send.field_rate = vec2(field_rate, field_rate * float(total_subframes));

    return timing_send_valid(send.frame, send.working_length, send.yc, send.sample_geometry,
        send.working_geometry, send.porch_top, send.sync);
}

#endif  // ARCADE_SEND_INC
