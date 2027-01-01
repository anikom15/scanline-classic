"""Capture characterization renders of the production beam setup send and beam pass.

The send and the beam pass run as production fragment bodies on the Vulkan fragment runner. Inputs
are synthetic and fixed: a timing mode per scan type, a 1024 x 512 packed frame with a complete mip
chain, and the push values of the seven production preset sets in doc/beam/beam_cleanup.md. Each
case sends the setup texture into the beam pass, as the pipeline does, and writes the beam output.

Captures are temporary. Take one before an edit and one after it, then compare them:

    python tests/experiments/harness/beam_characterization.py capture OUT_DIR
    python tests/experiments/harness/beam_characterization.py compare OLD_DIR NEW_DIR

Requires SCANLINE_VULKAN_TESTS=1 only for the tests that call this module; this script needs the
Vulkan SDK and the runner's environment, as in doc/VULKAN_SHADER_TESTING.md.
"""

import argparse
import hashlib
import json
import math
import os
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness import timing_texture  # noqa: E402
from harness import vulkan_compute  # noqa: E402

ROOT = vulkan_compute.ROOT
SHADERCASES = ROOT / "tests" / "shadercases" / "integration"
RUNNER_SOURCE = ROOT / "tests" / "harness" / "vulkan-fragment.c"

# Packed frame texture, in texels. Bloom integrates every level of its complete mip chain.
SOURCE_SIZE = (1024, 512)
# Input words for the send and the beam pass. Setup texels start at SETUP_WORDS.
SETUP_WORDS = 512
BEAM_BUFFER_WORDS = 640
SEND_BUFFER_WORDS = 64
# Output columns of the runner; every case renders a grid of this width.
OUTPUT_COLUMNS = 11
ROWS = 120
# Timing inputs: mode, core height in lines, field. Mode 1 gives a progressive 262-line field;
# mode 4 is interlaced and reports a 625-line full frame, as in the beam setup tests.
TIMINGS = {"progressive": (1, 240.0, 0.0), "interlaced": (4, 480.0, 1.0)}
# Beam controls shared by all production sets (doc/beam/beam_cleanup.md, "Step 0").
SHARED_CONTROLS = {
    "BEAM_FOCUS": 50.0, "CORNER_CORRECTION": 0.0, "UNDERSCAN": 10.0, "USER_H_POS": 50.0,
    "USER_V_POS": 50.0, "S_CORRECTION_H": 0.0, "BEAM_BLOOM": 0.7,
}
# The seven production sets. Aspect 0 selects 4:3 and 1 selects 16:9.
PRESET_SETS = [
    {"name": "set1", "presets": 54, "deflection": 90.0, "magnetic": 30.0, "size": 56.0,
     "underscan_toggle": 0.0, "trapezoid": 8.0, "s_vertical": 2.0, "aspect": 0.0},
    {"name": "set2", "presets": 13, "deflection": 110.0, "magnetic": 40.0, "size": 56.0,
     "underscan_toggle": 0.0, "trapezoid": 0.0, "s_vertical": 0.0, "aspect": 0.0},
    {"name": "set3", "presets": 7, "deflection": 110.0, "magnetic": 40.0, "size": 53.0,
     "underscan_toggle": 0.0, "trapezoid": 0.0, "s_vertical": 0.0, "aspect": 0.0},
    {"name": "set4", "presets": 2, "deflection": 90.0, "magnetic": 20.0, "size": 50.0,
     "underscan_toggle": 1.0, "trapezoid": 0.0, "s_vertical": 0.0, "aspect": 0.0},
    {"name": "set5", "presets": 2, "deflection": 110.0, "magnetic": 30.0, "size": 45.5,
     "underscan_toggle": 0.0, "trapezoid": 7.0, "s_vertical": 14.0, "aspect": 1.0},
    {"name": "set6", "presets": 2, "deflection": 110.0, "magnetic": 30.0, "size": 45.5,
     "underscan_toggle": 0.0, "trapezoid": 7.0, "s_vertical": 7.0, "aspect": 1.0},
    {"name": "set7", "presets": 1, "deflection": 110.0, "magnetic": 40.0, "size": 54.0,
     "underscan_toggle": 0.0, "trapezoid": 0.0, "s_vertical": 0.0, "aspect": 0.0},
]
# Environment variables the runner reads for beam captures. Each run sets only what it needs.
RUNNER_OPTIONS = ("SCANLINE_VULKAN_FULL_MIPS", "SCANLINE_VULKAN_LINEAR",
                  "SCANLINE_VULKAN_SETUP_WORDS", "SCANLINE_VULKAN_MIP_MARKER",
                  "SCANLINE_VULKAN_TIMESTAMPS")
