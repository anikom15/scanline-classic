#!/usr/bin/env python3
"""Compile built presets with configured RetroArch releases and video drivers."""

import argparse
import fnmatch
import itertools
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / ".vscode" / "retroarch.local.json"
DEFAULT_PORTABLE_CONFIG = ROOT / ".vscode" / "retroarch.json"
ERROR_LINE = re.compile(
    r"\[ERROR\]\s+(?:\[(?:Slang|Vulkan|GLCore)\]|D3DCompile)",
    re.IGNORECASE,
)
NIGHTLY_FORMAT_ERROR = re.compile(
    r'^\[ERROR\] \[Slang\] Failed to find format "(?:R16G16|R32G32)_(?:UINT|SINT|SFLOAT)"\.$'
)
AUDIO_STARTED = re.compile(
    r"\[DEBUG\] \[Audio\] Started audio driver\b",
    re.IGNORECASE,
)
AUDIO_SHUTDOWN = re.compile(r"\bis_shutdown\s*=\s*true\b", re.IGNORECASE)
SHADER_START = re.compile(r'\[Slang\] Compiling shader: "([^"]+)"')
RSLC_COMPLETE = re.compile(r'\[Slang\] Compiled "([^"]+)" with rslc\.')
HLSL_START = "[Slang] Using the compiler's HLSL and its tables directly."
DISPLAY_SERVER_FOUND = re.compile(r'\[Video\] Found display server: "([^"]+)"\.')


