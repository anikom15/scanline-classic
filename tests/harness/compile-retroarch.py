#!/usr/bin/env python3
"""Compile built presets with RetroArch and optionally librashader."""

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import contextlib
import errno
import fnmatch
import hashlib
import itertools
import json
import math
import os
from fractions import Fraction
from pathlib import Path, PureWindowsPath
import queue
import re
import secrets
import shutil
import signal
import socket
from statistics import median
import struct
import subprocess
import sys
import tempfile
import threading
import time


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.test_results import ResultReporter
from scripts import unittest_process_guard

DEFAULT_CONFIG = ROOT / ".vscode" / "retroarch.local.json"
DEFAULT_PORTABLE_CONFIG = ROOT / ".vscode" / "retroarch.json"
DEFAULT_LIBRASHADER_CLI = Path("external") / "librashader" / "target" / "release" / (
    "librashader-cli.exe" if sys.platform == "win32" else "librashader-cli"
)
DEFAULT_LIBRASHADER_IMAGE = Path("external") / "librashader" / "triangle.png"
LIBRASHADER_PIXMAPS = Path("tests") / "share" / "pixmaps"
LIBRASHADER_VIEWPORT = (1920, 1080)
# Arcade General has no timing catalog entry, so its cases come from these fixtures (width,
# height, frame rate) of the plan's visual-baseline table.
ARCADE_FIXTURES = (
    (320, 224, 59.185606), (320, 240, 59.94), (384, 224, 59.637405), (512, 384, 60.096154),
    (640, 480, 59.940476), (800, 600, 60.316541), (1024, 768, 60.0),
)
# 320x224 is also captured as a vertical game (core aspect 3:4, rotated 90 degrees) and at 3:2,
# as (label, OriginalAspect, rotation). librashader leaves turning the output to the frontend.
ARCADE_EXTRA_ASPECTS = (("3x4_rotated", 3 / 4, 1), ("3x2", 3 / 2, 0))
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
LANE_WAIT_SECONDS = 120.0
LOCK_BROKER_ENV = "_SCANLINE_RETROARCH_LOCK_BROKER"
LOCK_BROKER = None
LOCK_ANCHOR = None


def lock_root():
    """Find a machine-wide lock directory independent of process environment."""
    if os.name != "nt":
        return Path("/tmp") / "scanline-classic-retroarch-locks"
    import ctypes
    import uuid

    shell = ctypes.WinDLL("shell32", use_last_error=True)
    ole = ctypes.WinDLL("ole32", use_last_error=True)
    shell.SHGetKnownFolderPath.argtypes = (
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
    shell.SHGetKnownFolderPath.restype = ctypes.c_long
    ole.CoTaskMemFree.argtypes = (ctypes.c_void_p,)
    folder_id = (ctypes.c_ubyte * 16).from_buffer_copy(
        uuid.UUID("dfdf76a2-c82a-4d63-906a-5644ac457385").bytes_le)
    result = ctypes.c_void_p()
    status = shell.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(result))
    if status:
        raise OSError(f"cannot resolve the Windows Public folder (HRESULT {status:#x})")
    try:
        return Path(ctypes.wstring_at(result.value)) / "scanline-classic-retroarch-locks"
    finally:
        ole.CoTaskMemFree(result)


LOCK_ROOT = None
LEASE_INDEX_RESOURCE = "retroarch:ownership-record-index"


