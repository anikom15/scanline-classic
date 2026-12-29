"""Shared helpers for timing texture tests."""

from pathlib import Path
import struct

from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_width_experiment as width
from harness import timing_texture
from harness import vulkan_compute


class _TimingTextureSupport:
    """Share the compiled texture fixture within a process."""

    fixture = None

    @classmethod
    def setUpClass(cls):
        """Compile real producer and texture-consuming fragment wrappers."""
        if _TimingTextureSupport.fixture is not None:
            for name, value in _TimingTextureSupport.fixture.items():
                setattr(cls, name, value)
            return
        include = [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"]
        cls.shaders = [
            vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", include),
            timing_texture.compile_producer(),
            timing_texture.compile_reader(),
        ]
        cls.candidate_reader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "timing-texture-candidate.frag",
            [vulkan_compute.ROOT / "shaders" / "include",
             vulkan_compute.ROOT / "tests" / "shadercases" / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        cls.frameh_reader = timing_texture.compile_frameh_reader()
        cls.validation_reader = vulkan_compute.compile_shader(
            Path("integration") / "timing-validation-reader.frag",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])
        raster.require_no_fp64(cls.candidate_reader)
        _TimingTextureSupport.fixture = {
            name: getattr(cls, name)
            for name in ("shaders", "candidate_reader", "frameh_reader", "validation_reader")
        }

    def render(self, mode=1, height=240, frame=0, field=0, offset=0.0,
               injected=None, header=0, index=7, candidate=False, gate=0, line=0, sample_index=0,
               candidate_consumer=False, working_rate=None, source_size=None, tail=None):
        """Return eleven output texels from the fragment reader."""
        inputs = [mode, raster.float_bits(height), frame, raster.float_bits(field), raster.float_bits(offset),
                  int(injected is not None), *(injected or (0, 0, 0)), header, raster.float_bits(index),
                  int(candidate), int(gate), line, sample_index,
                  raster.float_bits(working_rate) if working_rate is not None else 0]
        data = struct.pack("<44I", *inputs, *([0] * (44 - len(inputs))))
        words = list(struct.unpack("<44I", data))
        if tail is not None:
            if len(tail) > 2:
                raise ValueError("Synthetic raster fixture supports at most two exceptions")
            words[43] = len(tail)
            for index, pair in enumerate(tail):
                words[20 + index * 2] = pair[0]
                words[21 + index * 2] = raster.float_bits(pair[1])
            data = struct.pack("<44I", *words)
        shaders = self.shaders[:2] + [self.candidate_reader if candidate_consumer else self.shaders[2]]
        kwargs = {"source_size": source_size} if source_size is not None else {}
        if source_size is not None:
            kwargs["buffer_words"] = len(words)
        output, _ = vulkan_compute.execute_fragments(*shaders, data, **kwargs)
        values = struct.unpack("<44f", output)
        return [values[i:i + 4] for i in range(0, 44, 4)]
