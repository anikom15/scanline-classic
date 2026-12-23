"""Stage compute consumer candidates as isolated RetroArch fragment probes."""

import argparse
import hashlib
from pathlib import Path

from experiments.harness import pseudo64_field_phase_experiment as phase
from experiments.harness import pseudo64_field_rate_experiment as field_rate
from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_raster_experiment as raster
from harness import famicom_waveform
from harness import timing_texture
from harness import vulkan_compute


PROBES = {
    "vga-delta": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-vga-delta.comp",
        "geometry",
        ["floatBitsToUint(value.y)", "0x40900000u | (floatBitsToUint(value.x) & 0xfffffu)",
         "1364u + uint(abs(value.z) * 5.0)"],
        (3,),
    ),
    "modezero-length": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-modezero-length.comp",
        "geometry",
        ["floatBitsToUint(value.x * 300.0)"],
        (1, 2),
    ),
    "uniform-length": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-consumer-length.comp",
        "geometry",
        ["1u + uint(value.x * 3.0)", "floatBitsToUint(32.0 + value.y)",
         "floatBitsToUint(240.0 + value.z)", "uint(value.z * 3.0)",
         "floatBitsToUint(value.w)"],
        (3, 4),
    ),
    "storage": (
        raster.ROOT / "tests" / "shadercases" / "integration" / "pseudo64-profile-storage.comp",
        "geometry",
        ["1u + uint(value.x * 3.0)", "floatBitsToUint(32.0 + value.y)",
         "floatBitsToUint(240.0 + value.z)", "uint(value.z * 3.0)",
         "floatBitsToUint(value.w)", "floatBitsToUint(240.0)", "1364u", "357368u"],
        (8,),
    ),
    "real-storage": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-real-storage.comp",
        "geometry",
        ["1u + uint(value.x * 3.0)", "floatBitsToUint(32.0)",
         "floatBitsToUint(240.0)", "uint(value.z * 3.0)", "floatBitsToUint(value.w)"],
        (5, 6, 7),
    ),
    "frame-callers": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-frame-callers.comp",
        "phase",
        ["uint(abs(value.x) * 8.0) % 8u", "uint(abs(value.y) * 23.0) % 24u",
         "floatBitsToUint(256.0)", "floatBitsToUint(240.0)", "uint(abs(value.z) * 7.0)",
         "floatBitsToUint(float(value.w > 0.5))", "floatBitsToUint(1024.0)",
         "floatBitsToUint(1024.0)", "floatBitsToUint(1024.0)", "floatBitsToUint(1024.0)",
         "11u", "floatBitsToUint(value.y * 180.0)"] + ["0u"] * 10,
        (12, 14, 15, 16),
    ),
    "vga-uniform-length": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-vga-uniform-length.comp",
        "geometry",
        ["floatBitsToUint(0.001 + abs(value.x) * 299.0)"] + ["0u"] * 7,
        (2, 4, 5),
    ),
    "pixel-raster": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-raster.comp",
        "geometry",
        ["1u + uint(value.x * 3.0)", "floatBitsToUint(240.0)",
         "uint(value.z * 3.0)", "floatBitsToUint(value.w)", "floatBitsToUint(value.y * 240.0)"],
        (5, 6, 7, 8),
    ),
    "pixel-position": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-position.comp",
        "geometry",
        ["1u + uint(value.x * 3.0)", "floatBitsToUint(240.0)",
         "uint(value.z * 3.0)", "floatBitsToUint(value.w)", "floatBitsToUint(value.y * 400000.0)"],
        (5, 6, 7, 8),
    ),
    "pixel-descriptor": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-descriptor.comp",
        "geometry",
        ["0u", "0u", "0u", "0u", "floatBitsToUint(floor(abs(value.x) * 10000.0))",
         "floatBitsToUint(1364.0)", "floatBitsToUint(1364.0)", "floatBitsToUint(1364.0)",
         "floatBitsToUint(1364.0)", "floatBitsToUint(262.0)", "0u", "0u", "0u", "0u"],
        (14, 15, 16, 17),
    ),
    "beam-transport": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-beam-transport.comp",
        "geometry",
        ["0u", "0u", "0u", "floatBitsToUint(1364.0 + value.x)",
         "floatBitsToUint(value.y)", "floatBitsToUint(value.z)"] + ["0u"] * 10
        + ["floatBitsToUint(240.0)", "uint(value.w > 0.5)"],
        (6, 12, 14, 15),
    ),
    "field-clock-values": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-field-clock-values.comp",
        "geometry",
        ["uint(abs(value.x) * 24.0)"] + ["0u"] * 16,
        (1, 2, 5, 6),
    ),
    "width-fallback": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-width-fallback.comp",
        "geometry",
        ["uint(value.x * 23.0)", "floatBitsToUint(0.0)",
         "floatBitsToUint(0.0)", "uint(value.z > 0.5)", "0u"],
        (5,),
    ),
    "vga-storage": (
        raster.ROOT / "tests" / "shadercases" / "integration" / "pseudo64-profile-vga-storage.comp",
        "geometry",
        ["22u + uint(value.x > 0.5)", "floatBitsToUint(0.0)",
         "floatBitsToUint(13.5 + value.y)", "floatBitsToUint(480.0)",
         "uint(value.z * 3.0)", "floatBitsToUint(value.w)", "0u", "800u", "420000u"],
        (9, 10),
    ),
    "presentation": (
        raster.ROOT / "tests" / "shadercases" / "integration" / "pseudo64-profile-presentation.comp",
        "geometry",
        ["1u + uint(value.x * 3.0)", "floatBitsToUint(240.0)",
         "uint(value.z * 3.0)", "floatBitsToUint(value.w)",
         "floatBitsToUint(4000.0)", "floatBitsToUint(600.0)",
         "floatBitsToUint(13.5 + value.y)", "uint(value.x > 0.5)"],
        (7, 8),
    ),
    "send-presentation": (
        raster.ROOT / "tests" / "shadercases" / "integration" / "pseudo64-send-presentation.comp",
        "geometry",
        ["22u + uint(value.x > 0.5)", "floatBitsToUint(242.0)",
         "uint(value.z * 3.0)", "floatBitsToUint(value.w)",
         "floatBitsToUint(2048.0)", "floatBitsToUint(512.0)"],
        (5, 6, 7),
    ),
    "send-half-width": (
        raster.ROOT / "tests" / "shadercases" / "integration" / "pseudo64-send-half-width.comp",
        "geometry",
        ["1u + uint(value.x * 3.0)", "floatBitsToUint(32.0)"],
        (2, 3, 4, 5),
    ),
    "beam-width": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-beam-width.comp",
        "geometry",
        ["22u + uint(value.x > 0.5)", "floatBitsToUint(240.0)", "0u"],
        (3,),
    ),
    "profile-beam-width": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-beam-width.comp",
        "geometry",
        ["11u + uint(value.x > 0.5)", "floatBitsToUint(240.0)",
         "floatBitsToUint(0.0)", "floatBitsToUint(25.0 + value.y)"],
        (4,),
    ),
    "width-valid": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-width-valid.comp",
        "geometry",
        ["floatBitsToUint(value.x)", "floatBitsToUint(value.y)", "floatBitsToUint(value.z)"],
        (3,),
    ),
    "noise-iq-width": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-noise-iq-width.comp",
        "geometry",
        ["0u", "1u + uint(value.x * 3.0)", "floatBitsToUint(240.0)"],
        (3, 4),
    ),
    "sd-delta": (
        raster.ROOT / "tests" / "shadercases" / "integration" / "pseudo64-sd-delta.comp",
        "geometry",
        ["uint(value.x * 23.0)"],
        (1,),
    ),
    "field-rate-lookup": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-field-rate-lookup.comp",
        "field-rate",
        ["1u + uint(value.x * 22.0)", "floatBitsToUint(240.0)",
         "uint(value.z * 3.0)", "floatBitsToUint(value.w)", "1u + uint(value.y * 15.0)",
         "floatBitsToUint(59.94)"],
        (5,),
    ),
    "famicom-carrier": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-famicom-carrier.comp",
        "phase",
        ["1u + uint(value.x * 3.0)"],
        (1, 2),
    ),
    "famicom-phase": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-famicom-phase.comp",
        "phase",
        ["1u + uint(value.x * 3.0)", "floatBitsToUint(240.0)",
         "uint(value.z * 3.0)", "floatBitsToUint(value.w)",
         "floatBitsToUint(value.y * 360.0)", "300u + uint(value.x * 24.0)",
         "uint(value.y * 240.0)", "uint(value.z > 0.5)"],
        (8, 9, 10),
    ),
    "clamp-reference": (
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp-reference.comp",
        "clamp",
        ["1u + uint(value.x * 3.0)", "floatBitsToUint(32.0 + value.y)",
         "floatBitsToUint(240.0)", "uint(value.z * 3.0)", "floatBitsToUint(value.w)",
         "30u + uint(value.z * 20.0)", "floatBitsToUint(500000.0)",
         "floatBitsToUint(250.0)", "floatBitsToUint(value.x)", "floatBitsToUint(20.0)",
         "floatBitsToUint(224.0)", "floatBitsToUint(100.0)", "floatBitsToUint(220.0)",
         "floatBitsToUint(80.0)", "floatBitsToUint(1.0)", "1u", "0u",
         "uint(value.y > 0.5)"],
        (18, 20, 24, 26),
    ),
}

