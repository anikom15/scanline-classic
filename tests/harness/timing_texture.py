"""Extract the production timing fragment for the Vulkan texture harness."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import statistics
import struct
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.harness import pseudo64_field_phase_experiment as phase
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from harness import vulkan_compute


def cache_text(path, content):
    """Atomically publish and verify a content-addressed generated shader."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        with tempfile.TemporaryDirectory(prefix="timing-source-", dir=vulkan_compute.CACHE) as temporary:
            staged = Path(temporary) / path.name
            staged.write_bytes(content.encode("utf-8"))
            vulkan_compute.publish(staged, path)
    if path.read_bytes() != content.encode("utf-8"):
        raise RuntimeError(f"Cached timing shader differs: {path}")


def famicom_phase_source():
    """Extract the actual Famicom phase and gate functions."""
    source = (vulkan_compute.ROOT / "shaders" / "famicom-special.slang").read_text(encoding="utf-8")
    gate = source.split("const float FAMICOM_PHASE_OFFSET_CYCLES_NTSC", 1)[1]
    gate = "const float FAMICOM_PHASE_OFFSET_CYCLES_NTSC" + gate.split("float famicom_monochrome_voltage", 1)[0]
    cycles = source.split("float famicom_phase_cycles(", 1)[1].split("\nlayout(location = 0)", 1)[0]
    phase_index = source.split("    int phase_index = ", 1)[1].split("\n", 1)[0]
    return (gate + "float famicom_phase_cycles(" + cycles
            + "\nint experiment_famicom_phase_index(float phase_cycles) {\n"
            + "    int phase_index = " + phase_index + "\n"
            + "    return phase_index;\n}\n")


def compile_reader():
    """Include the production Famicom phase and gate routines in the texture reader."""
    root = vulkan_compute.ROOT
    content = famicom_phase_source()
    demod_source = (root / "shaders" / "display-yc-demod.slang").read_text(encoding="utf-8")
    demod = demod_source.split("    float phase = 2.0 * PI * carrier_phase(", 1)[1]
    demod = "    float phase = 2.0 * PI * carrier_phase(" + demod.split(
        "    vec2 chroma_components = simple_components;", 1
    )[0] + "    vec2 chroma_components = simple_components;\n"
    demod = (
        "struct ExperimentDemodConfig { float USER_COLOR; float USER_TINT; };\n"
        "vec2 experiment_demod_phase(FrameHState timing, double FrameWidth, float sample_index,\n"
        "    float Fsc, float Fs, float InitialSubcarrierPhaseFrac, vec2 yc) {\n"
        "    ExperimentDemodConfig config = ExperimentDemodConfig(50.0, 0.0);\n"
        "    ivec2 exceptions = timing.exceptions; float DecoderPal = 0.0;\n"
        + demod + "    return chroma_components;\n}\n"
    )
    digest = hashlib.sha256((content + demod).encode("utf-8")).hexdigest()
    directory = vulkan_compute.CACHE / f"timing-gate-v2-{digest}"
    path = directory / "famicom-phase-test.inc"
    cache_text(path, content)
    demod_path = directory / "demod-phase-test.inc"
    cache_text(demod_path, demod)
    return vulkan_compute.compile_shader(
        root / "tests" / "shadercases" / "integration" / "timing-texture-reader.frag",
        [vulkan_compute.generate_timing_include(), root / "shaders" / "include", directory,
         root / "tests" / "shadercases" / "integration", raster.EXPERIMENT_SHADERCASES / "integration",
         width.generated_width_include(),
         geometry.generated_geometry_include()],
    )


