"""Compare matched presets using total elapsed time from the stock librashader CLI."""

import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
from time import perf_counter


def profile(args):
    """Run matched pairs serially and retain commands, logs and timing summaries."""
    pairs = {
        name: [root.resolve() / "presets" / name for root in (args.candidate, args.legacy)]
        for name in dict.fromkeys(args.preset)
    }
    for path in (args.cli, args.image, *(path for pair in pairs.values() for path in pair)):
        if not path.is_file():
            raise ValueError(f"required file does not exist: {path}")
    if not args.dry_run:
        args.output.mkdir(parents=True)
    report = {}
    jobs = [(driver, name, pair) for driver in args.driver for name, pair in pairs.items()]
    for index, (driver, name, pair) in enumerate(jobs, 1):
        samples = {"candidate": [], "legacy": []}
        for repeat in range(args.repeat + 1):
            members = list(zip(samples, pair))
            if repeat % 2:
                members.reverse()
            for member, preset in members:
                label = f"round-{repeat:02d}" if repeat else "warmup"
                stem = args.output / f"{index:02d}-{label}-{member}"
                command = [
                    str(args.cli.resolve()), "render", "--runtime", driver,
                    "--preset", str(preset), "--image", str(args.image.resolve()),
                    "--out", str(stem.with_suffix(".png").resolve()), "--frame", "1",
                    "--dimensions", "1920x1080", "--frames-per-second", args.fps,
                    "--params", "TIMING_MODE=0,REGION_SELECT_525=1,REGION_SELECT_625=1",
                ]
                log = stem.with_suffix(".log")
                print(f"{driver} {name} {member} {label}", flush=True)
                if args.dry_run:
                    print(json.dumps(command))
                    continue
                with log.open("w", encoding="utf-8") as stream:
                    stream.write(json.dumps(command) + "\n")
                    stream.flush()
                    started = perf_counter()
                    completed = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                               timeout=120)
                    elapsed = perf_counter() - started
                    stream.write(f"\nExit code: {completed.returncode}\nElapsed seconds: {elapsed:.9f}\n")
                if completed.returncode or not stem.with_suffix(".png").is_file():
                    raise ValueError(f"librashader render failed or produced no image: {log}")
                if repeat:
                    samples[member].append(elapsed)
        if args.dry_run:
            continue
        report[f"{driver}/{name}"] = {
            member: {"samples_seconds": values, "median_seconds": median(values),
                     "min_seconds": min(values), "max_seconds": max(values)}
            for member, values in samples.items()
        }
        (args.output / "render-summary.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )


def main():
    """Read the explicit profile inputs and report any failed launch."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cli", "candidate", "legacy", "image", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--preset", action="append", required=True, help="path relative to presets/")
    parser.add_argument("--driver", action="append", choices=("d3d12", "vulkan"), required=True)
    parser.add_argument("--fps", required=True, help="frame rate of the selected fixture and mode")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--dry-run", action="store_true", help="print commands without rendering")
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    if len(set(args.driver)) != len(args.driver):
        parser.error("--driver values must be distinct")
    try:
        profile(args)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"ERROR: {exc}\n")


if __name__ == "__main__":
    main()
