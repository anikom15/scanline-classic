"""Shared Vulkan dispatch and raster-test utilities."""

import json
import os
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness import vulkan_compute


ROOT = vulkan_compute.ROOT
EXPERIMENT_SHADERCASES = ROOT / "tests" / "experiments" / "shadercases"
CHUNK_SIZE = 8192

def double_bits(value):
    """Return the raw bits of a binary64 value."""
    return struct.unpack("<Q", struct.pack("<d", value))[0]


def float_bits(value):
    """Return a value rounded to binary32 as raw bits."""
    return struct.unpack("<I", struct.pack("<f", value))[0]


def float_from_bits(value):
    """Decode a binary32 bit pattern."""
    return struct.unpack("<f", struct.pack("<I", value))[0]


def dispatch_words(spirv, words, stride):
    """Execute bounded chunks and concatenate the returned 32-bit words."""
    if len(words) % stride:
        raise ValueError("Incomplete shader input record")
    output = []
    device = None
    for offset in range(0, len(words), CHUNK_SIZE * stride):
        chunk = words[offset:offset + CHUNK_SIZE * stride]
        raw, current = vulkan_compute.execute(spirv, struct.pack(f"<{len(chunk)}I", *chunk), len(chunk) // stride)
        if device is not None and current != device:
            raise RuntimeError(f"Vulkan device changed during comparison:\n{device}\n{current}")
        device = current
        output.extend(struct.unpack(f"<{len(chunk)}I", raw))
    if device is None:
        raise ValueError("At least one shader case is required")
    return output, device


def require_no_fp64(spirv):
    """Reject candidate SPIR-V containing binary64 types or capability."""
    disassembler = vulkan_compute.tool("spirv-dis")
    assembly = vulkan_compute.run_checked([str(disassembler), str(spirv)]).stdout.decode("utf-8")
    if re.search(r"\b(?:OpCapability\s+Float64|OpTypeFloat\s+64)\b", assembly):
        raise RuntimeError("The candidate SPIR-V unexpectedly contains FP64")


def prepare_retroarch(directory, shader):
    """Prepare a single-pass RetroArch compilation probe under var."""
    directory.mkdir(parents=True, exist_ok=True)
    relative_shader = os.path.relpath(shader, directory)
    preset = directory / f"aaa-generic-{shader.stem}.slangp"
    configuration = directory / "retroarch.json"
    contents = {
        preset: f"shaders = 1\nshader0 = {relative_shader}\nfilter_linear0 = false\n"
                "scale_type0 = source\nscale0 = 1.0\n",
        configuration: json.dumps({
            "preset_dir": ".",
            "timeout_seconds": 120,
            "systems": {"sfc": {"presets": [preset.name]}},
        }, indent=2) + "\n",
    }
    for path, content in contents.items():
        if path.exists():
            existing = path.read_text(encoding="utf-8")
            matches = json.loads(existing) == json.loads(content) if path == configuration else existing == content
            if not matches:
                raise RuntimeError(f"Refusing to overwrite an existing different file: {path}")
        else:
            path.write_text(content, encoding="utf-8")
    return preset, configuration