def lock_file(stream, exclusive):
    """Acquire one nonblocking shared or exclusive lock and return its unlock callback."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        import msvcrt

        class Overlapped(ctypes.Structure):
            """Match the Windows OVERLAPPED structure used by file locking."""
            _fields_ = [
                ("internal", ctypes.c_size_t), ("internal_high", ctypes.c_size_t),
                ("offset", wintypes.DWORD), ("offset_high", wintypes.DWORD), ("event", wintypes.HANDLE),
            ]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.LockFileEx.argtypes = (
            wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
            ctypes.POINTER(Overlapped))
        kernel.LockFileEx.restype = wintypes.BOOL
        kernel.UnlockFileEx.argtypes = (
            wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(Overlapped))
        kernel.UnlockFileEx.restype = wintypes.BOOL
        handle = msvcrt.get_osfhandle(stream.fileno())
        overlapped = Overlapped()
        flags = 1 | (2 if exclusive else 0)
        if not kernel.LockFileEx(handle, flags, 0, 1, 0, ctypes.byref(overlapped)):
            error = ctypes.get_last_error()
            if error in (32, 33):
                raise BlockingIOError(errno.EAGAIN, "file lock is occupied")
            raise ctypes.WinError(error)

        def unlock():
            """Release the Windows byte-range lock."""
            if not kernel.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(overlapped)):
                raise ctypes.WinError(ctypes.get_last_error())
        return unlock

    import fcntl
    fcntl.flock(stream.fileno(), (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
    return lambda: fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


@contextlib.contextmanager
def resource_locks(names, timeout=LANE_WAIT_SECONDS, cancelled=None):
    """Hold machine-wide advisory locks until all acquired resources are released."""
    if not isinstance(names, dict):
        names = dict.fromkeys(names, True)
    root = LOCK_ROOT if LOCK_ROOT is not None else lock_root()
    root.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    with contextlib.ExitStack() as stack:
        for name, exclusive in sorted(names.items()):
            path = root / (hashlib.sha256(name.encode("utf-8")).hexdigest() + ".lock")
            stream = stack.enter_context(path.open("a+b"))
            while True:
                if cancelled is not None and cancelled.is_set():
                    raise InterruptedError("RetroArch lock acquisition was cancelled")
                try:
                    unlock = lock_file(stream, exclusive)
                    stack.callback(unlock)
                    break
                except OSError as exc:
                    if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                        raise
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"timed out waiting for RetroArch ownership: {name}") from exc
                    time.sleep(0.05)
        yield


@contextlib.contextmanager
def lease_record(names, preserve_on_error=False):
    """Persist ownership until a case has finished or its process tree is reaped."""
    root = LOCK_ROOT if LOCK_ROOT is not None else lock_root()
    directory = root / "leases"
    directory.mkdir(parents=True, exist_ok=True)
    if not isinstance(names, dict):
        names = dict.fromkeys(names, True)
    with resource_locks({LEASE_INDEX_RESOURCE: True}):
        for existing in directory.glob("*.json"):
            try:
                previous = json.loads(existing.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue
            except (OSError, ValueError) as exc:
                raise OSError(f"cannot inspect RetroArch ownership record {existing}: {exc}") from exc
            if (not isinstance(previous, dict) or any(
                    not isinstance(name, str) or not isinstance(exclusive, bool)
                    for name, exclusive in previous.items())):
                raise OSError(f"invalid RetroArch ownership record: {existing}")
            if any(name in previous and (exclusive or previous[name]) for name, exclusive in names.items()):
                raise OSError(
                    f"abandoned RetroArch ownership record: {existing}; verify the owned processes have "
                    "exited before removing this record"
                )
        identifier = secrets.token_hex(16)
        temporary = directory / f".{identifier}.tmp"
        record = directory / f"{identifier}.json"
        created = False
        try:
            with temporary.open("x", encoding="utf-8") as stream:
                created = True
                json.dump(names, stream, sort_keys=True)
                stream.write("\n")
            os.replace(temporary, record)
        finally:
            if created:
                try:
                    temporary.unlink()
                except FileNotFoundError:
                    pass
    completed = False
    try:
        yield
        completed = True
    finally:
        if completed or not preserve_on_error:
            with resource_locks({LEASE_INDEX_RESOURCE: True}):
                record.unlink()


def receive_lock_message(connection, cancelled=None):
    """Read one bounded JSON message, returning None on closure or cancellation."""
    data = bytearray()
    while b"\n" not in data:
        if cancelled is not None and cancelled.is_set():
            return None
        try:
            chunk = connection.recv(65536)
        except socket.timeout:
            if cancelled is None:
                raise TimeoutError("RetroArch lock broker did not respond")
            continue
        if not chunk:
            return None
        data.extend(chunk)
        if len(data) > 1024 * 1024:
            raise ValueError("RetroArch lock broker message is too large")
    return json.loads(data.partition(b"\n")[0].decode("utf-8"))


def send_lock_message(connection, message):
    """Send one JSON message to the local lock broker."""
    connection.sendall((json.dumps(message) + "\n").encode("utf-8"))


class ReleaseLockBroker:
    """Hold scheduler leases until explicit release or owned-process cleanup."""

    def __init__(self, ready=None, require_anchor=False, preserve_abandoned=False):
        """Create a private loopback endpoint for this supervisor."""
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.listener.settimeout(0.1)
        self.token = secrets.token_hex(32)
        self.finished = threading.Event()
        self.stopping = threading.Event()
        self.ready = ready if ready is not None else threading.Event()
        if ready is None:
            self.ready.set()
        self.anchor_ready = threading.Event()
        if not require_anchor:
            self.anchor_ready.set()
        self.anchor = None
        self.anchor_lock = threading.Lock()
        self.group = None
        self.preserve_abandoned = preserve_abandoned
        self.workers = []
        self.errors = []
        self.acceptor = threading.Thread(target=self.accept, daemon=True)

    def start(self):
        """Start accepting scheduler requests and return its private configuration."""
        self.acceptor.start()
        return json.dumps({"port": self.listener.getsockname()[1], "token": self.token, "pid": os.getpid()})

    def accept(self):
        """Start one lease handler per authenticated scheduler connection."""
        while not self.stopping.is_set():
            try:
                connection, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError as exc:
                if not self.stopping.is_set():
                    self.errors.append(exc)
                return
            worker = threading.Thread(target=self.serve, args=(connection,), daemon=True)
            self.workers.append(worker)
            worker.start()

    def serve(self, connection):
        """Keep an abandoned lease until the supervisor has reaped its process tree."""
        with connection:
            connection.settimeout(0.1)
            try:
                request = receive_lock_message(connection, self.stopping)
                if (not isinstance(request, dict) or not isinstance(request.get("token"), str)
                        or not secrets.compare_digest(request["token"], self.token)):
                    raise ValueError("invalid RetroArch lock broker request")
                while not self.ready.wait(0.1):
                    if self.stopping.is_set():
                        return
                if request.get("anchor") is True:
                    pid = request.get("pid")
                    with self.anchor_lock:
                        if self.stopping.is_set():
                            return
                        if (os.name != "posix" or not isinstance(pid, int) or self.anchor is not None
                                or os.getpgid(pid) != self.group):
                            raise ValueError("invalid RetroArch cleanup anchor")
                        self.anchor = connection
                        self.anchor_ready.set()
                        send_lock_message(connection, {"ready": True})
                    self.finished.wait()
                    return
                while not self.anchor_ready.wait(0.1):
                    if self.stopping.is_set():
                        return
                names = request.get("names")
                if (not isinstance(names, dict) or any(
                        not isinstance(name, str) or not isinstance(exclusive, bool)
                        for name, exclusive in names.items())):
                    raise ValueError("invalid RetroArch lock resource list")
                released = False
                with resource_locks(names, cancelled=self.stopping), lease_record(names, preserve_on_error=True):
                    try:
                        send_lock_message(connection, {"acquired": True})
                        message = receive_lock_message(connection, self.finished)
                    except (OSError, ValueError, UnicodeError):
                        message = None
                    if message != {"release": True} or self.stopping.is_set():
                        self.finished.wait()
                        if self.preserve_abandoned:
                            report_guardian_error(
                                "Windows process cleanup is unconfirmed; retaining the RetroArch ownership record.")
                            raise OSError("Windows process cleanup is unconfirmed")
                    else:
                        released = True
                if released:
                    send_lock_message(connection, {"released": True})
            except (OSError, ValueError, UnicodeError, json.JSONDecodeError) as exc:
                if not self.stopping.is_set():
                    try:
                        send_lock_message(connection, {"error": str(exc)})
                    except OSError:
                        pass

    def stop(self):
        """Stop accepting new leases while retaining any existing ownership."""
        self.stopping.set()
        self.acceptor.join()
        self.listener.close()

    def close(self):
        """Release abandoned leases only after the supervisor has reaped its children."""
        self.stop()
        self.finished.set()
        for worker in self.workers:
            worker.join()
        if self.errors:
            raise OSError(f"RetroArch lock broker failed: {self.errors[0]}")


@contextlib.contextmanager
def owned_resource_locks(names):
    """Acquire resources in the supervisor when running as its scheduler."""
    if LOCK_BROKER is None:
        with resource_locks(names), lease_record(names):
            yield
        return
    with socket.create_connection(("127.0.0.1", LOCK_BROKER["port"]), timeout=5) as connection:
        connection.settimeout(LANE_WAIT_SECONDS + 5)
        send_lock_message(connection, {"token": LOCK_BROKER["token"], "names": names})
        response = receive_lock_message(connection)
        if not isinstance(response, dict) or response.get("acquired") is not True:
            raise OSError(f"RetroArch lock broker: {response}")
        try:
            yield
        finally:
            send_lock_message(connection, {"release": True})
            response = receive_lock_message(connection)
            if not isinstance(response, dict) or response.get("released") is not True:
                raise OSError(f"RetroArch lock broker release failed: {response}")


def enter_lock_broker():
    """Move the private broker configuration out of the scheduler environment."""
    global LOCK_BROKER, LOCK_ANCHOR
    LOCK_BROKER = json.loads(os.environ.pop(LOCK_BROKER_ENV))
    if os.name == "posix":
        LOCK_ANCHOR = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--_lock-anchor"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True,
            env={**os.environ, LOCK_BROKER_ENV: json.dumps(LOCK_BROKER)},
        )
        if LOCK_ANCHOR.stdout.readline().strip() != "ready":
            raise RuntimeError("RetroArch cleanup anchor failed to start")
        LOCK_ANCHOR.stdout.close()


def run_lock_anchor():
    """Remain in the owned POSIX group and terminate it if the guardian disappears."""
    configuration = json.loads(os.environ.pop(LOCK_BROKER_ENV))
    try:
        with socket.create_connection(("127.0.0.1", configuration["port"]), timeout=5) as connection:
            connection.settimeout(None)
            send_lock_message(connection, {
                "token": configuration["token"], "anchor": True, "pid": os.getpid(),
            })
            if receive_lock_message(connection) != {"ready": True}:
                raise RuntimeError("RetroArch cleanup anchor was not accepted")
            print("ready", flush=True)
            receive_lock_message(connection)
    finally:
        os.killpg(os.getpgrp(), signal.SIGKILL)


def report_guardian_error(message):
    """Report cleanup trouble without abandoning locks if stderr has closed."""
    try:
        print(message, file=sys.stderr, flush=True)
    except OSError:
        pass


def run_lock_guardian():
    """Own leases independently and clean up the job if the supervisor disappears."""
    global LOCK_ROOT
    initial = sys.stdin.readline()
    if not initial:
        return 3
    settings = json.loads(initial)
    if settings["lock_root"] is not None:
        LOCK_ROOT = Path(settings["lock_root"])
    ready = threading.Event()
    broker = ReleaseLockBroker(ready=ready, require_anchor=os.name == "posix",
                               preserve_abandoned=os.name == "nt")
    configuration = broker.start()
    print(configuration, flush=True)
    job = None
    identity = None
    clean_shutdown = False
    try:
        message = sys.stdin.readline()
        if not message:
            return 0
        identity = json.loads(message)["identity"]
        if os.name == "nt":
            job = unittest_process_guard.WindowsJob(identity)
        else:
            broker.group = identity
        ready.set()
        try:
            print("ready", flush=True)
        except BrokenPipeError:
            message = ""
        else:
            message = sys.stdin.readline()
        if message:
            if json.loads(message) != {"done": True}:
                raise ValueError("invalid RetroArch guardian shutdown message")
            clean_shutdown = True
        return 0
    finally:
        broker.stop()
        if not clean_shutdown and identity is not None:
            if job is not None:
                while True:
                    try:
                        job.terminate()
                        break
                    except (OSError, RuntimeError) as exc:
                        report_guardian_error(f"ERROR: waiting for RetroArch job cleanup: {exc}")
                        time.sleep(1)
            elif os.name == "posix":
                with broker.anchor_lock:
                    anchor = broker.anchor
                if anchor is not None:
                    try:
                        send_lock_message(anchor, {"terminate": True})
                    except OSError as exc:
                        report_guardian_error(f"ERROR: RetroArch cleanup anchor failed: {exc}")
                reported = False
                while True:
                    try:
                        os.killpg(identity, 0)
                    except ProcessLookupError:
                        break
                    except OSError as exc:
                        report_guardian_error(f"ERROR: checking RetroArch process group: {exc}")
                    if not reported:
                        report_guardian_error(
                            "Waiting for owned RetroArch processes before releasing ownership.")
                        reported = True
                    time.sleep(0.05)
        broker.close()
        if job is not None:
            job.close()


def supervise_retroarch(script, arguments):
    """Keep leases in a guardian that survives unexpected supervisor termination."""
    options = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
               else {"start_new_session": True})
    guardian = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--_lock-guardian"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, **options,
    )
    expected_exit = threading.Event()
    unexpected_exit = threading.Event()
    monitor_errors = []
    monitor = None

    def send(message):
        """Send a control message to the guardian."""
        guardian.stdin.write(json.dumps(message) + "\n")
        guardian.stdin.flush()

    def ready(identity):
        """Give the guardian ownership of the job or process group before execution."""
        nonlocal monitor
        send({"identity": identity})
        if guardian.stdout.readline().strip() != "ready":
            raise RuntimeError("RetroArch lock guardian failed to take ownership")

        def watch_guardian():
            """Stop the owned Windows job if its lock owner unexpectedly exits."""
            guardian.wait()
            if expected_exit.is_set():
                return
            unexpected_exit.set()
            if os.name == "nt":
                try:
                    job = unittest_process_guard.WindowsJob(identity)
                    try:
                        job.terminate()
                    finally:
                        job.close()
                except (OSError, RuntimeError) as exc:
                    monitor_errors.append(exc)
                    report_guardian_error(f"ERROR: could not stop owned RetroArch processes: {exc}")

        monitor = threading.Thread(target=watch_guardian, daemon=True)
        monitor.start()

    try:
        send({"lock_root": str(LOCK_ROOT) if LOCK_ROOT is not None else None})
        configuration = guardian.stdout.readline().strip()
        if not configuration:
            raise RuntimeError("RetroArch lock guardian failed to start")
        status = unittest_process_guard.supervise(
            script, arguments, environment_overrides={LOCK_BROKER_ENV: configuration},
            wait_for_group=True, on_ready=ready,
        )
        if unexpected_exit.is_set() or guardian.poll() is not None:
            raise RuntimeError("RetroArch lock guardian exited unexpectedly")
        expected_exit.set()
        send({"done": True})
    finally:
        expected_exit.set()
        guardian.stdin.close()
        guardian.stdout.close()
        guardian.wait()
        if monitor is not None:
            monitor.join()
    if monitor_errors:
        raise RuntimeError(f"RetroArch guardian cleanup failed: {monitor_errors[0]}")
    if guardian.returncode:
        raise RuntimeError(f"RetroArch lock guardian failed with status {guardian.returncode}")
    return status


def resource_path(path):
    """Normalize a filesystem resource for cross-invocation locking."""
    return os.path.normcase(str(path.resolve()))


def path_locks(paths):
    """Protect directories and descendants while allowing unrelated siblings to overlap."""
    locks = {}
    for path in paths:
        path = path.resolve()
        for parent in path.parents:
            locks.setdefault(f"path:{resource_path(parent)}", False)
        locks[f"path:{resource_path(path)}"] = True
    return locks


def configured_path(cfg, executable, key, default):
    """Resolve a RetroArch path setting relative to the installation."""
    value = None
    for line in cfg.read_text(encoding="utf-8-sig").splitlines():
        if re.match(r"\s*#include\b", line):
            raise ValueError(f"RetroArch config includes are unsupported for isolation: {cfg}")
        if re.match(rf"^\s*{re.escape(key)}\s*=", line):
            match = re.match(rf'^\s*{re.escape(key)}\s*=\s*"([^"]*)"\s*$', line)
            if not match:
                raise ValueError(f"cannot resolve {key} in RetroArch config: {cfg}")
            value = match.group(1)
    if not value:
        return (executable.parent / default).resolve()
    if value.startswith(":"):
        return (executable.parent / value[1:].lstrip("\\/").replace("\\", os.sep)).resolve()
    path = Path(value).expanduser()
    return (path if path.is_absolute() else executable.parent / path).resolve()


def system_directory(cfg, executable):
    """Resolve the configured RetroArch system directory for one installation."""
    return configured_path(cfg, executable, "system_directory", "system")


def validate_release_isolation(releases, drivers):
    """Reject installations and system directories shared by the two releases."""
    stable, nightly = releases["stable"], releases["nightly"]
    if (os.path.samefile(stable, nightly) or stable.parent == nightly.parent or stable.parent in nightly.parent.parents
            or nightly.parent in stable.parent.parents):
        raise ValueError("stable and nightly RetroArch must use separate installation directories")
    stable_dirs = [system_directory(cfg, stable) for cfg in drivers.values()]
    nightly_dirs = [system_directory(cfg, nightly) for cfg in drivers.values()]
    for first in [stable.parent, *stable_dirs]:
        for second in [nightly.parent, *nightly_dirs]:
            if first == second or first in second.parents or second in first.parents:
                raise ValueError(f"stable and nightly share mutable installation or system paths: "
                                 f"{first} and {second}")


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


def fixture_system(identifier, system_name):
    """Name the fixture folder of the system that owns a timing profile."""
    owners = []
    for base in sorted((ROOT / "presetdata" / "params" / "sys").glob("*/base.json")):
        with base.open(encoding="utf-8") as stream:
            parameters = json.load(stream).get("parameters", {})
        if ("TIMING_PROFILE" in parameters
                and profile_id(parameters["TIMING_PROFILE"], f"{base}: TIMING_PROFILE") == identifier):
            owners.append(base.parent.name)
    return system_name if system_name in owners or not owners else owners[0]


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
            parameters = {"TIMING_MODE": 0.0, "REGION_SELECT_525": 0.0, "REGION_SELECT_625": 0.0}
            # Remap targets (PAL-M, PAL-N) are not reachable automatically.
            for remap in profile.get("remaps", []):
                if remap.get("to") == mode_name:
                    family = remap.get("region_select")
                    value = remap.get("value")
                    if family not in ("525", "625") or type(value) is not int or value < 0:
                        raise ValueError(f"invalid timing remap for {profile.get('name')}/{mode_name}")
                    parameters["TIMING_MODE"] = float(list(modes).index(mode_name) + 1)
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


def arcade_input_cases():
    """Expand the arcade fixtures into CLI inputs, each with its rate and source aspect ratio."""
    cases = []
    for width, height, rate in ARCADE_FIXTURES:
        fixture = ROOT / LIBRASHADER_PIXMAPS / "arcade" / f"arcade-{width}x{height}.png"
        if not fixture.is_file():
            raise ValueError(f"missing arcade fixture: {fixture}")
        aspects = (("4x3", 4 / 3, 0),) + (ARCADE_EXTRA_ASPECTS if (width, height) == (320, 224) else ())
        for label, aspect, rotation in aspects:
            cases.append({
                "profile_name": "arcade",
                "mode_name": f"aspect_{label}",
                "size": (width, height),
                "frames_per_second": rate,
                "aspect_ratio": aspect,
                "rotation": rotation,
                "parameters": {},
                "fixture": fixture,
                "image": fixture,
            })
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


def stage_content(source, directory):
    """Copy content and any CUE track files into the private case directory."""
    destination = directory / source.name
    if source.suffix.lower() == ".cue":
        for line in source.read_text(encoding="utf-8-sig").splitlines():
            if not re.match(r"^\s*FILE(?:\s|$)", line, re.IGNORECASE):
                continue
            match = re.match(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))\s+\S+\s*$', line, re.IGNORECASE)
            if not match:
                raise ValueError(f"Invalid CUE FILE declaration in {source}: {line}")
            name = match.group(1) or match.group(2)
            windows_path = PureWindowsPath(name)
            relative = Path(name.replace("\\", "/"))
            if windows_path.is_absolute() or windows_path.drive or relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"CUE track must be relative to its content directory: {name}")
            track = (source.parent / relative).resolve()
            if not track.is_relative_to(source.parent.resolve()):
                raise ValueError(f"CUE track escapes its content directory: {name}")
            target = directory / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(track, target)
    shutil.copy2(source, destination)
    return destination


def run_case(executable, cfg, driver, system, preset, timeout, log_path, allow_format_xfail=False,
             timing_path=None):
    """Run one isolated RetroArch process and return its result and diagnostics."""
    with tempfile.TemporaryDirectory(prefix="retroarch-compile-") as directory:
        temporary = Path(directory)
        override = temporary / "override.cfg"
        writable = {}
        for key in ("savefile_directory", "savestate_directory", "cache_directory",
                    "screenshot_directory", "playlist_directory", "recording_output_directory",
                    "recording_config_directory", "input_remapping_directory", "rgui_config_directory"):
            writable[key] = temporary / key
            writable[key].mkdir()
        for key, default in (("input_remapping_directory", "config/remaps"),
                             ("rgui_config_directory", "config")):
            source = configured_path(cfg, executable, key, default)
            if source.is_dir():
                shutil.copytree(source, writable[key], dirs_exist_ok=True)
        options = temporary / "core-options.cfg"
        source_options = configured_path(cfg, executable, "core_options_path", "retroarch-core-options.cfg")
        if source_options.is_file():
            shutil.copy2(source_options, options)
        writable["core_options_path"] = options
        for key in ("content_history_path", "content_favorites_path", "content_image_history_path",
                    "content_music_history_path", "content_video_history_path"):
            writable[key] = temporary / (key + ".lpl")
        content = stage_content(system["content"], temporary)
        override.write_text(
            f'video_driver = "{driver}"\n'
            'video_shader_enable = "true"\n'
            'video_shader_delay = "0"\n'
            'video_threaded = "false"\n'
            'auto_overrides_enable = "false"\n'
            'config_save_on_exit = "false"\n'
            'content_runtime_log = "false"\n'
            'content_runtime_log_aggregate = "false"\n'
            + "".join(f'{key} = "{value}"\n' for key, value in writable.items()),
            encoding="utf-8",
        )
        command = [
            str(executable), "--verbose", "--log-file", str(log_path),
            "--config", str(cfg), "--appendconfig", str(override),
            "--set-shader", str(preset), "-L", str(system["core"]), str(content),
        ]
        with log_path.with_suffix(".process.log").open("wb") as output:
            process = subprocess.Popen(command, cwd=executable.parent, stdout=output, stderr=subprocess.STDOUT)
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
            termination_error = None
            if polled is None:
                try:
                    process.terminate()
                except OSError as exc:
                    if process.poll() is None:
                        termination_error = exc
                        try:
                            process.kill()
                        except OSError:
                            process.wait()
                            raise
            else:
                exit_code = polled
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            if termination_error is not None:
                raise OSError(f"failed to terminate RetroArch cleanly: {termination_error}") from termination_error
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


def run_release_case(case, releases, drivers, systems, timeout, log_dir, timings):
    """Run a case under release, installation, and shared-system ownership."""
    index, (release, driver, (relative, preset, system_name)) = case
    log_path = log_dir / f"{index:04d}-{release}-{driver}.log"
    executable = releases[release]
    cfg = drivers[driver]
    try:
        paths = [executable.parent, system_directory(cfg, executable)]
        names = path_locks(paths)
        names[f"release:{release}"] = True
        with owned_resource_locks(names):
            timing_options = {"timing_path": log_path.with_suffix(".timings.json")} if timings else {}
            result, errors = run_case(
                executable, cfg, driver, systems[system_name], preset, timeout, log_path,
                allow_format_xfail=release == "nightly", **timing_options,
            )
    except (OSError, ValueError) as exc:
        result, errors = "ERROR", [str(exc)]
    return release, driver, relative, system_name, log_path, result, errors


def release_results(cases, releases, drivers, systems, timeout, log_dir, timings, parallel, verbose):
    """Yield results as cases finish, with at most one active case per release."""
    def announce(case):
        """Report a case when it is actually submitted."""
        _, (release, driver, (relative, _, system_name)) = case
        if verbose:
            print(f"RUN: {release} / {driver} / {system_name} / {relative}", flush=True)

    if not parallel:
        for case in cases:
            announce(case)
            yield run_release_case(case, releases, drivers, systems, timeout, log_dir, timings)
        return
    lanes = {release: iter([case for case in cases if case[1][0] == release]) for release in releases}
    with ThreadPoolExecutor(max_workers=2) as executor:
        pending = {}

        def submit_next(release):
            """Submit the next case only after the release's previous case finishes."""
            case = next(lanes[release], None)
            if case is not None:
                announce(case)
                future = executor.submit(
                    run_release_case, case, releases, drivers, systems, timeout, log_dir, timings,
                )
                pending[future] = release

        for release in releases:
            submit_next(release)
        while pending:
            finished, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in finished:
                release = pending.pop(future)
                result = future.result()
                yield result
                submit_next(release)


