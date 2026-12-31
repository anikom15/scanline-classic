#!/usr/bin/env python3
"""Generate static, mode-sized triangle fixtures for librashader tests."""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TIMING_PROFILES = Path("presetdata") / "timing-profiles.json"
SYSTEM_PARAMETERS = Path("presetdata") / "params" / "sys"
SOURCE_IMAGE = Path("external") / "librashader" / "triangle.png"
PIXMAP_ROOT = Path("tests") / "share" / "pixmaps"


def parse_profile_id(value, label):
    """Parse a non-negative integral timing-profile ID."""
    try:
        parsed = Fraction(str(value))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"{label} must be an integer timing-profile ID") from exc
    if parsed.denominator != 1 or parsed < 0:
        raise ValueError(f"{label} must be an integer timing-profile ID")
    return parsed.numerator


def load_profiles(root):
    """Load timing profiles and map their IDs to configured system names."""
    with (root / TIMING_PROFILES).open(encoding="utf-8") as stream:
        document = json.load(stream)
    profiles = document.get("profiles") if isinstance(document, dict) else None
    if not isinstance(profiles, list):
        raise ValueError("timing profile database must contain a profiles list")

    profile_systems = {}
    for base_path in sorted((root / SYSTEM_PARAMETERS).glob("*/base.json")):
        system_name = base_path.parent.name
        if not re.fullmatch(r"[A-Za-z0-9_-]+", system_name):
            raise ValueError(f"unsafe system name in timing parameters: {system_name}")
        with base_path.open(encoding="utf-8") as stream:
            document = json.load(stream)
        if not isinstance(document, dict):
            raise ValueError(f"system timing parameters must be an object: {base_path}")
        parameters = document.get("parameters", {})
        if not isinstance(parameters, dict):
            raise ValueError(f"system parameters must be an object: {base_path}")
        if "TIMING_PROFILE" in parameters:
            identifier = parse_profile_id(
                parameters["TIMING_PROFILE"], f"{base_path}: TIMING_PROFILE",
            )
            profile_systems.setdefault(identifier, []).append(system_name)

    profile_ids = set()
    for profile in profiles:
        if not isinstance(profile, dict):
            raise ValueError("timing profile entries must be objects")
        identifier = parse_profile_id(profile.get("id"), "timing profile id")
        if identifier in profile_ids:
            raise ValueError(f"duplicate timing profile ID: {identifier}")
        profile_ids.add(identifier)
    unknown_ids = set(profile_systems) - profile_ids
    if unknown_ids:
        raise ValueError(f"system parameters reference unknown timing profiles: {sorted(unknown_ids)}")
    return profiles, profile_systems


