#!/usr/bin/env python3
"""Compile built presets with RetroArch and optionally librashader."""

import argparse
import fnmatch
import itertools
import json
from fractions import Fraction
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / ".vscode" / "retroarch.local.json"
DEFAULT_PORTABLE_CONFIG = ROOT / ".vscode" / "retroarch.json"
DEFAULT_LIBRASHADER_CLI = Path("external") / "librashader" / "target" / "release" / (
    "librashader-cli.exe" if sys.platform == "win32" else "librashader-cli"
)
DEFAULT_LIBRASHADER_IMAGE = Path("external") / "librashader" / "triangle.png"
LIBRASHADER_PIXMAPS = Path("tests") / "share" / "pixmaps"
ERROR_LINE = re.compile(
    r"\[ERROR\]\s+(?:\[(?:Slang|Vulkan|GLCore)\]|D3DCompile)",
    re.IGNORECASE,
)
TIMING_PROFILE_PARAMETER = re.compile(r"^\s*TIMING_PROFILE\s*=\s*([^\s#]+)", re.MULTILINE)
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
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ValueError(f"{label} must be a non-empty path")
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = base / path
    path = path.resolve()
    if not path.is_file():
        raise ValueError(f"{label} is not a file: {path}")
    return path


def profile_id(value, label):
    """Parse an integral timing-profile ID."""
    try:
        parsed = Fraction(str(value))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"{label} must be an integer timing-profile ID") from exc
    if parsed.denominator != 1 or parsed < 0:
        raise ValueError(f"{label} must be an integer timing-profile ID")
    return parsed.numerator


def positive_fraction(value, label):
    """Parse a positive timing value, including JSON rational pairs."""
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a positive number")
    try:
        if isinstance(value, list):
            if len(value) != 2 or any(type(part) is not int for part in value):
                raise ValueError
            parsed = Fraction(value[0], value[1])
        else:
            parsed = Fraction(str(value))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"{label} must be a positive number") from exc
    if parsed <= 0:
        raise ValueError(f"{label} must be a positive number")
    return parsed


def mode_frames_per_second(mode, interlaced):
    """Average and round a timing mode's documented field rates."""
    scan = "interlaced" if interlaced else "progressive"
    field_rates = mode.get("field_rates_hz")
    if not isinstance(field_rates, dict):
        raise ValueError(f"timing mode {mode.get('name')} has no field rates")
    scan_rates = field_rates.get(scan)
    if not isinstance(scan_rates, dict):
        raise ValueError(f"timing mode {mode.get('name')} has no {scan} field rates")
    fields = [
        positive_fraction(scan_rates[parity], f"{scan} {parity} field rate")
        for parity in ("even", "odd")
        if parity in scan_rates
    ]
    if len(fields) != 2:
        raise ValueError(f"timing mode {mode.get('name')} needs even and odd {scan} field rates")
    mean_field_rate = sum(fields, Fraction(0)) / len(fields)
    return round(float(mean_field_rate), 2)


def load_timing_profiles(path):
    """Load timing profiles indexed by their public numeric IDs."""
    with path.open(encoding="utf-8") as stream:
        document = json.load(stream)
    profiles = document.get("profiles") if isinstance(document, dict) else None
    if not isinstance(profiles, list):
        raise ValueError(f"timing profile database must contain a profiles list: {path}")
    indexed = {}
    for profile in profiles:
        if not isinstance(profile, dict):
            raise ValueError("timing profile entries must be objects")
        identifier = profile_id(profile.get("id"), "timing profile id")
        if identifier in indexed:
            raise ValueError(f"duplicate timing profile ID: {identifier}")
        indexed[identifier] = profile
    return indexed