def compile_producer():
    """Compile the real send-timing fragment with test-provided vertex inputs."""
    root = vulkan_compute.ROOT
    source = (root / "shaders" / "send-timing.slang").read_text(encoding="utf-8")
    prefix, remainder = source.split("layout(push_constant) uniform Push\n", 1)
    push, remainder = remainder.split("} config;", 1)
    fragment = remainder.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    prefix = "\n".join(line for line in prefix.splitlines() if not line.startswith("#pragma "))
    prefix = prefix.replace("#version 450", '#version 450\n#extension GL_GOOGLE_include_directive : require\n'
                            '#include "p64-profile-data.inc"\n#include "timing-profiles.inc"', 1)
    generated = (
        prefix + "\nstruct Push\n" + push + "};\n"
        '#include "pseudo64-profile-width.inc"\n#include "pseudo64-profile-phase.inc"\n'
        "layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;\n"
        "layout(location = 0) out vec4 FragColor;\n"
        "void main()\n{\n"
        "    Push config;\n"
        "    config.OriginalSize = vec4(input_data.words[16] != 0u ? uintBitsToFloat(input_data.words[16]) : 256.0,\n"
        "        uintBitsToFloat(input_data.words[1]), 0.0, 0.0);\n"
        "    config.OutputSize = vec4(11.0, 1.0, 0.0, 0.0);\n"
        "    config.OriginalFPS = input_data.words[17] != 0u ? uintBitsToFloat(input_data.words[17]) : 59.94;\n"
        "    config.FrameCount = input_data.words[2];\n"
        "    config.TotalSubFrames = 1u;\n"
        "    config.FIELD_ODD = uintBitsToFloat(input_data.words[3]);\n"
        "    config.PHASE_ZERO = uintBitsToFloat(input_data.words[4]);\n"
        "    FrameHState vFrameH = frameh_legacy_state(int(input_data.words[0]), config.OriginalSize.xy,\n"
        "        config.FrameCount, config.FIELD_ODD);\n"
        "    ivec2 exception = vFrameH.exceptions.y > 0 ? TIMING_RASTER_EXCEPTIONS[vFrameH.exceptions.x] : ivec2(0);\n"
        "    vec4 vRasterSync = vec4(timing_profile_horizontal_sync_cycles(vFrameH.mode, 0.0),\n"
        "        timing_profile_vertical_sync_lines(vFrameH.mode, 0.0), vec2(exception));\n"
        "    vec2 vTexCoord = vec2(gl_FragCoord.x / 11.0, 0.0);\n"
        + body + "\n"
        "    if (record == 0 && input_data.words[9] != 0u)\n"
        "        FragColor.x = uintBitsToFloat(input_data.words[9]);\n"
        "    if (record == 7 && input_data.words[11] != 0u)\n"
        "        FragColor.x = experiment_profile_phase(vFrameH.mode, config.OriginalSize.y, config.FrameCount,\n"
        "            config.FIELD_ODD, config.PHASE_ZERO + timing_profile_initial_phase(vFrameH.mode, 0.0), vec3(-1.0));\n"
        "    if (record == 7 && input_data.words[5] != 0u)\n"
        "        FragColor = vec4(uintBitsToFloat(input_data.words[6]), uintBitsToFloat(input_data.words[7]),\n"
        "            uintBitsToFloat(input_data.words[8]), 0.0);\n"
        "    if (record == 8 && input_data.words[11] != 0u) {\n"
        "        uvec2 clock; vec3 parts;\n"
        "        experiment_profile_width(vFrameH.mode, DSP_SD_WORKING_FS / 1.0e6, 0.0, false, clock, parts);\n"
        "        FragColor = vec4(parts, 0.0);\n"
        "    }\n"
        "    if (record == 8 && input_data.words[15] != 0u) {\n"
        "        float rate = uintBitsToFloat(input_data.words[15]);\n"
        "        vec3 parts;\n"
        "        if (input_data.words[11] != 0u) {\n"
        "            uvec2 clock;\n"
        "            experiment_profile_width(vFrameH.mode, rate, 0.0, false, clock, parts);\n"
        "        } else {\n"
        "            parts = frame_width_pack(contract_working_frame_width(vFrameH.mode, rate));\n"
        "        }\n"
        "        FragColor = vec4(parts, 0.0);\n"
        "    }\n}\n"
    )
    digest = hashlib.sha256(generated.encode("utf-8")).hexdigest()
    directory = vulkan_compute.CACHE / f"timing-fragment-v2-{digest}"
    path = directory / "timing-producer.frag"
    cache_text(path, generated)
    includes = [vulkan_compute.generate_timing_include(), root / "shaders",
                root / "tests" / "shadercases" / "integration", raster.EXPERIMENT_SHADERCASES / "integration",
                width.generated_width_include(), phase.generated_profile_include()]
    return vulkan_compute.compile_shader(path, includes)


def benchmark():
    """Compare isolated texture-consuming fragment passes with GPU timestamps."""
    root = vulkan_compute.ROOT
    include = [vulkan_compute.generate_timing_include(), root / "shaders" / "include"]
    vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", include)
    producer = compile_producer()
    reference = vulkan_compute.compile_shader(Path("integration") / "timing-texture-reference.frag", include)
    candidate = vulkan_compute.compile_shader(
        raster.EXPERIMENT_SHADERCASES / "integration" / "timing-texture-candidate.frag",
        [root / "shaders" / "include", root / "tests" / "shadercases" / "integration",
         width.generated_width_include(), geometry.generated_geometry_include()],
    )
    raster.require_no_fp64(candidate)
    results = {}
    cases, _ = geometry.cases()
    for label, line, field in (("sfc/ntsc/progressive/odd", 258, 1),
                               ("psx/ntsc/progressive/even", 2, 0)):
        case = next(item for item in cases if item.label == label and item.line == line
                    and item.rate == raster.float_bits(32) and item.frame == 0 and item.field_odd == field)
        words = [case.mode, raster.float_bits(case.height), 0, raster.float_bits(field), 0, 0, 0, 0, 0, 0,
                 raster.float_bits(7), 1, 0, line, case.sample] + [0] * 29
        data = struct.pack("<44I", *words)
        timings = {"fp64": [], "candidate": []}
        for iteration in range(7):
            outputs = []
            for name, shader in (("fp64", reference), ("candidate", candidate)):
                output, info = vulkan_compute.execute_fragments(
                    vertex, producer, shader, data, rows=256, timestamps=True)
                expected = struct.pack("<4f", *case.bounds, *case.position)
                if output != expected * (11 * 256):
                    raise RuntimeError(f"{label}: {name} fragment result differs from the JSON oracle")
                match = re.search(r"GPU fragment pass nanoseconds: (\d+)", info)
                if not match:
                    raise RuntimeError(f"Missing Vulkan fragment timestamp: {info}")
                outputs.append(output)
                if iteration >= 2:
                    timings[name].append(int(match.group(1)))
            if outputs[0] != outputs[1]:
                raise RuntimeError(f"{label}: fragment paths disagree")
        results[label] = {name: {"median_ns": statistics.median(values), "samples_ns": values}
                          for name, values in timings.items()}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", action="store_true", required=True, help="measure isolated fragment passes")
    parser.parse_args()
    print(json.dumps(benchmark(), indent=2))