def pixmap_jobs(root, selected_systems=None):
    """Build static fixture paths for selected systems and supported modes."""
    profiles, profile_systems = load_profiles(root)
    available_systems = {
        name for systems in profile_systems.values() for name in systems
    }
    selected = available_systems if selected_systems is None else set(selected_systems)
    unknown_systems = selected - available_systems
    if unknown_systems:
        raise ValueError(f"systems have no timing profile: {', '.join(sorted(unknown_systems))}")

    jobs = []
    destinations = set()
    for profile in profiles:
        identifier = parse_profile_id(profile.get("id"), "timing profile id")
        systems = set(profile_systems.get(identifier, ())) & selected
        if not systems:
            continue
        modes = profile.get("modes")
        output_modes = profile.get("output_modes")
        if not isinstance(modes, list) or not isinstance(output_modes, list):
            raise ValueError(f"timing profile {profile.get('name')} needs modes and output_modes")
        mode_names = set()
        for mode in modes:
            if not isinstance(mode, dict) or not isinstance(mode.get("name"), str):
                raise ValueError(f"invalid timing mode in profile {profile.get('name')}")
            if mode["name"] in mode_names:
                raise ValueError(f"duplicate timing mode {mode['name']} in {profile.get('name')}")
            mode_names.add(mode["name"])
        for output_mode in output_modes:
            if not isinstance(output_mode, dict):
                raise ValueError(f"invalid output mode in timing profile {profile.get('name')}")
            size = output_mode.get("size")
            timing_modes = output_mode.get("timing_modes")
            if (not isinstance(size, list) or len(size) != 2
                    or any(type(dimension) is not int or dimension <= 0 for dimension in size)
                    or not isinstance(timing_modes, list) or not timing_modes
                    or any(not isinstance(name, str) for name in timing_modes)
                    or any(name not in mode_names for name in timing_modes)):
                raise ValueError(f"invalid output mode in timing profile {profile.get('name')}")
            width, height = size
            for system_name in sorted(systems):
                for mode_name in timing_modes:
                    if not isinstance(mode_name, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", mode_name):
                        raise ValueError(f"unsafe timing mode name: {mode_name}")
                    fixture_mode = mode_name.removesuffix(f"_{width}")
                    destination = (
                        root / PIXMAP_ROOT / system_name
                        / f"{fixture_mode}_{width}x{height}.png"
                    )
                    if destination in destinations:
                        raise ValueError(f"duplicate pixmap output path: {destination}")
                    destinations.add(destination)
                    jobs.append((destination, width, height))
    return jobs


def png_dimensions(path):
    """Read width and height from a PNG header."""
    with path.open("rb") as stream:
        header = stream.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError(f"ImageMagick did not produce a valid PNG: {path}")
    return int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")


def convert_fixture(magick, source, destination, width, height):
    """Resize one source image to an exact output-mode canvas."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix=f".{destination.stem}-", suffix=".png",
        dir=destination.parent, delete=False,
    ) as temporary:
        temporary_path = Path(temporary.name)
    try:
        command = [
            magick, str(source), "-filter", "Lanczos",
            "-resize", f"{width}x{height}!", "-strip",
            "-define", "png:exclude-chunks=date,time", str(temporary_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)
        if png_dimensions(temporary_path) != (width, height):
            raise ValueError(
                f"ImageMagick output dimensions do not match {width}x{height}: {temporary_path}"
            )
        temporary_path.replace(destination)
    finally:
        temporary_path.unlink(missing_ok=True)


def main(argv=None):
    """Generate missing static pixmaps, preserving existing specialized fixtures."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--system", action="append", dest="systems",
        help="generate only this system (may be repeated; default: all mapped systems)",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="replace existing pixmaps instead of preserving them",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="list planned outputs without invoking ImageMagick",
    )
    args = parser.parse_args(argv)

    try:
        source = ROOT / SOURCE_IMAGE
        if not source.is_file():
            raise ValueError(f"source triangle image not found: {source}")
        jobs = pixmap_jobs(ROOT, args.systems)
        magick = None
        if not args.dry_run:
            magick = shutil.which("magick")
            if magick is None:
                raise FileNotFoundError(
                    "ImageMagick command 'magick' was not found on PATH; "
                    "add its installation directory to PATH."
                )

        generated = 0
        skipped = 0
        for destination, width, height in jobs:
            if destination.exists() and not args.force:
                print(f"SKIP: {destination} (already exists)")
                skipped += 1
                continue
            if args.dry_run:
                print(f"PLAN: {destination} ({width}x{height})")
            else:
                try:
                    convert_fixture(magick, source, destination, width, height)
                except subprocess.CalledProcessError as exc:
                    detail = (exc.stderr or exc.stdout or "").strip()
                    raise RuntimeError(
                        f"ImageMagick failed for {destination} (exit {exc.returncode})"
                        + (f": {detail}" if detail else "")
                    ) from exc
                print(f"WRITE: {destination} ({width}x{height})")
                generated += 1
        if args.dry_run:
            print(f"Dry run: {len(jobs) - skipped} planned, {skipped} existing.")
        else:
            print(f"Generated {generated} pixmaps; preserved {skipped} existing.")
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
