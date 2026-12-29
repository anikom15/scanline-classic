"""Run unittest discovery or selectors in bounded, process-isolated units."""

import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
import contextlib
import io
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.test_results import ResultReporter
from scripts import unittest_process_guard


def flatten(suite):
    """Yield the individual tests in a unittest suite."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def configure_path(start):
    """Make repository and discovery imports available to spawned workers."""
    for path in (str(ROOT), str(start)):
        if path not in sys.path:
            sys.path.insert(0, path)


def work_units(suite):
    """Group classes, keeping modules with module fixtures in one unit."""
    units = {}
    seen = set()
    for test in flatten(suite):
        test_id = test.id()
        if test_id in seen:
            raise ValueError(f"duplicate test selection: {test_id}")
        seen.add(test_id)
        module = sys.modules.get(type(test).__module__)
        has_module_fixture = module is not None and (
            hasattr(module, "setUpModule") or hasattr(module, "tearDownModule")
            or hasattr(module, "setUpModuleAsync") or hasattr(module, "tearDownModuleAsync")
        )
        key = type(test).__module__ if has_module_fixture else (
            type(test).__module__, type(test).__qualname__
        )
        units.setdefault(key, []).append(test_id)
    return list(units.values())


@contextlib.contextmanager
def capture_process_output():
    """Capture native and child-process output as well as Python streams."""
    with tempfile.TemporaryFile(mode="w+b") as output:
        saved = [os.dup(1), os.dup(2)]

        def set_windows_handles():
            """Keep Windows child standard handles in sync with the C descriptors."""
            if sys.platform == "win32":
                import ctypes
                import msvcrt
                kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel.SetStdHandle.argtypes = (ctypes.c_ulong, ctypes.c_void_p)
                kernel.SetStdHandle.restype = ctypes.c_int
                for descriptor, handle in ((1, -11), (2, -12)):
                    if not kernel.SetStdHandle(handle, msvcrt.get_osfhandle(descriptor)):
                        raise ctypes.WinError(ctypes.get_last_error())

        try:
            os.dup2(output.fileno(), 1)
            os.dup2(output.fileno(), 2)
            set_windows_handles()
            yield output
        finally:
            os.dup2(saved[0], 1)
            os.dup2(saved[1], 2)
            set_windows_handles()
            for descriptor in saved:
                os.close(descriptor)


class NativeCaptureResult(unittest.TextTestResult):
    """Associate native output with failed tests or failed class fixtures."""

    def __init__(self, stream, descriptions, verbosity, native):
        """Keep native output offsets alongside unittest's normal report."""
        super().__init__(stream, descriptions, verbosity)
        self.native = native
        self.boundary = 0
        self.start = None
        self.failed = False
        self.fixture_failed = False
        self.failed_ranges = []

    def position(self):
        """Return the shared native output file's current offset."""
        return os.lseek(self.native.fileno(), 0, os.SEEK_CUR)

    def startTest(self, test):
        """Mark the beginning of a test's native output."""
        self.start = self.position()
        self.failed = False
        super().startTest(test)

    def stopTest(self, test):
        """Retain native output only for unsuccessful tests."""
        end = self.position()
        if self.failed:
            self.failed_ranges.append((self.start, end))
        self.start = None
        self.boundary = end
        super().stopTest(test)

    def mark_failure(self):
        """Record a test failure or output from a failing fixture."""
        if self.start is None:
            self.fixture_failed = True
            end = self.position()
            self.failed_ranges.append((self.boundary, end))
            self.boundary = end
        else:
            self.failed = True

    def addError(self, test, err):
        """Retain native output for errors, including fixture errors."""
        self.mark_failure()
        super().addError(test, err)

    def addFailure(self, test, err):
        """Retain native output for assertion failures."""
        self.mark_failure()
        super().addFailure(test, err)

    def addSubTest(self, test, subtest, err):
        """Retain native output for failing subtests."""
        if err is not None:
            self.mark_failure()
        super().addSubTest(test, subtest, err)

    def addUnexpectedSuccess(self, test):
        """Retain native output for unexpected successes."""
        self.mark_failure()
        super().addUnexpectedSuccess(test)


def run_unit(start, ids, verbose):
    """Run one unit in a worker and return its complete unittest report."""
    configure_path(Path(start))
    loader = unittest.TestLoader()
    stream = io.StringIO()
    captured = io.StringIO()
    with capture_process_output() as native, \
            contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
        suite = loader.loadTestsFromNames(ids)
        result = unittest.TextTestRunner(
            stream=stream, verbosity=2 if verbose else 1, buffer=not verbose,
            resultclass=lambda output, descriptions, verbosity: NativeCaptureResult(
                output, descriptions, verbosity, native)).run(suite)
        native.seek(0)
        native_bytes = native.read()
        native_output = native_bytes.decode("utf-8", errors="replace")
        failure_output = b"".join(native_bytes[start:end] for start, end in result.failed_ranges)
    return {
        "ids": ids,
        "count": result.testsRun,
        "successful": result.wasSuccessful(),
        "report": stream.getvalue(),
        "output": captured.getvalue() + native_output,
        "failure_output": ((captured.getvalue() if result.fixture_failed else "")
                           + failure_output.decode("utf-8", errors="replace")),
        "skips": [(test.id(), reason) for test, reason in result.skipped],
        "expected_failures": len(result.expectedFailures),
    }


