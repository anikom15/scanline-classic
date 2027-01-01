#
# Copyright (C) 2025-2026 W. M. Martinez
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Build Scanline Classic output and enforce repository lint gates."""

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from scripts.generate_filter_taps import generate_filter_taps
from scripts.generate_timing_profiles import generate_timing_profiles

# Paths
ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'out')
PRESETDATA = os.path.join(ROOT, 'presetdata')
PRESETS_OUT = os.path.join(OUT, 'presets')

# Files to copy to OUT
top_files = ['README.md', 'COPYING', 'NEWS']
top_dirs = ['share', 'doc', 'config', 'shaders']

def default_workers():
    """Return a bounded CPU-derived worker count, clamped to 1--32."""
    count = os.cpu_count() or 4
    return max(1, min(32, count))

def prepare_out_folder(verbose=False):
    """Create the build output tree and copy distributed files and directories into it.

    Args:
        verbose: Print removals, creations, and copy operations.

    Preconditions:
        ``ROOT``, ``OUT``, ``PRESETS_OUT``, ``top_files``, and ``top_dirs`` describe
        the repository layout; this function does not create or validate ``ROOT``.

    Side effects:
        Deletes the existing ``OUT`` directory before recreating ``PRESETS_OUT``.
        Missing source files or directories are reported as warnings and skipped.
        Existing output files/directories inside ``OUT`` are removed by the initial
        recursive deletion.
    """
    # Remove OUT first
    if os.path.exists(OUT):
        if verbose:
            print(f"Removing existing folder: {OUT}")
        shutil.rmtree(OUT)
    if verbose:
        print(f"Creating folder: {PRESETS_OUT}")
    os.makedirs(PRESETS_OUT, exist_ok=True)

    # Copy top-level directories that ship with the build output.
    for dirname in top_dirs:
        src = os.path.join(ROOT, dirname)
        dst = os.path.join(OUT, dirname)
        if os.path.exists(src):
            if verbose:
                print(f"Copying {src} to {dst}")
            def ignore_prototypes(directory, names):
                """Exclude IDE-only shader prototypes from the copied output."""
                if dirname == 'shaders' and directory == os.path.join(src, 'include'):
                    return {'filter-taps.inc', 'rf-taps.inc', 'rf-cheb-taps.inc',
                            'timing-selection.inc', 'timing-raster.inc',
                            'timing-line-standard.inc',
                            'timing-properties.inc', 'timing-presentation-fast.inc',
                            'timing-presentation.inc', 'timing-sample-data.inc',
                            'timing-storage-data.inc', 'timing-carrier-data.inc',
                            'timing-field-rate.inc', 'timing-profile-reference.inc',
                            'p64-real.inc', 'p64-width.inc', 'p64-profile.inc', 'p64-raster.inc',
                            'p64-sampling.inc', 'p64-phase.inc', 'p64-phase-fast.inc'}.intersection(names)
                return set()

            shutil.copytree(src, dst, dirs_exist_ok=True, ignore=ignore_prototypes)
        else:
            print(f"Warning: directory not found at {src}")

    # Copy top-level files
    for fname in top_files:
        src = os.path.join(ROOT, fname)
        if os.path.exists(src):
            if verbose:
                print(f"Copying {src} to {OUT}")
            shutil.copy2(src, OUT)
        else:
            print(f"Warning: {fname} not found.")

def get_python_executable():
    """Return the project virtual-environment Python when present, otherwise ``python``.

    The virtual environment layout is platform-specific: ``Scripts/python.exe`` on
    Windows and ``bin/python`` on Unix-like systems.
    """
    # Prefer .venv/Scripts/python.exe on Windows, .venv/bin/python on Unix
    venv_dir = os.path.join(ROOT, '.venv')
    if os.name == 'nt':
        venv_python = os.path.join(venv_dir, 'Scripts', 'python.exe')
    else:
        venv_python = os.path.join(venv_dir, 'bin', 'python')
    if os.path.exists(venv_python):
        return venv_python
    return 'python'

def derive_pro_hr_preset(source):
    """Create a temporary high-resolution professional preset from a source preset.

    Args:
        source: Parsed professional preset input mapping.

    Returns:
        A derived mapping with the ``pro-hr`` type, HR display pipeline, and HR
        professional TVL parameter set.
    """
    derived = dict(source)
    derived["type"] = "pro-hr"

    pipeline_replacements = {
        "disp/crt-cv-sd.json": "disp/crt-cv-hr.json",
        "disp/crt-rgb-sd.json": "disp/crt-rgb-hr.json",
        "disp/crt-yc-sd.json": "disp/crt-yc-hr.json",
    }
    derived["pipelines"] = [
        pipeline_replacements.get(path, path)
        for path in source.get("pipelines", [])
    ]
    derived["parameter_sets"] = [
        re.sub(r"(disp/tvl-p-[0-9]+)\.json$", r"\1-hr.json", path)
        for path in source.get("parameter_sets", [])
    ]
    return derived

def stage_pro_hr_presets(directory):
    """Write temporary pro-hr preset inputs derived from professional inputs.

    Args:
        directory: Temporary directory that will receive the derived JSON files.

    Returns:
        Sorted paths for the staged derivative preset inputs.
    """
    professional_dir = os.path.join(PRESETDATA, "input", "professional")
    staged_dir = os.path.join(directory, "pro-hr")
    os.makedirs(staged_dir, exist_ok=True)
    staged = []
    if not os.path.isdir(professional_dir):
        return staged

    for name in sorted(os.listdir(professional_dir)):
        if not name.lower().endswith(".json"):
            continue
        source_path = os.path.join(professional_dir, name)
        with open(source_path, "r", encoding="utf-8") as source_file:
            source = json.load(source_file)
        derived = derive_pro_hr_preset(source)
        staged_path = os.path.join(staged_dir, name)
        with open(staged_path, "w", encoding="utf-8") as staged_file:
            json.dump(derived, staged_file, indent=2)
            staged_file.write("\n")
        staged.append(staged_path)
    return staged

def run_presetgen(verbose=False, jobs=1):
    """Run presetgen concurrently for every JSON input below ``PRESETDATA/input``.

    Args:
        verbose: Pass presetgen's ``-v`` flag and print each command.
        jobs: Maximum number of worker threads; callers may pass any integer, but
            ``main`` first clamps it to at least one.

    Returns:
        ``None``. With no input JSON files, the function reports that fact and exits
        normally; a presetgen subprocess failure prints an error and terminates.

    Side effects:
        Writes generated presets into ``OUT`` through the external presetgen process.
        Launches an external Python process per discovered ``.json`` input,
        retrying transient Windows errors on PresetGen's publication locks.
        The input list is sorted before submission, but completed-process ordering
        is not guaranteed.

    Raises:
        The function invokes ``subprocess.run(..., check=True)``; a nonzero result
        is caught, reported, and converted to ``sys.exit(1)``.
    """
    python_exec = get_python_executable()
    presetgen_config = os.path.join(PRESETDATA, 'presetgen.json')
    # Find all JSON files in presetdata/input/ and its subdirectories
    input_dir = os.path.join(PRESETDATA, 'input')
    input_files = []
    for root, dirs, files in os.walk(input_dir):
        if os.path.abspath(root) == os.path.abspath(os.path.join(input_dir, "pro-hr")):
            dirs[:] = []
            continue
        for f in files:
            if f.lower().endswith('.json'):
                input_files.append(os.path.join(root, f))
    if not input_files:
        print(f"No input JSON files found in {input_dir}.")
        return

    input_files.sort()

    # PresetGen recopies its shader root; stage the generated includes, not IDE prototypes.
    with tempfile.TemporaryDirectory(prefix='scanline-presetgen-') as temporary:
        shader_source = os.path.join(temporary, 'shaders')
        shutil.copytree(os.path.join(OUT, 'shaders'), shader_source)
        staged_derivatives = stage_pro_hr_presets(temporary)
        input_files.extend(staged_derivatives)
        input_files.sort()
        with open(presetgen_config, encoding='utf-8') as config_file:
            config = json.load(config_file)
        for key in ('pipeline_root', 'parameter_root'):
            config[key] = os.path.abspath(os.path.join(os.path.dirname(presetgen_config), config[key]))
        config['root_path'] = shader_source
        staged_config = os.path.join(temporary, 'presetgen.json')
        with open(staged_config, 'w', encoding='utf-8') as config_file:
            json.dump(config, config_file)

        def run_one(infile):
            """Generate one preset using the staged shader tree."""
            cmd = [
                python_exec, os.path.join(ROOT, 'external', 'presetgen', 'presetgen.py'),
                '--input', infile,
                '--output', OUT,
                '--config', staged_config,
            ]
            if verbose:
                cmd.append('-v')
                print(f"Running: {' '.join(cmd)}")
            for attempt in range(4):
                try:
                    result = subprocess.run(cmd, check=True, stderr=subprocess.PIPE,
                                            text=True, errors='replace')
                except subprocess.CalledProcessError as exc:
                    diagnostic = (exc.stderr or '').rstrip().splitlines()
                    # Windows can deny exclusive creation while another worker removes the lock.
                    lock_failure = diagnostic and re.fullmatch(
                        r'PermissionError: \[WinError (?:5|32|33)\] .*'
                        r'[\\/](?:\.shader-copy|menu-manifest\.json)\.lock[\'\"]',
                        diagnostic[-1],
                    )
                    if not lock_failure or attempt == 3:
                        if exc.stderr:
                            sys.stderr.write(exc.stderr)
                        raise
                    time.sleep(0.1 * 2 ** attempt)
                else:
                    if result.stderr:
                        sys.stderr.write(result.stderr)
                    return

        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as executor:
            futures = {executor.submit(run_one, infile): infile for infile in input_files}
            for future in concurrent.futures.as_completed(futures):
                infile = futures[future]
                try:
                    future.result()
                except Exception as exc:
                    print(f"Error: presetgen failed for {infile}: {exc}")
                    sys.exit(1)

def normalize_flat_preset_paths(verbose=False):
    """Normalize legacy relative shader/share paths in generated ``.slangp`` files.

    Args:
        verbose: Print the number of normalized preset files and the number where
            final-pass scale-type entries were removed.

    Invariants:
        Only files whose names end in ``.slangp`` under ``PRESETS_OUT`` are read.
        A file with no parseable positive ``shaders=N`` header is not edited for
        final-pass scale-type keys.

    The scan is limited to ``PRESETS_OUT``. It rewrites three-level
    ``shaders``/``share`` relative paths to Windows-style separators and removes
    scale-type keys for the final pass reported by ``shaders=N``. Files are
    rewritten only when their content changes.

    Side effects:
        Opens matching preset files in UTF-8 and replaces only files whose
        normalized content differs.
    """
    presets_dir = PRESETS_OUT
    if not os.path.exists(presets_dir):
        return

    pattern = re.compile(r'\.\.[\\/]\.\.[\\/]\.\.[\\/](shaders|share)')
    updated_files = 0
    fixed_scale_type_files = 0

    for root, _, files in os.walk(presets_dir):
        for name in files:
            if not name.lower().endswith('.slangp'):
                continue
            path = os.path.join(root, name)
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            fixed = pattern.sub(r'..\\..\\\1', content)

            lines = fixed.splitlines()
            shaders_count = None
            for line in lines:
                stripped = line.strip()
                if stripped.startswith('shaders') and '=' in stripped:
                    try:
                        shaders_count = int(stripped.split('=', 1)[1].strip())
                    except ValueError:
                        shaders_count = None
                    break

            removed_last_scale_type = False
            if shaders_count is not None and shaders_count > 0:
                last_index = shaders_count - 1
                remove_keys = {
                    f"scale_type{last_index}",
                    f"scale_type_x{last_index}",
                    f"scale_type_y{last_index}",
                }
                filtered_lines = []
                for line in lines:
                    if '=' in line:
                        key = line.split('=', 1)[0].strip()
                        if key in remove_keys:
                            removed_last_scale_type = True
                            continue
                    filtered_lines.append(line)
                fixed = '\n'.join(filtered_lines)
                if content.endswith('\n'):
                    fixed += '\n'

            if fixed != content:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(fixed)
                updated_files += 1
                if removed_last_scale_type:
                    fixed_scale_type_files += 1

    if verbose and updated_files:
        print(f"Normalized relative paths in {updated_files} preset file(s).")
    if verbose and fixed_scale_type_files:
        print(f"Removed final-pass scale_type entries in {fixed_scale_type_files} preset file(s).")

def run_shader_lint(verbose=False, strict_structure=False):
    """Run the repository shader linter as a subprocess.

    Args:
        verbose: Forward whether lint output should be verbose (currently only
            affects build-level printing).
        strict_structure: Add ``--strict-structure`` to the linter command.

    Side effects:
        Prints the command and exits the build process if linting fails.
    """
    python_exec = get_python_executable()
    cmd = [python_exec, os.path.join(ROOT, 'scripts', 'lint_shaders.py')]
    if strict_structure:
        cmd.append('--strict-structure')
    print(f"Running: {' '.join(cmd)}")
    try:
        subprocess.run(cmd, check=True)
    except Exception as exc:
        print(f"Error: shader lint failed: {exc}")
        sys.exit(1)

def run_python_lint():
    """Run the repository Python docstring and syntax linter."""
    python_exec = get_python_executable()
    cmd = [python_exec, os.path.join(ROOT, 'scripts', 'lint_py.py')]
    print(f"Running: {' '.join(cmd)}")
    try:
        subprocess.run(cmd, check=True)
    except Exception as exc:
        print(f"Error: Python lint failed: {exc}")
        sys.exit(1)

def parse_args():
    """Create the build argument parser and return the parsed command-line options."""
    parser = argparse.ArgumentParser(description='Build scanline-classic output')
    parser.add_argument('-v', '--verbose', action='store_true')
    parser.add_argument('--jobs', type=int, default=default_workers())
    parser.add_argument(
        '--lint-shaders',
        action='store_true',
        help='Run shader lint (scripts/lint_shaders.py) before build steps',
    )
    parser.add_argument(
        '--lint-python',
        action='store_true',
        help='Run Python lint (scripts/lint_py.py) before build steps',
    )
    parser.add_argument(
        '--strict-structure',
        action='store_true',
        help='Use strict shader structure checks when running --lint-shaders',
    )
    return parser.parse_args()

def main():
    """Execute the configured build steps and print the output location."""
    args = parse_args()
    verbose = args.verbose
    jobs = max(1, args.jobs)

    if args.strict_structure and not args.lint_shaders:
        print("Error: --strict-structure requires --lint-shaders")
        sys.exit(2)

    if args.lint_shaders:
        run_shader_lint(verbose=verbose, strict_structure=args.strict_structure)
    if args.lint_python:
        run_python_lint()

    prepare_out_folder(verbose=verbose)
    generate_filter_taps(ROOT, os.path.join(OUT, 'shaders', 'include'))
    generate_timing_profiles(ROOT, os.path.join(OUT, 'shaders', 'include'))
    run_presetgen(verbose=verbose, jobs=jobs)
    normalize_flat_preset_paths(verbose=verbose)

    print("Build complete. Output in 'out' folder.")

if __name__ == '__main__':
    main()
