"""Tests for the optional pre-commit lint hook."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
GIT = shutil.which("git")
BASH = shutil.which("bash")
if not BASH and os.name == "nt" and GIT:
    candidate = Path(GIT).resolve().parent.parent / "bin" / "bash.exe"
    if candidate.is_file():
        BASH = str(candidate)


@unittest.skipUnless(GIT and BASH, "Git and Bash are required to test the optional pre-commit hook")
class PreCommitHookTests(unittest.TestCase):
    """Run the hook in a temporary Git repository with a fake linter."""

    def setUp(self):
        """Create an isolated repository and executable linter stand-in."""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        subprocess.run([GIT, "init", "-q", str(self.root)], check=True, capture_output=True)
        fake_python = self.root / ".venv" / "bin" / "python"
        fake_python.parent.mkdir(parents=True)
        fake_python.write_text(
            '#!/usr/bin/env bash\n'
            'printf "lint:%s\\n" "$1"\n'
            'if [ "${FAIL_SHADER:-0}" = "1" ] && [ "$1" = "scripts/lint_shaders.py" ]; then exit 17; fi\n',
            encoding="utf-8",
        )
        fake_python.chmod(0o755)

    def run_hook(self, fail_shader=False):
        """Run the hook without invoking repository linters or modifying the real repo."""
        return subprocess.run(
            [BASH, str(ROOT / ".githooks" / "pre-commit")], cwd=self.root,
            env={**os.environ, "FAIL_SHADER": "1" if fail_shader else "0"},
            capture_output=True, text=True,
        )

    def test_runs_both_linters_in_order(self):
        """Successful shader lint is followed by Python lint."""
        result = self.run_hook()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(result.stdout.index("lint:scripts/lint_shaders.py"),
                        result.stdout.index("lint:scripts/lint_py.py"))

    def test_stops_when_shader_linter_fails(self):
        """A shader failure stops the hook before Python lint."""
        result = self.run_hook(fail_shader=True)
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertIn("lint:scripts/lint_shaders.py", result.stdout)
        self.assertNotIn("lint:scripts/lint_py.py", result.stdout)


if __name__ == "__main__":
    unittest.main()