def subprocess_text(value):
    """Decode captured subprocess output regardless of Python's timeout behavior."""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""


def format_librashader_parameters(parameters):
    """Serialize numeric preset overrides for the librashader CLI."""
    return ",".join(f"{name}={value:g}" for name, value in parameters.items())


def preset_shader_stages(preset):
    """Read the ordered pass names from a flat built preset."""
    count = None
    shaders = {}
    for line in preset.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("#reference"):
            raise ValueError(f"intermediate output does not support referenced presets: {preset}")
        match = re.match(r'^\s*(shaders|shader\d+)\s*=\s*(?:"([^"]*)"|([^#]*?))\s*(?:#.*)?$', line)
        if not match:
            continue
        key = match.group(1)
        value = (match.group(2) if match.group(2) is not None else match.group(3)).strip()
        if key == "shaders":
            if count is not None or not value.isdecimal() or int(value) < 1:
                raise ValueError(f"invalid shader count in {preset}: {value!r}")
            count = int(value)
        else:
            index = int(key[6:])
            if index in shaders or not value:
                raise ValueError(f"invalid or duplicate {key} in {preset}")
            name = value.replace("\\", "/").rsplit("/", 1)[-1]
            shaders[index] = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).stem)
    if count is None or any(index not in shaders or not shaders[index] for index in range(count)):
        raise ValueError(f"missing shader count or pass names in {preset}")
    return [shaders[index] for index in range(count)]