VERTEX = """
layout(std140, set = 0, binding = 0) uniform UBO { mat4 MVP; } global;
#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;
void main() { gl_Position = global.MVP * Position; vTexCoord = TexCoord; }
#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
"""


def generated_beam_frame_include(candidate=False):
    """Stage the actual beam-frame function or its high-component adaptation."""
    root = raster.ROOT / "shaders"
    source = (root / "beam.slang").read_text(encoding="utf-8")
    start = "struct BeamFrame {"
    end = "\nvoid main()\n{"
    if source.count(start) != 1:
        raise ValueError("Unexpected beam-frame declaration")
    beam = start + source.split(start, 1)[1].split(end, 1)[0]
    if beam.count("BeamFrame beam_frame_from_timing(") != 1:
        raise ValueError("Unexpected beam-frame function")
    if candidate:
        for old, new in (("float output_width, float active_top", "vec4 working_width, float active_top"),
                         ("frame.output_width = output_width;",
                          "frame.output_width = experiment_beam_output_width(working_width);")):
            if beam.count(old) != 1:
                raise ValueError(f"Unexpected beam-frame expression: {old}")
            beam = beam.replace(old, new, 1)
        helper = (root / "include" / "beam-render.inc").read_text(encoding="utf-8")
        signature = "vec2 active_center_offset("
        if helper.count(signature) != 1:
            raise ValueError("Unexpected beam active-center function")
        helper = signature + helper.split(signature, 1)[1].split("\n}", 1)[0] + "\n}\n"
        beam = helper + beam
    directory = vulkan_compute.CACHE / (
        "beam-frame-" + hashlib.sha256(beam.encode("utf-8")).hexdigest())
    filename = "generated-beam-frame-candidate.inc" if candidate else "generated-beam-frame.inc"
    timing_texture.cache_text(directory / filename, beam)
    return directory