def preset_timing_profile_id(preset, system_name):
    """Read TIMING_PROFILE from a preset, falling back for standalone test presets."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", system_name):
        raise ValueError(f"unsafe system name for timing-profile lookup: {system_name}")
    text = preset.read_text(encoding="utf-8")
    values = {
        profile_id(value, f"{preset}: TIMING_PROFILE")
        for value in TIMING_PROFILE_PARAMETER.findall(text)
    }
    if len(values) > 1:
        raise ValueError(f"{preset} declares conflicting TIMING_PROFILE values")
    if values:
        return values.pop()

    params_root = ROOT / "presetdata" / "params" / "sys"
    system_base = params_root / system_name / "base.json"
    if not system_base.is_file():
        system_base = params_root / "generic" / "base.json"
    with system_base.open(encoding="utf-8") as stream:
        parameters = json.load(stream).get("parameters", {})
    if "TIMING_PROFILE" not in parameters:
        raise ValueError(f"no TIMING_PROFILE is available for {preset} or system {system_name}")
    return profile_id(parameters["TIMING_PROFILE"], f"{system_base}: TIMING_PROFILE")


def profile_input_cases(profile, system_name, fallback_image):
    """Expand a timing profile's supported size/mode pairs into CLI inputs."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", system_name):
        raise ValueError(f"unsafe pixmap system name: {system_name}")
    raw_modes = profile.get("modes")
    output_modes = profile.get("output_modes")
    if not isinstance(raw_modes, list) or not isinstance(output_modes, list):
        raise ValueError(f"timing profile {profile.get('name')} must define modes and output_modes")
    modes = {}
    for mode in raw_modes:
        if not isinstance(mode, dict) or not isinstance(mode.get("name"), str):
            raise ValueError(f"invalid mode in timing profile {profile.get('name')}")
        if mode["name"] in modes:
            raise ValueError(f"duplicate mode {mode['name']} in timing profile {profile.get('name')}")
        modes[mode["name"]] = mode

    pixmap_root = ROOT / LIBRASHADER_PIXMAPS
    cases = []
    seen = set()
    for output_mode in output_modes:
        if not isinstance(output_mode, dict):
            raise ValueError(f"invalid output mode in timing profile {profile.get('name')}")
        size = output_mode.get("size")
        if (not isinstance(size, list) or len(size) != 2
                or any(type(dimension) is not int or dimension <= 0 for dimension in size)):
            raise ValueError(f"invalid output size in timing profile {profile.get('name')}")
        interlaced = output_mode.get("interlaced", False)
        timing_modes = output_mode.get("timing_modes")
        if (not isinstance(interlaced, bool) or not isinstance(timing_modes, list)
                or any(not isinstance(mode_name, str) for mode_name in timing_modes)):
            raise ValueError(f"invalid output mode in timing profile {profile.get('name')}")
        width, height = size
        for mode_name in timing_modes:
            if mode_name not in modes:
                raise ValueError(
                    f"unknown timing mode {mode_name} in profile {profile.get('name')} output modes"
                )
            key = (mode_name, width, height)
            if key in seen:
                raise ValueError(f"duplicate profile size/mode case: {profile.get('name')}/{key}")
            seen.add(key)
            if not re.fullmatch(r"[a-z][a-z0-9_]*", mode_name):
                raise ValueError(f"unsafe timing mode name: {mode_name}")
            parameters = {
                "TIMING_MODE": 0.0,
                "REGION_SELECT_525": 1.0,
                "REGION_SELECT_625": 1.0,
            }
            for remap in profile.get("remaps", []):
                if remap.get("to") == mode_name:
                    family = remap.get("region_select")
                    value = remap.get("value")
                    if family not in ("525", "625") or type(value) is not int or value < 0:
                        raise ValueError(f"invalid timing remap for {profile.get('name')}/{mode_name}")
                    parameters[f"REGION_SELECT_{family}"] = float(value + 1)
            fixture_mode = mode_name.removesuffix(f"_{width}")
            fixture = pixmap_root / system_name / f"{fixture_mode}_{width}x{height}.png"
            cases.append({
                "profile_name": profile["name"],
                "mode_name": mode_name,
                "size": (width, height),
                "frames_per_second": mode_frames_per_second(modes[mode_name], interlaced),
                "parameters": parameters,
                "fixture": fixture,
                "image": fixture if fixture.is_file() else fallback_image,
            })
    if not cases:
        raise ValueError(f"timing profile {profile.get('name')} has no output mode cases")
    return cases