def png_dimensions(path):
    """Read the dimensions of a PNG from its IHDR chunk."""
    with path.open("rb") as stream:
        header = stream.read(24)
    if (len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n"
            or header[8:16] != b"\x00\x00\x00\rIHDR"):
        raise ValueError(f"invalid PNG header: {path}")
    dimensions = struct.unpack(">II", header[16:24])
    if not all(dimensions):
        raise ValueError(f"invalid PNG dimensions: {path}")
    return dimensions


def preset_stage_sizes(preset, pass_count, original, viewport=LIBRASHADER_VIEWPORT):
    """Calculate pass framebuffer dimensions using librashader scaling rules."""
    settings = {}
    pattern = re.compile(
        r'^\s*(scale_type_x|scale_type_y|scale_type|scale_x|scale_y|scale)(\d+)'
        r'\s*=\s*(?:"([^"]*)"|([^#]*?))\s*(?:#.*)?$'
    )
    for line in preset.read_text(encoding="utf-8").splitlines():
        match = pattern.match(line)
        if match:
            key = (int(match.group(2)), match.group(1))
            if key in settings:
                raise ValueError(f"duplicate {match.group(1)}{match.group(2)} in {preset}")
            settings[key] = (match.group(3) if match.group(3) is not None else match.group(4)).strip()

    sizes = []
    source = original
    for index in range(pass_count):
        dimensions = []
        for axis, suffix in enumerate(("x", "y")):
            scale_type = settings.get((index, "scale_type"), settings.get((index, f"scale_type_{suffix}"), "source"))
            value = settings.get((index, "scale"), settings.get((index, f"scale_{suffix}"), "1"))
            if scale_type not in ("source", "original", "viewport", "absolute"):
                raise ValueError(f"invalid scale type {scale_type!r} for pass {index} in {preset}")
            try:
                factor = struct.unpack("f", struct.pack("f", float(value.rstrip(";"))))[0]
                integer_factor = (
                    settings.get((index, "scale_type")) == "absolute"
                    or ((index, "scale") not in settings
                        and settings.get((index, f"scale_type_{suffix}")) == "absolute")
                )
                if integer_factor:
                    factor = math.trunc(factor)
                base = {"source": source[axis], "original": original[axis],
                        "viewport": viewport[axis], "absolute": 1}[scale_type]
                scaled = struct.unpack("f", struct.pack("f", factor * base))[0]
                if not math.isfinite(scaled):
                    raise ValueError("non-finite scale")
                dimensions.append(max(1, min(16384, math.floor(scaled + 0.5))))
            except (ValueError, OverflowError, struct.error) as exc:
                raise ValueError(f"invalid scale {value!r} for pass {index} in {preset}") from exc
        source = tuple(dimensions)
        sizes.append(source)
    return sizes


