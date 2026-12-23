"""Adapt the production RGB and legacy YBR filters for presentation-fit tests."""

import contextlib
import hashlib
import io
from pathlib import Path
import tempfile

from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import timing_texture, vulkan_compute
from scripts.generate_filter_taps import generate_filter_taps


def _replace_once(text, old, new):
    """Replace exactly one expected expression."""
    if text.count(old) != 1:
        raise ValueError(f"Unexpected display-frame expression: {old}")
    return text.replace(old, new, 1)


def _filter_taps():
    """Generate and cache the filter-tap include."""
    vulkan_compute.CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="presentation-taps-", dir=vulkan_compute.CACHE) as directory:
        with contextlib.redirect_stdout(io.StringIO()):
            generate_filter_taps(vulkan_compute.ROOT, Path(directory))
        content = (Path(directory) / "filter-taps.inc").read_text(encoding="utf-8")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    output = vulkan_compute.CACHE / ("presentation-taps-" + digest) / "generated-filter-taps.inc"
    timing_texture.cache_text(output, content)
    return output.parent


def compile_filter(component, candidate, presentation_include, fixed_delta=False):
    """Compile the real filter with selected experimental substitutions."""
    root = vulkan_compute.ROOT
    filename = "display-component-frame.inc" if component else "display-rgb-filter.inc"
    frame = (root / "shaders" / "include" / filename).read_text(encoding="utf-8")
    if fixed_delta:
        frame = _replace_once(frame, "float Delta = float(OutputFrameWidth / max(InputFrameWidth, 1.0lf));",
                              "float Delta = experiment_sd_filter_delta();")
        frame = '#include "pseudo64-sd-delta.inc"\n' + frame
    if candidate:
        decision = """timing_profile_presentation_fits(mode, original_size.y, frame_count,
            field_odd, OutputFrameWidth, """
        end = "BaseFrameWidthOut, OutputFrameHeight, output_size.xy)" if component else \
              "BaseFrameWidth, OutputFrameHeight, output_size.xy)"
        old = decision + end
        setup = """    uvec2 experiment_clock;
    vec3 experiment_parts;
"""
        setup += ("    uvec2 experiment_width = experiment_profile_width(mode, "
                  + ("32.0, 16.0, true" if component else
                     "vga ? output_fs : working_fs, vga ? 0.0 : output_fs, !vga")
                  + ", experiment_clock, experiment_parts);\n")
        marker = "    InputTextureFits = contract_pixel_texture_fits"
        frame = _replace_once(frame, marker, setup + marker)
        frame = _replace_once(frame, old, """experiment_profile_presentation_fits(mode,
            original_size.y, frame_count, field_odd, experiment_width, output_size.xy)""")
    digest = hashlib.sha256(frame.encode("utf-8")).hexdigest()
    directory = vulkan_compute.CACHE / ("presentation-frame-" + digest)
    frame_path = directory / "presentation-frame.inc"
    timing_texture.cache_text(frame_path, frame)
    includes = [presentation_include, vulkan_compute.generate_timing_include(), _filter_taps(),
                directory, raster.EXPERIMENT_SHADERCASES / "integration",
                width.generated_width_include(), geometry.generated_geometry_include(),
                root / "shaders" / "include"]
    source = """#version 450
#extension GL_GOOGLE_include_directive : require
#include "timing-profiles.inc"
#include "timing-presentation.inc"
#include "generated-filter-taps.inc"
"""
    if candidate:
        source += '#include "pseudo64-profile-presentation.inc"\n'
    source += """#include "presentation-frame.inc"
layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 result;
float word_float(uint index) { return uintBitsToFloat(input_data.words[index]); }
void main()
{
    uint record = uint(gl_FragCoord.y) * 11u + uint(gl_FragCoord.x);
    uint base = 44u + record * 20u;
    vec4 original_size = vec4(word_float(base + 1u), word_float(base + 2u), 0.0, 0.0);
    vec4 source_size = vec4(vec2(textureSize(Source, 0)), 0.0, 0.0);
    vec4 output_size = vec4(word_float(base + 10u), word_float(base + 11u), 0.0, 0.0);
    int mode = timing_profile_select(word_float(base), original_size.xy, word_float(base + 3u),
        word_float(base + 4u), word_float(base + 5u), word_float(base + 6u));
    uint frame = input_data.words[base + 7u];
    float field = word_float(base + 8u);
    float output_rate = word_float(base + 9u);
    vec2 pixel = vec2(word_float(base + 12u), word_float(base + 13u));
    float frame_height, input_length, output_length, packed_width, fits, base_width;
    float deskew, carry, factor;
    double input_width, output_width;
    vec4 pattern;
    ivec2 exceptions;
"""
    if component:
        source += """    KaiserFilter yfilt, cfilt;
    vec3 gain, bias;
    display_component_frame(mode, original_size, source_size, output_size, frame, field,
        word_float(base + 3u), word_float(base + 4u), word_float(base + 5u),
        word_float(base + 14u), word_float(base + 15u), word_float(base + 16u), word_float(base + 17u),
        0.0, 0.0, 0.0, 0.0, false, yfilt, cfilt, frame_height, input_length, output_length,
        input_width, output_width, gain, bias, deskew, carry, factor, packed_width, fits, base_width,
        pattern, exceptions);
    result = display_component_sample(Source, source_size.xy, pixel, yfilt, cfilt,
        frame_height, input_length, output_length, input_width, output_width, vec3(1.0), vec3(0.0),
        deskew, carry, factor, packed_width, fits, base_width, pattern, exceptions, RGB_TO_Y_601,
        false, true, word_float(base + 18u), 0.0, 0.0, 0.0);
"""
    else:
        source += """    KaiserFilter filt;
    bool vga = input_data.words[base + 19u] != 0u;
    display_rgb_frame(mode, original_size, source_size, output_size, frame, field,
        vga ? 0.0 : 32.0, output_rate, vga, word_float(base + 14u), word_float(base + 15u),
        filt, frame_height, input_length, output_length, input_width, output_width, packed_width,
        fits, base_width, deskew, carry, factor, pattern, exceptions);
    result = display_rgb_sample(Source, source_size.xy, pixel, filt, frame_height, input_length,
        output_length, input_width, output_width, packed_width, fits, base_width, deskew, carry,
        factor, pattern, exceptions, 0.0, 0.0);
"""
    source += "}\n"
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("presentation-filter-" + digest) / "presentation-filter.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(path, includes)


