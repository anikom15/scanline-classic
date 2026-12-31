// Filename: arcade-timing.inc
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

// Pure Arcade General (JAMMA) timing derivation. Nothing here reads a texture or a push constant.
// The plan is doc/JAMMA_TIMING.md; the derivation and its rejection rules are its Timing derivation
// and Send contract sections. Content classes are 0 low, 1 medium and 2 high; monitors are 0 SD,
// 1 medium and 2 high.

#ifndef ARCADE_TIMING_INC
#define ARCADE_TIMING_INC

// Lowest field height, in lines, of medium content.
const float ARCADE_MEDIUM_FIELD_HEIGHT = 328.0;
// Lowest field height, in lines, of high content.
const float ARCADE_HIGH_FIELD_HEIGHT = 432.0;
// Largest source height, in lines, that the derivation accepts.
const float ARCADE_MAX_SOURCE_HEIGHT = 1056.0;
// Largest field height, in lines, that the SD monitor shows.
const float ARCADE_SD_MAX_FIELD_HEIGHT = 300.0;
// Smallest ratio of lines per field to active lines per field.
const float ARCADE_MIN_LINES_PER_ACTIVE = 1.04;
// Largest fraction of a line that is active picture; the rest is blanking.
const float ARCADE_MAX_ACTIVE_FRACTION = 0.84;
// Source height at which the SD monitor switches to interlaced scan.
const float ARCADE_SCAN_SWITCH_SD = 328.0;
// Source height at which the medium monitor switches to interlaced scan.
const float ARCADE_SCAN_SWITCH_MEDIUM = 432.0;
// Source height at which the high monitor switches to interlaced scan.
const float ARCADE_SCAN_SWITCH_HIGH = 656.0;
// Horizontal sync width as a fraction of horizontal blanking.
const float ARCADE_HSYNC_BLANKING_FRACTION = 0.45;
// Horizontal sync width as a fraction of the clocks in one line.
const float ARCADE_HSYNC_LINE_FRACTION = 0.0735;
// Horizontal back porch as a fraction of horizontal blanking.
const float ARCADE_HBACK_BLANKING_FRACTION = 0.40;
// Vertical sync width, in lines.
const float ARCADE_VSYNC_LINES = 3.0;
// Largest vertical back porch, in lines.
const float ARCADE_VBACK_MAX_LINES = 15.0;
// Vertical back porch as a fraction of the lines left after the field and sync.
const float ARCADE_VBACK_LINE_FRACTION = 0.6;
// Largest clock factor that the search tries.
const int ARCADE_MAX_CLOCK_FACTOR = 256;
// Clock-factor errors closer than this are a tie, and the smaller factor wins. Exact ties, such as
// the factors of a dot count that is an exact multiple of a line, differ only by float rounding.
const float ARCADE_CLOCK_TIE = 1.0e-6;
// Reference square-pixel clock of low content, in hertz: 135 MHz / 22.
const float ARCADE_REF_HZ_LOW = 135000000.0 / 22.0;
// Ratio of the medium reference clock to the low reference clock.
const float ARCADE_REF_HZ_MEDIUM_RATIO = 2.25;
// Ratio of the high reference clock to the low reference clock.
const float ARCADE_REF_HZ_HIGH_RATIO = 4.0;
// Width, in samples, of the working texture.
const uint ARCADE_WORKING_TEXTURE_WIDTH = 2048u;
// Height, in rows, of the working texture.
const uint ARCADE_WORKING_TEXTURE_HEIGHT = 1024u;
// Width, in samples, of the native texture.
const uint ARCADE_NATIVE_TEXTURE_WIDTH = 2048u;
// Height, in rows, of the native texture.
const uint ARCADE_NATIVE_TEXTURE_HEIGHT = 2048u;

