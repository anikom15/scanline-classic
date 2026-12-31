"""Adapt the production RGB and legacy YBR filters for presentation-fit tests."""

import contextlib
import hashlib
import io
from pathlib import Path
import re

from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import timing_texture, vulkan_compute
from scripts.generate_filter_taps import generate_filter_taps


def _replace_once(text, old, new):
    """Replace exactly one expected expression."""
    if text.count(old) != 1:
        raise ValueError(f"Unexpected display-frame expression: {old}")
    return text.replace(old, new, 1)


def _replace_once_in_function(text, function_name, old, new):
    """Replace one expression within a named production frame function."""
    start = text.index(f"void {function_name}(")
    end = text.find("\nvoid ", start + 1)
    if end == -1:
        end = len(text)
    function = _replace_once(text[start:end], old, new)
    return text[:start] + function + text[end:]


def _read_shadercase(name):
    """Read source fixtures from the integration shadercase directory."""
    path = vulkan_compute.ROOT / "tests" / "shadercases" / "integration" / name
    return path.read_text(encoding="utf-8")


def _render_template(name, **values):
    """Fill every named slot in a checked-in shader template."""
    source = _read_shadercase(name)
    for key, value in values.items():
        marker = f"@{key}@"
        if source.count(marker) != 1:
            raise ValueError(f"{name}: expected one {marker} template slot")
        source = source.replace(marker, value)
    if re.search(r"@[A-Z_]+@", source):
        raise ValueError(f"{name}: unresolved shader template slot")
    return source


def _replace_pattern_once(text, pattern, replacement):
    """Replace one production-source expression selected by a regular expression."""
    updated, count = re.subn(pattern, replacement, text, count=1)
    if count != 1:
        raise ValueError(f"Expected one production expression matching {pattern!r}, found {count}")
    return updated


def _filter_taps():
    """Generate and cache the filter-tap include."""
    vulkan_compute.CACHE.mkdir(parents=True, exist_ok=True)
    with vulkan_compute.staging_directory("presentation-taps-") as directory:
        with contextlib.redirect_stdout(io.StringIO()):
            generate_filter_taps(vulkan_compute.ROOT, directory)
        content = (directory / "filter-taps.inc").read_text(encoding="utf-8")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    output = vulkan_compute.CACHE / ("presentation-taps-" + digest) / "generated-filter-taps.inc"
    timing_texture.cache_text(output, content)
    return output.parent


def compile_filter(ycc, candidate, fixed_delta=False, reference_vga_raster=False,
                   reference_sampling=False):
    """Compile the real filter with selected experimental substitutions."""
    root = vulkan_compute.ROOT
    filename = "display-ycc-frame.inc" if ycc else "display-rgb-filter.inc"
    frame = (root / "shaders" / "include" / filename).read_text(encoding="utf-8")
    if reference_vga_raster:
        if ycc:
            raise ValueError("The VGA raster reference requires the RGB filter")
        frame = _replace_pattern_once(
            frame,
            r"vec2 line_range;\s*if\s*\(vga\)\s*"
            r"line_range\s*=\s*raster_uniform_split_line_range\(OutputFrameWidth,\s*output_y\);"
            r"\s*else\s+if\s*\(!raster_working_line_range\("
            r"\s*OutputFrameWidth,\s*vRasterPattern,\s*vRasterException,\s*output_y,\s*line_range\)\)"
            r"\s*return\s+vec4\(1\.0,\s*0\.0,\s*1\.0,\s*1\.0\);",
            _read_shadercase("presentation-filter-p64-range.inc").strip())
    if fixed_delta:
        frame = _replace_pattern_once(
            frame,
            r"kfilt\.Delta\s*=\s*!vga\s*&&\s*native_pixel_rate\s*>\s*0\.0\s*"
            r"\?\s*0\.5\s*:\s*display_rgb_delta\(output_width,\s*input_width\);",
            _read_shadercase("presentation-filter-fixed-delta-statement.inc").strip())
        frame = _read_shadercase("presentation-filter-fixed-delta-include.inc") + frame
    if candidate:
        rates = "presentation-filter-candidate-rates-ycc.inc" if ycc else \
            "presentation-filter-candidate-rates-rgb.inc"
        setup = _render_template(
            "presentation-filter-candidate-setup.inc",
            WIDTH_RATES=_read_shadercase(rates).strip())
        marker = "    InputTextureFits = contract_pixel_texture_fits"
        function_name = "display_ycc_frame" if ycc else "display_rgb_frame"
        frame = _replace_once_in_function(frame, function_name, marker, setup + marker)
        frame = _replace_pattern_once(
            frame,
            r"timing_profile_presentation_fits_maximum\(\s*OutputFrameWidth,"
            r"\s*BaseFrameWidth(?:Out)?,\s*OutputFrameHeight,\s*output_size\.xy,"
            r"\s*raster_max_line_clocks\(\s*OutputFrameHeight,\s*BaseFrameWidth(?:Out)?,"
            r"\s*vRasterPattern,\s*vRasterException\s*\)\s*\)",
            _read_shadercase("presentation-filter-candidate-fit.inc").strip())
    digest = hashlib.sha256(frame.encode("utf-8")).hexdigest()
    directory = vulkan_compute.CACHE / ("presentation-frame-" + digest)
    frame_path = directory / "presentation-frame.inc"
    timing_texture.cache_text(frame_path, frame)
    includes = [vulkan_compute.generate_timing_include(), _filter_taps(),
                directory, raster.EXPERIMENT_SHADERCASES / "integration",
                width.generated_width_include(), geometry.generated_geometry_include(),
                root / "shaders" / "include"]
    candidate_includes = _read_shadercase("presentation-filter-candidate-include.inc") if candidate else ""
    if reference_sampling:
        candidate_includes += _read_shadercase("display-sampling-reference.inc")
    filter_calls = _read_shadercase(
        "presentation-filter-ycc-body.inc" if ycc else "presentation-filter-rgb-body.inc")
    source = _render_template(
        "presentation-filter-wrapper.frag.in",
        CANDIDATE_INCLUDES=candidate_includes,
        FILTER_CALLS=filter_calls)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("presentation-filter-" + digest) / "presentation-filter.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(path, includes)