def generated_field_clock_fp32_include():
    """Directly demote the two actual generated field-clock lookup functions."""
    source = (vulkan_compute.generate_timing_include() / "timing-profiles.inc").read_text(
        encoding="utf-8")
    functions = []
    for part in ("numerators", "denominators"):
        signature = f"uvec4 timing_profile_field_clock_{part}(int mode)"
        if source.count(signature) != 1:
            raise ValueError(f"Unexpected generated field-clock lookup: {signature}")
        body = source.split(signature, 1)[1]
        if "\n}" not in body:
            raise ValueError(f"Missing generated function terminator: {signature}")
        functions.append((signature + body.split("\n}", 1)[0] + "\n}")
                         .replace("uvec4", "vec4"))
    content = "\n\n".join(functions) + "\n"
    directory = vulkan_compute.CACHE / (
        "field-clock-fp32-" + hashlib.sha256(content.encode("utf-8")).hexdigest())
    timing_texture.cache_text(directory / "pseudo64-field-clock-values.inc", content)
    return directory


def generated_frame_caller_fp32_include():
    """Extract unchanged FP32 helpers needed by the frame-caller experiment."""
    root = raster.ROOT / "shaders" / "include"
    sources = (
        (vulkan_compute.generate_timing_include() / "p64-profile-data.inc",
         ("vec4 timing_profile_sd_sample_geometry(",)),
        (vulkan_compute.generate_timing_include() / "timing-profiles.inc",
         ("float timing_profile_pixel_clock_hz(", "float timing_profile_subcarrier_hz(",
          "float timing_profile_initial_phase(", "float timing_profile_clocks_per_line(")),
        (root / "p64-width.inc", ("vec2 p64_sample_geometry(",)),
        (root / "contract.inc", ("float contract_pixel_packed_width(", "float contract_fs_original(",
                                 "float contract_subcarrier_freq_hz(", "float contract_working_sample_rate(")),
        (root / "contract-storage.inc", ("bool contract_pixel_texture_fits(",)),
        (root / "dsp.inc", ("int dyadic_max_lod(",)),
    )
    functions = []
    for path, signatures in sources:
        text = path.read_text(encoding="utf-8")
        for signature in signatures:
            if text.count(signature) != 1:
                raise ValueError(f"Expected exactly one {signature} in {path}")
            remainder = text.split(signature, 1)[1]
            if "\n}" not in remainder:
                raise ValueError(f"Missing function terminator for {signature} in {path}")
            functions.append(signature + remainder.split("\n}", 1)[0] + "\n}\n")
    content = "\n".join(functions)
    directory = vulkan_compute.CACHE / ("frame-caller-fp32-" + hashlib.sha256(
        content.encode("utf-8")).hexdigest())
    timing_texture.cache_text(directory / "pseudo64-frame-caller-fp32.inc", content)
    return directory


