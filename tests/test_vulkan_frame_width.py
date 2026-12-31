"""GPU test harness regression tests."""

import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from harness import timing_texture, vulkan_compute


class VulkanCachePermissionTests(unittest.TestCase):
    """Published cache entries must stay usable by other accounts."""

    @unittest.skipUnless(sys.platform == "win32", "Windows ACL inheritance")
    def test_published_entry_inherits_cache_permissions(self):
        """A staged and hard-linked entry keeps the cache directory's grants."""
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "cache"
            cache.mkdir()
            subprocess.run(["icacls", str(cache), "/grant", "*S-1-1-0:(OI)(CI)R"],
                           check=True, capture_output=True)
            entry = cache / "entry" / "shared.inc"
            with patch.object(vulkan_compute, "CACHE", cache):
                timing_texture.cache_text(entry, "shared\n")
            saved = Path(directory) / "acl.txt"
            subprocess.run(["icacls", str(entry), "/save", str(saved)], check=True, capture_output=True)
            self.assertIn(";;;WD)", saved.read_text(encoding="utf-16-le"))


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanHarnessTests(unittest.TestCase):
    """Verify shader caching and GPU selection."""

    def test_shader_cache_tracks_includes(self):
        """A changed transitive include must produce and execute new SPIR-V."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "cache.comp"
            outer = root / "outer.inc"
            include = root / "value.inc"
            source.write_text(
                '#version 450\n'
                '#extension GL_GOOGLE_include_directive : require\n'
                '#include "outer.inc"\n'
                'layout(local_size_x = 1) in;\n'
                'layout(set = 0, binding = 0, std430) buffer Result { uint value; } result;\n'
                'void main() { result.value = VALUE; }\n',
                encoding="utf-8",
            )
            outer.write_text('#include "value.inc"\n', encoding="utf-8")
            previous = None
            for value in (1, 2):
                include.write_text(f"const uint VALUE = {value}u;\n", encoding="utf-8")
                spirv = vulkan_compute.compile_shader(source, [root])
                if previous is not None:
                    self.assertNotEqual(spirv, previous)
                output, _ = vulkan_compute.execute(spirv, b"\0" * 4, 1)
                self.assertEqual(struct.unpack("<I", output)[0], value)
                previous = spirv

    def test_invalid_gpu_selection_fails(self):
        """An invalid device index cannot silently fall back to another GPU."""
        include = vulkan_compute.ROOT / "shaders" / "include"
        spirv = vulkan_compute.compile_shader(Path("unit") / "pseudo64-real-round.comp", [include])
        with patch.dict(os.environ, {"SCANLINE_VULKAN_DEVICE": "4294967294"}):
            with self.assertRaisesRegex(RuntimeError, "Select a physical GPU"):
                vulkan_compute.execute(spirv, b"\0" * 40, 1)


if __name__ == "__main__":
    unittest.main()
