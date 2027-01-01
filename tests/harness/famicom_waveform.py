"""Compile production Famicom waveform fragments with test-provided resources."""

import hashlib
import re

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


def read_shadercase(name):
    """Read a maintained Famicom test shader or template."""
    path = vulkan_compute.ROOT / "tests" / "shadercases" / "integration" / name
    return path.read_text(encoding="utf-8")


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
        body = body.replace(fetch, read_shadercase("famicom-waveform-compact-fetch.inc").strip())

    carrier = ""
    if candidate:
        integer_gate = definitions.find("bool famicom_integer_gate")
        if integer_gate >= 0:
            definitions = definitions[:integer_gate]
        raster_pattern = (
            r"    vec2 raster = raster_pixel_position\([\s\S]*?"
            r"if \(!famicom_raster_active\([\s\S]*?\)\) \{"
        )
        body, count = re.subn(
            raster_pattern, read_shadercase("famicom-waveform-candidate-raster.inc").rstrip(),
            body)
        if count != 1:
            raise ValueError(f"Unexpected Famicom raster block count: {count}")
        first = "    if (CarrierPerClockOperands.x == 0u) {"
        last = "    int wave_phase ="
        if body.count(first) != 1 or body.count(last) != 1:
            raise ValueError("Unexpected Famicom carrier or phase-index expression")
        before, tail = body.split(first, 1)
        _, after = tail.split(last, 1)
        body = (before + read_shadercase("famicom-waveform-candidate-phase.inc").rstrip()
                + "\n    int wave_phase =" + after)
        includes = [raster.EXPERIMENT_SHADERCASES / "integration", phase.generated_profile_include(),
                    width.generated_width_include(), geometry.generated_geometry_include(),
                    root / "shaders" / "include"]
    else:
        first = "    float fsc = contract_subcarrier_freq_hz(TIMING_PROFILE_MODE);"
        last = "    InitialPhase = contract_initial_subcarrier_phase_frac("
        if source.count(first) != 1 or source.count(last) != 1:
            raise ValueError("Unexpected Famicom carrier operand setup")
        carrier = first + source.split(first, 1)[1].split(last, 1)[0]
        includes = [vulkan_compute.generate_timing_include(), root / "shaders" / "include"]
    generated = read_shadercase("famicom-waveform-wrapper.frag.in")
    for key, value in {
        "CANDIDATE": str(int(candidate)),
        "PHYSICAL_SOURCE": str(int(physical_source)),
        "DEFINITIONS": definitions,
        "CARRIER_SETUP": carrier,
        "BODY": body,
    }.items():
        marker = f"@{key}@"
        if marker not in generated:
            raise ValueError(f"Missing Famicom template slot: {marker}")
        generated = generated.replace(marker, value)
    if re.search(r"@[A-Z_]+@", generated):
        raise ValueError("Unresolved Famicom waveform template slot")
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