def fragment_source(source, inputs, outputs):
    """Preserve the compute candidate body while replacing its input/output transport."""
    text = source.read_text(encoding="utf-8")
    marker = "void main()\n"
    if text.count(marker) != 1 or text.count("gl_GlobalInvocationID.x") != 1:
        raise ValueError(f"Unexpected compute entry point in {source}")
    includes = [line for line in text.splitlines() if line.startswith("#include ")]
    if not includes:
        raise ValueError(f"Unexpected compute includes in {source}")
    body = text.split(marker, 1)[1]
    body = body.replace("gl_GlobalInvocationID.x", "0u").replace("results.words", "words")
    if "results." in body:
        raise ValueError(f"Unsupported compute buffer access in {source}")
    count = max(11, len(inputs), max(outputs) + 1)
    values = inputs + ["0u"] * (count - len(inputs))
    components = [f"uintBitsToFloat(words[{index}])" for index in outputs]
    components += ["0.0"] * (4 - len(components))
    return "#version 450\n" + "\n".join(includes) + VERTEX + """layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;
void experiment_probe(inout uint words[""" + str(count) + """])
""" + body + """
void main() {
    vec4 value = texture(Source, vTexCoord);
    uint words[""" + str(count) + """] = uint[""" + str(count) + """](""" + ", ".join(values) + """);
    experiment_probe(words);
    FragColor = vec4(""" + ", ".join(components) + """);
}
"""