// Content class of a field, from its height and the TIMING_MODE parameter.
//
// Parameters:
//   - `field_height`: field height in lines, above 0
//   - `timing_mode`: 0 detects the class from the height; 1, 2 and 3 force low, medium and high
//
// Returns: 0 low, 1 medium, 2 high; -1 for a height above 1056 or a timing mode outside 0 to 3
int arcade_content_class(float field_height, int timing_mode)
{
    if (timing_mode < 0 || timing_mode > 3)
        return -1;
    if (timing_mode > 0)
        return timing_mode - 1;
    if (!(field_height > 0.0) || field_height > ARCADE_MAX_SOURCE_HEIGHT)
        return -1;
    if (field_height < ARCADE_MEDIUM_FIELD_HEIGHT)
        return 0;
    if (field_height < ARCADE_HIGH_FIELD_HEIGHT)
        return 1;
    return 2;
}

// Whether a monitor can show a field of a given class and height.
//
// Parameters:
//   - `content_class`: class from arcade_content_class, 0 to 2
//   - `field_height`: field height in lines
//   - `monitor`: 0 SD, 1 medium, 2 high
//
// Returns: true when the class is at most the monitor's class and, on SD, the field is at most 300 lines
bool arcade_monitor_accepts(int content_class, float field_height, int monitor)
{
    if (monitor < 0 || monitor > 2 || content_class < 0 || content_class > monitor)
        return false;
    return monitor != 0 || field_height <= ARCADE_SD_MAX_FIELD_HEIGHT;
}

// Whether a source height is in the range the derivation accepts.
//
// Parameters:
//   - `source_height`: source height in lines, `OriginalSize.y`
//
// Returns: true for a height above 0 and at most 1056; false for NaN, infinity or a larger value
bool arcade_source_height_accepted(float source_height)
{
    return source_height > 0.0 && source_height <= ARCADE_MAX_SOURCE_HEIGHT;
}

// Whether a source is scanned in interlaced fields.
//
// Parameters:
//   - `source_height`: source height in lines
//   - `monitor`: 0 SD, 1 medium, 2 high; other values return false
//   - `interlace_allowed`: the preset's ARCADE_INTERLACE setting
//
// Returns: true when interlacing is allowed and the source height is at or above the monitor's switch point
bool arcade_scan_interlaced(float source_height, int monitor, bool interlace_allowed)
{
    float switch_height;
    if (monitor == 0)
        switch_height = ARCADE_SCAN_SWITCH_SD;
    else if (monitor == 1)
        switch_height = ARCADE_SCAN_SWITCH_MEDIUM;
    else if (monitor == 2)
        switch_height = ARCADE_SCAN_SWITCH_HIGH;
    else
        return false;
    return interlace_allowed && source_height >= switch_height;
}

// Field height of a source, from its scan.
//
// Parameters:
//   - `source_height`: source height in lines
//   - `interlaced`: true for two fields per frame
//
// Returns: ceil(source_height / 2) when interlaced, otherwise the source height
float arcade_field_height(float source_height, bool interlaced)
{
    return interlaced ? ceil(source_height / 2.0) : source_height;
}

// Parity of the field shown for a frame; 0 is an even field.
//
// Parameters:
//   - `frame_count`: RetroArch frame counter, a non-negative whole number
//   - `field_odd`: FIELD_ODD parameter; 1 makes the first field odd
//   - `interlaced`: true for two fields per frame; progressive sources return 0
//
// Returns: 0 or 1
int arcade_field_parity(float frame_count, int field_odd, bool interlaced)
{
    return interlaced ? (int(frame_count) + field_odd) % 2 : 0;
}

// Number of source lines shown in one field.
//
// Parameters:
//   - `source_height`: source height in lines
//   - `parity`: 0 for the even field, 1 for the odd field
//   - `interlaced`: true for two fields per frame
//
// Returns: floor((source_height - parity + 1) / 2) when interlaced, otherwise the source height
float arcade_active_lines(float source_height, int parity, bool interlaced)
{
    return interlaced ? floor((source_height - float(parity) + 1.0) / 2.0) : source_height;
}

