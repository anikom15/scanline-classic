// Filename: display-beam-frame.inc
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

#include "cfetch-display-beam-setup.inc"
#include "cfetch-timing.inc"
#include "contract-sampling.inc"
#include "timing-properties.inc"

// Include guard: the header is included once per compilation unit.
#ifndef DISPLAY_BEAM_FRAME_INC
#define DISPLAY_BEAM_FRAME_INC

// Size-independent frame geometry shared by the display beam consumers.
// `mask_aspect` is the selected display aspect; original and full heights are
// in lines; `original_width` is the whole line in source pixels; `interlaced`
// is 0 or 1; output dimensions are in samples and lines; `active_center` is
// normalized to the frame; `pixel_aspect` is source pixel width over height.
struct DisplayBeamFrame {
    float mask_aspect;
    float original_width;
    float original_height;
    float full_height;
    float interlaced;
    float output_width;
    float output_height;
    vec2 active_center;
    float pixel_aspect;
};

// Returns the pixel aspect ratio implied by a profiled dot clock.
//
// Parameters:
//   - `reference_clock_hz`: positive square-pixel clock of a progressive field
//   - `pixel_clock_hz`: positive timing pixel clock
//   - `clock_factor`: positive timing clocks per source pixel
//   - `interlaced`: true when two fields share the frame, doubling the reference
//
// Returns: source pixel width divided by height.
float display_beam_clock_pixel_aspect(float reference_clock_hz, float pixel_clock_hz,
    float clock_factor, bool interlaced)
{
    float effective_dot_clock_hz = pixel_clock_hz / clock_factor;
    return reference_clock_hz * (interlaced ? 2.0 : 1.0) / effective_dot_clock_hz;
}

// Returns the pixel aspect ratio implied by the core-reported display aspect.
// Temporary fallback for timings without a real dot clock.
//
// Parameters:
//   - `original_aspect`: core-reported display aspect ratio
//   - `original_size`: positive source image width and height in pixels
//
// Returns: source pixel width divided by height.
float display_beam_fallback_pixel_aspect(float original_aspect, vec2 original_size)
{
    return original_aspect * original_size.y / original_size.x;
}

// Returns the center of the active image relative to the frame center, in frame units.
// Positive is right and down. Arguments are source-pixel units; clock_factor converts active
// source pixels to stored horizontal samples, and interlaced inputs double vertical units.
//
// Parameters:
//   - `width`, `height`: frame size in samples and lines
//   - `source_width`, `source_height`: active source size in source pixels
//   - `clock_factor`: stored samples per active source pixel
//   - `top`: active beam top in field lines
//   - `left`: active left in source pixels
//   - `interlaced`: true when the frame is interlaced
//
// Returns: the active image center offset.
vec2 active_center_offset(
    float width, float height, float source_width, float source_height,
    float clock_factor, float top, float left, bool interlaced)
{
    float full_height = height * (interlaced ? 2.0 : 1.0);
    float top_full = top * (interlaced ? 2.0 : 1.0);
    return vec2((left + source_width * clock_factor * 0.5) / width - 0.5,
                (top_full + source_height * 0.5) / full_height - 0.5);
}

// Returns the scale that fits the whole video frame onto the 4:3 reference
// raster, filling its smaller axis. The tube shape then stretches that raster,
// so a wider mask widens the picture instead of zooming it.
//
// Parameters:
//   - `content_aspect`: positive display aspect of the full video frame
//
// Returns: per-axis magnification, one on the axis that exactly fills.
vec2 beam_reference_fill_scale(float content_aspect)
{
    const float REFERENCE_ASPECT = 4.0 / 3.0;
    return max(vec2(content_aspect / REFERENCE_ASPECT,
        REFERENCE_ASPECT / content_aspect), vec2(1.0));
}

// Builds beam frame geometry from already fetched and validated timing records.
//
// Parameters:
//   - `header`: timing payload header
//   - `geometry`: native frame geometry record
//   - `storage`: native frame storage record
//   - `placement`: active image placement record
//   - `output_width`: output width in samples
//   - `active_top`: active beam top in field lines
//   - `original_size`: source image dimensions in xy
//   - `aspect`: display aspect menu selection
//   - `pixel_aspect`: source pixel width divided by height
//
// Returns: the assembled frame geometry.
DisplayBeamFrame display_beam_frame_from_timing(vec4 header, vec4 geometry,
    vec4 storage, vec4 placement, float output_width, float active_top,
    vec4 original_size, float aspect, float pixel_aspect)
{
    DisplayBeamFrame frame;
    frame.mask_aspect = (aspect < 0.5) ? (4.0 / 3.0)
        : (aspect < 1.5) ? (16.0 / 9.0)
        : (aspect < 2.5) ? (5.0 / 4.0) : (16.0 / 10.0);
    frame.full_height = storage.w;
    frame.interlaced = geometry.x;
    frame.original_height = frame.interlaced > 0.5
        ? frame.full_height * 0.5 : header.w;
    float presentation_height = frame.interlaced > 0.5
        ? frame.full_height : frame.original_height;
    frame.output_width = output_width;
    frame.output_height = presentation_height;
    frame.pixel_aspect = pixel_aspect;
    frame.original_width = header.z / geometry.w;
    frame.active_center = active_center_offset(header.z, frame.original_height,
        original_size.x, original_size.y, geometry.w, active_top,
        placement.x, frame.interlaced > 0.5);
    return frame;
}

