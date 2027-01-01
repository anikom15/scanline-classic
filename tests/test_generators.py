"""Tests for filter, RF, and timing data generation."""

import contextlib
import copy
from fractions import Fraction
import io
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import generate_filter_taps as filters
from scripts import generate_timing_profiles as timing
from scripts import rf_taps


ROOT = Path(__file__).resolve().parents[1]


class FilterGeneratorTests(unittest.TestCase):
    """Check filter calculations and their source input validation."""

    def test_numeric_expressions_reject_code_and_unsupported_operators(self):
        """Only supported arithmetic is accepted in shader constants."""
        self.assertEqual(filters._number_expression("-(2 + 6) / 4"), -2)
        for expression in ("2 ** 3", "True", "float(1)", "a + 1"):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                filters._number_expression(expression)

    def test_parameter_validation_and_duplicate_constants(self):
        """Parameter ranges and unique constant declarations are validated."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "parameters.inc"
            path.write_text(
                '#pragma parameter GAIN "Gain" 2.0 0.0 4.0 0.5\n'
                'const float LIMIT = 2.0 * 4.0;\n',
                encoding="utf-8",
            )
            self.assertEqual(filters._parameter(path, "GAIN"), (0.0, 4.0))
            self.assertEqual(filters._constant(path, "LIMIT"), 8.0)
            path.write_text(
                '#pragma parameter GAIN "Gain" 5.0 0.0 4.0 0.5\n'
                'const float LIMIT = 1.0;\nconst float LIMIT = 2.0;\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Invalid GAIN"):
                filters._parameter(path, "GAIN")
            with self.assertRaisesRegex(ValueError, "Expected one LIMIT"):
                filters._constant(path, "LIMIT")

    def test_gaussian_and_kaiser_design_bounds(self):
        """Reference filter designs use bounded physically meaningful inputs."""
        sigma = filters._sigma(1_000_000, 3)
        self.assertAlmostEqual(sigma, math.sqrt(0.3 * math.log(10)) / (2 * math.pi * 1_000_000))
        taps = filters._gaussian_taps(sigma, 32_000_000, 0.01)
        self.assertEqual(taps, 27)
        self.assertEqual(filters._kaiser_taps(32_000_000, 1_000_000, 40), 73)
        self.assertEqual(filters._butterworth_taps(
            1_000_000, 0, 32_000_000, 0.01, 1e-6,
            guarded_sigma=True, clamp_cutoff=False,
        ), 1)
        with self.assertRaises(ValueError):
            filters._sigma(0, 3)
        with self.assertRaises(ValueError):
            filters._kaiser_taps(32_000_000, 0, 40)
        with self.assertRaises(ValueError):
            filters._butterworth_taps(
                17_000_000, 3, 32_000_000, 0.01, 1e-6,
                guarded_sigma=False, clamp_cutoff=False,
            )

    def test_hilbert_coefficients_are_antisymmetric(self):
        """The generated Hilbert kernel has odd symmetry."""
        coeffs = filters._iq_hilbert_coefficients(0.01)
        self.assertGreater(len(coeffs), 2)
        self.assertNotIn(0, coeffs)
        for offset, coefficient in coeffs.items():
            self.assertAlmostEqual(coefficient, -coeffs[-offset])

    def test_reference_tap_caps_near_fixed_rate(self):
        """Check candidate fixed-rate perturbations against generated tap caps."""
        baseline = filters.calculate_filter_taps(ROOT)
        for delta in (-4.0, 4.0):
            with self.subTest(delta=delta), \
                    mock.patch.object(filters, "SYSTEM_DSP_HZ", 32_000_000.0 + delta), \
                    mock.patch.object(filters, "DISPLAY_DSP_HZ", 32_000_000.0 + delta):
                self.assertEqual(filters.calculate_filter_taps(ROOT), baseline)

    def test_generator_writes_only_to_selected_output_and_is_stable(self):
        """Generator output is confined to the requested directory and unchanged on reruns."""
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            fake_rf = ({"rf-taps.inc": "rf\n", "rf-cheb-taps.inc": "cheb\n"}, {"taps": 1})
            with mock.patch.object(filters, "render_rf_taps", return_value=fake_rf), \
                    contextlib.redirect_stdout(io.StringIO()):
                filters.generate_filter_taps(ROOT, output)
                files = {path.name: path.read_bytes() for path in output.iterdir()}
                with mock.patch.object(Path, "write_text", side_effect=AssertionError("unchanged output rewritten")):
                    filters.generate_filter_taps(ROOT, output)
            self.assertEqual(set(files), {"filter-taps.inc", "rf-taps.inc", "rf-cheb-taps.inc"})
            self.assertEqual((output / "rf-taps.inc").read_bytes(), b"rf\n")


class RfGeneratorTests(unittest.TestCase):
    """Check RF filter symmetry, normalization, and signal behavior."""

    def test_hamming_tables_have_unit_carrier_gain_and_zero_vsb_shelf(self):
        """RF kernels preserve carrier gain and VSB omits the consumer shelf."""
        radius, tables, _ = rf_taps.hamming_tables(16.0)
        self.assertGreater(radius, 0)
        for receiver, consumer, vsb in tables:
            for kind in (receiver, consumer, vsb):
                gain = kind[0][0].real + 2 * sum(base.real for base, _ in kind[1:])
                self.assertAlmostEqual(gain, 1.0, places=12)
            self.assertTrue(all(shelf == 0j for _, shelf in vsb))
        with self.assertRaisesRegex(ValueError, "Invalid RF region"):
            rf_taps.hamming_tables(4.0)

    def test_hamming_kernel_conjugate_symmetry(self):
        """Complex RF taps have even real and odd imaginary parts."""
        region = rf_taps.RF_REGION_SETS[0]
        for vsb in (False, True):
            positive = rf_taps.hamming_kernel(3, region, 16.0, vsb)
            negative = rf_taps.hamming_kernel(-3, region, 16.0, vsb)
            for plus, minus in zip(positive, negative):
                self.assertAlmostEqual(plus.real, minus.real)
                self.assertAlmostEqual(plus.imag, -minus.imag)

    def test_chebyshev_sections_are_stable_and_normalized(self):
        """Chebyshev sections have stable poles and unit DC response."""
        sections = rf_taps.chebyshev_edge(0.5, 16.0)
        self.assertTrue(sections)
        self.assertAlmostEqual(abs(rf_taps._cascade_gain(sections, 0)), 1.0, places=10)
        for _, _, _, a1, a2 in sections:
            roots = ((-a1 + complex(a1 * a1 - 4 * a2) ** 0.5) / 2,
                     (-a1 - complex(a1 * a1 - 4 * a2) ** 0.5) / 2)
            self.assertTrue(all(abs(root) < 1 for root in roots))

    def test_response_and_group_delay_of_delayed_impulse(self):
        """A delayed unit impulse has flat magnitude and the expected delay."""
        taps = [0j, 0j, 1 + 0j]
        self.assertAlmostEqual(abs(rf_taps.response(taps, 0.7)), 1.0)
        self.assertAlmostEqual(rf_taps.group_delay(taps, 0.7), 2.0, places=8)
        self.assertEqual(rf_taps.apply_equalizer(taps, []), taps)

    def test_chebyshev_impulse_has_normalized_carrier_and_stopband_rejection(self):
        """A representative RF design rejects the stopband and preserves the carrier."""
        region = rf_taps.RF_REGION_SETS[0]
        base, shelf = rf_taps.chebyshev_impulse(region, 16, 1024)
        self.assertAlmostEqual(abs(rf_taps.response(base, 0)), 1.0, places=8)
        self.assertAlmostEqual(abs(rf_taps.response(shelf, 0)), 0.0, places=8)
        self.assertLess(rf_taps.stopband_peak(base, region, 16, points=128), 0.01)


class TimingGeneratorTests(unittest.TestCase):
    """Check validation against the timing profile source of truth."""

    @classmethod
    def setUpClass(cls):
        """Load the catalog used by the build."""
        cls.data = json.loads((ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))

    def test_famicom_profile_is_reachable_by_preset_parameters(self):
        """The Famicom preset selects catalog profile 7 and all of its modes."""
        preset = json.loads(
            (ROOT / "presetdata" / "input" / "arcade" / "nvs.json").read_text(
                encoding="utf-8"))
        parameters = {}
        for relative_path in preset["parameter_sets"]:
            parameter_set = json.loads(
                (ROOT / "presetdata" / "params" / relative_path).read_text(encoding="utf-8"))
            parameters.update(parameter_set["parameters"])
        parameters.update(preset["parameter_overrides"])

        profile = next(profile for profile in self.data["profiles"]
                       if profile["id"] == parameters["TIMING_PROFILE"])
        self.assertEqual(profile["name"], "famicom")
        self.assertEqual(
            [mode["name"] for mode in profile["modes"]],
            ["ntsc", "palm", "pal", "ntsc_rendering_off"],
        )
        source, _ = timing.generate_source_parts(self.data)
        self.assertIn("if (profile_id == 7.0)", source)

    def test_catalog_generates_all_expected_runtime_includes(self):
        """Validated timing catalog generation is deterministic and does not mutate input."""
        before = copy.deepcopy(self.data)
        source, parts = timing.generate_source_parts(self.data)
        self.assertEqual(self.data, before)
        self.assertTrue(source)
        self.assertTrue(parts)
        self.assertTrue(all(name.endswith(".inc") and text for name, text in parts.items()))
        for name in (
            "timing-selection.inc",
            "timing-raster.inc",
            "timing-line-standard.inc",
            "timing-properties.inc",
            "timing-presentation-fast.inc",
            "timing-presentation.inc",
            "timing-sample-data.inc",
            "timing-storage-data.inc",
            "timing-carrier-data.inc",
            "timing-field-rate.inc",
        ):
            self.assertIn(name, parts)
        self.assertNotIn("timing-profile-reference.inc", parts)
        for symbol in ("timing_profile_pixel_clock_exact_bits", "timing_profile_storage_factors_bits"):
            self.assertNotIn(symbol, source)
            self.assertTrue(all(symbol not in text for text in parts.values()))
        reference_source, with_reference = timing.generate_source_parts(self.data, include_reference=True)
        self.assertEqual(source, reference_source)
        reference = with_reference.pop("timing-profile-reference.inc")
        self.assertEqual(with_reference, parts)
        self.assertIn("timing_profile_pixel_clock_exact_bits", reference)
        self.assertIn("timing_profile_storage_factors_bits", reference)
        reference_declaration = re.compile(
            r"(?m)^(?:bool|float|int|uint|void|uvec2|uvec4|ivec2|vec2|vec4)\s+"
            r"(timing_profile_[A-Za-z0-9_]+)\s*\("
        )
        reference_prototype = (
            ROOT / "shaders" / "include" / "timing-profile-reference.inc"
        ).read_text(encoding="utf-8")
        self.assertEqual(
            set(reference_declaration.findall(reference)),
            set(reference_declaration.findall(reference_prototype)),
        )
        self.assertNotIn(
            "timing_profile_storage_length(", source,
            "the combined generated timing source must not reintroduce FP64 storage arithmetic",
        )
        self.assertIn("uvec4 timing_profile_field_clock_numerators(int mode)", parts["timing-properties.inc"])
        self.assertIn("uvec4 timing_profile_field_clock_denominators(int mode)", parts["timing-properties.inc"])
        self.assertIn(
            "uint timing_profile_subframe_field_rate_bits(int mode, uint field_clocks,",
            parts["timing-field-rate.inc"],
        )
        self.assertIn("const uint timing_profile_field_rate_values[", parts["timing-field-rate.inc"])
        self.assertNotIn("dvec", parts["timing-properties.inc"])
        self.assertNotIn("timing_profile_raster_position(", source)
        self.assertNotIn("double", parts["timing-raster.inc"])
        self.assertNotIn(
            "TIMING_RASTER_EXCEPTIONS", source,
            "the generated timing source must not declare a mutable exception table",
        )
        self.assertIn(
            "out ivec2 exception)",
            parts["timing-raster.inc"],
            "the raster descriptor returns the single exception pair",
        )
        with tempfile.TemporaryDirectory() as directory:
            timing.generate_timing_profiles(ROOT, directory)
            written = {path.name: path.read_text(encoding="utf-8") for path in Path(directory).iterdir()}
        self.assertEqual(written, parts)

    def test_declared_reference_clock_overrides_line_standard(self):
        """A mode may supply its own square-pixel clock for another monitor class."""
        data = copy.deepcopy(self.data)
        data["profiles"][0]["modes"][0]["reference_clock_hz"] = [35_000_000, 2]
        _, parts = timing.generate_source_parts(data)
        body = parts["timing-properties.inc"].split("float timing_profile_reference_clock_hz(int mode)")[1]
        self.assertIn("case 1: return 17500000.0;", body.split("default:")[0])
        for invalid in (0, -1, True, 500_000_001, [1, 0], [1], "25175000"):
            with self.subTest(value=invalid):
                data["profiles"][0]["modes"][0]["reference_clock_hz"] = invalid
                with self.assertRaisesRegex(ValueError, "reference clock"):
                    timing.generate_source_parts(data)

    def test_split_runtime_modules_have_disjoint_definitions_and_include_paths(self):
        """Generated modules have unique owners and no compatibility aggregates."""
        _, parts = timing.generate_source_parts(self.data)
        runtime_names = set(parts)
        self.assertIn("timing_profile_field_rate_values", parts["timing-field-rate.inc"])
        self.assertNotIn("#ifndef TIMING_PROFILES_INC", parts["timing-selection.inc"])
        self.assertNotIn("#define TIMING_PROFILES_INC", parts["timing-selection.inc"])
        for name in runtime_names - {"timing-field-rate.inc"}:
            self.assertNotIn("timing_profile_field_rate_values", parts[name])
        owners = {}
        declaration = re.compile(r"(?:^|\n)(?:float|int|bool|vec2|vec4|uvec2|uvec4|ivec2|uint|void)\s+"
                                 r"(timing_profile_[A-Za-z0-9_]+)\s*\(")
        for name in runtime_names:
            for symbol in declaration.findall(parts[name]):
                owners.setdefault(symbol, set()).add(name)
        duplicates = {symbol: names for symbol, names in owners.items() if len(names) > 1}
        self.assertFalse(duplicates)
        for name in runtime_names:
            prototype = ROOT / "shaders" / "include" / name
            self.assertTrue(prototype.is_file(), f"Missing IDE prototype for {name}")
            prototype_text = prototype.read_text(encoding="utf-8")
            self.assertNotIn(f'#include "{name}"', prototype_text, name)
            generated_symbols = set(declaration.findall(parts[name]))
            declared_symbols = set(declaration.findall(prototype_text))
            self.assertEqual(generated_symbols, declared_symbols, name)
        self.assertIn('#include "fp32x-scaling.inc"', parts["timing-presentation-fast.inc"])

        include_root = ROOT / "shaders" / "include"
        for name, unwanted in (
            ("phase.inc", "timing-field-rate.inc"),
            ("p64-phase-fast.inc", "timing-field-rate.inc"),
            ("p64-profile.inc", "timing-sample-data.inc"),
            ("p64-profile.inc", "timing-storage-data.inc"),
        ):
            self.assertNotIn(f'#include "{unwanted}"',
                             (include_root / name).read_text(encoding="utf-8"))
        for path in (ROOT / "shaders").glob("*.slang"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn('#include "include/contract.inc"', text)

    def test_duplicate_profile_id_and_invalid_clock_are_rejected(self):
        """Duplicate profile IDs and nonpositive line lengths are invalid."""
        duplicate = copy.deepcopy(self.data)
        duplicate["profiles"][1]["id"] = duplicate["profiles"][0]["id"]
        with self.assertRaisesRegex(ValueError, "duplicate profile ID"):
            timing.generate_source(duplicate)
        invalid = copy.deepcopy(self.data)
        invalid["profiles"][0]["modes"][0]["clocks_per_line"] = 0
        with self.assertRaisesRegex(ValueError, "Invalid clocks_per_line"):
            timing.generate_source(invalid)

    def test_profile_zero_is_invalid_for_every_timing_mode(self):
        """Profile 0 selects mode 0 only for integer TIMING_MODE 0-3 and -1 for every other value."""
        source = timing.generate_source(self.data)
        self.assertIn(
            "    if (profile_id == 0.0)\n"
            "        return timing_mode >= 0.0 && timing_mode <= 3.0 && timing_mode == floor(timing_mode) ? 0 : -1;\n",
            source)

    def test_invalid_line_override_contradicting_field_clocks_is_rejected(self):
        """Per-line clock overrides must agree with the catalog field duration."""
        data = copy.deepcopy(self.data)
        mode = data["profiles"][0]["modes"][0]
        override = mode["line_overrides"][0]
        override["clocks"] += 1
        with self.assertRaisesRegex(ValueError, "contradict field clocks"):
            timing.generate_source(data)

    def test_second_line_override_in_one_field_is_rejected(self):
        """A raster exception carries one line override per mode, scan and field."""
        data = copy.deepcopy(self.data)
        mode = data["profiles"][0]["modes"][0]
        extra = dict(mode["line_overrides"][0])
        extra["line"] -= 2
        mode["line_overrides"].append(extra)
        with self.assertRaisesRegex(ValueError, "Multiple line overrides"):
            timing.generate_source(data)

    def test_storage_clock_sum_preserves_alternating_lines_and_overrides(self):
        """Storage factors match the generated cumulative-clock expression."""
        mode = {
            "clocks_per_line": 10,
            "line_clocks": {"odd": 10, "even": 8},
            "field_lines": {
                "progressive": {"even": 4, "odd": 5},
                "interlaced": {"even": 4, "odd": 5},
            },
            "line_overrides": [
                {"scan": "progressive", "field": "odd", "line": 3, "clocks": 12},
                {"scan": "progressive", "field": "odd", "line": 5, "clocks": 11},
            ],
        }
        self.assertEqual(timing._storage_clock_sum(mode, "progressive", "odd"), 49.0)

    def test_rational_clock_bounds_and_bool_rejection(self):
        """Field clocks preserve exact ratios and enforce shader precision bounds."""
        self.assertEqual(timing._field_clocks([6, 4], "field"), Fraction(3, 2))
        for value in (True, 0, [1, 0], [1, 2 ** 20 + 1], 2 ** 52):
            with self.subTest(value=value), self.assertRaises(ValueError):
                timing._field_clocks(value, "field")


class TimingPresetTests(unittest.TestCase):
    """Check that every shipped preset selects a catalog timing profile explicitly."""

    def test_every_shipped_preset_sets_a_catalog_timing_profile(self):
        """Each catalog preset sets TIMING_PROFILE to an ID in the catalog; JAMMA presets use profile 0."""
        data = json.loads((ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
        profile_ids = {float(profile["id"]) for profile in data["profiles"]}
        presets = sorted((ROOT / "presetdata" / "input").rglob("*.json"))
        self.assertTrue(presets)
        for path in presets:
            preset = json.loads(path.read_text(encoding="utf-8"))
            values = {}
            for name in preset.get("parameter_sets", []):
                parameter_set = json.loads((ROOT / "presetdata" / "params" / name).read_text(encoding="utf-8"))
                values.update(parameter_set["parameters"])
            values.update(preset.get("parameter_overrides", {}))
            with self.subTest(preset=path.name):
                self.assertIn("TIMING_PROFILE", values)
                if path.stem.startswith("jamma-"):
                    self.assertEqual(float(values["TIMING_PROFILE"]), 0.0)
                else:
                    self.assertIn(float(values["TIMING_PROFILE"]), profile_ids)

    def test_built_arcade_presets_hold_the_preset_table_values(self):
        """PresetGen writes each JAMMA preset with the profile, monitor and interlace of the plan's table."""
        expected = {
            "jamma-19": (0.0, 0.0, 1.0),
            "jamma-25": (0.0, 0.0, 1.0),
            "jamma-29": (0.0, 0.0, 1.0),
            "jamma-hi": (0.0, 2.0, 1.0),
            "jamma-hi-ponly": (0.0, 2.0, 0.0),
            "jamma-med": (0.0, 1.0, 1.0),
            "jamma-med-ponly": (0.0, 1.0, 0.0),
        }
        presets = sorted((ROOT / "presetdata" / "input" / "arcade").glob("jamma-*.json"))
        self.assertEqual(sorted(path.stem for path in presets), sorted(expected))
        with tempfile.TemporaryDirectory() as temporary:
            config = {
                "root_path": str(ROOT / "shaders"),
                "pipeline_root": str(ROOT / "presetdata" / "pipelines"),
                "parameter_root": str(ROOT / "presetdata" / "params"),
            }
            config_path = Path(temporary) / "presetgen.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            output = Path(temporary) / "out"
            for path in presets:
                with self.subTest(preset=path.name):
                    subprocess.run(
                        [sys.executable, str(ROOT / "external" / "presetgen" / "presetgen.py"),
                         "--input", str(path), "--output", str(output), "--config", str(config_path)],
                        check=True, capture_output=True, text=True)
                    built = (output / "presets" / "arcade" / f"{path.stem}.slangp").read_text(encoding="utf-8")
                    values = dict(re.findall(r"^(TIMING_PROFILE|ARCADE_MONITOR|ARCADE_INTERLACE) = (\S+)$",
                                             built, re.MULTILINE))
                    self.assertEqual(
                        tuple(float(values.get(name, "nan")) for name in
                              ("TIMING_PROFILE", "ARCADE_MONITOR", "ARCADE_INTERLACE")),
                        expected[path.stem])


if __name__ == "__main__":
    unittest.main()