# Tolerance from the plan: |new - old| <= max(1e-4, 1e-4 * |old|).
ABSOLUTE_TOLERANCE = 1e-4
RELATIVE_TOLERANCE = 1e-4


def float_bits(value):
    """Return the binary32 encoding of a value as an unsigned word."""
    return struct.unpack("<I", struct.pack("<f", value))[0]


def runner_environment(overrides):
    """Return the process environment with only the given runner options set."""
    environment = {key: value for key, value in os.environ.items() if key not in RUNNER_OPTIONS}
    environment.update(overrides)
    return environment


def run_runner(vertex, writer, reader, data, rows, buffer_words, source_size, overrides):
    """Render through the fragment runner and return the RGBA32F output bytes."""
    device = os.environ.get("SCANLINE_VULKAN_DEVICE", "4294967295")
    command = [str(vulkan_compute.build_runner(RUNNER_SOURCE)), str(vertex), str(writer),
               str(reader), str(rows), device, str(buffer_words),
               str(source_size[0]), str(source_size[1])]
    result = vulkan_compute.run_checked(command, input=data, timeout=120,
                                        env=runner_environment(overrides))
    if b"Validation Error:" in result.stderr:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    expected = rows * OUTPUT_COLUMNS * 16
    if len(result.stdout) != expected:
        raise RuntimeError(f"Runner returned {len(result.stdout)} bytes, expected {expected}")
    return result.stdout


def extract_fragment_body(shader_path):
    """Return the production fragment stage and the text of its main function body."""
    text = (ROOT / shader_path).read_text(encoding="utf-8")
    fragment = text.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    return text, fragment, body


def compile_setup_send():
    """Compile the production beam setup send, with ASPECT read from input word 44."""
    _, _, body = extract_fragment_body("shaders/send-display-beam-setup.slang")
    template = (SHADERCASES / "beam-characterization-setup-wrapper.frag.in").read_text(
        encoding="utf-8")
    if template.count("@PRODUCTION_FRAGMENT_BODY@") != 1:
        raise ValueError("Setup wrapper needs exactly one body slot")
    source = template.replace("@PRODUCTION_FRAGMENT_BODY@", body)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / f"beam-characterization-setup-{digest}" / "setup.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), ROOT / "shaders" / "include"])


def beam_push_layout(beam_text):
    """Return (kind, name, first word) for each push member, in declaration order."""
    start = beam_text.index("layout(push_constant) uniform Push")
    block = beam_text[beam_text.index("{", start) + 1:beam_text.index("} config;", start)]
    layout = []
    word = 0
    for kind, name in re.findall(r"^\s*(float|vec4)\s+(\w+);", block, re.M):
        layout.append((kind, name, word))
        word += 4 if kind == "vec4" else 1
    return layout


def compile_beam_reader(rows, mip, debug=False):
    """Compile the production beam fragment with input-word push values and a setup sampler.

    With debug set, OPTION_DEBUG is defined so the debug members and the passthrough exist.
    """
    beam_text, fragment, _ = extract_fragment_body("shaders/crt-beam.slang")
    includes = [line for line in beam_text.split("#pragma stage vertex", 1)[0].splitlines()
                if line.startswith('#include "include/')]
    members = []
    loads = []
    for kind, name, word in beam_push_layout(beam_text):
        members.append(f"    {kind} {name};")
        if kind == "vec4":
            args = ", ".join(f"uintBitsToFloat(input_data.words[{word + i}])" for i in range(4))
            loads.append(f"    config.{name} = vec4({args});")
        else:
            loads.append(f"    config.{name} = uintBitsToFloat(input_data.words[{word}]);")
    header = ["#version 450", "#extension GL_GOOGLE_include_directive : require"]
    if mip:
        header.append("#define ENABLE_MIPMAPPING")
    if debug:
        header.append("#define OPTION_DEBUG")
    header += includes
    source_fragment = fragment.replace("layout(location = 0) in vec2 vTexCoord;", "vec2 vTexCoord;")
    main_prefix = (f"void main()\n{{\n    load_config();\n"
                   f"    vTexCoord = gl_FragCoord.xy / vec2({OUTPUT_COLUMNS}.0, {rows}.0);\n")
    if source_fragment.count("void main()\n{\n") != 1:
        raise ValueError("Beam fragment needs exactly one main function")
    source_fragment = source_fragment.replace("void main()\n{\n", main_prefix, 1)
    source = "\n".join(header) + "\n\n"
    source += ("layout(set = 0, binding = 0, std430) readonly buffer Input { uint words[]; } "
               "input_data;\n\nstruct Push\n{\n" + "\n".join(members) + "\n};\n\nPush config;\n\n"
               "void load_config()\n{\n" + "\n".join(loads) + "\n}\n\n" + source_fragment)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / f"beam-characterization-beam-{digest}" / "beam.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(path, [ROOT / "shaders", ROOT / "shaders" / "include"])