// Validates the Timing send and derives beam frame geometry from it.
//
// Parameters:
//   - `timing`: timing send texture
//   - `timing_size`: actual timing texture dimensions
//   - `original_size`: source image dimensions in xy
//   - `aspect`: display aspect menu selection
//   - `output_fs`: requested output sample rate in MHz, or zero for native
//   - `original_aspect`: core-reported display aspect, read only for timings
//     without a real dot clock
//   - `frame`: receives the frame geometry on success
//
// Returns: true when the timing records and pixel aspect are usable.
bool display_beam_frame_from_timing_texture(sampler2D timing, vec2 timing_size,
    vec4 original_size, float aspect, float output_fs, float original_aspect,
    out DisplayBeamFrame frame)
{
    if (timing_size.x < CFETCH_TIMING_MIN_WIDTH
        || timing_size.y != CFETCH_TIMING_HEIGHT)
        return false;
    vec4 header = texelFetch(timing, ivec2(0, 0), 0);
    vec4 exception_layout = header.x == CFETCH_TIMING_VERSION_1016
        ? texelFetch(timing, ivec2(5, 0), 0) : vec4(0.0);
    if (!cfetch_timing_valid(timing_size, header.x, exception_layout))
        return false;

    vec4 geometry = cfetch_timing_frame_geometry(timing);
    vec4 storage = cfetch_timing_frame_storage(timing);
    vec4 placement = cfetch_timing_active_placement(timing);
    vec4 sample_geometry = cfetch_timing_sample_geometry(timing);
    vec4 working_geometry = cfetch_timing_working_geometry(timing);
    vec4 signal = cfetch_timing_yc_signal(timing);
    float active_top = cfetch_timing_beam_active_top(timing);
    vec2 output_geometry = sample_geometry_from_values(signal.y, header.z,
        vec4(sample_geometry.x, working_geometry.z, sample_geometry.y, sample_geometry.z),
        output_fs);
    if (!(output_fs >= 0.0) || isnan(output_fs) || isinf(output_fs)
        || !(output_geometry.x > 0.0) || !(output_geometry.y > 0.0)
        || any(isnan(output_geometry)) || any(isinf(output_geometry))
        || !(original_size.x > 0.0) || isinf(original_size.x)
        || !(original_size.y > 0.0) || isinf(original_size.y))
        return false;

    int mode = int(header.y);
    // Sole source of the reference clock. A runtime-derived timing such as GTF
    // supplies its own square-pixel clock here.
    float reference_clock_hz = timing_profile_reference_clock_hz(mode);
    if (!(reference_clock_hz >= 0.0))
        return false;
    float pixel_aspect = reference_clock_hz > 0.0
        ? display_beam_clock_pixel_aspect(reference_clock_hz, signal.y,
            geometry.w, geometry.x > 0.5)
        : display_beam_fallback_pixel_aspect(original_aspect, original_size.xy);
    if (!(pixel_aspect > 0.0) || isinf(pixel_aspect))
        return false;

    frame = display_beam_frame_from_timing(header, geometry, storage, placement,
        output_geometry.x, active_top, original_size, aspect, pixel_aspect);
    return true;
}

// Packs one texel of the version 4 display beam setup from a frame.
//
// Parameters:
//   - `frame`: frame geometry from display_beam_frame_from_timing_texture
//   - `record`: texel index; 0 header, 1 reference scale and field height, 2 active center
//
// Returns: the texel value; zero for any other index.
vec4 display_beam_setup_record(DisplayBeamFrame frame, int record)
{
    if (record == 0)
        return vec4(CFETCH_DISPLAY_BEAM_SETUP_VERSION, frame.mask_aspect,
            frame.output_width, frame.output_height);
    if (record == 1) {
        vec2 reference_scale = beam_reference_fill_scale(
            frame.pixel_aspect * frame.original_width / max(frame.output_height, 1.0));
        return vec4(reference_scale, frame.original_height, 0.0);
    }
    if (record == 2)
        return vec4(frame.active_center, 0.0, 0.0);
    return vec4(0.0);
}

#endif  // DISPLAY_BEAM_FRAME_INC
