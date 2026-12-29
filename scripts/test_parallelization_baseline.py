"""Record serial test discovery and timing baselines for local parallelization."""

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import unittest


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "doc" / "test" / "TEST_PARALLELIZATION_WORKLOADS.json"


class TimingResult(unittest.TestResult):
    """Record serial unittest timing and verdicts."""

    def __init__(self):
        """Initialize timing state and verdict records."""
        super().__init__()
        self.started = {}
        self.records = {}
        self.subtests = []

    def startTest(self, test):
        """Start timing one unittest case."""
        super().startTest(test)
        self.started[test.id()] = time.perf_counter()

    def stopTest(self, test):
        """Record elapsed time and default to success when no failure occurred."""
        elapsed = time.perf_counter() - self.started.pop(test.id(), time.perf_counter())
        self.records.setdefault(test.id(), {
            "outcome": "pass",
            "elapsed_seconds": round(elapsed, 6),
        })
        super().stopTest(test)

    def addSkip(self, test, reason):
        """Record a skipped unittest."""
        super().addSkip(test, reason)
        self.records[test.id()] = {"outcome": "skip", "reason": reason,
                                   "elapsed_seconds": self.elapsed(test)}

    def addError(self, test, err):
        """Record an errored unittest."""
        super().addError(test, err)
        self.records[test.id()] = {"outcome": "error", "reason": self._exc_info_to_string(err, test),
                                   "elapsed_seconds": self.elapsed(test)}

    def addFailure(self, test, err):
        """Record a failed unittest."""
        super().addFailure(test, err)
        self.records[test.id()] = {"outcome": "fail", "reason": self._exc_info_to_string(err, test),
                                   "elapsed_seconds": self.elapsed(test)}

    def addExpectedFailure(self, test, err):
        """Record an expected failure."""
        super().addExpectedFailure(test, err)
        self.records[test.id()] = {"outcome": "expected_failure",
                                   "reason": self._exc_info_to_string(err, test),
                                   "elapsed_seconds": self.elapsed(test)}

    def addUnexpectedSuccess(self, test):
        """Record an unexpected success."""
        super().addUnexpectedSuccess(test)
        self.records[test.id()] = {"outcome": "unexpected_success",
                                   "elapsed_seconds": self.elapsed(test)}

    def addSubTest(self, test, subtest, outcome):
        """Record failing subtests and mark their parent unsuccessful."""
        super().addSubTest(test, subtest, outcome)
        if outcome is not None:
            verdict = "fail" if issubclass(outcome[0], test.failureException) else "error"
            self.subtests.append({"id": subtest.id(), "outcome": verdict,
                                  "reason": "".join(traceback.format_exception(*outcome))})
            self.records[test.id()] = {"outcome": verdict, "elapsed_seconds": self.elapsed(test)}

    def elapsed(self, test):
        """Return elapsed seconds for an active test."""
        started = self.started.get(test.id())
        if started is None:
            return 0.0
        return round(time.perf_counter() - started, 6)


def discover_suite():
    """Discover the unittest suite used by serial baseline runs."""
    for path in (str(ROOT), str(ROOT / "tests")):
        if path not in sys.path:
            sys.path.insert(0, path)
    return unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")


def load_manifest(path=MANIFEST_PATH):
    """Load and validate the fixed workload manifest."""
    document = json.loads(path.read_text(encoding="utf-8"))
    workloads = document.get("workloads")
    if not isinstance(workloads, list) or not workloads:
        raise ValueError("workload manifest must contain a nonempty workloads list")
    for workload in workloads:
        if not isinstance(workload, dict) or not workload.get("id"):
            raise ValueError("each workload must have an id")
        if not isinstance(workload.get("selector"), str):
            raise ValueError(f"workload {workload['id']} must have a selector")
    return document


def discover_tests():
    """Discover unittest IDs and reject duplicates."""
    discovery = discover_suite()
    tests = []

    def flatten(suite):
        """Flatten a unittest suite into individual test objects."""
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                yield from flatten(item)
            else:
                yield item

    for test in flatten(discovery):
        tests.append(test.id())
    if len(tests) != len(set(tests)):
        raise ValueError("unittest discovery produced duplicate IDs")
    return sorted(tests)


def inventory_document():
    """Create discovery inventory and environment metadata."""
    ids = discover_tests()
    return {
        "revision": subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip(),
        "python_executable": sys.executable,
        "python": sys.version,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "workload_ids": ids,
        "count": len(ids),
    }


def run_unittest_inventory():
    """Run serial discovery once and capture per-test timings and outcomes."""
    result = TimingResult()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        discover_suite().run(result)
    counts = {name: sum(record["outcome"] == name for record in result.records.values())
              for name in ("pass", "skip", "fail", "error", "expected_failure", "unexpected_success")}
    return {
        "count": len(result.records),
        "tests": dict(sorted(result.records.items())),
        "subtests": result.subtests,
        "counts": counts,
    }


def resolve_python():
    """Use the interpreter running the recorder for all workloads."""
    return sys.executable