def sampled_fragment_source(source, name):
    """Keep the texture-sampling candidate while replacing its input buffer."""
    text = source.read_text(encoding="utf-8")
    buffer = """layout(set = 0, binding = 0, std430) readonly buffer Input {
    uint words[];
} input_data;
"""
    record = """    uint record = uint(gl_FragCoord.x);
    uint base = 44u + record * 4u;"""
    inputs = ("1u + uint(value.x * 3.0), floatBitsToUint(32.0 + value.y), "
              "uint(value.z * 10.0), 0u" if name == "display-nearest" else
              "uint(value.x * 8.0), floatBitsToUint(value.y * 10.0), "
              "floatBitsToUint(4.0), uint(value.z * 3.0)")
    replacements = {
        "#extension GL_GOOGLE_include_directive : require\n": "",
        buffer: VERTEX,
        "layout(set = 0, binding = 1) uniform sampler2D Source;":
            "layout(set = 0, binding = 2) uniform sampler2D Source;",
        "layout(location = 0) out vec4 result;": "layout(location = 0) out vec4 FragColor;",
        record: """    vec4 value = texture(Source, vTexCoord);
    uint words[4] = uint[4](""" + inputs + """);
    uint base = 0u;""",
        "input_data.words": "words",
        "result =": "FragColor =",
    }
    for old, new in replacements.items():
        if old not in text:
            raise ValueError(f"Unexpected display fragment source in {source}: {old}")
        text = text.replace(old, new)
    return text


def waveform_fragment_source():
    """Replace the Vulkan test buffer with sampled inputs for RetroArch."""
    text, _ = famicom_waveform.waveform_source(True, physical_source=True)
    buffer = "layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } input_data;\n"
    first = "    uint record = uint(gl_FragCoord.y) * 11u + uint(gl_FragCoord.x);\n"
    last = "    float source_width = uintBitsToFloat(input_data.words[base + 8u]);\n"
    if text.count(buffer) != 1 or text.count(first) != 1 or text.count(last) != 1:
        raise ValueError("Unexpected Famicom waveform test transport")
    text = text.replace(buffer, "")
    before, remainder = text.split(first, 1)
    _, after = remainder.split(last, 1)
    text = before + """    vec4 probe = texture(Source, gl_FragCoord.xy / vec2(textureSize(Source, 0)));
    int vTimingProfileMode = 1 + int(abs(probe.x) * 3.0);
    float height = 224.0 + 224.0 * float(probe.y > 0.5);
    uint frame = uint(abs(probe.z) * 3.0);
    float field = probe.w;
    float offset = probe.x * 180.0;
    uint requested_sample = 18u * 1364u + 252u + uint(abs(probe.y) * 24.0);
    uint debug_pal = uint(probe.z > 0.5);
    uint fits = 1u;
    float source_width = probe.y > 0.5 ? 512.0 : 256.0;
""" + after
    text = famicom_waveform.replace_once(text, "#define TIMING_PROFILE_MODE", VERTEX + "#define TIMING_PROFILE_MODE")
    return famicom_waveform.replace_once(
        text, "layout(set = 0, binding = 1) uniform sampler2D Source;",
        "layout(set = 0, binding = 2) uniform sampler2D Source;")