// Nominal lines per field of a class.
//
// Parameters:
//   - `content_class`: class from arcade_content_class
//
// Returns: 262, 393 or 524 lines; 0 for a class outside 0 to 2
float arcade_nominal_lines(int content_class)
{
    if (content_class == 0)
        return 262.0;
    if (content_class == 1)
        return 393.0;
    if (content_class == 2)
        return 524.0;
    return 0.0;
}

// Nominal horizontal line rate of a class.
//
// Parameters:
//   - `content_class`: class from arcade_content_class
//
// Returns: 15625, 23437.5 or 31250 hertz; 0 for a class outside 0 to 2
float arcade_line_rate(int content_class)
{
    if (content_class == 0)
        return 15625.0;
    if (content_class == 1)
        return 23437.5;
    if (content_class == 2)
        return 31250.0;
    return 0.0;
}

// Square-pixel reference clock of a class.
//
// Parameters:
//   - `content_class`: class from arcade_content_class
//
// Returns: the low clock, 2.25 times it for medium and 4 times it for high, in hertz; 0 outside 0 to 2
float arcade_ref_hz(int content_class)
{
    if (content_class == 0)
        return ARCADE_REF_HZ_LOW;
    if (content_class == 1)
        return ARCADE_REF_HZ_LOW * ARCADE_REF_HZ_MEDIUM_RATIO;
    if (content_class == 2)
        return ARCADE_REF_HZ_LOW * ARCADE_REF_HZ_HIGH_RATIO;
    return 0.0;
}

// Working sample rate of a class, which sets the bandlimit.
//
// Parameters:
//   - `content_class`: class from arcade_content_class
//
// Returns: 32, 48 or 64 MHz; 0 for a class outside 0 to 2
float arcade_working_rate(int content_class)
{
    if (content_class == 0)
        return 32000000.0;
    if (content_class == 1)
        return 48000000.0;
    if (content_class == 2)
        return 64000000.0;
    return 0.0;
}

// Output sample rate of a monitor.
//
// Parameters:
//   - `monitor`: 0 SD, 1 medium, 2 high
//
// Returns: 16, 24 or 32 MHz; 0 for a monitor outside 0 to 2
float arcade_output_rate(int monitor)
{
    if (monitor == 0)
        return 16000000.0;
    if (monitor == 1)
        return 24000000.0;
    if (monitor == 2)
        return 32000000.0;
    return 0.0;
}

// Rounds a lines-per-field estimate to a count a field can hold, and applies the minimum.
//
// Interlaced fields take a whole number plus a half line. Progressive fields take a half line,
// or a whole line when `whole_lines` is set. The minimum is 1.04 lines per active line, rounded
// up to a whole line for progressive fields and to a whole line plus a half when interlaced.
//
// Parameters:
//   - `estimate`: lines per field before rounding, above 0
//   - `field_height`: field height in lines, above 0
//   - `interlaced`: true for two fields per frame
//   - `whole_lines`: true to round a progressive field to a whole line; ignored when interlaced
//
// Returns: lines per field, including vertical blanking, never below the minimum
float arcade_snap_lines(float estimate, float field_height, bool interlaced, bool whole_lines)
{
    if (interlaced)
        return max(floor(estimate) + 0.5, ceil(ARCADE_MIN_LINES_PER_ACTIVE * field_height - 0.5) + 0.5);
    if (whole_lines)
        return max(floor(estimate + 0.5), ceil(ARCADE_MIN_LINES_PER_ACTIVE * field_height));
    return max(floor(2.0 * estimate + 0.5) / 2.0, ceil(ARCADE_MIN_LINES_PER_ACTIVE * field_height));
}

// Lines per field, which fps alone does not fix.
//
// Starts from the nominal line count for the class and corrects it so that the field rate
// matches fps, keeping the minimum lines per active line.
//
// Parameters:
//   - `fps`: field rate in hertz, above 0
//   - `content_class`: class from arcade_content_class
//   - `field_height`: field height in lines
//   - `interlaced`: true for two fields per frame; the count is then a whole number plus a half
//
// Returns: lines per field, including vertical blanking; 0 for an invalid class
float arcade_lines_per_field(float fps, int content_class, float field_height, bool interlaced)
{
    float n = arcade_line_rate(content_class) / fps;
    return arcade_snap_lines(n, field_height, interlaced, false);
}

