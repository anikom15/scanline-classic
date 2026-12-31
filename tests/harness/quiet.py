"""Keep output from code under test out of the unittest report."""

import contextlib
import io
import subprocess
import sys
from unittest import mock


def report(message):
    """Print a diagnostic summary only when the run requested verbose output."""
    if {"-v", "--verbose"}.intersection(sys.argv):
        print(message)


@contextlib.contextmanager
def quiet_build():
    """Redirect stdout, including that of child processes the build inherits."""
    run = subprocess.run

    def captured(*args, **kwargs):
        """Pipe child stdout unless the caller already routes it."""
        if not kwargs.get("capture_output"):
            kwargs.setdefault("stdout", subprocess.PIPE)
        return run(*args, **kwargs)

    with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(subprocess, "run", captured):
        yield
