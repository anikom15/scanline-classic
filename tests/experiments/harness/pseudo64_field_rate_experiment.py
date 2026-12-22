"""Generate and stage the experimental profile field-rate probe."""

import hashlib
import json
from fractions import Fraction
from pathlib import Path
import tempfile

from experiments.harness import pseudo64_raster_experiment as raster
from harness import vulkan_compute


def generated_profile_include():
    """Generate a test-only JSON-derived profile lookup for field-rate arithmetic."""
    data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    profile_modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
    lines = ["bool experiment_field_rate_profile(int mode, float height, uint frame_count,",
             "    float field_odd, out uvec2 pixel_clock, out uint field_clocks) {",
             "    if (mode == 0) return false;",
             "    if (isnan(height) || isinf(height) || height <= 0.0) return false;",
             "    bool odd = false;"]
    for mode_index, mode in enumerate(profile_modes, 1):
        threshold = mode["raster"].get("interlace_height_threshold")
        scan_modes = ("progressive", "interlaced") if "interlaced" in mode["field_lines"] else ("progressive",)
        first = 1 if mode["first_field"] == "odd" else 0
        if "pixel_clock_hz" in mode:
            pixel_clock = Fraction(mode["pixel_clock_hz"])
        elif "pixel_clock_multiplier" in mode:
            pixel_clock = Fraction(mode["subcarrier_hz"]) * Fraction(*mode["pixel_clock_multiplier"])
        else:
            pixel_clock = Fraction(mode["subcarrier_hz"])
        lines.append(f"    if (mode == {mode_index}) {{")
        lines.append("        odd = ((frame_count % 2u + "
                     f"{first}u + (field_odd > 0.5 ? 1u : 0u)) % 2u) != 0u;")
        for scan in scan_modes:
            condition = "true"
            if threshold is not None:
                condition = ("height > " + str(threshold) + ".0"
                             if scan == "interlaced" else "height <= " + str(threshold) + ".0")
            lines.append(f"        if ({condition}) {{")
            lines.append(f"            float clocks = odd ? {float(mode['field_clocks'][scan]['odd']):.9g}"
                         f" : {float(mode['field_clocks'][scan]['even']):.9g};")
            clock_bits = raster.double_bits(float(pixel_clock))
            lines.append(f"            pixel_clock = uvec2({clock_bits & 0xffffffff}u, {clock_bits >> 32}u);")
            lines.append("            field_clocks = uint(clocks);")
            lines.append("            return true;")
            lines.append("        }")
        lines.append("    }")
    lines.extend(["    return false;", "}"])
    content = ("\n".join(lines) + "\n").encode("utf-8")
    directory = vulkan_compute.CACHE / ("field-rate-" + hashlib.sha256(content).hexdigest())
    output = directory / "pseudo64-profile-field-rate-data.inc"
    directory.mkdir(parents=True, exist_ok=True)
    if not output.is_file():
        with tempfile.TemporaryDirectory(prefix="field-rate-", dir=vulkan_compute.CACHE) as temporary:
            staged = Path(temporary) / output.name
            staged.write_bytes(content)
            vulkan_compute.publish(staged, output)
    if output.read_bytes() != content:
        raise RuntimeError(f"Cached field-rate profile include is invalid: {output}")
    return directory


def prepare_retroarch():
    """Stage a content-addressed single-pass RetroArch compilation probe."""
    paths = [
        Path("integration") / "pseudo64-profile-field-rate.slang",
        Path("integration") / "pseudo64-profile-field-rate.inc",
        Path("unit") / "pseudo64-mod.inc",
    ]
    contents = [(path, (raster.EXPERIMENT_SHADERCASES / path).read_bytes()) for path in paths]
    data = generated_profile_include() / "pseudo64-profile-field-rate-data.inc"
    contents.append((Path("integration") / data.name, data.read_bytes()))
    digest = hashlib.sha256()
    for path, content in contents:
        digest.update(str(path).encode("utf-8") + b"\0" + content + b"\0")
    directory = raster.ROOT / "var" / "pseudo64-field-rate-compilation" / digest.hexdigest()
    for path, content in contents:
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_bytes() != content:
                raise RuntimeError(f"Staged compilation probe differs: {target}")
        else:
            target.write_bytes(content)
    return raster.prepare_retroarch(directory, directory / paths[0])


if __name__ == "__main__":
    preset, configuration = prepare_retroarch()
    print(f"Preset: {preset}\nPortable configuration: {configuration}")
