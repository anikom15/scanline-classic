"""Build and run the initial single-buffer Vulkan compute test harness."""

import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid


ROOT = Path(__file__).resolve().parents[2]
benchmark_cache = os.environ.get("SCANLINE_VULKAN_CACHE")
CACHE = Path(benchmark_cache).expanduser().resolve() if benchmark_cache else ROOT / "var" / "vulkan-tests"
RUNNER_SOURCE = ROOT / "tests" / "harness" / "vulkan-compute.c"


def tool(name):
    """Find a required executable or report the missing prerequisite."""
    path = shutil.which(name)
    if path is None:
        raise RuntimeError(f"Vulkan shader tests require {name} on PATH")
    return Path(path)


def run_checked(command, **kwargs):
    """Run a subprocess and include its diagnostics in any failure."""
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)
    if result.returncode:
        raise RuntimeError(
            f"Command failed ({result.returncode}): {subprocess.list2cmdline(map(str, command))}\n"
            f"{result.stdout.decode(errors='replace')}\n{result.stderr.decode(errors='replace')}"
        )
    return result


def digest_files(hasher, paths):
    """Include file paths and contents in a build cache key."""
    for path in sorted(paths):
        hasher.update(str(path).encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")


@contextlib.contextmanager
def staging_directory(prefix, parent=None):
    """Create a scratch directory whose files inherit the cache permissions.

    ``tempfile`` directories are owner-only on Windows, and hard links keep that
    ACL, which would lock other accounts out of published cache entries.
    """
    directory = Path(parent or CACHE) / f"{prefix}{uuid.uuid4().hex}"
    directory.mkdir()
    try:
        yield directory
    finally:
        shutil.rmtree(directory)


def publish(temporary, destination):
    """Publish a cache entry atomically without overwriting another process."""
    try:
        os.link(temporary, destination)
    except FileExistsError:
        pass


def build_runner(source=RUNNER_SOURCE):
    """Build the native runner from its source and installed Vulkan SDK."""
    compiler = tool("gcc")
    sdk_value = os.environ.get("VULKAN_SDK")
    if sys.platform == "win32" and not sdk_value:
        raise RuntimeError("Set VULKAN_SDK to the installed Vulkan SDK directory")
    flags = ["-std=c11", "-O0", "-Wall", "-Wextra", "-Werror"]
    dependencies = [source]
    link = ["-lvulkan"]
    if sdk_value:
        sdk = Path(sdk_value)
        include = sdk / "Include" if sys.platform == "win32" else sdk / "include"
        if not (include / "vulkan" / "vulkan.h").is_file():
            raise RuntimeError(f"Vulkan SDK headers not found under {include}")
        flags.extend(["-I", str(include)])
        dependencies.extend(include.rglob("*.h"))
        if sys.platform == "win32":
            library = sdk / "Lib" / "vulkan-1.lib"
            if not library.is_file():
                raise RuntimeError(f"Vulkan loader import library not found: {library}")
            dependencies.append(library)
            link = [str(library)]
    identity = run_checked([str(compiler), "--version"]).stdout
    hasher = hashlib.sha256(identity + str(compiler).encode() + repr(flags + link).encode())
    digest_files(hasher, dependencies)
    CACHE.mkdir(parents=True, exist_ok=True)
    binary = CACHE / (f"{source.stem}-{hasher.hexdigest()}" + (".exe" if sys.platform == "win32" else ""))
    if not binary.is_file():
        with staging_directory("runner-") as directory:
            temporary = directory / binary.name
            run_checked([str(compiler), *flags, str(source), "-o", str(temporary), *link])
            publish(temporary, binary)
    return binary


def generate_timing_include():
    """Generate runtime timing modules and test-only include adapters in a cache."""
    generator = ROOT / "scripts" / "generate_timing_profiles.py"
    profiles = ROOT / "presetdata" / "timing-profiles.json"
    hasher = hashlib.sha256(sys.version.encode())
    digest_files(hasher, [generator, profiles, Path(__file__)])
    directory = CACHE / f"timing-{hasher.hexdigest()}"
    spec = importlib.util.spec_from_file_location("vulkan_timing_generator", generator)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load timing generator: {generator}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _, sources = module.generate_source_parts(
        json.loads(profiles.read_text(encoding="utf-8")), include_reference=True)
    test_adapters = {
        "timing-test-profiles.inc": (
            '#include "timing-selection.inc"\n'
            '#include "timing-raster.inc"\n'
            '#include "timing-properties.inc"\n'
        ),
        "timing-test-profile-data.inc": (
            '#include "timing-sample-data.inc"\n'
            '#include "timing-storage-data.inc"\n'
            '#include "timing-carrier-data.inc"\n'
            '#include "timing-field-rate.inc"\n'
        ),
    }
    sources.update(test_adapters)
    CACHE.mkdir(parents=True, exist_ok=True)
    directory.mkdir(parents=True, exist_ok=True)
    for name, text in sources.items():
        output = directory / name
        generated = text.encode("utf-8")
        if not output.is_file():
            with staging_directory("timing-") as temporary:
                temporary_output = temporary / name
                temporary_output.write_bytes(generated)
                publish(temporary_output, output)
        if output.read_bytes() != generated:
            raise RuntimeError(f"Cached timing include is invalid: {output}")
    return directory


def compile_shader(path, include_dirs):
    """Preprocess, compile, and validate a focused compute wrapper."""
    compiler = tool("glslangValidator")
    validator = tool("spirv-val")
    source = ROOT / "tests" / "shadercases" / path
    include_flags = [f"-I{directory}" for directory in include_dirs]
    preprocessed = run_checked([str(compiler), "-E", *include_flags, str(source)]).stdout
    flags = ["-V", "--target-env", "vulkan1.0"]
    identity = run_checked([str(compiler), "--version"]).stdout
    identity += run_checked([str(validator), "--version"]).stdout
    hasher = hashlib.sha256(identity + str(compiler).encode() + repr(flags).encode() + preprocessed)
    CACHE.mkdir(parents=True, exist_ok=True)
    spirv = CACHE / f"{source.stem}-{hasher.hexdigest()}.spv"
    expanded = CACHE / f"{source.stem}-{hasher.hexdigest()}{source.suffix}"
    if not expanded.is_file():
        with staging_directory("source-") as directory:
            temporary = directory / expanded.name
            temporary.write_bytes(preprocessed)
            publish(temporary, expanded)
    if not spirv.is_file():
        with staging_directory("shader-") as directory:
            temporary = directory / spirv.name
            run_checked([str(compiler), *flags, str(expanded), "-o", str(temporary)])
            run_checked([str(validator), "--target-env", "vulkan1.0", str(temporary)])
            publish(temporary, spirv)
    else:
        run_checked([str(validator), "--target-env", "vulkan1.0", str(spirv)])
    return spirv


def execute(spirv, data, groups, timestamps=False):
    """Run a bounded GPU dispatch and return its raw storage-buffer bytes."""
    if sys.byteorder != "little":
        raise RuntimeError("The Vulkan test buffer protocol requires a little-endian host")
    if not data or len(data) % 4:
        raise ValueError("Vulkan input must be a nonempty array of 32-bit words")
    device = os.environ.get("SCANLINE_VULKAN_DEVICE", "4294967295")
    environment = dict(os.environ, SCANLINE_VULKAN_TIMESTAMPS="1") if timestamps else None
    result = run_checked(
        [str(build_runner()), str(spirv), str(len(data) // 4), str(groups), device],
        input=data,
        timeout=30,
        env=environment,
    )
    if len(result.stdout) != len(data):
        raise RuntimeError(f"Vulkan runner returned {len(result.stdout)} bytes, expected {len(data)}")
    return result.stdout, result.stderr.decode(errors="replace").strip()


def execute_fragments(vertex, writer, reader, data, rows=1, timestamps=False, buffer_words=None,
                      source_size=None, timing_copy=False, mip_marker=False):
    """Render and sample RGBA32F, optionally copying a timing texture to a second image.

    `mip_marker` gives the source a second mip level filled with 8.0 in every channel.
    """
    row_size = 11 * 4 * 4
    if sys.byteorder != "little":
        raise ValueError("Timing fragment input requires a little-endian host")
    if not 1 <= rows <= 4096:
        raise ValueError("Fragment output row count must be between 1 and 4096")
    if buffer_words is None:
        if len(data) != row_size:
            raise ValueError("Timing fragment input must contain exactly one 11-texel RGBA32F row")
    elif buffer_words < rows * 11 * 4 or len(data) != buffer_words * 4:
        raise ValueError("Extended fragment input must match its storage-buffer word count")
    device = os.environ.get("SCANLINE_VULKAN_DEVICE", "4294967295")
    padded = data + bytes(row_size * (rows - 1))
    overrides = {}
    if timestamps:
        overrides["SCANLINE_VULKAN_TIMESTAMPS"] = "1"
    if mip_marker:
        overrides["SCANLINE_VULKAN_MIP_MARKER"] = "1"
    environment = dict(os.environ, **overrides) if overrides else None
    command = [str(build_runner(ROOT / "tests" / "harness" / "vulkan-fragment.c")),
               str(vertex), str(writer), str(reader), str(rows), device]
    if buffer_words is not None:
        command.append(str(buffer_words))
    if source_size is not None:
        if buffer_words is None or len(source_size) != 2 or any(
                not isinstance(value, int) or value <= 0 for value in source_size):
            raise ValueError("A positive source image size requires an extended input buffer")
        command.extend(str(value) for value in source_size)
    if timing_copy:
        if source_size is None or source_size[0] < 64:
            raise ValueError("A timing copy requires a source image at least 64 texels wide")
        command.append("1")
    result = run_checked(
        command, input=data if buffer_words is not None else padded,
        timeout=30, env=environment,
    )
    if b"Validation Error:" in result.stderr:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    output_size = row_size * rows
    if len(result.stdout) != output_size:
        raise RuntimeError(f"Vulkan fragment runner returned {len(result.stdout)} bytes, expected {output_size}")
    return result.stdout, result.stderr.decode(errors="replace").strip()
