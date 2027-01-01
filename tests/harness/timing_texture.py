"""Extract the production timing fragment for the Vulkan texture harness."""

import hashlib
from pathlib import Path
import re
import sys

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
        with vulkan_compute.staging_directory("timing-source-") as temporary:
            staged = temporary / path.name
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
    """Compile the cfetch timing reader with production phase and gate routines."""
    root = vulkan_compute.ROOT
    content = famicom_phase_source()
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    directory = vulkan_compute.CACHE / f"timing-gate-v2-{digest}"
    path = directory / "famicom-phase-test.inc"
    cache_text(path, content)
    return vulkan_compute.compile_shader(
        root / "tests" / "shadercases" / "integration" / "timing-cfetch-reader.frag",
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


def compile_arcade_producer():
    """Compile the real Arcade General send fragment with test-provided push inputs."""
    root = vulkan_compute.ROOT
    source = (root / "shaders" / "send-arcade-timing.slang").read_text(encoding="utf-8")
    prefix, remainder = source.split("layout(push_constant) uniform Push\n", 1)
    push, remainder = remainder.split("} config;", 1)
    fragment = remainder.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    prefix = "\n".join(line for line in prefix.splitlines()
                       if not line.startswith(("#pragma ", "#version ")))
    generated = render_shader_template(
        "arcade-producer.frag.in", PREFIX=prefix, PUSH=push, BODY=body)
    digest = hashlib.sha256(generated.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / f"arcade-fragment-v1-{digest}" / "arcade-producer.frag"
    cache_text(path, generated)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), root / "shaders"])


def compile_raw_reader():
    """Compile a reader that returns each Timing texel unchanged."""
    return vulkan_compute.compile_shader(
        Path("integration") / "timing-raw-reader.frag",
        [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])