def beam_controls(preset):
    """Return the push values of one production set, keyed by push member name."""
    values = dict(SHARED_CONTROLS)
    values.update({
        "DEFLECTION_ANGLE": preset["deflection"], "MAGNETIC_CORRECTION": preset["magnetic"],
        "USER_H_SIZE": preset["size"], "USER_V_SIZE": preset["size"],
        "USER_UNDERSCAN_TOGGLE": preset["underscan_toggle"],
        "TRAPEZOIDAL_CORRECTION": preset["trapezoid"],
        "S_CORRECTION_V": preset["s_vertical"], "ASPECT": preset["aspect"],
    })
    return values


def beam_word_values(preset):
    """Return the beam push words, keyed by member name, for one set."""
    controls = beam_controls(preset)
    full = {
        "SourceSize": (SOURCE_SIZE[0], SOURCE_SIZE[1], 1.0 / SOURCE_SIZE[0], 1.0 / SOURCE_SIZE[1]),
        "DisplayBeamSetupSize": (3.0, 1.0, 1.0 / 3.0, 1.0),
    }
    full.update(controls)
    return full


def send_words(timing, aspect):
    """Return the 64-word input buffer for the setup send, given a timing and ASPECT."""
    mode, height, field = timing
    words = [0] * SEND_BUFFER_WORDS
    words[0] = mode
    words[1] = float_bits(height)
    words[3] = float_bits(field)
    words[39] = float_bits(4.0 / 3.0)
    words[41] = float_bits(64.0)
    words[42] = float_bits(1.0)
    words[44] = float_bits(aspect)
    return words


def run_setup_send(timing, aspect, cache):
    """Return the three setup texels the production send writes for one timing and ASPECT."""
    key = (timing, aspect)
    if key not in cache:
        words = send_words(timing, aspect)
        output = run_runner(cache["vertex"], cache["producer"], cache["send"],
                            struct.pack(f"<{len(words)}I", *words), 1, SEND_BUFFER_WORDS,
                            (64, 1), {})
        cache[key] = [tuple(texel) for texel in struct.iter_unpack("<4f", output)][:3]
    return cache[key]


def beam_footprint_taps(texels, rows, preset):
    """Return the vertical tap count the beam pass computes, for the case report.

    Reads the version 4 texels: header (version, mask aspect, output width, presentation height),
    then reference scale with field height, then active center. This mirrors the shader's
    footprint formula so the captures show which cases take each tap count. It is not an oracle
    for the rendered values.
    """
    header, scale_row, _ = texels
    presentation = header[3]
    stored_rows = min(presentation * max(math.floor(SOURCE_SIZE[1] / max(presentation, 1.0)), 1.0),
                      float(SOURCE_SIZE[1]))
    underscan = 1.0 - SHARED_CONTROLS["UNDERSCAN"] * 0.01 if preset["underscan_toggle"] > 0.5 else 1.0
    magnification = scale_row[1] * (preset["size"] / 50.0) * underscan
    footprint = stored_rows * (1.0 / rows) / max(magnification, 1.0e-6)
    return int(min(max(math.ceil(footprint - 0.05), 1.0), 4.0))


def cases():
    """Yield (name, preset, timing name, mipmapping, rows) for every characterization case.

    The matrix covers the taps the beam pass takes: progressive sets take two to three, and
    interlaced sets take four.
    """
    for preset in PRESET_SETS:
        for timing_name in TIMINGS:
            for mip in (True, False):
                suffix = "mip" if mip else "nomip"
                yield (f"{preset['name']}-{timing_name}-{suffix}", preset, timing_name, mip, ROWS)