def file_path(value, base, label):
    """Resolve and validate a configured file."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty path")
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = base / path
    path = path.resolve()
    if not path.is_file():
        raise ValueError(f"{label} is not a file: {path}")
    return path


def load_config(path, portable_path):
    """Load local paths and portable settings, then assign built presets."""
    path = path.resolve()
    with path.open(encoding="utf-8") as stream:
        config = json.load(stream)
    if not isinstance(config, dict):
        raise ValueError("local configuration must be a JSON object")
    if "preset_dir" in config or "timeout_seconds" in config:
        raise ValueError("move preset_dir and timeout_seconds from local to portable configuration")
    portable_path = portable_path.resolve()
    with portable_path.open(encoding="utf-8") as stream:
        portable = json.load(stream)
    if not isinstance(portable, dict):
        raise ValueError("portable configuration must be a JSON object")
    base = path.parent
    releases = config.get("retroarch")
    drivers = config.get("drivers")
    systems = config.get("systems")
    if not isinstance(releases, dict) or set(releases) != {"stable", "nightly"}:
        raise ValueError("retroarch must contain stable and nightly executable paths")
    releases = {key: file_path(value, base, f"retroarch.{key}") for key, value in releases.items()}
    required_drivers = {"vulkan", "d3d12"} if sys.platform == "win32" else {"vulkan"}
    if not isinstance(drivers, dict) or not required_drivers <= set(drivers) or set(drivers) - {"vulkan", "d3d12"}:
        raise ValueError(f"drivers must contain {', '.join(sorted(required_drivers))} cfg paths")
    drivers = {key: file_path(drivers[key], base, f"drivers.{key}") for key in sorted(required_drivers)}
    if not isinstance(systems, dict) or not systems:
        raise ValueError("systems must be a non-empty object")

    preset_dir = portable.get("preset_dir", "../out/presets")
    if not isinstance(preset_dir, str) or not preset_dir.strip():
        raise ValueError("preset_dir must be a non-empty path")
    preset_dir = Path(preset_dir).expanduser()
    if not preset_dir.is_absolute():
        preset_dir = portable_path.parent / preset_dir
    preset_dir = preset_dir.resolve()
    if not preset_dir.is_dir():
        raise ValueError(f"preset_dir is not a directory: {preset_dir}; run build.py first")
    presets = sorted(preset_dir.rglob("*.slangp"))
    if not presets:
        raise ValueError(f"no built presets found in {preset_dir}; run build.py first")

    mappings = portable.get("systems", {})
    if not isinstance(mappings, dict):
        raise ValueError("portable systems must be an object")
    checked_mappings = {}
    for name, entry in mappings.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(entry, dict):
            raise ValueError("each portable system must have a non-empty name and an object value")
        patterns = entry.get("presets", [])
        if not isinstance(patterns, list) or any(
            not isinstance(pattern, str) or not pattern.strip() for pattern in patterns
        ):
            raise ValueError(f"portable systems.{name}.presets must be a list of non-empty patterns")
        checked_mappings[name] = patterns

    checked_systems = {}
    for name, entry in systems.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(entry, dict):
            raise ValueError("each local system must have a non-empty name and an object value")
        if "presets" in entry:
            raise ValueError(f"move systems.{name}.presets from local to portable configuration")
        checked_systems[name] = {
            "core": file_path(entry.get("core"), base, f"systems.{name}.core"),
            "content": file_path(entry.get("content"), base, f"systems.{name}.content"),
        }

    assignments = []
    for preset in presets:
        relative = preset.relative_to(preset_dir).as_posix()
        if preset.stem.startswith("aaa-generic-"):
            assignments.extend((relative, preset, name) for name in checked_systems)
            continue
        matches = [
            name for name, patterns in checked_mappings.items()
            if any(fnmatch.fnmatchcase(relative, pattern) for pattern in patterns)
        ]
        if len(matches) > 1:
            raise ValueError(
                f"preset {relative} must match at most one system; matched: {', '.join(matches)}"
            )
        if not matches:
            print(f"WARNING: preset {relative} has no system mapping; skipping unless selected with "
                  "--preset and --system", file=sys.stderr)
        elif matches[0] not in checked_systems:
            print(f"WARNING: preset {relative} maps to system {matches[0]}, which is not configured "
                  "locally; skipping", file=sys.stderr)
        assignments.append((relative, preset, matches[0] if matches else None))

    timeout = portable.get("timeout_seconds", 120)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout < float("inf"):
        raise ValueError("timeout_seconds must be a finite positive number")
    return releases, drivers, checked_systems, assignments, timeout


def inspect_log(text):
    """Find video failure markers and detect the audio-start stopping point."""
    lines = text.splitlines()
    errors = [line for line in lines if ERROR_LINE.search(line)]
    ready = any(AUDIO_STARTED.search(line) and not AUDIO_SHUTDOWN.search(line) for line in lines)
    return errors, ready


def read_log(path):
    """Read RetroArch logs without assuming one text encoding."""
    data = path.read_bytes() if path.is_file() else b""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def unexpected_video_errors(errors, allow_format_xfail):
    """Keep every video error except the narrowly scoped nightly format defect."""
    return [line for line in errors if not (
        allow_format_xfail and NIGHTLY_FORMAT_ERROR.fullmatch(line)
    )]


def observe_timing(text, line_count, elapsed, observations, final=False):
    """Record newly observed complete log markers and return the consumed line count."""
    lines = text.splitlines()
    if not final and text and not text.endswith(("\n", "\r")):
        lines = lines[:-1]
    for line in lines[line_count:]:
        start = SHADER_START.search(line)
        complete = RSLC_COMPLETE.search(line)
        display_server = DISPLAY_SERVER_FOUND.search(line)
        if start:
            observations.append({"event": "shader_start", "shader": start.group(1), "seconds": elapsed})
        elif complete:
            observations.append({"event": "rslc_complete", "shader": complete.group(1), "seconds": elapsed})
        elif HLSL_START in line:
            observations.append({"event": "hlsl_start", "seconds": elapsed})
        elif display_server:
            observations.append({
                "event": "display_server_found",
                "server": display_server.group(1),
                "seconds": elapsed,
            })
        elif AUDIO_STARTED.search(line) and not AUDIO_SHUTDOWN.search(line):
            observations.append({"event": "audio_start", "seconds": elapsed})
    return len(lines)


def run_case(executable, cfg, driver, system, preset, timeout, log_path, allow_format_xfail=False,
             timing_path=None):
    """Run one isolated RetroArch process and return its result and diagnostics."""
    with tempfile.TemporaryDirectory(prefix="retroarch-compile-") as directory:
        override = Path(directory) / "override.cfg"
        override.write_text(
            f'video_driver = "{driver}"\n'
            'video_shader_enable = "true"\n'
            'video_shader_delay = "0"\n'
            'video_threaded = "false"\n'
            'auto_overrides_enable = "false"\n'
            'config_save_on_exit = "false"\n'
            f'cache_directory = "{directory}"\n',
            encoding="utf-8",
        )
        command = [
            str(executable), "--verbose", "--log-file", str(log_path),
            "--config", str(cfg), "--appendconfig", str(override),
            "--set-shader", str(preset), "-L", str(system["core"]), str(system["content"]),
        ]
        process = subprocess.Popen(command, cwd=executable.parent)
        started = time.monotonic()
        deadline = started + timeout
        result = "TIMEOUT"
        observations = []
        line_count = 0
        exit_code = None
        try:
            while time.monotonic() < deadline:
                text = read_log(log_path)
                if timing_path is not None:
                    line_count = observe_timing(text, line_count, time.monotonic() - started, observations)
                if allow_format_xfail and text and not text.endswith(("\n", "\r")):
                    text = text.rpartition("\n")[0]
                errors, ready = inspect_log(text)
                if unexpected_video_errors(errors, allow_format_xfail):
                    result = "FAIL"
                    break
                exit_code = process.poll()
                if exit_code is not None:
                    result = "ERROR"
                    break
                if ready:
                    result = "PASS"
                    break
                time.sleep(0.1)
        finally:
            stopped = time.monotonic()
            polled = process.poll()
            if polled is None:
                process.terminate()
            else:
                exit_code = polled
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        text = read_log(log_path)
        errors, _ = inspect_log(text)
        if unexpected_video_errors(errors, allow_format_xfail):
            result = "FAIL"
        elif errors and result == "PASS":
            result = "XFAIL"
        if timing_path is not None:
            observe_timing(text, line_count, stopped - started, observations, final=True)
            timing_path.write_text(json.dumps({
                "result": result,
                "elapsed_seconds": stopped - started,
                "process_exit_code": exit_code,
                "observations": observations,
            }, indent=2) + "\n", encoding="utf-8")
        return result, errors


def main(argv=None):
    """Run or preview the full matrix or a selected subset."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="local configuration path")
    parser.add_argument("--portable-config", type=Path, default=DEFAULT_PORTABLE_CONFIG,
                        help="portable configuration path")
    parser.add_argument("--release", action="append", choices=("stable", "nightly"))
    parser.add_argument("--driver", action="append", choices=("vulkan", "d3d12"))
    parser.add_argument("--system", action="append")
    parser.add_argument("--preset", action="append", help="exact path relative to preset_dir")
    parser.add_argument("--timings", action="store_true", help="record observed shader compilation markers")
    parser.add_argument("--dry-run", action="store_true", help="list selected cases without launching RetroArch")
    args = parser.parse_args(argv)
    try:
        releases, drivers, systems, assignments, timeout = load_config(args.config, args.portable_config)
        for label, selection, available in (
            ("release", args.release, releases), ("driver", args.driver, drivers),
            ("system", args.system, systems),
            ("preset", args.preset, {entry[0] for entry in assignments}),
        ):
            unknown = set(selection or ()) - set(available)
            if unknown:
                raise ValueError(f"unknown {label}: {', '.join(sorted(unknown))}")
        if args.preset and not args.system:
            unmapped = {relative for relative, _, name in assignments if name is None} & set(args.preset)
            if unmapped:
                raise ValueError(f"unmapped presets require --system: {', '.join(sorted(unmapped))}")
        selected = []
        for relative, preset, system_name in assignments:
            if args.preset and relative not in args.preset:
                continue
            if system_name is None:
                if args.preset and args.system:
                    selected.extend((relative, preset, name) for name in systems if name in args.system)
            elif system_name in systems and (not args.system or system_name in args.system):
                selected.append((relative, preset, system_name))
        if not selected:
            raise ValueError("selection contains no presets")
        selected_releases = [name for name in releases if not args.release or name in args.release]
        selected_drivers = [name for name in drivers if not args.driver or name in args.driver]
        cases = itertools.product(selected_releases, selected_drivers, selected)
        if args.dry_run:
            count = 0
            for release, driver, (relative, _, system_name) in cases:
                print(f"PLAN: {release} / {driver} / {system_name} / {relative}")
                count += 1
            print(f"Dry run: {count} cases; RetroArch was not launched.")
            return 0
        log_root = ROOT / "var" / "retroarch-test-logs"
        log_root.mkdir(parents=True, exist_ok=True)
        log_dir = Path(tempfile.mkdtemp(prefix="run-", dir=log_root))
        counts = {"PASS": 0, "XFAIL": 0, "FAIL": 0, "TIMEOUT": 0, "ERROR": 0}
        for index, (release, driver, (relative, preset, system_name)) in enumerate(cases, 1):
            log_path = log_dir / f"{index:04d}-{release}-{driver}.log"
            print(f"RUN: {release} / {driver} / {system_name} / {relative}", flush=True)
            try:
                timing_options = {"timing_path": log_path.with_suffix(".timings.json")} if args.timings else {}
                result, errors = run_case(
                    releases[release], drivers[driver], driver, systems[system_name], preset, timeout, log_path,
                    allow_format_xfail=release == "nightly", **timing_options,
                )
            except OSError as exc:
                result, errors = "ERROR", [str(exc)]
            counts[result] += 1
            print(f"{result}: {relative} (log: {log_path})", flush=True)
            if args.timings and log_path.with_suffix(".timings.json").is_file():
                print(f"Timings: {log_path.with_suffix('.timings.json')}", flush=True)
            if result != "XFAIL" and release == "nightly" and any(
                NIGHTLY_FORMAT_ERROR.fullmatch(error) for error in errors
            ):
                print("XFAIL: known RetroArch two-channel format lookup (libretro/RetroArch#20365)", flush=True)
            for error in errors:
                print(error, flush=True)
        print("Summary: " + ", ".join(f"{key}={value}" for key, value in counts.items()))
        if counts["ERROR"]:
            return 3
        if counts["TIMEOUT"]:
            return 2
        return 1 if counts["FAIL"] else 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