def prepare_retroarch(name):
    """Stage an exact candidate body and its generated dependencies under var."""
    if name == "famicom-waveform":
        family = "phase"
    elif name in ("display-nearest", "clamp-sampled"):
        filename = "pseudo64-display-sampling.frag" if name == "display-nearest" else "pseudo64-clamp-texture.frag"
        source = raster.EXPERIMENT_SHADERCASES / "integration" / filename
        family = "geometry" if name == "display-nearest" else "clamp"
    else:
        source, family, inputs, outputs = PROBES[name]
    if family == "phase":
        preset, _ = phase.prepare_generated_retroarch()
    elif family == "field-rate":
        preset, _ = field_rate.prepare_retroarch()
    else:
        preset, _ = geometry.prepare_retroarch(clamp=family == "clamp")
    roots = [preset.parent]
    if family == "phase":
        geometry_preset, _ = geometry.prepare_retroarch(clamp=True)
        roots.append(geometry_preset.parent)
    dependencies = {}
    for root in roots:
        for path in sorted(root.rglob("*.inc")):
            relative = path.relative_to(root)
            content = path.read_bytes()
            if relative in dependencies and dependencies[relative] != content:
                raise RuntimeError(f"Conflicting compilation dependency: {relative}")
            dependencies[relative] = content
    if family == "phase":
        relative = Path("integration") / "pseudo64-famicom-phase.inc"
        dependencies[relative] = (raster.EXPERIMENT_SHADERCASES / relative).read_bytes()
    if name == "field-rate-lookup":
        relative = Path("integration") / "pseudo64-profile-field-rate-lookup.inc"
        dependencies[relative] = (field_rate.generated_lookup_include() / relative.name).read_bytes()
    if name == "modezero-length":
        relative = Path("integration") / "pseudo64-modezero-length.inc"
        dependencies[relative] = (raster.EXPERIMENT_SHADERCASES / relative).read_bytes()
    if name in ("presentation", "send-presentation", "send-half-width"):
        relative = Path("integration") / ("pseudo64-profile-presentation.inc" if name == "presentation"
                                          else "pseudo64-send-presentation.inc")
        dependencies[relative] = (raster.EXPERIMENT_SHADERCASES / relative).read_bytes()
    if name in ("send-presentation", "send-half-width", "noise-iq-width", "frame-callers"):
        relative = Path("integration") / "pseudo64-scale.inc"
        dependencies[relative] = (raster.EXPERIMENT_SHADERCASES / relative).read_bytes()
    if name == "sd-delta":
        relative = Path("integration") / "pseudo64-sd-delta.inc"
        dependencies[relative] = (raster.EXPERIMENT_SHADERCASES / relative).read_bytes()
    if name in ("width-valid", "beam-transport"):
        relative = Path("integration") / "pseudo64-width-valid.inc"
        dependencies[relative] = (raster.EXPERIMENT_SHADERCASES / relative).read_bytes()
    if name == "beam-transport":
        relative = Path("integration") / "pseudo64-beam-transport.inc"
        dependencies[relative] = (raster.EXPERIMENT_SHADERCASES / relative).read_bytes()
        relative = Path("integration") / "generated-beam-frame-candidate.inc"
        dependencies[relative] = (generated_beam_frame_include(True) / relative.name).read_bytes()
    if name == "field-clock-values":
        relative = Path("integration") / "pseudo64-field-clock-values.inc"
        dependencies[relative] = (generated_field_clock_fp32_include() / relative.name).read_bytes()
    if name in ("pixel-raster", "pixel-position", "pixel-descriptor"):
        relative = Path("integration") / "pseudo64-pixel-raster.inc"
        dependencies[relative] = (raster.EXPERIMENT_SHADERCASES / relative).read_bytes()
    if name in ("real-storage", "frame-callers", "vga-uniform-length"):
        relative = Path("integration") / "pseudo64-profile-storage.inc"
        dependencies[relative] = (raster.EXPERIMENT_SHADERCASES / relative).read_bytes()
    if name == "frame-callers":
        relative = Path("integration") / "pseudo64-frame-caller-fp32.inc"
        dependencies[relative] = (generated_frame_caller_fp32_include() / relative.name).read_bytes()
    contents = list(dependencies.items())
    shader = Path("integration") / f"pseudo64-{name}-consumer.slang"
    if name == "famicom-waveform":
        content = waveform_fragment_source()
    elif name in ("display-nearest", "clamp-sampled"):
        includes = ("common.inc", "dsp.inc") if name == "display-nearest" else ("random.inc",)
        for include in includes:
            contents.append((Path("integration") / include,
                             (raster.ROOT / "shaders" / "include" / include).read_bytes()))
        content = sampled_fragment_source(source, name)
    else:
        content = fragment_source(source, inputs, outputs)
    contents.append((shader, content.encode("utf-8")))
    digest = hashlib.sha256()
    for path, content in contents:
        digest.update(str(path).encode("utf-8") + b"\0" + content + b"\0")
    directory = raster.ROOT / "var" / "pseudo64-consumer-compilation" / digest.hexdigest()
    for path, content in contents:
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_bytes() != content:
                raise RuntimeError(f"Staged compilation probe differs: {target}")
        else:
            target.write_bytes(content)
    return raster.prepare_retroarch(directory, directory / shader)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", choices=(*PROBES, "display-nearest", "clamp-sampled", "famicom-waveform"))
    args = parser.parse_args()
    preset, configuration = prepare_retroarch(args.probe)
    print(f"Preset: {preset}\nPortable configuration: {configuration}")
