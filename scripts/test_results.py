"""Compact progress and diagnostic reporting for local test harnesses."""


class ResultReporter:
    """Display one indicator per result and retain failure diagnostics."""

    def __init__(self, verbose=False):
        """Select detailed or compact progress output."""
        self.verbose = verbose
        self.failures = []
        self.count = 0

    def record(self, status, message, details=""):
        """Report a verdict, keeping error details visible in either mode."""
        self.count += 1
        if self.verbose:
            print(f"{status}: {message}", flush=True)
            if details:
                print(details, end="" if details.endswith("\n") else "\n", flush=True)
        else:
            marker = {"PASS": ".", "XFAIL": "x", "SKIP": "s",
                      "FAIL": "F", "TIMEOUT": "T", "ERROR": "E"}[status]
            print(marker, end="", flush=True)
            if status in ("FAIL", "TIMEOUT", "ERROR"):
                self.failures.append(f"{status}: {message}\n{details}".rstrip())

    def finish(self):
        """Finish compact progress and display retained failure diagnostics."""
        if not self.verbose and self.count:
            print()
        for failure in self.failures:
            print(failure)