def write_intermediate_preset(preset, destination, pass_count, stage_sizes):
    """Copy a flat preset with a shorter chain and absolute asset paths."""
    lines = preset.read_text(encoding="utf-8").splitlines()
    assignment = re.compile(r'^\s*([^#\s=]+)\s*=\s*(?:"([^"]*)"|([^#]*?))\s*(?:#.*)?$')
    textures = set()
    for line in lines:
        match = assignment.match(line)
        if match and match.group(1) == "textures":
            value = match.group(2) if match.group(2) is not None else match.group(3)
            textures.update(name.strip() for name in value.split(";") if name.strip())
    output = []
    for line in lines:
        match = assignment.match(line)
        if not match:
            output.append(line)
            continue
        key = match.group(1)
        value = (match.group(2) if match.group(2) is not None else match.group(3)).strip()
        if key == "shaders":
            output.append(f"shaders = {pass_count}")
        elif re.fullmatch(r"shader\d+", key):
            if int(key[6:]) < pass_count:
                path = (preset.parent / value.replace("\\", "/")).resolve()
                output.append(f'{key} = "{path}"')
        elif key in textures:
            path = (preset.parent / value.replace("\\", "/")).resolve()
            output.append(f'{key} = "{path}"')
        elif re.fullmatch(r"(?:scale_type(?:_[xy])?|scale(?:_[xy])?)\d+", key):
            continue
        else:
            output.append(line)
    for index, (width, height) in enumerate(stage_sizes[:pass_count]):
        output.extend([
            f"scale_type_x{index} = absolute", f"scale_type_y{index} = absolute",
            f"scale_x{index} = {width}", f"scale_y{index} = {height}",
        ])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(output) + "\n", encoding="utf-8")


