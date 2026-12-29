"""Tests for the stock librashader CLI timing runner."""

from argparse import Namespace
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


PROFILE = runpy.run_path(str(Path(__file__).parent / "harness/profile-librashader.py"))["profile"]


class LibrashaderProfileTests(unittest.TestCase):
    """Exercise matched run ordering and elapsed time reporting."""

    def test_profile_excludes_warmups_and_reports_measured_rounds(self):
        """Use a fake CLI result and deterministic durations."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = Namespace(cli=root / "cli.exe", candidate=root / "candidate",
                             legacy=root / "legacy", image=root / "fixture.png",
                             output=root / "run", preset=["test.slangp"], driver=["vulkan"],
                             repeat=2, fps="59.92", dry_run=False)
            args.cli.touch()
            args.image.touch()
            for package in (args.candidate, args.legacy):
                (package / "presets").mkdir(parents=True)
                (package / "presets/test.slangp").touch()
            order = []

            def render(command, **kwargs):
                """Write a placeholder output and record which package was selected."""
                order.append(Path(command[command.index("--preset") + 1]).parents[1].name)
                Path(command[command.index("--out") + 1]).touch()
                return Namespace(returncode=0)

            with redirect_stdout(io.StringIO()), \
                 patch.dict(PROFILE.__globals__, {"perf_counter": iter(
                     [0, 100, 0, 100, 0, 3, 0, 2, 0, 4, 0, 5]
                 ).__next__}), \
                 patch("subprocess.run", side_effect=render):
                PROFILE(args)
            self.assertEqual(order, ["candidate", "legacy", "legacy", "candidate", "candidate", "legacy"])
            report = json.loads((args.output / "render-summary.json").read_text(encoding="utf-8"))
            self.assertEqual(report["vulkan/test.slangp"]["legacy"], {
                "samples_seconds": [3, 5], "median_seconds": 4, "min_seconds": 3, "max_seconds": 5,
            })
