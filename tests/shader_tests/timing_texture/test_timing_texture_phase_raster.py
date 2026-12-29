"""Check phase and raster consumers of the timing texture."""

from fractions import Fraction
import math
import os
import unittest

from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_width_experiment as width

from shader_tests.timing_texture.support import _TimingTextureSupport


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanTimingPhaseRasterTests(_TimingTextureSupport, unittest.TestCase):
    """Check phase and raster consumers of the timing texture."""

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