def positive_int(value):
    """Parse a positive worker count."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def default_worker_count():
    """Choose the profiled bound for the requested unittest workload."""
    return 6 if os.environ.get("SCANLINE_VULKAN_TESTS") == "1" else 3


def terminate_pool(executor):
    """Stop surviving workers when a worker exits without completing its unit."""
    # Python 3.12 has no public ProcessPoolExecutor worker-termination API.
    processes = list(executor._processes.values())
    for process in processes:
        if process.is_alive():
            process.terminate()
    executor.shutdown(wait=True, cancel_futures=True)


def main(argv=None):
    """Discover or select tests and report bounded worker results."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selectors", nargs="*", help="unittest module, class, or test names")
    parser.add_argument("-s", "--start-directory", default=str(ROOT / "tests"))
    parser.add_argument("-p", "--pattern", default="test_*.py")
    parser.add_argument("-k", action="append", dest="patterns", help="filter test names as in unittest")
    parser.add_argument(
        "-j", "--workers", type=positive_int, default=default_worker_count(),
        help=("maximum worker processes (default: 3 CPU-only, 6 when "
              "SCANLINE_VULKAN_TESTS=1; use 1 for serial execution)"),
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    start = Path(args.start_directory).resolve()
    configure_path(start)
    loader = unittest.TestLoader()
    if args.patterns:
        loader.testNamePatterns = [pattern if "*" in pattern else f"*{pattern}*" for pattern in args.patterns]
    discovery_output = io.StringIO()
    with capture_process_output() as native, \
            contextlib.redirect_stdout(discovery_output), contextlib.redirect_stderr(discovery_output):
        suite = (loader.loadTestsFromNames(args.selectors) if args.selectors else
                 loader.discover(str(start), pattern=args.pattern))
        native.seek(0)
        discovery_native = native.read().decode("utf-8", errors="replace")
    if args.verbose or loader.errors:
        print(discovery_output.getvalue() + discovery_native, end="")
    if loader.errors:
        for error in loader.errors:
            print(error, file=sys.stderr)
        return 1
    try:
        units = work_units(suite)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not units:
        print("No tests selected", file=sys.stderr)
        return 1

    started = time.monotonic()
    results = []
    worker_errors = []
    reporter = ResultReporter(args.verbose)
    executor = ProcessPoolExecutor(
        max_workers=args.workers, mp_context=multiprocessing.get_context("spawn"))
    interrupted = False
    try:
        futures = {executor.submit(run_unit, str(start), unit, args.verbose): unit for unit in units}
        pending = set(futures)
        pool_terminated = False
        while pending:
            completed, pending = wait(pending, timeout=0.2, return_when=FIRST_COMPLETED)
            if not completed and not pool_terminated and any(
                    process.exitcode not in (None, 0)
                    for process in list(executor._processes.values())):
                terminate_pool(executor)
                pool_terminated = True
            for future in completed:
                try:
                    result = future.result()
                except Exception as exc:
                    worker_errors.append((futures[future], exc))
                    reporter.record("ERROR", f"Worker error for {', '.join(futures[future])}",
                                    f"{type(exc).__name__}: {exc}")
                    continue
                results.append(result)
                details = result["report"] + (
                    result["output"] if args.verbose else result["failure_output"])
                reporter.record("PASS" if result["successful"] else "FAIL",
                                ", ".join(result["ids"]), details)
    except KeyboardInterrupt:
        interrupted = True
    finally:
        executor.shutdown(wait=True, cancel_futures=True)
    if interrupted:
        print("\nInterrupted; workers have been reaped.", file=sys.stderr)
        return 130
    reporter.finish()
    skips = Counter(reason for result in results for _, reason in result["skips"])
    if skips:
        print("Skipped: " + "; ".join(f"{count} {reason}" for reason, count in sorted(skips.items())))
    expected_failures = sum(result["expected_failures"] for result in results)
    if expected_failures:
        print(f"Expected failures: {expected_failures}")
    count = sum(result["count"] for result in results)
    failed = sum(not result["successful"] for result in results)
    print(f"Ran {count} tests in {time.monotonic() - started:.2f}s "
          f"({len(results)}/{len(units)} units, {failed} failed, {len(worker_errors)} worker errors)")
    return int(bool(failed or worker_errors))


if __name__ == "__main__":
    if unittest_process_guard.GUARD_ENV in os.environ:
        unittest_process_guard.enter_guard()
        sys.exit(main())
    sys.exit(unittest_process_guard.supervise(Path(__file__), sys.argv[1:]))
