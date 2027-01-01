"""Check the pure beam functions on the GPU against independent Python oracles.

Each oracle is written from the documented formula, not copied from the shader. Inputs run
through tests/shadercases/unit/beam-pure.comp, which packs one 24-word record per call: word 0
is a selector and words 1..23 are float arguments. Results come back in the first four words.
"""

import math
import os
import struct
import unittest

from harness import vulkan_compute

RECORD_WORDS = 24
TARGET_NITS = 100.0
REFERENCE_ASPECT = 4.0 / 3.0

# Geometry controls for a neutral beam: no deflection or corrections, full size, centred.
NEUTRAL = (0.0, 0.0, 50.0, 50.0, 50.0, 50.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

# Selector numbers, matching the dispatch in beam-pure.comp.
ACTIVE_CENTER = 1
PINCUSHION = 2
PINCUSHION_NL = 3
MAGNETIC = 4
TRAPEZOID = 5
CORNER = 6
S_CORRECTION = 7
GEOMETRIC = 8
GEOMETRY_SIZE = 9
GEOMETRY_ANGLES = 10
GEOMETRY_S = 11
POSITION = 12
SCREEN_TO_FRAME = 13
SCREEN_TO_FRAME_FLAT = 14
FRAME_TO_SOURCE = 15
KERNEL = 16
BLOOM_TERM = 17
BLOOM_UV = 18
ROW_FOOTPRINT = 19
TAP_OFFSET = 20
VERTICAL_TAPS = 21
FITTED_HEIGHT = 22
BICUBIC = 23
SETUP_RECORD = 24


def smoothstep(edge0, edge1, x):
    """Return the Hermite step between two edges."""
    t = min(max((x - edge0) / (edge1 - edge0), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def geometry_oracle(deflection, magnetic, h_size, v_size, h_pos, v_pos,
                    underscan_toggle, underscan, trapezoid, corner, s_h, s_v):
    """Return the geometry fields from the documented control scaling."""
    scale = 1.0 - underscan * 0.01 if underscan_toggle > 0.5 else 1.0
    return {
        "size": (h_size / 50.0 * scale, v_size / 50.0 * scale),
        "offset": ((h_pos - 50.0) / 50.0, (v_pos - 50.0) / 50.0),
        "theta": math.radians(deflection / 4.0),
        "magnetic": magnetic * 0.01,
        "trapezoid": trapezoid * 0.01,
        "corner": corner * 0.01,
        "s": (s_h * 0.01, s_v * 0.01),
    }


def pincushion_oracle(x, y, theta):
    """Return the electrostatic pincushion of a square-space point."""
    theta = max(theta, 0.001)
    tx, ty = x * theta, y * theta
    return (math.atan(tx * math.cos(ty)) / theta, math.atan(ty * math.cos(tx)) / theta)


def pincushion_nl_oracle(x, y, theta):
    """Return the blended pincushion: the safe branch near the origin, arcsine far out."""
    theta = max(theta, 0.001)
    tx, ty = x * theta, y * theta
    safe_x, safe_y = pincushion_oracle(x, y, theta)
    cx, cy = min(max(tx, -1.0), 1.0), min(max(ty, -1.0), 1.0)
    nl_x = math.atan(math.asin(cx) * math.cos(math.asin(cy))) / theta
    nl_y = math.atan(math.asin(cy) * math.cos(math.asin(cx))) / theta
    blend_x = smoothstep(0.05, 0.3, abs(tx))
    blend_y = smoothstep(0.05, 0.3, abs(ty))
    return (safe_x + (nl_x - safe_x) * blend_x, safe_y + (nl_y - safe_y) * blend_y)


def magnetic_oracle(x, y, strength, theta):
    """Return the magnetic correction; x is updated before y uses it."""
    effective = theta * strength
    if effective < 0.001:
        return (x, y)
    px, py = x * effective, y * effective
    new_x = math.tan(px) / math.cos(py)
    new_y = math.tan(py) / math.cos(new_x)
    return (new_x / effective, new_y / effective)


def s_oracle(x, y, h, v):
    """Return the S correction; y uses the corrected x."""
    new_x = x * (1.0 + h * y * y)
    new_y = y * (1.0 + v * new_x * new_x)
    return (new_x, new_y)


def corner_oracle(x, y, strength):
    """Return the corner correction, scaled by the shared x squared times y squared term."""
    factor = 1.0 + strength * x * x * y * y
    return (x * factor, y * factor)


def mitchell_kernel(x, b, c):
    """Return the Mitchell-Netravali kernel value at distance x."""
    x = abs(x)
    if x < 1.0:
        return ((12.0 - 9.0 * b - 6.0 * c) * x ** 3 + (-18.0 + 12.0 * b + 6.0 * c) * x * x
                + (6.0 - 2.0 * b)) / 6.0
    if x < 2.0:
        return ((-b - 6.0 * c) * x ** 3 + (6.0 * b + 30.0 * c) * x * x
                + (-12.0 * b - 48.0 * c) * x + (8.0 * b + 24.0 * c)) / 6.0
    return 0.0


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanBeamPureTests(unittest.TestCase):
    """Check each pure beam function against its oracle."""

    @classmethod
    def setUpClass(cls):
        """Compile the beam pure-function compute wrapper once."""
        cls.shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "beam-pure.comp",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])

    def run_cases(self, cases):
        """Dispatch (selector, args...) records and return the first four results of each."""
        words = []
        for case in cases:
            record = [float(value) for value in case]
            if len(record) > RECORD_WORDS:
                raise ValueError("record has too many arguments")
            record += [0.0] * (RECORD_WORDS - len(record))
            words.extend(record)
        output, _ = vulkan_compute.execute(
            self.shader, struct.pack(f"<{len(words)}f", *words), len(cases))
        rows = list(struct.iter_unpack(f"<{RECORD_WORDS}f", output))
        return [row[:4] for row in rows]

    def run_one(self, case):
        """Run a single record and return its first four results."""
        return self.run_cases([case])[0]

    def assertVec(self, observed, expected, places=5):
        """Check each component of a result against its expected value."""
        for value, reference in zip(observed, expected):
            self.assertAlmostEqual(value, reference, places=places)

    # Active image centre.

    def test_active_center_offset(self):
        """The active centre is the source centre placed in the frame, with interlace doubling."""
        # Progressive, source equal to the frame: the centre is the frame centre.
        got = self.run_one((ACTIVE_CENTER, 640, 480, 640, 480, 1.0, 0, 0, 0))
        self.assertVec(got[:2], (0.0, 0.0))
        # Interlaced: the frame height doubles and top is doubled too.
        width, height, sw, sh, clock, top, left = 720.0, 240.0, 640.0, 240.0, 1.0, 3.0, 20.0
        got = self.run_one((ACTIVE_CENTER, width, height, sw, sh, clock, top, left, 1))
        full = height * 2.0
        expected = ((left + sw * clock * 0.5) / width - 0.5,
                    (top * 2.0 + sh * 0.5) / full - 0.5)
        self.assertVec(got[:2], expected)

    # Pincushion.

    def test_pincushion_origin_and_axes(self):
        """The origin is fixed, and an axis stays on the axis with the atan law."""
        theta = math.radians(15.0)
        for point in ((0.0, 0.0), (0.4, 0.0), (0.0, -0.6)):
            with self.subTest(point=point):
                got = self.run_one((PINCUSHION, point[0], point[1], theta))
                self.assertVec(got[:2], pincushion_oracle(point[0], point[1], theta))

    def test_pincushion_corner(self):
        """A corner uses both axes, so the y term depends on the corrected x."""
        theta = math.radians(20.0)
        got = self.run_one((PINCUSHION, 0.7, 0.9, theta))
        self.assertVec(got[:2], pincushion_oracle(0.7, 0.9, theta))

    def test_pincushion_nl_blend(self):
        """The non-linear form matches the safe branch near zero and the arcsine branch far out."""
        theta = math.radians(60.0)
        for point in ((0.01, 0.01), (0.5, 0.6), (0.9, 0.2)):
            with self.subTest(point=point):
                got = self.run_one((PINCUSHION_NL, point[0], point[1], theta))
                self.assertVec(got[:2], pincushion_nl_oracle(point[0], point[1], theta))
        near = self.run_one((PINCUSHION_NL, 0.01, 0.01, theta))
        self.assertVec(near[:2], pincushion_oracle(0.01, 0.01, theta), places=6)

    # Magnetic, trapezoid, corner, S and combined corrections.

    def test_magnetic_identity_and_threshold(self):
        """Zero strength and an effective angle under the threshold return the input."""
        self.assertVec(self.run_one((MAGNETIC, 0.3, -0.2, 0.0, 0.5))[:2], (0.3, -0.2))
        self.assertVec(self.run_one((MAGNETIC, 0.3, -0.2, 0.002, 0.2))[:2], (0.3, -0.2))

    def test_magnetic_order(self):
        """x is updated before y uses it, which a swapped order would miss."""
        got = self.run_one((MAGNETIC, 0.4, 0.3, 1.0, 0.5))
        self.assertVec(got[:2], magnetic_oracle(0.4, 0.3, 1.0, 0.5))
        swapped_y = math.tan(0.3 * 0.5) / math.cos(0.4 * 0.5)
        self.assertGreater(abs(got[1] - swapped_y / 0.5), 1e-4)

    def test_trapezoid_both_signs(self):
        """Trapezoid scales x by 1 + s*y^2; both signs move the top and bottom oppositely."""
        for strength in (0.2, -0.2):
            with self.subTest(strength=strength):
                got = self.run_one((TRAPEZOID, 0.5, 0.8, strength))
                self.assertVec(got[:2], (0.5 * (1.0 + strength * 0.64), 0.8))
        self.assertVec(self.run_one((TRAPEZOID, 0.5, 0.8, 0.0))[:2], (0.5, 0.8))

    def test_corner_both_signs(self):
        """Corner correction scales both axes by 1 + s*x^2*y^2, and zero is identity."""
        for strength in (0.3, -0.3):
            with self.subTest(strength=strength):
                got = self.run_one((CORNER, 0.6, 0.7, strength))
                self.assertVec(got[:2], corner_oracle(0.6, 0.7, strength))
        self.assertVec(self.run_one((CORNER, 0.6, 0.7, 0.0))[:2], (0.6, 0.7))

    def test_s_correction_order(self):
        """S correction updates x first, so y uses the corrected x."""
        got = self.run_one((S_CORRECTION, 0.5, 0.6, 0.4, 0.3))
        self.assertVec(got[:2], s_oracle(0.5, 0.6, 0.4, 0.3))
        unordered_y = 0.6 * (1.0 + 0.3 * 0.25)
        self.assertGreater(abs(got[1] - unordered_y), 1e-4)

    def test_geometric_order_and_thresholds(self):
        """Trapezoid, then S, then corner; each stage is skipped below 0.001."""
        point = (0.45, 0.55)
        got = self.run_one((GEOMETRIC, point[0], point[1], 0.2, 0.1, 0.3, -0.2))
        x, y = trapezoid_then(point, 0.2)
        x, y = s_oracle(x, y, 0.3, -0.2)
        x, y = corner_oracle(x, y, 0.1)
        self.assertVec(got[:2], (x, y))
        self.assertVec(self.run_one((GEOMETRIC, 0.3, 0.4, 0.0, 0.0, 0.0, 0.0))[:2], (0.3, 0.4))
        # Only trapezoid strength above the threshold applies.
        tiny = self.run_one((GEOMETRIC, 0.3, 0.4, 0.0005, 0.0, 0.0, 0.0))
        self.assertVec(tiny[:2], (0.3, 0.4))

    # Geometry state and positioning.

    def test_geometry_neutral_and_underscan(self):
        """Neutral controls give unit size and zero offset; underscan shrinks the size."""
        neutral = self.run_one((GEOMETRY_SIZE, 0, 0, 50, 50, 50, 50, 0, 0, 0, 0, 0, 0, 0))
        self.assertVec(neutral[:4], (1.0, 1.0, 0.0, 0.0))
        for toggle, underscan in ((1, 10.0), (0, 10.0)):
            with self.subTest(toggle=toggle):
                oracle = geometry_oracle(0, 0, 40, 45, 60, 40, toggle, underscan, 0, 0, 0, 0)
                got = self.run_one((GEOMETRY_SIZE, 0, 0, 40, 45, 60, 40, toggle, underscan,
                                    0, 0, 0, 0, 0))
                self.assertVec(got[:2], oracle["size"])
                self.assertVec(got[2:4], oracle["offset"])

    def test_geometry_angles_and_corrections(self):
        """Deflection, magnetic and the correction strengths are scaled into state."""
        args = (60.0, 30.0, 50, 50, 50, 50, 0, 0, 20.0, -10.0, 5.0, -5.0)
        oracle = geometry_oracle(*args)
        got = self.run_one((GEOMETRY_ANGLES,) + args + (0.0,))
        self.assertVec(got, (oracle["theta"], oracle["magnetic"], oracle["trapezoid"],
                             oracle["corner"]))
        got_s = self.run_one((GEOMETRY_S,) + args + (0.0,))
        self.assertVec(got_s[:2], oracle["s"])
        self.assertEqual(got_s[2], 0.0)
        bypassed = self.run_one((GEOMETRY_S,) + args + (1.0,))
        self.assertEqual(bypassed[2], 1.0)

    def test_position_offset_and_size(self):
        """Position subtracts the offset scaled by mask aspect, then divides by size."""
        sq = (0.5, 0.25)
        mask = 1.5
        # h=40 -> size 0.8; hpos=60 -> offset.x 0.2; v=50, vpos=50 neutral.
        got = self.run_one((POSITION, sq[0], sq[1], mask, 0, 0, 40, 50, 60, 50, 0, 0, 0, 0, 0, 0))
        self.assertVec(got[:2], ((0.5 - 0.2 * 1.5) / 0.8, 0.25 / 1.0))

    # Screen to frame.

    def test_screen_to_frame_identity(self):
        """With a 4:3 reference, neutral controls map the screen onto the frame unchanged."""
        for uv in ((0.25, 0.75), (0.5, 0.5), (0.9, 0.1)):
            with self.subTest(uv=uv):
                got = self.run_one((SCREEN_TO_FRAME, uv[0], uv[1], 1.0, 1.0, 4.0 / 3.0, 0.0)
                                   + NEUTRAL)
                self.assertVec(got[:2], uv)

    def test_screen_to_frame_widescreen_fill(self):
        """A 16:9 reference fills the x axis, so x is magnified about the frame centre."""
        uv = (0.25, 0.6)
        ref = (2.0, 1.0)
        got = self.run_one((SCREEN_TO_FRAME, uv[0], uv[1], ref[0], ref[1], 4.0 / 3.0, 0.0)
                           + NEUTRAL)
        fill_x = 0.5 * (((2.0 * uv[0] - 1.0) / ref[0]) + 1.0)
        self.assertVec(got[:2], (fill_x, uv[1]))

    def test_screen_to_frame_bypass(self):
        """With geometry bypass set, only the fill applies; deflection is ignored."""
        uv = (0.25, 0.6)
        got = self.run_one((SCREEN_TO_FRAME, uv[0], uv[1], 1.0, 1.0, 4.0 / 3.0, 1.0,
                            60.0, 30.0, 50.0, 50.0, 50.0, 50.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        self.assertVec(got[:2], uv)

    def test_screen_to_frame_center_offset(self):
        """A horizontal position offset moves the centre of the image in frame coordinates."""
        # hpos 60 gives offset.x 0.2; the offset is subtracted in square space, then mapped.
        got = self.run_one((SCREEN_TO_FRAME, 0.5, 0.5, 1.0, 1.0, 1.0, 0.0,
                            0.0, 0.0, 50.0, 50.0, 60.0, 50.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
        self.assertVec(got[:2], (0.4, 0.5))

    def test_screen_to_frame_flat_ignores_deflection(self):
        """The flat mapping ignores deflection and service corrections."""
        uv = (0.3, 0.7)
        flat = self.run_one((SCREEN_TO_FRAME_FLAT, uv[0], uv[1], 1.0, 1.0, 4.0 / 3.0, 0.0,
                             60.0, 30.0, 50.0, 50.0, 50.0, 50.0, 0.0, 0.0, 20.0, 20.0, 10.0, 10.0))
        self.assertVec(flat[:2], uv)

    def test_frame_to_source(self):
        """Frame coordinates shift by the centre and scale into the stored data."""
        got = self.run_one((FRAME_TO_SOURCE, 0.25, 0.5, 0.1, -0.2, 512.0, 240.0, 0.5, 0.25))
        self.assertVec(got[:2], ((0.25 + 0.1) * 0.5, (0.5 - 0.2) * 0.25))

    # Bloom and kernel.

    def test_kernel_parameters(self):
        """Focus maps to Mitchell B and C, with focus clamped to [0, 100]."""
        cases = ((0.0, (1.0, 0.0)), (50.0, (1.0 / 3.0, 1.0 / 3.0)),
                 (100.0, (0.0, 0.5)), (150.0, (0.0, 0.5)), (-20.0, (1.0, 0.0)))
        for focus, expected in cases:
            with self.subTest(focus=focus):
                got = self.run_one((KERNEL, focus))
                self.assertVec(got[:2], expected)

    def test_bloom_term_zero_and_levels(self):
        """Zero bloom gives zero; level weights halve for each finer level."""
        mean = (0.5, 0.25, 0.75)
        self.assertEqual(self.run_one((BLOOM_TERM, *mean, 2.0, 0.0, 3, 11))[0], 0.0)
        for level in (0, 5, 10):
            with self.subTest(level=level):
                line_scale = 512.0 / 240.0
                drive = (sum(mean) / 3.0) * line_scale / TARGET_NITS
                expected = 0.7 * drive / 2.0 ** (11 - (level + 1))
                got = self.run_one((BLOOM_TERM, *mean, line_scale, 0.7, level, 11))[0]
                self.assertAlmostEqual(got, expected, places=6)

    def test_bloom_uv(self):
        """Bloom scales about the centre: the centre stays fixed, and edges pull inward."""
        self.assertVec(self.run_one((BLOOM_UV, 0.5, 0.5, 2.0))[:2], (0.5, 0.5))
        self.assertVec(self.run_one((BLOOM_UV, 1.0, 1.0, 1.0))[:2], (0.75, 0.75))
        self.assertVec(self.run_one((BLOOM_UV, 0.0, 0.0, 3.0))[:2], (0.375, 0.375))

    # Vertical footprint and taps.

    def test_row_footprint(self):
        """The footprint is stored rows times output step over reference scale and size."""
        got = self.run_one((ROW_FOOTPRINT, 512.0, 1.0 / 480.0, 1.0, 50.0, 0.0, 0.0))
        self.assertAlmostEqual(got[0], 512.0 / 480.0, places=5)
        got = self.run_one((ROW_FOOTPRINT, 512.0, 1.0 / 480.0, 1.0, 50.0, 1.0, 10.0))
        self.assertAlmostEqual(got[0], 512.0 / 480.0 / 0.9, places=5)

    def test_tap_offsets_symmetric(self):
        """Tap offsets are centred and symmetric about the sample."""
        footprint, texel_h = 2.0, 1.0 / 512.0
        self.assertAlmostEqual(self.run_one((TAP_OFFSET, 0, 1, footprint, texel_h))[0], 0.0)
        for taps in (2, 3, 4):
            with self.subTest(taps=taps):
                offsets = [self.run_one((TAP_OFFSET, tap, taps, footprint, texel_h))[0]
                           for tap in range(taps)]
                expected = [((tap + 0.5) / taps - 0.5) * footprint * texel_h
                            for tap in range(taps)]
                for value, reference in zip(offsets, expected):
                    self.assertAlmostEqual(value, reference, places=7)
                self.assertAlmostEqual(sum(offsets), 0.0, places=7)

    def test_vertical_taps_tolerance(self):
        """Footprints just over a whole row keep one tap; more than that adds one per row."""
        cases = ((0.5, 1), (1.0, 1), (1.04, 1), (1.06, 2), (3.5, 4), (9.0, 4))
        for footprint, expected in cases:
            with self.subTest(footprint=footprint):
                got = self.run_one((VERTICAL_TAPS, footprint))[0]
                self.assertEqual(int(got), expected)

    def test_fitted_output_height(self):
        """The output height is the largest whole multiple of the presentation height that fits."""
        cases = ((240.0, 239.0, 240.0), (240.0, 480.0, 480.0), (240.0, 626.0, 480.0),
                 (240.0, 959.0, 720.0), (240.0, 1080.0, 960.0))
        for presentation, source, expected in cases:
            with self.subTest(source=source):
                got = self.run_one((FITTED_HEIGHT, presentation, source))[0]
                self.assertAlmostEqual(got, expected, places=4)

    # Bicubic weights.

    def test_bicubic_weights_match_kernel(self):
        """The weights equal the Mitchell kernel at the four tap distances and sum to one."""
        for focus_b, focus_c in ((0.0, 0.5), (1.0 / 3.0, 1.0 / 3.0), (1.0, 0.0)):
            for f in (0.0, 0.25, 0.5, 0.9):
                with self.subTest(b=focus_b, c=focus_c, f=f):
                    got = self.run_one((BICUBIC, f, focus_b, focus_c))
                    expected = [mitchell_kernel(1.0 + f, focus_b, focus_c),
                                mitchell_kernel(f, focus_b, focus_c),
                                mitchell_kernel(1.0 - f, focus_b, focus_c),
                                mitchell_kernel(2.0 - f, focus_b, focus_c)]
                    self.assertVec(got, expected, places=5)
                    self.assertAlmostEqual(sum(got), 1.0, places=5)

    def test_bicubic_catmull_rom_at_zero(self):
        """Catmull-Rom at a texel centre takes only that texel."""
        self.assertVec(self.run_one((BICUBIC, 0.0, 0.0, 0.5)), (0.0, 1.0, 0.0, 0.0), places=6)

    def test_bicubic_mirror_symmetry(self):
        """Weights at f and 1 - f are mirrored."""
        f = 0.3
        forward = self.run_one((BICUBIC, f, 1.0 / 3.0, 1.0 / 3.0))
        mirrored = self.run_one((BICUBIC, 1.0 - f, 1.0 / 3.0, 1.0 / 3.0))
        self.assertVec(forward, tuple(reversed(mirrored)), places=5)

    # Setup record.

    def test_setup_record_texels(self):
        """Each texel carries its documented fields, and unknown records are zero."""
        mask, out_w, out_h, pixel_aspect, orig_w, orig_h = 4.0 / 3.0, 960.0, 1080.0, 0.9, 704.0, 480.0
        centre = (0.125, -0.0625)
        common = (mask, out_w, out_h, pixel_aspect, orig_w, orig_h) + centre
        header = self.run_one((SETUP_RECORD, 0) + common)
        self.assertVec(header, (4.0, mask, out_w, out_h))
        aspect = pixel_aspect * orig_w / out_h
        ref = (max(aspect / REFERENCE_ASPECT, 1.0), max(REFERENCE_ASPECT / aspect, 1.0))
        field = self.run_one((SETUP_RECORD, 1) + common)
        self.assertVec(field, (ref[0], ref[1], orig_h, 0.0), places=5)
        self.assertVec(self.run_one((SETUP_RECORD, 2) + common), (centre[0], centre[1], 0.0, 0.0))
        self.assertVec(self.run_one((SETUP_RECORD, 3) + common), (0.0, 0.0, 0.0, 0.0))


def trapezoid_then(point, strength):
    """Return the trapezoid oracle output for a point."""
    x, y = point
    return (x * (1.0 + strength * y * y), y)


if __name__ == "__main__":
    unittest.main()
