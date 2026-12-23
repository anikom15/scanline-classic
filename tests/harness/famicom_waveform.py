"""Compile production Famicom waveform fragments with test-provided resources."""

import hashlib

from experiments.harness import pseudo64_field_phase_experiment as phase
from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import timing_texture, vulkan_compute


def replace_once(text, old, new):
    """Reject source changes that would invalidate the fragment adaptation."""
    if text.count(old) != 1:
        raise ValueError(f"Expected one Famicom fragment occurrence: {old}")
    return text.replace(old, new, 1)


def waveform_source(candidate, physical_source=False):
    """Adapt the real fragment body for compact or physical source images."""
    root = vulkan_compute.ROOT
    source = (root / "shaders" / "famicom-special.slang").read_text(encoding="utf-8")
    fragment = source.split("#pragma stage fragment\n", 1)[1]
    definitions, fragment = fragment.split("layout(location = 0) in vec2 vTexCoord;", 1)
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    fetch = "texelFetch(Source, ivec2(output_pos), 0)"
    if body.count(fetch) != 2:
        raise ValueError("Unexpected Famicom source fetches")
    if not physical_source:
        body = body.replace(fetch, "texelFetch(Source, ivec2(int(gl_FragCoord.x), 0), 0)")

    header = """#version 450
#extension GL_GOOGLE_include_directive : require
"""
    if candidate:
        definitions = definitions.split("float famicom_phase_cycles(", 1)[0]
        header += '#include "pseudo64-famicom-phase.inc"\n'
        old_raster = """    vec2 raster = p64_raster_position(
        p64_width_from_f32(FrameWidth), vRasterPattern, vRasterExceptions, sample_index);
    if (!famicom_raster_active(raster, config.OriginalSize.x, FrameWidth, ClockFactor, ActivePlacement,
        TIMING_PROFILE_MODE, vRasterPattern, vRasterExceptions)) {"""
        new_raster = """    uvec2 raster_value = experiment_geometry_position(width, geometry, uint(sample_index));
    vec2 raster = vec2(raster_value);
    if (!(raster.x >= ActivePlacement.x && raster.x < ActivePlacement.x + config.OriginalSize.x * ClockFactor
        && raster.y >= ActivePlacement.y && raster.y < ActivePlacement.y + ActivePlacement.z)) {"""
        body = replace_once(body, old_raster, new_raster)
        first = "    double CarrierPerClock = double(CarrierPerClockOperands.x) / double(CarrierPerClockOperands.y);"
        last = "    int phase_index = int(mod(floor(12.0 * phase_cycles + 1e-4), 12.0));"
        if body.count(first) != 1 or body.count(last) != 1:
            raise ValueError("Unexpected Famicom carrier or phase-index expression")
        before, tail = body.split(first, 1)
        _, after = tail.split(last, 1)
        body = before + """    float phase_cycles;
    float phase_initial;
    if (!experiment_famicom_phase(vTimingProfileMode, config.OriginalSize.y, frame, field,
        offset, uint(sample_index), uint(raster.y), PalMode > 0.5, phase_initial, phase_cycles)) {
        FragColor = vec4(-2.0);
        return;
    }
""" + "    int phase_index = int(mod(floor(fma(12.0, phase_cycles, 1e-4)), 12.0));" + after
        setup = """    ExperimentGeometry geometry;
    if (!experiment_geometry_profile(vTimingProfileMode, height, frame, field, geometry)) {
        FragColor = vec4(-3.0);
        return;
    }
    uvec2 clock;
    vec3 parts;
    uvec2 width = experiment_profile_width(vTimingProfileMode, 0.0, 0.0, false, clock, parts);
    float DataLength = float(experiment_geometry_clock_start(uint(ceil(geometry.lines)), geometry));
    float StorageWidth = exp2(ceil(log2(sqrt(DataLength))));
    float FrameWidth = float(geometry.nominal);
    float TextureFits = float(fits != 0u);
    float ClockFactor = source_width > 256.0 ? 2.0 : 4.0;
    float active_height = height > (vTimingProfileMode == 1 || vTimingProfileMode == 3 ? 262.0 : 312.0)
        ? floor(height * 0.5) : height;
    vec4 ActivePlacement = vec4(252.0, 18.0, active_height, 0.0);
    float InitialPhase = experiment_profile_phase(vTimingProfileMode, height, frame, field, offset, vec3(-1.0));
    float PalMode = float(vTimingProfileMode != 1 || debug_pal != 0u);
"""
        includes = [raster.EXPERIMENT_SHADERCASES / "integration", phase.generated_profile_include(),
                    width.generated_width_include(), geometry.generated_geometry_include()]
    else:
        header += '#include "p64-profile-data.inc"\n#include "timing-profiles.inc"\n'
        header += '#include "famicom-raster.inc"\n#include "signal-standard.inc"\n'
        setup = """            FamicomRaster state = famicom_raster_state(vTimingProfileMode, config.OriginalSize.xy,
            fits != 0u ? vec2(1024.0) : vec2(1.0), config.OutputSize.xy, frame, field);
    float FrameWidth = state.frame_width;
    float DataLength = state.data_length;
    float StorageWidth = state.storage_width;
    float TextureFits = state.texture_fits;
    float ClockFactor = state.clock_factor;
    vec4 ActivePlacement = state.active_placement;
    vec4 vRasterPattern = state.pattern;
    ivec2 vRasterExceptions = state.exceptions;
    P64ProfilePixelRatio ratio = p64_profile_pixel_ratio(vTimingProfileMode);
    vec2 CarrierPerClockOperands = fsc == 0.0 ? vec2(0.0, 1.0)
        : ratio.tag == P64_RATIO_RELATIVE
            ? vec2(float(ratio.denominator.x), float(ratio.numerator.x))
            : vec2(fsc, max(fs, EPS));
    float InitialPhase = contract_initial_subcarrier_phase_frac(vTimingProfileMode, height, frame, field,
        offset + timing_profile_initial_phase(vTimingProfileMode, 0.0), vec3(-1.0));
    float PalMode = signal_pal(vTimingProfileMode, height, frame, field, 59.94, float(debug_pal));
"""
        includes = [vulkan_compute.generate_timing_include(), root / "shaders" / "include"]
    if physical_source:
        if candidate:
            setup = replace_once(setup, "float TextureFits = float(fits != 0u);",
                                 "float TextureFits = float(fits != 0u"
                                 " && textureSize(Source, 0).x >= int(StorageWidth)"
                                 " && textureSize(Source, 0).y >= int(ceil(DataLength / StorageWidth)));")
        else:
            setup = replace_once(setup, "fits != 0u ? vec2(1024.0) : vec2(1.0)",
                                 "fits != 0u ? vec2(textureSize(Source, 0)) : vec2(1.0)")
    generated = header + definitions + """
#define TIMING_PROFILE_MODE vTimingProfileMode
layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 FragColor;
struct ExperimentConfig { vec4 OriginalSize; vec4 OutputSize; };
void main()
{
    uint record = uint(gl_FragCoord.y) * 11u + uint(gl_FragCoord.x);
    uint base = 44u + record * 9u;
    int vTimingProfileMode = int(input_data.words[base]);
    float height = uintBitsToFloat(input_data.words[base + 1u]);
    uint frame = input_data.words[base + 2u];
    float field = uintBitsToFloat(input_data.words[base + 3u]);
    float offset = uintBitsToFloat(input_data.words[base + 4u]);
    uint requested_sample = input_data.words[base + 5u];
    uint debug_pal = input_data.words[base + 6u];
    uint fits = input_data.words[base + 7u];
    float source_width = uintBitsToFloat(input_data.words[base + 8u]);
    ExperimentConfig config = ExperimentConfig(vec4(source_width, height, 0.0, 0.0), vec4(1024.0));
""" + setup + """
    vec2 position = vec2(float(requested_sample % uint(StorageWidth)),
                         float(requested_sample / uint(StorageWidth)));
    vec2 vTexCoord = (position + vec2(0.5)) / config.OutputSize.xy;
""" + body + "\n}\n"
    return generated, includes


def compile_waveform(candidate, physical_source=False):
    """Compile and validate a waveform fragment for the Vulkan harness."""
    generated, includes = waveform_source(candidate, physical_source)
    digest = hashlib.sha256(generated.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("famicom-waveform-" + digest) / "famicom-waveform.frag"
    timing_texture.cache_text(path, generated)
    shader = vulkan_compute.compile_shader(path, includes)
    if candidate:
        raster.require_no_fp64(shader)
    return shader
