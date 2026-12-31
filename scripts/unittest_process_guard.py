"""Own and clean up all processes launched by the unittest runner."""

import os
import signal
import subprocess
import sys
import time


GUARD_ENV = "_SCANLINE_UNITTEST_GUARD"


class WindowsJob:
    """Keep the runner and its descendants in a kill-on-close Windows job."""

    def __init__(self, name=None):
        """Create a private job or open one for termination and accounting."""
        import ctypes
        from ctypes import wintypes
        import uuid

        class BasicLimits(ctypes.Structure):
            """Match JOBOBJECT_BASIC_LIMIT_INFORMATION."""

            _fields_ = [
                ("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong),
                ("flags", wintypes.DWORD), ("minimum", ctypes.c_size_t),
                ("maximum", ctypes.c_size_t), ("active_limit", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                ("scheduling", wintypes.DWORD),
            ]

        class IoCounters(ctypes.Structure):
            """Match IO_COUNTERS."""

            _fields_ = [(name, ctypes.c_ulonglong) for name in (
                "read_ops", "write_ops", "other_ops", "read_bytes", "write_bytes", "other_bytes")]

        class ExtendedLimits(ctypes.Structure):
            """Match JOBOBJECT_EXTENDED_LIMIT_INFORMATION."""

            _fields_ = [
                ("basic", BasicLimits), ("io", IoCounters),
                ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
                ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t),
            ]

        class Accounting(ctypes.Structure):
            """Match JOBOBJECT_BASIC_ACCOUNTING_INFORMATION."""

            _fields_ = [
                ("user", ctypes.c_longlong), ("kernel", ctypes.c_longlong),
                ("period_user", ctypes.c_longlong), ("period_kernel", ctypes.c_longlong),
                ("faults", wintypes.DWORD), ("total", wintypes.DWORD),
                ("active", wintypes.DWORD), ("terminated", wintypes.DWORD),
            ]

        self.ctypes = ctypes
        self.accounting = Accounting
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        self.kernel.CreateJobObjectW.restype = wintypes.HANDLE
        self.kernel.OpenJobObjectW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
        self.kernel.OpenJobObjectW.restype = wintypes.HANDLE
        self.kernel.SetInformationJobObject.argtypes = (
            wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
        self.kernel.SetInformationJobObject.restype = wintypes.BOOL
        self.kernel.QueryInformationJobObject.argtypes = (
            wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p)
        self.kernel.QueryInformationJobObject.restype = wintypes.BOOL
        self.kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        self.kernel.TerminateJobObject.restype = wintypes.BOOL
        self.kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        self.kernel.CloseHandle.restype = wintypes.BOOL
        self.name = name or f"Local\\scanline-unittest-{uuid.uuid4().hex}"
        self.handle = (self.kernel.OpenJobObjectW(0x000C, False, self.name) if name
                       else self.kernel.CreateJobObjectW(None, self.name))
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        if name:
            return
        try:
            limits = ExtendedLimits()
            limits.basic.flags = 0x2000
            if not self.kernel.SetInformationJobObject(
                    self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            self.close()
            raise

    def terminate(self):
        """Request job termination and wait for its active-process count to drain."""
        if not self.kernel.TerminateJobObject(self.handle, 1):
            raise self.ctypes.WinError(self.ctypes.get_last_error())
        deadline = time.monotonic() + 10
        while True:
            accounting = self.accounting()
            if not self.kernel.QueryInformationJobObject(
                    self.handle, 1, self.ctypes.byref(accounting),
                    self.ctypes.sizeof(accounting), None):
                raise self.ctypes.WinError(self.ctypes.get_last_error())
            if accounting.active == 0:
                return
            if time.monotonic() >= deadline:
                raise RuntimeError("Timed out waiting for unittest processes to terminate")
            time.sleep(0.02)

    def close(self):
        """Close the job, killing any remaining owned processes."""
        if self.handle:
            if not self.kernel.CloseHandle(self.handle):
                raise self.ctypes.WinError(self.ctypes.get_last_error())
            self.handle = None


def join_windows_job(name):
    """Assign the supervisor to its parent's job before starting workers."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenJobObjectW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.OpenJobObjectW.restype = wintypes.HANDLE
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.OpenJobObjectW(1, False, name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not kernel.AssignProcessToJobObject(handle, kernel.GetCurrentProcess()):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        if not kernel.CloseHandle(handle):
            raise ctypes.WinError(ctypes.get_last_error())


def supervise(script, arguments, environment_overrides=None, wait_for_group=False, on_ready=None):
    """Run the scheduler in an owned process tree and clean it up on exit."""
    environment = os.environ.copy()
    if environment_overrides:
        environment.update(environment_overrides)
    command = [sys.executable, str(script), *arguments]
    if os.name == "nt":
        job = WindowsJob()
        try:
            if on_ready is not None:
                on_ready(job.name)
            environment[GUARD_ENV] = job.name
            process = subprocess.Popen(
                command, env=environment, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            previous = signal.signal(signal.SIGBREAK, signal.default_int_handler)
            try:
                try:
                    while True:
                        try:
                            status = process.wait(timeout=0.1)
                            break
                        except subprocess.TimeoutExpired:
                            continue
                except KeyboardInterrupt:
                    job.terminate()
                    process.wait()
                    print("\nInterrupted; owned process termination was requested.", file=sys.stderr)
                    return 130
                job.terminate()
                return status
            finally:
                signal.signal(signal.SIGBREAK, previous)
        finally:
            job.close()
    if os.name != "posix":
        raise RuntimeError(f"Unittest process cleanup is unsupported on {os.name}")
    read_fd, write_fd = os.pipe()
    try:
        environment[GUARD_ENV] = str(write_fd)
        process = subprocess.Popen(
            command, env=environment, pass_fds=(write_fd,), start_new_session=True)
    except BaseException:
        os.close(read_fd)
        os.close(write_fd)
        raise
    os.close(write_fd)
    interrupted = False
    try:
        if on_ready is not None:
            on_ready(process.pid)
        os.read(read_fd, 1)
    except KeyboardInterrupt:
        interrupted = True
    finally:
        os.close(read_fd)
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        status = process.wait()
        if wait_for_group:
            reported = False
            deadline = time.monotonic() + 5
            while True:
                try:
                    os.killpg(process.pid, 0)
                except ProcessLookupError:
                    break
                if not reported and time.monotonic() >= deadline:
                    print("Waiting for owned processes to exit before releasing ownership.", file=sys.stderr)
                    reported = True
                time.sleep(0.05)
    if interrupted:
        print("\nInterrupted; owned processes have been reaped.", file=sys.stderr)
        return 130
    return status


def enter_guard():
    """Join the parent's job or protect its POSIX liveness descriptor."""
    value = os.environ.pop(GUARD_ENV)
    if os.name == "nt":
        join_windows_job(value)
    else:
        os.set_inheritable(int(value), False)