def load_config(path, portable_path, retroarch=True, selected_systems=None):
    """Load local paths and portable settings, then assign built presets."""
    config = {}
    if retroarch:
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
    required_drivers = {"vulkan", "d3d12"} if sys.platform == "win32" else {"vulkan"}
    if retroarch:
        releases = config.get("retroarch")
        drivers = config.get("drivers")
        systems = config.get("systems")
        if not isinstance(releases, dict) or set(releases) != {"stable", "nightly"}:
            raise ValueError("retroarch must contain stable and nightly executable paths")
        releases = {key: file_path(value, base, f"retroarch.{key}") for key, value in releases.items()}
        if not isinstance(drivers, dict) or not required_drivers <= set(drivers) or set(drivers) - {"vulkan", "d3d12"}:
            raise ValueError(f"drivers must contain {', '.join(sorted(required_drivers))} cfg paths")
        drivers = {key: file_path(drivers[key], base, f"drivers.{key}") for key in sorted(required_drivers)}
        if not isinstance(systems, dict) or not systems:
            raise ValueError("systems must be a non-empty object")
    else:
        releases = {}
        drivers = dict.fromkeys(sorted(required_drivers))
        systems = {}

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

    if not retroarch:
        systems = dict.fromkeys(checked_mappings, {})
        for name in selected_systems or ():
            systems.setdefault(name, {})
        if not systems:
            raise ValueError("portable configuration has no systems; select a system with --system")

    checked_systems = {}
    for name, entry in systems.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(entry, dict):
            raise ValueError("each local system must have a non-empty name and an object value")
        if "presets" in entry:
            raise ValueError(f"move systems.{name}.presets from local to portable configuration")
        checked_systems[name] = ({
            "core": file_path(entry.get("core"), base, f"systems.{name}.core"),
            "content": file_path(entry.get("content"), base, f"systems.{name}.content"),
        } if retroarch else {})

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


def subprocess_text(value):
    """Decode captured subprocess output regardless of Python's timeout behavior."""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""


def format_librashader_parameters(parameters):
    """Serialize numeric preset overrides for the librashader CLI."""
    return ",".join(f"{name}={value:g}" for name, value in parameters.items())