// Pixel aspect of the square-pixel model: the ratio of pixel height to width.
//
// Parameters:
//   - `aspect`: OriginalAspect, the displayed width to height ratio of the picture
//   - `width`: source width in samples, `OriginalSize.x`, above 0
//   - `field_height`: field height in lines, above 0
//
// Returns: aspect * field_height / width; the caller guarantees the inputs are positive
float arcade_pixel_aspect(float aspect, float width, float field_height)
{
    return aspect * field_height / width;
}

// Dot clock, the rate of one picture dot in hertz.
//
// The square-pixel clock sets the dot clock, but it is never below the rate that leaves the
// minimum horizontal blanking.
//
// Parameters:
//   - `pixel_aspect`: pixel aspect from arcade_pixel_aspect, above 0
//   - `ref_hz`: square-pixel reference clock from arcade_ref_hz, in hertz
//   - `width`: source width in samples
//   - `h_frequency`: horizontal frequency in hertz, lines per field times fps
//
// Returns: the larger of ref_hz / pixel_aspect and width * h_frequency / 0.84, in hertz
float arcade_dot_clock(float pixel_aspect, float ref_hz, float width, float h_frequency)
{
    return max(ref_hz / pixel_aspect, width * h_frequency / ARCADE_MAX_ACTIVE_FRACTION);
}

// Dots per line, not rounded; the clock factor is chosen after this.
//
// Parameters:
//   - `dot_clock`: dot clock in hertz from arcade_dot_clock
//   - `h_frequency`: horizontal frequency in hertz, above 0
//
// Returns: dot_clock / h_frequency
float arcade_dots_per_line(float dot_clock, float h_frequency)
{
    return dot_clock / h_frequency;
}

// Clock factor that makes the master clocks per line closest to a whole number.
//
// The factor must bring the dot clock into [working_rate, 2 * working_rate]. Each candidate's
// whole clock count is forced to be even when the line count is a half, so fields hold a whole
// number of clocks. The candidate with the smallest relative error wins; ties go to the
// smaller factor. Factors above ARCADE_MAX_CLOCK_FACTOR are not searched.
//
// Parameters:
//   - `working_rate`: working sample rate in hertz from arcade_working_rate
//   - `dot_clock`: dot clock in hertz
//   - `dots`: dots per line from arcade_dots_per_line, not rounded
//   - `half_lines`: true when the line count is a whole number plus a half
//   - `clocks`: out, master clocks per line for the chosen factor; 0 when no factor fits
//
// Returns: the chosen factor, at least 1; 0 when no factor satisfies the bounds
int arcade_clock_factor(float working_rate, float dot_clock, float dots, bool half_lines,
    out float clocks)
{
    int best = 0;
    float best_error = 0.0;
    clocks = 0.0;
    for (int factor = 1; factor <= ARCADE_MAX_CLOCK_FACTOR; ++factor) {
        float rate = float(factor) * dot_clock;
        if (rate > 2.0 * working_rate)
            break;
        if (rate < working_rate)
            continue;
        float exact = float(factor) * dots;
        float whole = half_lines ? 2.0 * floor(exact / 2.0 + 0.5) : floor(exact + 0.5);
        // The deviation is taken before the division, so an exact count has zero error in any
        // arithmetic. A GPU divide is not correctly rounded and could otherwise rank exact ties.
        float error = abs(whole - exact) / exact;
        if (best == 0 || error < best_error - ARCADE_CLOCK_TIE) {
            best = factor;
            best_error = error;
            clocks = whole;
        }
    }
    return best;
}