def run_workload(workload, cache_condition="warm", trials=None):
    """Run one fixed workload serially for the requested number of trials."""
    selector = workload["selector"]
    kind = workload["kind"]
    trials = trials if trials is not None else (3 if kind == "unittest" else 1)
    if trials < 1 or (kind != "unittest" and trials != 1):
        raise ValueError("unittest trials must be positive; compilation workloads require one trial")
    working_directory = ROOT
    if kind == "unittest":
        command = [resolve_python(), "-m", "unittest", "-v", selector]
        environment = dict(os.environ)
        working_directory = ROOT / "tests"
        environment["PYTHONPATH"] = str(ROOT) + os.pathsep + environment.get("PYTHONPATH", "")
        if workload.get("gpu"):
            environment["SCANLINE_VULKAN_TESTS"] = "1"
    elif kind == "retroarch":
        command = [resolve_python(), "tests/harness/compile-retroarch.py",
                   "--verbose",
                   "--release", workload.get("release", "stable"),
                   "--driver", workload.get("driver", "vulkan"),
                   "--preset", selector]
        environment = dict(os.environ)
    elif kind == "librashader":
        command = [resolve_python(), "tests/harness/compile-retroarch.py",
                   "--verbose",
                   "--backend", "librashader", "--driver",
                   workload.get("driver", "vulkan"), "--preset", selector]
        environment = dict(os.environ)
    else:
        raise ValueError(f"unsupported workload kind: {kind}")

    def execute():
        """Execute one subprocess, retaining output and end-to-end timing."""
        started = time.perf_counter()
        completed = subprocess.run(command, cwd=working_directory, env=environment,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", errors="replace")
        return {"elapsed_seconds": round(time.perf_counter() - started, 6),
                "returncode": completed.returncode, "output": completed.stdout}

    samples = []
    warmup = None
    with contextlib.ExitStack() as stack:
        if kind == "unittest" and workload.get("gpu"):
            cache_root = ROOT / "var" / "test-baselines"
            cache_root.mkdir(parents=True, exist_ok=True)
            directory = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="baseline-", dir=cache_root)))
            if cache_condition == "warm":
                cache = directory / "warm"
                cache.mkdir()
                environment["SCANLINE_VULKAN_CACHE"] = str(cache)
                warmup = execute()
                if warmup["returncode"] != 0:
                    return {"id": workload["id"], "selector": selector, "kind": kind,
                            "command": command, "warmup": warmup, "samples": []}
        for trial in range(1, trials + 1):
            if kind == "unittest" and workload.get("gpu") and cache_condition == "cold":
                cache = directory / f"cold-{trial}"
                cache.mkdir()
                environment["SCANLINE_VULKAN_CACHE"] = str(cache)
            sample = execute()
            sample["trial"] = trial
            sample["cache_condition"] = (
                cache_condition if kind == "unittest" and workload.get("gpu")
                else "empty per-case RetroArch shader cache; other caches uncontrolled"
                if kind == "retroarch" else "not controlled"
            )
            samples.append(sample)
    return {"id": workload["id"], "selector": selector, "kind": kind,
            "command": command, "cwd": str(working_directory), "warmup": warmup,
            "samples": samples}


def tool_versions():
    """Capture locally installed compiler and Vulkan tool versions."""
    result = {}
    for name in ("gcc", "glslangValidator", "spirv-val", "vulkaninfo"):
        executable = shutil.which(name)
        if executable is None:
            result[name] = None
            continue
        try:
            completed = subprocess.run(
                [executable, "--version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=30,
            )
            result[name] = {"path": executable, "output": completed.stdout.strip()}
        except (OSError, subprocess.TimeoutExpired) as exc:
            result[name] = {"path": executable, "error": str(exc)}
    return result


def write_inventory(path):
    """Write discovery inventory and environment metadata."""
    document = inventory_document()
    document["tools"] = tool_versions()
    document["serial_discovery"] = run_unittest_inventory()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return document


def main(argv=None):
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--workload")
    parser.add_argument("--cache-condition", choices=("cold", "warm"), default="warm")
    parser.add_argument("--trials", type=int, help="override unittest trials; compilation requires one")
    args = parser.parse_args(argv)
    if args.trials is not None and args.trials < 1:
        parser.error("--trials must be positive")

    manifest = load_manifest()
    output = {
        "manifest": str(MANIFEST_PATH),
        "revision": inventory_document()["revision"],
        "cache_condition": args.cache_condition,
        "workloads": [],
    }
    if args.workload:
        selected = [workload for workload in manifest["workloads"]
                    if workload["id"] == args.workload]
        if not selected:
            parser.error(f"unknown workload: {args.workload}")
    elif args.results:
        selected = manifest["workloads"]
    else:
        selected = []

    for workload in selected:
        try:
            output["workloads"].append(run_workload(workload, args.cache_condition, args.trials))
        except ValueError as exc:
            parser.error(str(exc))

    inventory = write_inventory(args.inventory) if args.inventory else None
    if args.results:
        args.results.parent.mkdir(parents=True, exist_ok=True)
        args.results.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    if args.results:
        print(f"Wrote {len(output['workloads'])} workload results to {args.results}")
    if inventory:
        print(f"Wrote {inventory['count']} discovered IDs to {args.inventory}; "
              f"outcomes: {inventory['serial_discovery']['counts']}")
    inventory_ok = inventory is None or all(
        inventory["serial_discovery"]["counts"][name] == 0
        for name in ("fail", "error", "unexpected_success")
    )
    return 0 if inventory_ok and all(workload["samples"] for workload in output["workloads"]) and all(
        sample["returncode"] == 0
        for workload in output["workloads"]
        for sample in workload["samples"]
    ) else 1


if __name__ == "__main__":
    sys.exit(main())