def run_librashader_case(executable, image, driver, preset, timeout, output_path, log_path,
                         frames_per_second, parameters=None, timing_path=None):
    """Render one preset with librashader and retain its output and diagnostics."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        str(executable), "render", "--preset", str(preset), "--image", str(image),
        "--out", str(output_path), "--runtime", driver, "--frame", "1",
        "--dimensions", "1920x1080", "--frames-per-second", f"{frames_per_second:.2f}",
    ]
    if parameters:
        command.extend(["--params", format_librashader_parameters(parameters)])
    started = time.monotonic()
    process_exit_code = None
    stdout = ""
    stderr = ""
    try:
        completed = subprocess.run(
            command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout,
        )
        process_exit_code = completed.returncode
        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
        if process_exit_code != 0:
            result = "FAIL"
        elif not output_path.is_file():
            result = "ERROR"
            stderr += f"\nlibrashader-cli exited successfully but did not create {output_path}"
        else:
            with output_path.open("rb") as stream:
                valid_png = stream.read(8) == b"\x89PNG\r\n\x1a\n"
            if valid_png:
                result = "PASS"
            else:
                result = "ERROR"
                stderr += f"\nlibrashader-cli did not create a PNG with the expected signature at {output_path}"
    except subprocess.TimeoutExpired as exc:
        result = "TIMEOUT"
        stdout = subprocess_text(exc.stdout)
        stderr = subprocess_text(exc.stderr)
        stderr += f"\nlibrashader-cli timed out after {timeout:g} seconds"

    elapsed = time.monotonic() - started
    log_path.write_text(
        f"Command: {json.dumps(command)}\n"
        f"Exit code: {process_exit_code}\n"
        f"STDOUT:\n{stdout}\nSTDERR:\n{stderr}\n",
        encoding="utf-8",
    )
    if result == "PASS":
        errors = []
    else:
        errors = [line for line in (stdout + "\n" + stderr).splitlines() if line.strip()]
        if not errors:
            errors = [f"librashader-cli exited with code {process_exit_code}"]
    if timing_path is not None:
        timing_path.write_text(json.dumps({
            "result": result,
            "elapsed_seconds": elapsed,
            "process_exit_code": process_exit_code,
            "observations": [],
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
    parser.add_argument("--backend", choices=("retroarch", "librashader", "both"),
                        default="retroarch", help="compiler backend(s) to run (default: retroarch)")
    parser.add_argument("--librashader-cli", type=Path,
                        help="path to librashader-cli (defaults to the pinned submodule release build)")
    parser.add_argument("--timings", action="store_true", help="write per-case timing sidecars")
    parser.add_argument("--dry-run", action="store_true",
                        help="list selected cases without launching any compiler")
    args = parser.parse_args(argv)
    try:
        run_retroarch = args.backend in ("retroarch", "both")
        run_librashader = args.backend in ("librashader", "both")
        if args.librashader_cli and not run_librashader:
            raise ValueError("--librashader-cli requires --backend librashader or both")
        releases, drivers, systems, assignments, timeout = load_config(
            args.config, args.portable_config, retroarch=run_retroarch, selected_systems=args.system,
        )
        librashader_cli = None
        librashader_image = None
        timing_profiles = None
        if run_librashader:
            cli_path = (args.librashader_cli or DEFAULT_LIBRASHADER_CLI).expanduser()
            if not cli_path.is_absolute():
                cli_path = ROOT / cli_path
            cli_path = cli_path.resolve()
            if not cli_path.is_file():
                raise ValueError(
                    f"librashader CLI not found: {cli_path}; build it as described in "
                    "doc/LIBRASHADER_COMPATIBILITY_TESTING.md"
                )
            librashader_cli = cli_path
            librashader_image = file_path(DEFAULT_LIBRASHADER_IMAGE, ROOT, "librashader test image")
            timing_profiles = load_timing_profiles(ROOT / "presetdata" / "timing-profiles.json")
        for label, selection, available in (
            ("release", args.release if run_retroarch else None, releases), ("driver", args.driver, drivers),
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
        librashader_cases = []
        if run_librashader:
            for driver in selected_drivers:
                for relative, preset, system_name in selected:
                    selected_profile_id = preset_timing_profile_id(preset, system_name)
                    profile = timing_profiles.get(selected_profile_id)
                    if profile is None:
                        raise ValueError(
                            f"{preset} selects timing profile {selected_profile_id}, "
                            "which is not present in presetdata/timing-profiles.json"
                        )
                    for profile_case in profile_input_cases(
                        profile, system_name, librashader_image,
                    ):
                        librashader_cases.append({
                            "driver": driver,
                            "relative": relative,
                            "preset": preset,
                            "system_name": system_name,
                            **profile_case,
                        })
        if args.dry_run:
            count = 0
            for release, driver, (relative, _, system_name) in cases:
                print(f"PLAN: {release} / {driver} / {system_name} / {relative}")
                count += 1
            if run_librashader:
                for case in librashader_cases:
                    width, height = case["size"]
                    print(
                        f"PLAN: librashader / {case['driver']} / {case['system_name']} / "
                        f"{case['relative']} / {case['profile_name']}/{case['mode_name']} / "
                        f"{width}x{height} / {case['frames_per_second']:.2f} FPS / "
                        f"image={case['image']} / "
                        f"params={format_librashader_parameters(case['parameters'])}"
                    )
                print(
                    f"Dry run: {count} RetroArch cases and {len(librashader_cases)} "
                    "librashader cases; no compiler was launched."
                )
            else:
                print(f"Dry run: {count} cases; RetroArch was not launched.")
            return 0
        counts = {"PASS": 0, "XFAIL": 0, "FAIL": 0, "TIMEOUT": 0, "ERROR": 0}
        log_dir = ROOT / "var" / "retroarch-test-logs"
        if run_retroarch:
            log_dir.mkdir(parents=True, exist_ok=True)
            log_dir = Path(tempfile.mkdtemp(prefix="run-", dir=log_dir))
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
        if run_librashader:
            run_root = ROOT / "var" / "librashader-test-runs"
            run_root.mkdir(parents=True, exist_ok=True)
            run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=run_root))
            for index, case in enumerate(librashader_cases, 1):
                driver = case["driver"]
                relative = case["relative"]
                preset = case["preset"]
                width, height = case["size"]
                mode_name = case["mode_name"]
                fps = case["frames_per_second"]
                stem = f"{index:04d}-{driver}-{mode_name}-{width}x{height}"
                log_path = run_dir / f"{stem}.log"
                output_path = run_dir / f"{stem}.png"
                print(
                    f"RUN: librashader / {driver} / {case['system_name']} / {relative} / "
                    f"{case['profile_name']}/{mode_name} / {width}x{height} / {fps:.2f} FPS",
                    flush=True,
                )
                try:
                    timing_options = {"timing_path": log_path.with_suffix(".timings.json")} \
                        if args.timings else {}
                    result, errors = run_librashader_case(
                        librashader_cli, case["image"], driver, preset, timeout,
                        output_path, log_path, fps, case["parameters"], **timing_options,
                    )
                except OSError as exc:
                    result, errors = "ERROR", [str(exc)]
                counts[result] += 1
                print(
                    f"{result}: {relative} / {case['profile_name']}/{mode_name} "
                    f"{width}x{height} (log: {log_path}, output: {output_path})",
                    flush=True,
                )
                if args.timings and log_path.with_suffix(".timings.json").is_file():
                    print(f"Timings: {log_path.with_suffix('.timings.json')}", flush=True)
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