def compile_send_filter(candidate, uniform_fp32=False, uniform_length_fp32=False, reference_sampling=False):
    """Run the timing-send filter with selected experimental substitutions."""
    if candidate and uniform_fp32:
        raise ValueError("Choose only one timing-send fit candidate")
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / "display-ybr-filter.slang").read_text(encoding="utf-8")
    fragment = shader.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    body = _replace_pattern_once(
        body, r"vec2 timing_size\s*=\s*config\.TimingSize\.xy;",
        _read_shadercase("presentation-send-fixed-timing-size.inc").strip())
    body = _replace_once(body, "vec2 setup_size = config.DisplaySetupYCSize.xy;",
                         "vec2 setup_size = vec2(CFETCH_DISPLAY_SETUP_YC_WIDTH, 1.0);")
    body = _replace_once(body, "!cfetch_display_setup_yc_valid(DisplaySetupYC, setup_size)",
                         "false")
    body = _replace_once(body, "cfetch_display_setup_yc_y_filter(DisplaySetupYC)",
                         "vec4(yfilt.fc_norm, yfilt.taps, yfilt.beta, yfilt.gain)")
    body = _replace_once(body, "cfetch_display_setup_yc_c_filter(DisplaySetupYC)",
                         "vec4(cfilt.fc_norm, cfilt.taps, cfilt.beta, cfilt.gain)")
    body = _replace_pattern_once(
        body, r"vTexCoord\s*\*\s*config\.OutputSize\.xy",
        _read_shadercase("presentation-send-pixel-coordinate.inc").strip())
    body = _replace_once(body, "Source, DisplaySetupYC, true,", "Source, Source, false,")
    experiment_includes = ""
    if uniform_length_fp32:
        body = _replace_pattern_once(
            body,
            r"display_raster_output_length\(\s*(?:timing\.mode,\s*)?timing\.height,\s*timing\.width,"
            r"\s*output_width_f32,\s*timing\.pattern,\s*timing\.exception\s*\)",
            _read_shadercase("presentation-send-uniform-length.inc").strip())
    if candidate or uniform_fp32:
        replacement = "presentation-send-uniform-fit.inc" if uniform_fp32 else \
            "presentation-send-pseudo64-fit.inc"
        body = _replace_pattern_once(
            body,
            r"display_raster_presentation_fits\(\s*(?:timing\.mode,\s*)?timing\.height,\s*timing\.width,"
            r"\s*output_width_f32,\s*timing\.pattern,\s*timing\.exception,\s*config\.OutputSize\.xy\s*\)",
            _read_shadercase(replacement).strip())
    if candidate or uniform_fp32 or uniform_length_fp32:
        experiment_includes += _read_shadercase("presentation-send-candidate-includes.inc")
    source = _render_template(
        "presentation-send-filter-wrapper.frag.in",
        SAMPLING_REFERENCE=_read_shadercase("display-sampling-reference.inc") if reference_sampling else "",
        EXPERIMENT_INCLUDES=experiment_includes,
        PRODUCTION_FRAGMENT_BODY=body)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("presentation-send-filter-" + digest) / "presentation-send-filter.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), _filter_taps(),
               raster.EXPERIMENT_SHADERCASES / "integration",
               width.generated_width_include(), geometry.generated_geometry_include(),
               root / "shaders" / "include"])