// Refined pixel clock, horizontal frequency and lines per field, from the chosen clock factor.
//
// The pixel clock is the factor times the dot clock, so it is exact and keeps the factor bounds
// of arcade_clock_factor. The horizontal frequency is the pixel clock over the clocks per line,
// and the line count snaps that frequency over fps. A progressive field with an odd clock count
// rounds to a whole line; the other fields take a half line when the estimate calls for one.
// The field rate, horizontal frequency over lines, is for the caller to compute.
//
// Parameters:
//   - `dot_clock`: dot clock in hertz from arcade_dot_clock, above 0
//   - `factor`: clock factor from arcade_clock_factor, at least 1
//   - `clocks`: master clocks per line from arcade_clock_factor; even when interlaced
//   - `fps`: field rate in hertz, above 0
//   - `field_height`: field height in lines, above 0
//   - `interlaced`: true for two fields per frame
//   - `pixel_clock`: out, master pixel clock in hertz, factor times dot_clock; 0 on invalid input
//   - `h_frequency`: out, horizontal frequency in hertz, pixel_clock over clocks; 0 on invalid input
//
// Returns: lines per field, including vertical blanking; 0 when clocks or fps is not above 0
float arcade_refine_timing(float dot_clock, int factor, float clocks, float fps, float field_height,
    bool interlaced, out float pixel_clock, out float h_frequency)
{
    if (!(clocks > 0.0) || !(fps > 0.0)) {
        pixel_clock = 0.0;
        h_frequency = 0.0;
        return 0.0;
    }
    pixel_clock = float(factor) * dot_clock;
    h_frequency = pixel_clock / clocks;
    bool whole_lines = !interlaced && mod(clocks, 2.0) == 1.0;
    return arcade_snap_lines(h_frequency / fps, field_height, interlaced, whole_lines);
}

// Sign of `a * b - c * n` in exact arithmetic, from the residuals of two binary32 products.
//
// Parameters:
//   - `a`, `b`: finite binary32 factors whose product does not overflow
//   - `c`, `n`: finite binary32 factors whose product does not overflow
//
// Returns: 1 when a * b is above c * n, -1 when it is below and 0 when the two are equal
int arcade_product_sign(float a, float b, float c, float n)
{
    precise float p = a * b;
    precise float p_error = fma(a, b, -p);
    precise float m = c * n;
    precise float m_error = fma(c, n, -m);
    precise float difference = (p - m) + (p_error - m_error);
    if (difference > 0.0)
        return 1;
    if (difference < 0.0)
        return -1;
    return 0;
}

// Ceiling of `a * b / c`, computed exactly from binary32 operands.
//
// The float quotient is only a starting point. The candidate is corrected until
// `c * (candidate - 1) < a * b <= c * candidate`, which is decided exactly by arcade_product_sign.
// This matters because the Arcade working count is near a whole number of samples, where a
// rounded product can fall on the wrong side of it.
//
// Parameters:
//   - `a`: a whole number from 1 to 2^27 - 1, such as a working rate in hertz
//   - `b`: finite factor from 1 to 2^24, not necessarily whole, such as lines per field
//   - `c`: finite denominator above 0
//   - `result`: out, ceil(a * b / c) when the result is true; 0 otherwise
//
// Returns: true when the ceiling is a whole number from 1 to 2^24 - 1; false outside the domain
bool arcade_ceil_ratio(float a, float b, float c, out float result)
{
    result = 0.0;
    if (!(a >= 1.0 && a < 134217728.0 && a == floor(a) && b >= 1.0 && b <= 16777216.0
            && c > 0.0 && !isinf(c)))
        return false;
    float candidate = ceil(a * b / c);
    for (int i = 0; i < 4; ++i) {
        if (!(candidate >= 1.0 && candidate < 16777216.0))
            return false;
        if (arcade_product_sign(a, b, c, candidate) > 0) {
            candidate += 1.0;
            continue;
        }
        if (arcade_product_sign(a, b, c, candidate - 1.0) <= 0) {
            candidate -= 1.0;
            continue;
        }
        result = candidate;
        return true;
    }
    return false;
}