def capture(out_dir):
    """Render every case and write the beam output and a manifest to out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cache = {
        "vertex": vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", []),
        "producer": timing_texture.compile_producer(),
        "send": compile_setup_send(),
    }
    picture = vulkan_compute.compile_shader(Path("integration") / "beam-characterization-source.frag", [])
    manifest = {"source_size": list(SOURCE_SIZE), "setup_words": SETUP_WORDS, "cases": {}}
    readers = {}
    for name, preset, timing_name, mip, rows in cases():
        timing = TIMINGS[timing_name]
        texels = run_setup_send(timing, preset["aspect"], cache)
        if (rows, mip) not in readers:
            readers[(rows, mip)] = compile_beam_reader(rows, mip)
        # The runner needs at least one word per output word; inputs sit below SETUP_WORDS.
        buffer_words = max(BEAM_BUFFER_WORDS, rows * OUTPUT_COLUMNS * 4)
        words = [0] * buffer_words
        values = beam_word_values(preset)
        for kind, member, word in beam_push_layout(extract_fragment_body("shaders/crt-beam.slang")[0]):
            # Debug-only members are zero in production; they are not read without OPTION_DEBUG.
            value = values.get(member, 0.0)
            if kind == "vec4":
                for index, component in enumerate(value):
                    words[word + index] = float_bits(component)
            else:
                words[word] = float_bits(value)
        for index, texel in enumerate(texels):
            for channel, component in enumerate(texel):
                words[SETUP_WORDS + index * 4 + channel] = float_bits(component)
        overrides = {"SCANLINE_VULKAN_LINEAR": "1", "SCANLINE_VULKAN_SETUP_WORDS": str(SETUP_WORDS)}
        if mip:
            overrides["SCANLINE_VULKAN_FULL_MIPS"] = "1"
        output = run_runner(cache["vertex"], picture, readers[(rows, mip)],
                            struct.pack(f"<{len(words)}I", *words), rows, buffer_words,
                            SOURCE_SIZE, overrides)
        (out_dir / f"{name}.bin").write_bytes(output)
        manifest["cases"][name] = {
            "preset": preset["name"], "timing": timing_name, "mip": mip, "rows": rows,
            "setup": texels, "taps": beam_footprint_taps(texels, rows, preset),
            "sha256": hashlib.sha256(output).hexdigest(),
        }
        print(f"captured {name}: taps={manifest['cases'][name]['taps']}", flush=True)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")


def compare(old_dir, new_dir):
    """Compare two captures with the plan's tolerance; return true when every case passes."""
    old = json.loads((old_dir / "manifest.json").read_text(encoding="utf-8"))
    new = json.loads((new_dir / "manifest.json").read_text(encoding="utf-8"))
    if set(old["cases"]) != set(new["cases"]):
        raise ValueError("Captures hold different case names")
    passed = True
    for name in sorted(old["cases"]):
        before = struct.unpack(f"<{(old_dir / (name + '.bin')).stat().st_size // 4}f",
                               (old_dir / (name + ".bin")).read_bytes())
        after = struct.unpack(f"<{(new_dir / (name + '.bin')).stat().st_size // 4}f",
                              (new_dir / (name + ".bin")).read_bytes())
        if len(before) != len(after):
            print(f"{name}: size differs")
            passed = False
            continue
        worst = (0.0, None, None)
        failures = 0
        for index, (a, b) in enumerate(zip(before, after)):
            difference = abs(b - a)
            if difference > worst[0]:
                worst = (difference, index, (a, b))
            if difference > max(ABSOLUTE_TOLERANCE, RELATIVE_TOLERANCE * abs(a)):
                failures += 1
        pixel = None
        if worst[1] is not None:
            texel = worst[1] // 4
            pixel = {"column": texel % OUTPUT_COLUMNS, "row": texel // OUTPUT_COLUMNS,
                     "channel": worst[1] % 4, "old": worst[2][0], "new": worst[2][1]}
        status = "pass" if failures == 0 else f"FAIL ({failures} values)"
        print(f"{name}: {status}; largest difference {worst[0]:.3g} at {pixel}")
        passed = passed and failures == 0
    return passed


def main(argv=None):
    """Run the capture or compare command."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    commands = parser.add_subparsers(dest="command", required=True)
    capture_parser = commands.add_parser("capture")
    capture_parser.add_argument("out_dir", type=Path)
    compare_parser = commands.add_parser("compare")
    compare_parser.add_argument("old_dir", type=Path)
    compare_parser.add_argument("new_dir", type=Path)
    arguments = parser.parse_args(argv)
    if arguments.command == "capture":
        capture(arguments.out_dir)
        return 0
    return 0 if compare(arguments.old_dir, arguments.new_dir) else 1


if __name__ == "__main__":
    sys.exit(main())