def compile_display_setup():
    """Compile the real display setup fragment with test-provided uniforms."""
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / "send-display-setup-yc.slang").read_text(encoding="utf-8")
    fragment = shader.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    source = _render_template("display-setup-wrapper.frag.in", PRODUCTION_FRAGMENT_BODY=body)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("display-setup-" + digest) / "display-setup.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), _filter_taps(), root / "shaders" / "include"])


def compile_system_setup(shader_name="send-system-setup.slang"):
    """Compile a system setup fragment with test-provided uniforms."""
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / shader_name).read_text(encoding="utf-8")
    fragment = shader.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    source = _render_template("system-setup-wrapper.frag.in", PRODUCTION_FRAGMENT_BODY=body)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / (Path(shader_name).stem + "-" + digest) / "system-setup.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [_filter_taps(), root / "shaders", root / "shaders" / "include"])


def compile_system_yc_filter_setup():
    """Compile the production system Y/C filter setup fragment."""
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / "send-system-yc-filter-setup.slang").read_text(encoding="utf-8")
    fragment = shader.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    source = _render_template(
        "system-yc-filter-setup-wrapper.frag.in", PRODUCTION_FRAGMENT_BODY=body)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("system-yc-filter-setup-" + digest) / "system-yc-filter-setup.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [_filter_taps(), root / "shaders", root / "shaders" / "include"])


def compile_display_beam_setup():
    """Compile the production beam setup fragment with generated Timing input."""
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / "send-display-beam-setup.slang").read_text(encoding="utf-8")
    fragment = shader.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    source = _render_template(
        "display-beam-setup-wrapper.frag.in", PRODUCTION_FRAGMENT_BODY=body)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("display-beam-setup-" + digest) / "display-beam-setup.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), root / "shaders" / "include"])


def compile_display_beam_vga_setup():
    """Compile the production VGA beam setup fragment with generated Timing input."""
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / "send-display-beam-vga-setup.slang").read_text(encoding="utf-8")
    fragment = shader.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    source = _render_template(
        "display-beam-setup-wrapper.frag.in", PRODUCTION_FRAGMENT_BODY=body)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("display-beam-vga-setup-" + digest) / "display-beam-setup.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), root / "shaders" / "include"])


def compile_display_clamp_setup():
    """Compile the production DSP clamp setup fragment with generated Timing input."""
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / "send-display-clamp-setup.slang").read_text(encoding="utf-8")
    fragment = shader.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    source = _render_template(
        "display-clamp-setup-wrapper.frag.in", PRODUCTION_FRAGMENT_BODY=body)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("display-clamp-setup-" + digest) / "display-clamp-setup.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), root / "shaders" / "include"])


def _production_function(name, signature):
    """Return one production function definition from its signature line to its closing brace.

    Parameters:
      - `name`: shader file under shaders/
      - `signature`: start of the function's declaration line

    Returns: the function source text, ending with the closing brace and newline
    """
    shader = (vulkan_compute.ROOT / "shaders" / name).read_text(encoding="utf-8")
    start = shader.index("\n" + signature) + 1
    end = shader.index("\n}\n", start) + len("\n}\n")
    return shader[start:end]


def _production_stages(name):
    """Split a production shader's stages for splicing into a wrapper.

    Parameters:
      - `name`: shader file under shaders/ with vertex and fragment stages

    Returns: (vertex body without gl_Position statements, fragment source with the
    fragment main renamed to production_main and interface layout lines removed)
    """
    shader = (vulkan_compute.ROOT / "shaders" / name).read_text(encoding="utf-8")
    vertex, fragment = shader.split("#pragma stage vertex\n", 1)[1].split(
        "#pragma stage fragment\n", 1)
    vertex_body = vertex.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    vertex_body = "\n".join(line for line in vertex_body.splitlines() if "gl_Position" not in line)
    if fragment.count("void main()\n{\n") != 1:
        raise ValueError(f"{name}: expected one fragment main")
    fragment = fragment.replace("void main()\n{\n", "void production_main()\n{\n", 1)
    fragment = "\n".join(line for line in fragment.splitlines()
                         if not line.lstrip().startswith("layout("))
    return vertex_body, fragment


def _compile_production_wrapper(template, cache_name, vertex_body, fragment, include_dirs):
    """Render a production stage wrapper into the cache and compile it.

    Parameters:
      - `template`: wrapper template name under tests/shadercases/integration/
      - `cache_name`: prefix for the cache directory and file
      - `vertex_body`: production vertex body, from _production_stages
      - `fragment`: production fragment source, from _production_stages
      - `include_dirs`: include directories for the compiler

    Returns: compiled fragment shader from vulkan_compute.compile_shader
    """
    source = _render_template(
        template, PRODUCTION_VERTEX_BODY=vertex_body, PRODUCTION_FRAGMENT_SOURCE=fragment)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / (cache_name + "-" + digest) / (cache_name + ".frag")
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(path, include_dirs)