def compile_send_filter(candidate, fixed_delta=False, uniform_fp32=False, uniform_length_fp32=False):
    """Run the timing-send filter with selected experimental substitutions."""
    if candidate and uniform_fp32:
        raise ValueError("Choose only one timing-send fit candidate")
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / "display-ybr-filter.slang").read_text(encoding="utf-8")
    fragment = shader.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    body = _replace_once(body, "vec2 timing_size = vec2(textureSize(Timing, 0));",
                         "vec2 timing_size = vec2(11.0, 1.0);")
    body = _replace_once(body, "vTexCoord * config.OutputSize.xy", "pixel")
    if fixed_delta:
        body = _replace_once(body, "kfilty.Delta = float(output_width / max(input_width, 1.0lf));",
                             "kfilty.Delta = experiment_sd_filter_delta();")
    if uniform_length_fp32:
        body = _replace_once(body, """display_component_output_length(timing.height, timing.width,
        output_width, timing.pattern, timing.exceptions)""",
            """experiment_send_uniform_length_fp32(texelFetch(Timing, ivec2(8, 0), 0).xyz,
        timing.height, timing.width)""")
    if candidate or uniform_fp32:
        replacement = ("""experiment_send_uniform_fit_fp32(texelFetch(Timing, ivec2(8, 0), 0).xyz,
            timing.height, timing.width, config.OutputSize.xy)""" if uniform_fp32 else
            """experiment_send_presentation_fits(texelFetch(Timing, ivec2(8, 0), 0).xyz,
            timing.height, timing.width, timing.pattern, timing.exceptions,
            timing_send_raster_exception(Timing), config.OutputSize.xy)""")
        body = _replace_once(body, """display_component_presentation_fits(timing.height, timing.width, output_width,
            timing.pattern, timing.exceptions, config.OutputSize.xy)""",
            replacement)
    source = """#version 450
#extension GL_GOOGLE_include_directive : require
#define FRAMEH_STATE_DATA_ONLY
#include "generated-filter-taps.inc"
#include "timing-send.inc"
#include "display-component-timing.inc"
#include "display-ybr-filter.inc"
"""
    if candidate or uniform_fp32 or uniform_length_fp32:
        source += '#include "pseudo64-send-presentation.inc"\n'
    if fixed_delta:
        source += '#include "pseudo64-sd-delta.inc"\n'
    source += """layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 FragColor;
#define Timing Source
struct TestConfig { vec4 SourceSize; vec4 OutputSize; float USER_MONOCHROME; };
void main()
{
    uint record = uint(gl_FragCoord.y) * 11u + uint(gl_FragCoord.x);
    uint base = 44u + record * 6u;
    TestConfig config = TestConfig(vec4(vec2(textureSize(Source, 0)), 0.0, 0.0),
                                   vec4(2048.0, 512.0, 0.0, 0.0), 0.0);
    vec2 pixel = vec2(uintBitsToFloat(input_data.words[base]), uintBitsToFloat(input_data.words[base + 1u]));
    KaiserFilter yfilt = design_kaiser_filter(uintBitsToFloat(input_data.words[base + 2u]),
        uintBitsToFloat(input_data.words[base + 3u]), DSP_SD_WORKING_FS, 1.0);
    KaiserFilter cfilt = design_kaiser_filter(uintBitsToFloat(input_data.words[base + 4u]),
        uintBitsToFloat(input_data.words[base + 5u]), DSP_SD_WORKING_FS, 1.0);
""" + body + "\n}\n"
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("presentation-send-filter-" + digest) / "presentation-send-filter.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [_filter_taps(), raster.EXPERIMENT_SHADERCASES / "integration",
               width.generated_width_include(), geometry.generated_geometry_include(),
               root / "shaders" / "include"])
