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


def render_shader_template(name, **values):
    """Fill the checked-in timing shader template."""
    path = vulkan_compute.ROOT / "tests" / "shadercases" / "integration" / name
    content = path.read_text(encoding="utf-8")
    for key, value in values.items():
        marker = f"@{key}@"
        if content.count(marker) != 1:
            raise ValueError(f"{name}: expected one {marker} template slot")
        content = content.replace(marker, value)
    if re.search(r"@[A-Z_]+@", content):
        raise ValueError(f"{name}: unresolved shader template slot")
    return content


def famicom_phase_source():
    """Extract the actual Famicom phase and gate functions."""
    gate_path = vulkan_compute.ROOT / "tests" / "shadercases" / "integration" / "timing-famicom-phase.inc"
    return gate_path.read_text(encoding="utf-8")


def compile_reader():
    """Include the production Famicom phase and gate routines in the texture reader."""
    root = vulkan_compute.ROOT
    content = famicom_phase_source()
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    directory = vulkan_compute.CACHE / f"timing-gate-v2-{digest}"
    path = directory / "famicom-phase-test.inc"
    cache_text(path, content)
    return vulkan_compute.compile_shader(
        root / "tests" / "shadercases" / "integration" / "timing-texture-reader.frag",
        [vulkan_compute.generate_timing_include(), root / "shaders" / "include", directory,
         root / "tests" / "shadercases" / "integration", raster.EXPERIMENT_SHADERCASES / "integration",
         width.generated_width_include(),
         geometry.generated_geometry_include()],
    )


def compile_frameh_reader():
    """Compile the production FrameH timing-state reader with a raster probe."""
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / "frameh-fetch.slang").read_text(encoding="utf-8")
    function = "FrameHState frameh_read_state()\n" + shader.split(
        "FrameHState frameh_read_state()\n", 1)[1].split("\nfloat current_field_parity()", 1)[0]
    source = render_shader_template("frameh-timing-wrapper.frag.in", READ_STATE=function)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / f"frameh-timing-{digest}" / "frameh-timing.frag"
    cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), root / "shaders" / "include"])


def compile_producer():
    """Compile the real send-timing fragment with test-provided vertex inputs."""
    root = vulkan_compute.ROOT
    source = (root / "shaders" / "send-timing.slang").read_text(encoding="utf-8")
    prefix, remainder = source.split("layout(push_constant) uniform Push\n", 1)
    push, remainder = remainder.split("} config;", 1)
    fragment = remainder.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    prefix = "\n".join(line for line in prefix.splitlines()
                       if not line.startswith(("#pragma ", "#version ")))
    generated = render_shader_template(
        "timing-producer.frag.in", PREFIX=prefix, PUSH=push, BODY=body)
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