def compile_limiter_yc():
    """Compile the production Y/C limiter stages with a buffer-driven parameter block.

    Parameters: none. Parameters are read from input words 44 to 49.

    Returns: compiled fragment shader for the limiter wrapper
    """
    vertex_body, fragment = _production_stages("limiter-yc.slang")
    return _compile_production_wrapper(
        "limiter-yc-wrapper.frag.in", "limiter-yc", vertex_body, fragment,
        [vulkan_compute.ROOT / "shaders" / "include"])


def compile_display_yc_amp():
    """Compile the production YBR amplifier with fixed setup fetches and buffer-driven gains.

    Parameters: none. Gains, biases, bypass and color lock are read from input words 44 to 51.

    Returns: compiled fragment shader for the amplifier wrapper; raises ValueError when the
    production source does not contain exactly two Timing fetches
    """
    vertex_body, fragment = _production_stages("display-yc-sharpen-amp.slang")
    fragment, timing_fetches = re.subn(
        r"texelFetch\(Timing, ivec2\(\d+, 0\), 0\)", "vec4(0.0)", fragment)
    if timing_fetches != 2:
        raise ValueError("display-yc-sharpen-amp: expected two Timing fetches")
    return _compile_production_wrapper(
        "display-yc-amp-wrapper.frag.in", "display-yc-amp", vertex_body, fragment,
        [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])


def _compile_pure_harness(name, cache_name, **slots):
    """Fill a pure-function harness template, cache the source and compile it.

    Parameters:
      - `name`: harness template under tests/shadercases/integration
      - `cache_name`: prefix of the cache directory, keyed by the source digest
      - `slots`: template slot values, passed to `_render_template`

    Returns: compiled fragment shader for the rendered source
    """
    root = vulkan_compute.ROOT
    source = _render_template(name, **slots)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / (cache_name + "-" + digest) / (cache_name + ".frag")
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), root / "shaders" / "include"])


def compile_clamp_pure_functions():
    """Compile the record-driven harness for the pure clamp helpers.

    Parameters: none.

    Returns: compiled fragment shader; each output texel evaluates one input record
    """
    return _compile_pure_harness("clamp-pure-functions.frag.in", "clamp-pure")


def compile_limiter_amp_pure_functions():
    """Compile the record-driven harness for the pure Y/C limiter and amplifier helpers.

    Parameters: none.

    Returns: compiled fragment shader; each output texel evaluates one input record
    """
    functions = "\n".join((
        _production_function("limiter-yc.slang", "vec2 limit_yc("),
        _production_function("display-yc-sharpen-amp.slang", "vec4 apply_display_yc_amp("),
    ))
    return _compile_pure_harness("limiter-amp-pure-functions.frag.in", "limiter-amp-pure",
                                 PURE_FUNCTIONS=functions)


def compile_arcade_timing_pure_functions():
    """Compile the record-driven harness for the pure Arcade General timing functions.

    Parameters: none.

    Returns: compiled fragment shader; each output texel evaluates one input record from
    shaders/include/arcade-timing.inc
    """
    return _compile_pure_harness("arcade-timing-pure-functions.frag.in", "arcade-timing-pure")


def compile_display_rgb_vga_clamp_setup():
    """Compile the production native VGA RGB clamp setup fragment with Timing input."""
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / "send-display-rgb-vga-clamp-setup.slang").read_text(encoding="utf-8")
    fragment = shader.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    source = _render_template(
        "display-clamp-setup-wrapper.frag.in", PRODUCTION_FRAGMENT_BODY=body)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("display-rgb-vga-clamp-setup-" + digest) / "display-clamp-setup.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), root / "shaders" / "include"])


def compile_display_rgb_vga_filter_setup():
    """Compile the production VGA RGB filter setup fragment with Timing input."""
    root = vulkan_compute.ROOT
    shader = (root / "shaders" / "send-display-rgb-vga-filter-setup.slang").read_text(encoding="utf-8")
    fragment = shader.split("#pragma stage fragment\n", 1)[1]
    body = fragment.split("void main()\n{\n", 1)[1].rsplit("\n}", 1)[0]
    source = _render_template(
        "display-rgb-vga-filter-setup-wrapper.frag.in", PRODUCTION_FRAGMENT_BODY=body)
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    path = vulkan_compute.CACHE / ("display-rgb-vga-filter-setup-" + digest) / "display-rgb-vga-filter-setup.frag"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [_filter_taps(), vulkan_compute.generate_timing_include(),
               root / "shaders" / "include"])
