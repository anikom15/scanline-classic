#!/usr/bin/env python3
"""Generate isolated RetroArch shader compilation presets under var."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import build
from scripts.generate_filter_taps import generate_filter_taps
from scripts.generate_timing_profiles import generate_timing_profiles


CATALOG = ROOT / "tests" / "presetdata" / "shaders.json"
OPTIONS = ROOT / "tests" / "presetdata" / "shader-config"
OUTPUT = ROOT / "var" / "shader-compilation"
MENU_BASE = "menus/menu-base.slang"


def load_catalog():
    """Load and validate the shader and structural-dependency catalog."""
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    if not isinstance(catalog, dict) or not catalog:
        raise ValueError("shader catalog must be a non-empty object")
    for shader, dependencies in catalog.items():
        path = ROOT / "shaders" / shader
        if (not isinstance(shader, str) or "\\" in shader or not shader.endswith(".slang")
                or not path.resolve().is_relative_to((ROOT / "shaders").resolve()) or not path.is_file()):
            raise ValueError(f"invalid shader path: {shader}")
        if (not isinstance(dependencies, list)
                or any(not isinstance(item, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", item)
                       or item in ("Source", "Original", "Menu", "Feedback") for item in dependencies)
                or len(dependencies) != len(set(dependencies))
                or sum(item.endswith("Feedback") for item in dependencies) > 1):
            raise ValueError(f"invalid dependencies for {shader}: {dependencies}")
    names = [preset_name(shader) for shader in catalog]
    if len(names) != len(set(names)):
        raise ValueError("shader paths produce duplicate preset names")
    return catalog


def preset_name(shader):
    """Return a portable, generic preset name for a shader path."""
    return "aaa-generic-" + shader.removesuffix(".slang").replace("/", "--")


def write_inputs(output, shader, dependencies):
    """Write PresetGen input files for one subject and its structural stubs."""
    name = preset_name(shader)
    input_dir = output / "inputs"
    pipeline_dir = output / "pipelines"
    input_dir.mkdir(parents=True, exist_ok=True)
    pipeline_dir.mkdir(parents=True, exist_ok=True)
    preset = {
        "filename": name,
        "type": "shaders",
        "title": f"Compile {shader}",
        "description": "Standalone compilation harness; structural inputs are not a functional pipeline.",
        "pipelines": [] if shader == MENU_BASE else [name + ".json"],
    }
    if shader != MENU_BASE:
        stages = {}
        options = {}
        for dependency in dependencies:
            if dependency == "BORDER":
                continue
            if dependency.endswith("Feedback"):
                options["subject"] = {"alias": dependency[:-len("Feedback")]}
                continue
            key = "stub-" + dependency
            stages[key] = "stock"
            options[key] = {"alias": dependency}
        stages["subject"] = shader
        pipeline = {"shaders": stages, "options": options}
        if "BORDER" in dependencies:
            pipeline["textures"] = ["BORDER"]
            preset_dir = output / "presets" / "shaders"
            border_source = os.path.relpath(
                ROOT / "share" / "bezel-tv.png", preset_dir)
            pipeline["texture_options"] = {
                "BORDER": {"source": Path(border_source).as_posix()}
            }
        (pipeline_dir / (name + ".json")).write_text(json.dumps(pipeline, indent=2) + "\n", encoding="utf-8")
    path = input_dir / (name + ".json")
    path.write_text(json.dumps(preset, indent=2) + "\n", encoding="utf-8")
    return path


def build_presets(catalog, shaders, output, options_file=None):
    """Generate requested PresetGen inputs and presets without changing the distribution."""
    output.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "config", output / "config", dirs_exist_ok=True)
    options_cfg = output / "config" / "options.cfg"
    if options_file is not None:
        shutil.copyfile(options_file, options_cfg)
    with tempfile.TemporaryDirectory(prefix="shader-sources-", dir=output) as temporary:
        staged_shaders = Path(temporary) / "shaders"
        shutil.copytree(ROOT / "shaders", staged_shaders)
        generate_filter_taps(ROOT, staged_shaders / "include")
        generate_timing_profiles(ROOT, staged_shaders / "include")
        config = json.loads((ROOT / "presetdata" / "presetgen.json").read_text(encoding="utf-8"))
        config["root_path"] = str(staged_shaders)
        config["pipeline_root"] = str(output / "pipelines")
        config["parameter_root"] = str(ROOT / "presetdata" / "params")
        config_path = Path(temporary) / "presetgen.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        for shader in shaders:
            input_path = write_inputs(output, shader, catalog[shader])
            subprocess.run([
                build.get_python_executable(), str(ROOT / "external" / "presetgen" / "presetgen.py"),
                "--input", str(input_path), "--output", str(output), "--config", str(config_path),
            ], check=True)
            print(f"Built {output / 'presets' / 'shaders' / (preset_name(shader) + '.slangp')}", flush=True)


def main(argv=None):
    """Generate all harnesses or a selected shader harness."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shader", action="append", help="shader path relative to shaders/, including .slang")
    parser.add_argument("--release", action="append", choices=("stable", "nightly"),
                        help="generate presets for the selected release (repeatable)")
    parser.add_argument("--driver", action="append", choices=("vulkan", "d3d12"),
                        help="generate presets for the selected driver (repeatable)")
    args = parser.parse_args(argv)
    try:
        catalog = load_catalog()
        unknown = set(args.shader or ()) - set(catalog)
        if unknown:
            raise ValueError("unknown shader: " + ", ".join(sorted(unknown)))
        releases = args.release or ["stable", "nightly"]
        drivers = args.driver or ["vulkan", "d3d12"]
        for release in releases:
            for driver in drivers:
                target = f"{release}-{driver}"
                build_presets(catalog, args.shader or sorted(catalog),
                              OUTPUT / target, OPTIONS / f"{target}.cfg")
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
