"""Stage compute consumer candidates as isolated RetroArch fragment probes."""

import argparse
import hashlib
from pathlib import Path

from experiments.harness import pseudo64_field_phase_experiment as phase
from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_raster_experiment as raster
from harness import famicom_waveform


PROBES = {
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
        (6,),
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


def fragment_source(source, inputs, outputs):
    """Preserve the compute candidate body while replacing its input/output transport."""
    text = source.read_text(encoding="utf-8")
    marker = "void main()\n"
    if text.count(marker) != 1 or text.count("gl_GlobalInvocationID.x") != 1:
        raise ValueError(f"Unexpected compute entry point in {source}")
    includes = [line for line in text.splitlines() if line.startswith("#include ")]
    if len(includes) != 1:
        raise ValueError(f"Unexpected compute includes in {source}")
    body = text.split(marker, 1)[1]
    body = body.replace("gl_GlobalInvocationID.x", "0u").replace("results.words", "words")
    if "results." in body:
        raise ValueError(f"Unsupported compute buffer access in {source}")
    count = max(11, len(inputs), max(outputs) + 1)
    values = inputs + ["0u"] * (count - len(inputs))
    components = [f"uintBitsToFloat(words[{index}])" for index in outputs]
    components += ["0.0"] * (4 - len(components))
    return "#version 450\n" + includes[0] + VERTEX + """layout(location = 0) out vec4 FragColor;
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
    preset, _ = (phase.prepare_generated_retroarch() if family == "phase"
                 else geometry.prepare_retroarch(clamp=family == "clamp"))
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
    if name in ("presentation", "send-presentation"):
        relative = Path("integration") / ("pseudo64-profile-presentation.inc" if name == "presentation"
                                          else "pseudo64-send-presentation.inc")
        dependencies[relative] = (raster.EXPERIMENT_SHADERCASES / relative).read_bytes()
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