def center_spot_luminance(image, timeout):
    """Measure mean Rec. 709 luma in the central 10% by 10% of a PNG."""
    completed = subprocess.run(
        [
            "magick", str(image), "-gravity", "center", "-crop", "10%x10%+0+0",
            "+repage", "-alpha", "off", "-colorspace", "sRGB",
            "-grayscale", "Rec709Luma", "-precision", "17", "-format", "%[fx:mean]", "info:",
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
    )
    if completed.returncode:
        raise ValueError(f"ImageMagick could not read {image}: {completed.stderr.strip()}")
    try:
        luminance = float(completed.stdout.strip())
    except ValueError as exc:
        raise ValueError(f"ImageMagick returned invalid luminance for {image}: {completed.stdout!r}") from exc
    if not 0.0 <= luminance <= 1.0:
        raise ValueError(f"ImageMagick returned out-of-range luminance for {image}: {luminance}")
    return luminance


def center_spot_rgb(image, timeout):
    """Measure mean sRGB channels in the central 10% by 10% of a PNG."""
    completed = subprocess.run(
        [
            "magick", str(image), "-gravity", "center", "-crop", "10%x10%+0+0",
            "+repage", "-alpha", "off", "-colorspace", "sRGB", "-precision", "17",
            "-format", "%[fx:mean.r],%[fx:mean.g],%[fx:mean.b]", "info:",
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
    )
    if completed.returncode:
        raise ValueError(f"ImageMagick could not read {image}: {completed.stderr.strip()}")
    try:
        channels = tuple(float(value) for value in completed.stdout.strip().split(","))
    except ValueError as exc:
        raise ValueError(f"ImageMagick returned invalid RGB for {image}: {completed.stdout!r}") from exc
    if len(channels) != 3 or any(not 0.0 <= value <= 1.0 for value in channels):
        raise ValueError(f"ImageMagick returned out-of-range RGB for {image}: {completed.stdout!r}")
    return channels


def srgb_to_lab(rgb):
    """Convert average encoded sRGB to CIELAB using the D65 white point."""
    red, green, blue = (
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in rgb
    )
    xyz = (
        (0.4124564 * red + 0.3575761 * green + 0.1804375 * blue) / 0.95047,
        0.2126729 * red + 0.7151522 * green + 0.0721750 * blue,
        (0.0193339 * red + 0.1191920 * green + 0.9503041 * blue) / 1.08883,
    )
    x, y, z = (value ** (1.0 / 3.0) if value > (6.0 / 29.0) ** 3
               else value / (3.0 * (6.0 / 29.0) ** 2) + 4.0 / 29.0 for value in xyz)
    return 116.0 * y - 16.0, 500.0 * (x - y), 200.0 * (y - z)


def ciede2000(first, second):
    """Calculate CIEDE2000 for two CIELAB colors with unit weighting factors."""
    l1, a1, b1 = first
    l2, a2, b2 = second
    c1, c2 = math.hypot(a1, b1), math.hypot(a2, b2)
    mean_c = (c1 + c2) / 2.0
    g = 0.5 * (1.0 - math.sqrt(mean_c ** 7 / (mean_c ** 7 + 25.0 ** 7)))
    ap1, ap2 = (1.0 + g) * a1, (1.0 + g) * a2
    cp1, cp2 = math.hypot(ap1, b1), math.hypot(ap2, b2)
    hp1 = math.degrees(math.atan2(b1, ap1)) % 360.0 if cp1 else 0.0
    hp2 = math.degrees(math.atan2(b2, ap2)) % 360.0 if cp2 else 0.0
    dh = hp2 - hp1
    if cp1 * cp2 == 0.0:
        dh = 0.0
    elif dh > 180.0:
        dh -= 360.0
    elif dh < -180.0:
        dh += 360.0
    delta_h = 2.0 * math.sqrt(cp1 * cp2) * math.sin(math.radians(dh / 2.0))
    mean_l, mean_cp = (l1 + l2) / 2.0, (cp1 + cp2) / 2.0
    if cp1 * cp2 == 0.0:
        mean_h = hp1 + hp2
    elif abs(hp1 - hp2) <= 180.0:
        mean_h = (hp1 + hp2) / 2.0
    elif hp1 + hp2 < 360.0:
        mean_h = (hp1 + hp2 + 360.0) / 2.0
    else:
        mean_h = (hp1 + hp2 - 360.0) / 2.0
    t = (1.0 - 0.17 * math.cos(math.radians(mean_h - 30.0))
         + 0.24 * math.cos(math.radians(2.0 * mean_h))
         + 0.32 * math.cos(math.radians(3.0 * mean_h + 6.0))
         - 0.20 * math.cos(math.radians(4.0 * mean_h - 63.0)))
    sl = 1.0 + 0.015 * (mean_l - 50.0) ** 2 / math.sqrt(20.0 + (mean_l - 50.0) ** 2)
    sc = 1.0 + 0.045 * mean_cp
    sh = 1.0 + 0.015 * mean_cp * t
    rt = (-2.0 * math.sqrt(mean_cp ** 7 / (mean_cp ** 7 + 25.0 ** 7))
          * math.sin(math.radians(60.0 * math.exp(-((mean_h - 275.0) / 25.0) ** 2))))
    dl, dc, delta_h = (l2 - l1) / sl, (cp2 - cp1) / sc, delta_h / sh
    return math.sqrt(dl * dl + dc * dc + delta_h * delta_h + rt * dc * delta_h)


def compare_center_spots(reference, candidate, timeout):
    """Compare equal-sized PNGs by CIEDE2000 of their average center colors."""
    if png_dimensions(reference) != png_dimensions(candidate):
        raise ValueError("comparison images have different dimensions")
    reference_rgb = center_spot_rgb(reference, timeout)
    candidate_rgb = center_spot_rgb(candidate, timeout)
    return reference_rgb, candidate_rgb, ciede2000(srgb_to_lab(reference_rgb), srgb_to_lab(candidate_rgb))


def remove_png_alpha(image, timeout):
    """Discard alpha without compositing, preserving the original on failure."""
    with tempfile.TemporaryDirectory(dir=image.parent) as temp_dir:
        converted = Path(temp_dir) / image.name
        completed = subprocess.run(
            ["magick", str(image), "-alpha", "off", str(converted)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
        if completed.returncode:
            raise ValueError(f"ImageMagick could not remove alpha from {image}: {completed.stderr.strip()}")
        converted.replace(image)


def run_librashader_case(executable, image, driver, preset, timeout, output_path, log_path,
                         frames_per_second, parameters=None, timing_path=None, spot_check=True,
                         dimensions=LIBRASHADER_VIEWPORT, remove_alpha=False, environment=None,
                         aspect_ratio=None, rotation=0):
    """Render one preset with librashader and retain its output and diagnostics."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        str(executable), "render", "--preset", str(preset), "--image", str(image),
        "--out", str(output_path), "--runtime", driver, "--frame", "1",
        "--dimensions", f"{dimensions[0]}x{dimensions[1]}", "--frames-per-second",
        f"{frames_per_second:.2f}" if aspect_ratio is None else f"{frames_per_second:.6f}",
    ]
    if aspect_ratio is not None:
        command.extend(["--aspect-ratio", f"{aspect_ratio:.9g}"])
    if rotation:
        command.extend(["--rotation", str(rotation)])
    if parameters:
        command.extend(["--params", format_librashader_parameters(parameters)])
    started = time.monotonic()
    process_exit_code = None
    stdout = ""
    stderr = ""
    spot_luminance = None
    try:
        completed = subprocess.run(
            command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, env=environment,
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
                try:
                    actual = png_dimensions(output_path)
                    if actual != dimensions:
                        raise ValueError(
                            f"output dimensions {actual[0]}x{actual[1]} do not match "
                            f"{dimensions[0]}x{dimensions[1]}"
                        )
                    spot_luminance = center_spot_luminance(output_path, timeout)
                except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    result = "ERROR"
                    stderr += f"\nCould not validate output dimensions or measure center spot luminance: {exc}"
                else:
                    try:
                        if remove_alpha:
                            remove_png_alpha(output_path, timeout)
                    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                        result = "ERROR"
                        stderr += f"\nCould not remove alpha from intermediate PNG: {exc}"
                    else:
                        if not spot_check or spot_luminance > 0.01:
                            result = "PASS"
                        else:
                            result = "FAIL"
                            stderr += (
                                f"\nCenter spot luminance {spot_luminance:.6%} "
                                "is not greater than 1%"
                            )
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
        f"Center spot luminance: {spot_luminance}\n"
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


def probe_windows_librashader_folders():
    """Report the Windows known folders used by the pinned librashader cache."""
    import ctypes
    import uuid

    shell = ctypes.WinDLL("shell32", use_last_error=True)
    ole = ctypes.WinDLL("ole32", use_last_error=True)
    shell.SHGetKnownFolderPath.argtypes = (
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
    shell.SHGetKnownFolderPath.restype = ctypes.c_long
    ole.CoTaskMemFree.argtypes = (ctypes.c_void_p,)
    folders = []
    for identifier in ("f1b32785-6fba-4fcf-9d55-7b8e7f157091", "3eb685db-65f9-4cf6-a03a-e3ef65729f3d"):
        folder_id = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(identifier).bytes_le)
        result = ctypes.c_void_p()
        status = shell.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(result))
        if status:
            raise OSError(f"cannot resolve private Windows cache folder (HRESULT {status:#x})")
        try:
            folders.append(ctypes.wstring_at(result.value))
        finally:
            ole.CoTaskMemFree(result)
    print(json.dumps(folders))


def validate_librashader_parallel_platform():
    """Reject platforms where the pinned CLI cache cannot be isolated safely."""
    if os.name == "nt" or (os.name == "posix" and sys.platform != "cygwin"):
        return
    raise ValueError("parallel librashader cache isolation is unsupported on this platform; "
                     "use --librashader-workers 1")


def private_librashader_environment(directory):
    """Create and verify a private cache environment for one serial worker lane."""
    validate_librashader_parallel_platform()
    environment = os.environ.copy()
    directory = Path(directory).resolve()
    if os.name == "nt":
        profile = directory / "profile"
        (profile / "AppData" / "Local").mkdir(parents=True)
        (profile / "AppData" / "Roaming").mkdir(parents=True)
        environment["USERPROFILE"] = str(profile)
        try:
            probe = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--_probe-librashader-cache"],
                env=environment, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError(f"cannot isolate librashader cache: {exc}; use --librashader-workers 1") from exc
        if probe.returncode:
            raise ValueError(f"cannot isolate librashader cache: {probe.stderr.strip()}; "
                             "use --librashader-workers 1")
        try:
            folders = json.loads(probe.stdout)
            if (not isinstance(folders, list) or len(folders) != 2
                    or any(not isinstance(folder, str) or not Path(folder).resolve().is_relative_to(profile)
                           for folder in folders)):
                raise ValueError("Windows known folders do not resolve inside the private profile")
        except (ValueError, OSError) as exc:
            raise ValueError(f"cannot isolate librashader cache: {exc}; use --librashader-workers 1") from exc
    elif sys.platform == "darwin":
        environment["HOME"] = str(directory)
    else:
        environment["XDG_CACHE_HOME"] = str(directory)
    return environment


def librashader_case_events(index, case, stages, run_dir, executable, timeout, timings,
                            reference_preset, reference_name, environment):
    """Yield reporting events for one indivisible timing/preset/driver case."""
    driver = case["driver"]
    relative = case["relative"]
    preset = case["preset"]
    width, height = case["size"]
    mode_name = case["mode_name"]
    fps = case["frames_per_second"]
    stem = f"{index:04d}-{driver}-{mode_name}-{width}x{height}"
    stage_indices = reversed(range(len(stages))) if stages is not None else [None]
    for stage_index in stage_indices:
        if stage_index is None:
            stage_stem = run_dir / stem
            intermediate = False
            stage_label = ""
        else:
            stage_stem = run_dir / stem / f"{stage_index:03d}-{stages[stage_index]}"
            intermediate = stage_index < len(stages) - 1
            stage_label = f" / pass {stage_index}: {stages[stage_index]}"
        log_path = Path(f"{stage_stem}.log")
        output_path = Path(f"{stage_stem}.png")
        yield ("run", (
            f"librashader / {driver} / {case['system_name']} / {relative} / "
            f"{case['profile_name']}/{mode_name} / {width}x{height} / {fps:.2f} FPS{stage_label}"
        ))
        try:
            stage_preset = preset
            if intermediate:
                stage_preset = Path(f"{stage_stem}.slangp")
                write_intermediate_preset(preset, stage_preset, stage_index + 1, case["stage_sizes"])
            options = {"timing_path": log_path.with_suffix(".timings.json")} if timings else {}
            if environment is not None:
                options["environment"] = environment
            if "aspect_ratio" in case:
                options["aspect_ratio"] = case["aspect_ratio"]
                options["rotation"] = case["rotation"]
            if intermediate:
                options.update(spot_check=False, dimensions=case["stage_sizes"][stage_index], remove_alpha=True)
            if reference_preset is not None:
                options["spot_check"] = False
            result, errors = run_librashader_case(
                executable, case["image"], driver, stage_preset, timeout,
                output_path, log_path, fps, case["parameters"], **options,
            )
        except OSError as exc:
            result, errors = "ERROR", [str(exc)]
        details = list(errors)
        if timings and log_path.with_suffix(".timings.json").is_file():
            details.append(f"Timings: {log_path.with_suffix('.timings.json')}")
        yield ("result", result, (
            f"librashader / {driver} / {case['system_name']} / {relative} / "
            f"{case['profile_name']}/{mode_name} {width}x{height}{stage_label} "
            f"(log: {log_path}, output: {output_path})"
        ), "\n".join(details))
        if reference_preset is not None:
            reference_output = run_dir / f"{stem}-reference.png"
            reference_log = run_dir / f"{stem}-reference.log"
            try:
                options = {"spot_check": False}
                if environment is not None:
                    options["environment"] = environment
                if "aspect_ratio" in case:
                    options["aspect_ratio"] = case["aspect_ratio"]
                    options["rotation"] = case["rotation"]
                ref_result, ref_errors = run_librashader_case(
                    executable, case["image"], driver, reference_preset, timeout,
                    reference_output, reference_log, fps, case["parameters"], **options,
                )
            except OSError as exc:
                ref_result, ref_errors = "ERROR", [str(exc)]
            yield ("result", ref_result, f"reference {reference_name} "
                   f"(log: {reference_log}, output: {reference_output})", "\n".join(ref_errors))
            if result == "PASS" and ref_result == "PASS":
                try:
                    reference_rgb, candidate_rgb, delta = compare_center_spots(reference_output, output_path, timeout)
                    comparison = {
                        "reference": reference_name, "candidate": relative,
                        "reference_rgb": reference_rgb, "candidate_rgb": candidate_rgb,
                        "delta_e_2000": delta, "threshold": 1.0,
                    }
                    comparison_path = run_dir / f"{stem}-comparison.json"
                    comparison_path.write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
                    compare_result = "PASS" if delta <= 1.0 else "FAIL"
                    yield ("result", compare_result, f"center spot CIEDE2000={delta:.6f} "
                           f"(threshold <= 1; {comparison_path})", "")
                except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    yield ("result", "ERROR", f"center spot comparison: {exc}", "")


def librashader_events(cases, stages_by_preset, run_dir, executable, timeout, timings,
                       reference_preset, reference_name, workers):
    """Stream case events with bounded workers and isolated caches when parallel."""
    if not cases:
        return
    indexed = iter(enumerate(cases, 1))

    def events_for(item, environment):
        """Create events for one selected case."""
        index, case = item
        return librashader_case_events(
            index, case, stages_by_preset.get(case["preset"]), run_dir, executable, timeout, timings,
            reference_preset, reference_name, environment,
        )

    if workers == 1:
        for item in indexed:
            yield from events_for(item, None)
        return
    with contextlib.ExitStack() as stack:
        environments = []
        for _ in range(min(workers, len(cases))):
            directory = stack.enter_context(tempfile.TemporaryDirectory(prefix=".librashader-cache-", dir=run_dir))
            environments.append(private_librashader_environment(directory))
        events = queue.Queue()
        with ThreadPoolExecutor(max_workers=len(environments)) as executor:
            pending = {}

            def execute(item, slot):
                """Forward worker events without touching the parent reporter."""
                try:
                    for event in events_for(item, environments[slot]):
                        events.put(("event", event))
                finally:
                    events.put(("done", slot))

            def submit_next(slot):
                """Keep at most one case active in each private cache lane."""
                item = next(indexed, None)
                if item is not None:
                    pending[slot] = executor.submit(execute, item, slot)

            for slot in range(len(environments)):
                submit_next(slot)
            while pending:
                kind, value = events.get()
                if kind == "event":
                    yield value
                else:
                    pending.pop(value).result()
                    submit_next(value)


PROFILED_LIBRASHADER_WORKERS = 5


def default_librashader_workers():
    """Choose the profiled worker count when cache isolation is supported."""
    if sys.platform in ("cygwin", "msys"):
        return 1
    return PROFILED_LIBRASHADER_WORKERS


def summarize_retroarch_samples(samples):
    """Report startup and compile-window estimates from passing timing sidecars."""
    startup = []
    compile_window = []
    for sample in samples:
        timing = sample["timing"]
        if sample["result"] != "PASS" or timing is None:
            continue
        startup.append(timing["elapsed_seconds"])
        markers = timing["observations"]
        start = next((item["seconds"] for item in markers if item["event"] == "shader_start"), None)
        audio = next((item["seconds"] for item in markers if item["event"] == "audio_start"), None)
        if start is not None and audio is not None and audio > start:
            compile_window.append(audio - start)

    def describe(values):
        """Return the sample count, median and observed range, if available."""
        return {
            "count": len(values),
            "median": median(values) if values else None,
            "min": min(values) if values else None,
            "max": max(values) if values else None,
        }

    return {
        "startup_seconds": describe(startup),
        "first_shader_to_audio_seconds": describe(compile_window),
    }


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
    parser.add_argument("--librashader-workers", type=int,
                        help="maximum concurrent librashader cases (default: 5 where supported)")
    parser.add_argument("--intermediates", action="store_true",
                        help="also render each preceding librashader pass for troubleshooting")
    parser.add_argument("--compare-preset",
                        help="compare one selected preset against this reference path relative to preset_dir")
    parser.add_argument("--timings", action="store_true", help="write per-case timing sidecars")
    parser.add_argument("--repeat", type=int, default=1,
                        help="repeat explicitly selected RetroArch cases serially and summarize timings")
    release_group = parser.add_mutually_exclusive_group()
    release_group.add_argument("--parallel-releases", dest="parallel_releases", action="store_true",
                               help="force stable and nightly into separate serial lanes")
    release_group.add_argument("--serial-releases", dest="parallel_releases", action="store_false",
                               help="force serial execution for all selected content")
    parser.set_defaults(parallel_releases=True)
    parser.add_argument("-v", "--verbose", action="store_true", help="show individual case details")
    parser.add_argument("--dry-run", action="store_true",
                        help="list selected cases without launching any compiler")
    args = parser.parse_args(argv)
    if args.preset:
        args.preset = [value.replace("\\", "/") for value in args.preset]
    if args.compare_preset is not None:
        args.compare_preset = args.compare_preset.replace("\\", "/")
    try:
        run_retroarch = args.backend in ("retroarch", "both")
        run_librashader = args.backend in ("librashader", "both")
        if args.repeat < 1:
            raise ValueError("--repeat must be a positive integer")
        repeated = args.repeat > 1
        if repeated and (args.backend != "retroarch" or len(args.release or ()) != 1
                         or len(args.driver or ()) != 1 or len(args.system or ()) != 1
                         or not args.preset):
            raise ValueError("--repeat requires RetroArch, one release, driver and system, and explicit presets")
        librashader_workers = args.librashader_workers
        if run_librashader and librashader_workers is None:
            librashader_workers = default_librashader_workers()
        if args.compare_preset is not None and not args.compare_preset.strip():
            raise ValueError("--compare-preset must not be empty")
        if args.librashader_cli and not run_librashader:
            raise ValueError("--librashader-cli requires --backend librashader or both")
        if args.librashader_workers is not None and args.librashader_workers < 1:
            raise ValueError("--librashader-workers must be a positive integer")
        if args.librashader_workers is not None and not run_librashader:
            raise ValueError("--librashader-workers requires --backend librashader or both")
        if args.intermediates and not run_librashader:
            raise ValueError("--intermediates requires --backend librashader or both")
        if args.compare_preset and (args.backend != "librashader" or args.intermediates
                                    or not args.preset or len(args.preset) != 1
                                    or not args.system or len(args.system) != 1):
            raise ValueError("--compare-preset requires --backend librashader, exactly one --preset "
                             "and --system, and no --intermediates")
        releases, drivers, systems, assignments, timeout = load_config(
            args.config, args.portable_config, retroarch=run_retroarch, selected_systems=args.system,
        )
        if run_retroarch:
            validate_release_isolation(releases, drivers)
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
            if librashader_workers > 1:
                validate_librashader_parallel_platform()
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
        if repeated:
            selected.sort(key=lambda assignment: args.preset.index(assignment[0]))
        reference_preset = None
        if args.compare_preset:
            references = [preset for relative, preset, _ in assignments if relative == args.compare_preset]
            if not references:
                raise ValueError(f"unknown reference preset: {args.compare_preset}")
            reference_preset = references[0]
            if reference_preset == selected[0][1]:
                raise ValueError("reference and selected presets must be different")
            if preset_timing_profile_id(reference_preset, args.system[0]) != preset_timing_profile_id(
                selected[0][1], args.system[0],
            ):
                raise ValueError("reference and selected presets must use the same timing profile")
        selected_releases = [name for name in releases if not args.release or name in args.release]
        selected_drivers = [name for name in drivers if not args.driver or name in args.driver]
        parallel_releases = args.parallel_releases and not repeated
        if repeated:
            args.timings = True
        cases = [
            (release, driver, assignment)
            for repeat in range(args.repeat)
            for release in selected_releases
            for driver in selected_drivers
            for assignment in (reversed(selected) if repeat % 2 else selected)
        ]
        librashader_cases = []
        stages_by_preset = {}
        if run_librashader:
            for driver in selected_drivers:
                for relative, preset, system_name in selected:
                    if args.intermediates and preset not in stages_by_preset:
                        stages_by_preset[preset] = preset_shader_stages(preset)
                    selected_profile_id = preset_timing_profile_id(preset, system_name)
                    profile = timing_profiles.get(selected_profile_id)
                    if profile is None and selected_profile_id != 0:
                        raise ValueError(
                            f"{preset} selects timing profile {selected_profile_id}, "
                            "which is not present in presetdata/timing-profiles.json"
                        )
                    for profile_case in (arcade_input_cases() if profile is None else profile_input_cases(
                        profile, fixture_system(selected_profile_id, system_name), librashader_image,
                    )):
                        if args.intermediates:
                            profile_case["stage_sizes"] = preset_stage_sizes(
                                preset, len(stages_by_preset[preset]), png_dimensions(profile_case["image"]),
                            )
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
                    if reference_preset is not None:
                        print(f"  reference: {args.compare_preset}")
                    if args.intermediates:
                        stages = stages_by_preset[case["preset"]]
                        sizes = [*case["stage_sizes"][:-1], LIBRASHADER_VIEWPORT]
                        print("  stages: " + ", ".join(
                            f"{index:03d}-{stages[index]} {sizes[index][0]}x{sizes[index][1]}"
                            for index in reversed(range(len(stages)))
                        ))
                print(
                    f"Dry run: {count} RetroArch cases and {len(librashader_cases)} "
                    "librashader cases; no compiler was launched."
                )
            else:
                print(f"Dry run: {count} cases; RetroArch was not launched.")
            return 0
        counts = {"PASS": 0, "XFAIL": 0, "FAIL": 0, "TIMEOUT": 0, "ERROR": 0}
        reporter = ResultReporter(args.verbose)
        log_dir = ROOT / "var" / "retroarch-test-logs"
        if run_retroarch:
            log_dir.mkdir(parents=True, exist_ok=True)
            log_dir = Path(tempfile.mkdtemp(prefix="run-", dir=log_dir))
        indexed_cases = list(enumerate(cases, 1))
        samples_by_preset = {}
        results = release_results(
            indexed_cases, releases, drivers, systems, timeout, log_dir, args.timings,
            parallel_releases, args.verbose,
        )
        for release, driver, relative, system_name, log_path, result, errors in results:
            counts[result] += 1
            details = list(errors)
            timing_path = log_path.with_suffix(".timings.json")
            has_timing = args.timings and timing_path.is_file()
            if has_timing:
                details.append(f"Timings: {timing_path}")
            if repeated:
                samples_by_preset.setdefault(relative, []).append({
                    "result": result,
                    "log": log_path.name,
                    "timing": json.loads(timing_path.read_text(encoding="utf-8")) if has_timing else None,
                })
            if result != "XFAIL" and release == "nightly" and any(
                NIGHTLY_FORMAT_ERROR.fullmatch(error) for error in errors
            ):
                details.append("XFAIL: known RetroArch two-channel format lookup (libretro/RetroArch#20365)")
            reporter.record(result, f"{release} / {driver} / {system_name} / {relative} (log: {log_path})",
                            "\n".join(details))
        if run_librashader:
            run_root = ROOT / "var" / "librashader-test-runs"
            run_root.mkdir(parents=True, exist_ok=True)
            run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=run_root))
            for event in librashader_events(
                librashader_cases, stages_by_preset, run_dir, librashader_cli, timeout, args.timings,
                reference_preset, args.compare_preset, librashader_workers,
            ):
                if event[0] == "run":
                    if args.verbose:
                        print(f"RUN: {event[1]}", flush=True)
                else:
                    _, result, message, details = event
                    counts[result] += 1
                    reporter.record(result, message, details)
        reporter.finish()
        if repeated:
            release, driver, (_, _, system_name) = cases[0]
            report_path = log_dir / "repeat-summary.json"
            report = {
                "release": release,
                "executable": str(releases[release]),
                "driver": driver,
                "driver_config": str(drivers[driver]),
                "system": system_name,
                "core": str(systems[system_name]["core"]),
                "content": str(systems[system_name]["content"]),
                "portable_config": str(args.portable_config.resolve()),
                "repeats": args.repeat,
                "presets": {
                    relative: {
                        "path": str(preset),
                        **summarize_retroarch_samples(samples_by_preset[relative]),
                        "samples": samples_by_preset[relative],
                    }
                    for relative, preset, _ in selected
                },
            }
            report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            print(f"Timing summary: {report_path}")
        print("Summary: " + ", ".join(f"{key}={value}" for key, value in counts.items()))
        if counts["ERROR"]:
            return 3
        if counts["TIMEOUT"]:
            return 2
        return 1 if counts["FAIL"] or (repeated and counts["XFAIL"]) else 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    if sys.argv[1:] == ["--_probe-librashader-cache"]:
        probe_windows_librashader_folders()
        sys.exit(0)
    if sys.argv[1:] == ["--_lock-guardian"]:
        sys.exit(run_lock_guardian())
    if sys.argv[1:] == ["--_lock-anchor"]:
        sys.exit(run_lock_anchor())
    if unittest_process_guard.GUARD_ENV in os.environ:
        unittest_process_guard.enter_guard()
        enter_lock_broker()
        sys.exit(main())
    try:
        sys.exit(supervise_retroarch(Path(__file__), sys.argv[1:]))
    except (OSError, RuntimeError) as exc:
        print(f"ERROR: RetroArch supervisor failed: {exc}", file=sys.stderr)
        sys.exit(3)
