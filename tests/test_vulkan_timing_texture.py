"""Real RGBA32F fragment producer/consumer timing transport tests."""

from dataclasses import replace
from fractions import Fraction
import math
import os
from pathlib import Path
import struct
import unittest

from experiments.harness import pseudo64_field_phase_experiment as phase
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_width_experiment as width
from harness import timing_texture
from harness import presentation_filter
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanTimingTextureTests(unittest.TestCase):
    """Run production send helpers and readers across real sampled images."""

    @classmethod
    def setUpClass(cls):
        """Compile real producer and texture-consuming fragment wrappers."""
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
        raster.require_no_fp64(cls.candidate_reader)

    def render(self, mode=1, height=240, frame=0, field=0, offset=0.0,
               injected=None, header=0, index=7, candidate=False, gate=0, line=0, sample_index=0,
               candidate_consumer=False, working_rate=None):
        """Return eleven output texels from the fragment reader."""
        inputs = [mode, raster.float_bits(height), frame, raster.float_bits(field), raster.float_bits(offset),
                  int(injected is not None), *(injected or (0, 0, 0)), header, raster.float_bits(index),
                  int(candidate), int(gate), line, sample_index,
                  raster.float_bits(working_rate) if working_rate is not None else 0]
        data = struct.pack("<44I", *inputs, *([0] * (44 - len(inputs))))
        shaders = self.shaders[:2] + [self.candidate_reader if candidate_consumer else self.shaders[2]]
        output, _ = vulkan_compute.execute_fragments(*shaders, data)
        values = struct.unpack("<44f", output)
        return [values[i:i + 4] for i in range(0, 44, 4)]

    def test_profile_send_matches_legacy_and_phase_reference(self):
        """Compare descriptor and signal transport with legacy and JSON phase oracle."""
        profiles, _ = phase.profile_cases()
        selected = [
            replace(next(case for case in profiles if case.label == label
                         and case.frame == frame and case.field_odd == field), height=height)
            for label, height, frame, field in (
                ("sfc/ntsc/progressive", 240, 1, 0),
                ("sfc/pal/interlaced", 480, 2, 1),
                ("psx/ntsc/progressive", 240, 3, 0),
            )
        ]
        results, _ = phase.compare([replace(case, phase_zero=0.1) for case in selected], generated_profiles=True)
        for case, reference in zip(selected, results):
            with self.subTest(case=case.label):
                texels = self.render(case.mode, case.height, case.frame, case.field_odd, offset=0.1)
                self.assertEqual(texels[10], (1.0, 0.0, 0.0, 1.0))
                expected_phase = raster.float_from_bits(reference["expected"])
                error = abs(texels[7][0] - expected_phase) % 1.0
                self.assertLessEqual(min(error, 1.0 - error) * 360.0, 1.0)
                expected_width = width.oracle(width.Case(case.mode, raster.float_bits(32), 0, False, 0))
                expected_output = width.oracle(width.Case(case.mode, raster.float_bits(16), 0, False, 0))
                self.assertEqual(texels[8][0], raster.float_from_bits(raster.float_bits(expected_width)))
                self.assertEqual(texels[8][1], raster.float_from_bits(raster.float_bits(expected_output)))
                clock, nominal_bits = width.profiles()[case.mode]
                nominal = raster.float_from_bits(nominal_bits)
                expected_rate = raster.float_from_bits(raster.float_bits(
                    texels[8][1] * float(clock) / nominal))
                self.assertEqual(texels[8][2], expected_rate)
                self.assertEqual(texels[8][3], texels[8][0])
                candidate = self.render(case.mode, case.height, case.frame, case.field_odd,
                                        offset=0.1, candidate=True)
                self.assertEqual(candidate[10], texels[10])
                self.assertEqual(candidate[8], texels[8])
                delta = abs(candidate[7][0] - texels[7][0]) % 1.0
                self.assertLessEqual(min(delta, 1.0 - delta) * 360.0, 1.0)
                for actual, expected in zip(candidate[9][:2], texels[9][:2]):
                    self.assertAlmostEqual(actual, expected, places=5)

    def test_header_and_size_validation(self):
        """Reject an invalid version and invalid supplied texture dimensions."""
        for version in (1013.0, 1014.0, 1017.0):
            with self.subTest(version=version):
                texels = self.render(header=raster.float_bits(version))
                self.assertEqual(texels[10], (0.0, 0.0, 0.0, 1.0))
                self.assertEqual(texels[0][3], 0.0)
                rejected = self.render(header=raster.float_bits(version), candidate_consumer=True)
                self.assertTrue(all(math.isnan(value) for value in rejected[0]))
        canonical = self.render(header=raster.float_bits(1016.0))
        self.assertEqual(canonical[10], (1.0, 0.0, 0.0, 1.0))
        self.assertEqual(canonical[0][3], 1.0)

    def test_invalid_profile_invalidates_scalar_send(self):
        """An invalid profile must not produce an accepted timing texture."""
        texels = self.render(mode=0xffffffff)
        self.assertEqual(texels[10][0], 0.0)
        self.assertEqual(texels[0][3], 0.0)
        self.assertTrue(math.isnan(texels[8][0]))

    def test_cfetch_raster_exception_tail(self):
        """Expose only catalog-backed exception tails through the public fetch API."""
        cases = (
            (1, 240, 1, 0, 259, -4),
            (2, 480, 3, 1, 18, 4),
            (23, 242, 0, 0, 0, 0),
        )
        for mode, height, frame, field, line, delta in cases:
            with self.subTest(mode=mode, height=height):
                texels = self.render(mode=mode, height=height, frame=frame,
                                     field=field, gate=6)
                count = 1 if line else 0
                self.assertEqual(texels[5][:2], (float(count), 11.0))
                self.assertEqual(texels[6][:2], (float(line), float(delta)))

    def test_system_setup_validates_timing_and_transport(self):
        """Exercise the real system setup producer with valid and invalid Timing."""
        setup = presentation_filter.compile_system_setup()
        words = [23, raster.float_bits(242.0), 0, raster.float_bits(0.0)]
        words.extend([0] * (44 - len(words)))
        output, _ = vulkan_compute.execute_fragments(
            self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words))
        texels = [values for values in struct.iter_unpack("<4f", output)]
        self.assertEqual(texels[0], (2.0, 0.0, 0.0, 0.0))
        words[9] = raster.float_bits(1014.0)
        output, _ = vulkan_compute.execute_fragments(
            self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words))
        texels = [values for values in struct.iter_unpack("<4f", output)]
        self.assertEqual(texels[0], (0.0, 0.0, 0.0, 0.0))

    def test_display_setup_uses_transported_working_rate(self):
        """Design both YBR filters from the sampled rate and reject old timing."""
        setup = presentation_filter.compile_display_setup()
        outputs = []
        for rate in (29.0e6, 32.0e6):
            words = [1, raster.float_bits(240.0), 0, raster.float_bits(0.0)]
            words.extend([0] * (44 - len(words)))
            words[18] = raster.float_bits(rate)
            for index, value in enumerate((5.4, 2.4, 6.4, 4.0), 19):
                words[index] = raster.float_bits(value)
            output, _ = vulkan_compute.execute_fragments(
                self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words))
            texels = [values for values in struct.iter_unpack("<4f", output)]
            self.assertEqual(texels[0], (4.0, 0.0, 0.0, 0.0))
            for texel, cutoff in zip(texels[6:8], (5.4, 2.4)):
                self.assertAlmostEqual(texel[0], cutoff * 1.0e6 / rate, delta=1.0e-7)
                self.assertGreaterEqual(texel[1], 1.0)
                self.assertEqual(texel[1] % 2, 1)
                self.assertGreater(texel[3], 0.0)
            outputs.append(texels[6][0])
        self.assertNotEqual(*outputs)
        words[9] = raster.float_bits(1014.0)
        output, _ = vulkan_compute.execute_fragments(
            self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words))
        self.assertEqual(output[:16], bytes(16))

    def test_phase_endpoints_and_subnormals(self):
        """Compare texture-backed modulation and trace at wrap and underflow edges."""
        fs, fsc = raster.float_bits(4000.0), raster.float_bits(1000.0)
        phases = (0, 0x80000000, 0x3f800000, 1, 0x007fffff, 0x00800000)
        result = {bits: self.render(injected=(bits, fs, fsc), index=0) for bits in phases}
        baseline = result[0][9]
        for bits in phases:
            with self.subTest(bits=hex(bits)):
                for actual, expected in zip(result[bits][9][:3], baseline[:3]):
                    self.assertAlmostEqual(actual, expected, places=6)
                actual_phase = result[bits][7][0]
                self.assertLessEqual(min(abs(actual_phase), abs(1.0 - actual_phase)) * 360, 1.0)

    def test_phase_near_wrap(self):
        """Compare sampled consumers just below, at and above phase cancellation."""
        fs, fsc = raster.float_bits(4000.0), raster.float_bits(1000.0)
        results = [self.render(injected=(bits, fs, fsc), index=3)
                   for bits in (0x3e7fffff, 0x3e800000, 0x3e800001)]
        for texels in results:
            phase_value = texels[9][2]
            self.assertLessEqual(min(abs(phase_value), abs(1.0 - phase_value)) * 360.0, 1.0)
            self.assertAlmostEqual(texels[9][0], results[1][9][0], places=6)
            self.assertAlmostEqual(texels[9][1], results[1][9][1], places=6)

    def test_texture_demodulation_phase(self):
        """Check production simple demodulation with texture-backed phase endpoints."""
        fs, fsc = raster.float_bits(4000.0), raster.float_bits(1000.0)
        zero = self.render(injected=(0, fs, fsc), index=7, gate=2)[2]
        for bits in (0x80000000, 0x3f800000, 1, 0x007fffff, 0x00800000):
            with self.subTest(bits=hex(bits)):
                demodulated = self.render(injected=(bits, fs, fsc), index=7, gate=2)[2]
                for actual, expected in zip(demodulated[:2], zero[:2]):
                    self.assertAlmostEqual(actual, expected, places=6)

    def test_texture_demodulation_pal_line_parity(self):
        """Check PAL alternation using the transported PC Engine raster width."""
        cases, _ = geometry.cases()
        case = next(case for case in cases if case.mode == 23
                    and case.rate == raster.float_bits(32) and case.line == 1
                    and case.frame == 0 and case.field_odd == 0
                    and case.position[1] == 1)
        signal = (0, raster.float_bits(4000.0), raster.float_bits(789.0))
        normal = self.render(mode=case.mode, index=case.sample, injected=signal, gate=2)[2]
        pal = self.render(mode=case.mode, index=case.sample, injected=signal, gate=5)[2]
        self.assertNotEqual(normal[1], 0.0)
        self.assertEqual(pal[0], normal[0])
        self.assertEqual(pal[1], -normal[1])

    def test_texture_phase_discrete_gate(self):
        """Check production Famicom gate decisions around six phase boundaries."""
        f32 = lambda value: raster.float_from_bits(raster.float_bits(value))
        offset = f32(-60.0 / 360.0)
        fs, fsc = raster.float_bits(4000.0), raster.float_bits(1000.0)
        endpoints = [self.render(injected=(bits, fs, fsc), index=0, gate=True)[6][:3]
                     for bits in (0, 0x80000000, 0x3f800000)]
        self.assertEqual(endpoints[0], endpoints[1])
        self.assertEqual(endpoints[0], endpoints[2])
        for degrees in range(0, 360, 30):
            texels = self.render(
                injected=(raster.float_bits(float(degrees)), fs, fsc),
                index=0,
                gate=True,
            )[6]
            gate_index = int(texels[1])
            self.assertGreaterEqual(gate_index, 0)
            self.assertLess(gate_index, 12)
            self.assertEqual(texels[2], float((5 + gate_index) % 12 < 6))

    def test_texture_width_and_descriptor_feed_raster(self):
        """Feed transported width and descriptor directly into candidate raster geometry."""
        cases, _ = geometry.cases()
        selected = [
            next(case for case in cases if case.label == label and case.rate == raster.float_bits(32)
                 and case.line == line and case.frame == frame and case.field_odd == field)
            for label, line, frame, field in (
                ("sfc/ntsc/progressive/odd", 258, 0, 1),
                ("sfc/pal/interlaced/odd", 17, 0, 0), ("psx/ntsc/progressive/even", 2, 0, 0),
                ("pcengine/line263/progressive/even", 1, 0, 0),
            )
        ]
        for case in selected:
            with self.subTest(case=case.label, line=case.line):
                texels = self.render(case.mode, case.height, case.frame, case.field_odd, candidate=True,
                                     gate=3, line=case.line, sample_index=case.sample)
                expected = (*case.bounds, *case.position)
                self.assertEqual(texels[0], expected)
                self.assertEqual(texels[1], expected)
                self.assertEqual(texels[2][0], 1.0)
                consumer = self.render(case.mode, case.height, case.frame, case.field_odd, candidate=True,
                                       line=case.line, sample_index=case.sample, candidate_consumer=True)
                self.assertEqual(consumer[0], expected)
        invalid = self.render(mode=1, candidate_consumer=True, line=999)
        self.assertTrue(all(math.isnan(value) for value in invalid[0]))

    def test_texture_width_and_descriptor_feed_deskew(self):
        """Compare physical deskew using transported production and candidate widths."""
        cases, _ = geometry.cases()
        selected = [
            next(case for case in cases if case.label == label and case.rate == raster.float_bits(32)
                 and case.line == line and case.frame == frame and case.field_odd == field)
            for label, line, frame, field in (
                ("sfc/ntsc/progressive/even", 0, 0, 0),
                ("sfc/ntsc/progressive/odd", 258, 0, 1),
                ("sfc/pal/interlaced/odd", 17, 0, 0), ("psx/ntsc/progressive/even", 2, 0, 0),
            )
        ]
        for case in selected:
            with self.subTest(case=case.label, line=case.line):
                nominal = int(raster.float_from_bits(width.profiles()[case.mode][1]))
                clocks = case.clocks[0]
                adjusted_width = raster.float_from_bits(raster.float_bits(case.width))
                output_width = max(1.0, adjusted_width * 0.5)
                product = float(Fraction.from_float(output_width) * clocks)
                physical = float(Fraction.from_float(product) / nominal)
                stored = math.ceil(physical)
                offset = raster.float_from_bits(raster.float_bits(float(Fraction.from_float(physical) - stored)))
                expected = (offset, float(clocks), float(stored), 1.0)
                reference = self.render(case.mode, case.height, case.frame, case.field_odd,
                                        gate=4, line=case.line)
                self.assertEqual(reference[0], expected)
                for candidate_width in (False, True):
                    actual = self.render(case.mode, case.height, case.frame, case.field_odd,
                                         gate=4, line=case.line, candidate=candidate_width,
                                         candidate_consumer=True)
                    self.assertEqual(actual[0], expected)
        invalid = self.render(mode=1, gate=4, line=999, candidate_consumer=True)
        self.assertTrue(all(math.isnan(value) for value in invalid[0]))

    def test_texture_deskew_subunit_profile_start(self):
        """Transport a 1 kHz profile width yielding a physical start below one."""
        mode, line, clocks, nominal = 5, 1, 3412, 3413
        physical = float(Fraction(clocks, nominal))
        offset = raster.float_from_bits(raster.float_bits(float(Fraction.from_float(physical) - 1)))
        expected = (offset, float(clocks), 1.0, 1.0)
        reference = self.render(mode=mode, gate=4, line=line, working_rate=0.001)
        self.assertEqual(reference[0], expected)
        for candidate_width in (False, True):
            actual = self.render(mode=mode, gate=4, line=line, working_rate=0.001,
                                 candidate=candidate_width, candidate_consumer=True)
            self.assertEqual(actual[0], expected)


if __name__ == "__main__":
    unittest.main()