// Working samples per line, which sets the bandlimit input width.
//
// Parameters:
//   - `working_rate`: working sample rate in hertz
//   - `h_frequency`: horizontal frequency in hertz, above 0
//
// Returns: working_rate / h_frequency, in samples
float arcade_working_width(float working_rate, float h_frequency)
{
    return working_rate / h_frequency;
}

// Output samples per line, which sets the display filter output width.
//
// Parameters:
//   - `output_rate`: output sample rate in hertz from arcade_output_rate
//   - `h_frequency`: horizontal frequency in hertz, above 0
//
// Returns: output_rate / h_frequency, in samples
float arcade_output_width(float output_rate, float h_frequency)
{
    return output_rate / h_frequency;
}

// Horizontal blanking, the clocks in a line that are not picture.
//
// Parameters:
//   - `clocks_per_line`: master clocks per line
//   - `width`: source width in samples
//   - `factor`: clock factor
//
// Returns: clocks_per_line - width * factor, in clocks
float arcade_blanking(float clocks_per_line, float width, float factor)
{
    return clocks_per_line - width * factor;
}

// Horizontal sync width, rounded down.
//
// Parameters:
//   - `blanking`: horizontal blanking in clocks from arcade_blanking
//   - `clocks_per_line`: master clocks per line
//
// Returns: the smaller of 45% of the blanking and 7.35% of the line, in whole clocks
float arcade_horizontal_sync(float blanking, float clocks_per_line)
{
    return floor(min(ARCADE_HSYNC_BLANKING_FRACTION * blanking,
        ARCADE_HSYNC_LINE_FRACTION * clocks_per_line));
}

// Horizontal back porch width, rounded down.
//
// Parameters:
//   - `blanking`: horizontal blanking in clocks from arcade_blanking
//
// Returns: 40% of the blanking, in whole clocks
float arcade_horizontal_back_porch(float blanking)
{
    return floor(ARCADE_HBACK_BLANKING_FRACTION * blanking);
}

// Vertical back porch height, rounded down.
//
// The result is negative when the field leaves no room for the sync; the field then fails
// the fit check in the send.
//
// Parameters:
//   - `lines`: lines per field, including vertical blanking
//   - `field_height`: field height in lines
//
// Returns: the smaller of 15 lines and 60% of the lines left after the field and the sync, in whole lines
float arcade_vertical_back_porch(float lines, float field_height)
{
    return floor(min(ARCADE_VBACK_MAX_LINES,
        ARCADE_VBACK_LINE_FRACTION * (lines - field_height - ARCADE_VSYNC_LINES)));
}

// Samples in a field, rounded up.
//
// Parameters:
//   - `width`: samples per line, not rounded
//   - `lines`: lines per field
//
// Returns: ceil(width * lines), in samples
float arcade_field_samples(float width, float lines)
{
    return ceil(width * lines);
}

// Packed width of a field: the smallest power of two whose square holds the samples.
//
// Parameters:
//   - `samples`: samples in the field
//
// Returns: a power of two from 1 to 32768 with width * width at least samples; 0 when none fits
uint arcade_packed_width(uint samples)
{
    for (uint width = 1u; width <= 32768u; width <<= 1u) {
        if (width * width >= samples)
            return width;
    }
    return 0u;
}

// Whether a field fits a texture, and the layout it would use.
//
// Parameters:
//   - `samples`: samples in the field
//   - `texture_width`: texture width in texels
//   - `texture_height`: texture height in texels
//   - `packed_width`: out, packed width from arcade_packed_width; 0 when no width fits
//   - `rows`: out, rows of the packed field; 0 when no width fits
//
// Returns: true when the packed width and the rows are both within the texture
bool arcade_field_fits(uint samples, uint texture_width, uint texture_height, out uint packed_width,
    out uint rows)
{
    packed_width = arcade_packed_width(samples);
    if (packed_width == 0u) {
        rows = 0u;
        return false;
    }
    rows = (samples + packed_width - 1u) / packed_width;
    return packed_width <= texture_width && rows <= texture_height;
}

#endif
