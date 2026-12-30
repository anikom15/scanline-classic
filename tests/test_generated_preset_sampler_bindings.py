"""Check sampler bindings against freshly generated production preset graphs."""

from functools import lru_cache
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

import build
from harness.quiet import quiet_build


ROOT = Path(__file__).resolve().parents[1]
IDENTIFIER = r"[A-Za-z_][A-Za-z_0-9]*"
ASSIGNMENT = re.compile(r'^\s*([^\s=#]+)\s*=\s*(?:"([^"]*)"|([^"#]*))\s*(?:#.*)?$')
COMMENTS = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*[\s\S]*?\*/')
INCLUDE = re.compile(r'^\s*#\s*(include|pragma\s+include_optional)\s+"([^"]+)"\s*$')
NAME = re.compile(rf"^\s*#\s*pragma\s+name\s+({IDENTIFIER})\s*$")
SAMPLER = re.compile(r"\buniform\s+(?:(?:lowp|mediump|highp)\s+)?sampler2D\b")


def clean_comments(text):
    """Remove comments without confusing quoted paths with comments."""
    def replace(match):
        """Preserve strings and line breaks while removing comments."""
        value = match.group()
        if value.startswith('"'):
            return value
        return "".join("\n" if char == "\n" else " " for char in value)

    return COMMENTS.sub(replace, text)


def relative_path(parent, value):
    """Resolve either preset path separator relative to its containing file."""
    return (parent / value.replace("\\", "/")).resolve()


def read_preset(path):
    """Parse a flat preset and validate its pass and texture entries."""
    entries = {}
    duplicates = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if re.match(r"^\s*#\s*reference\b", line):
            raise ValueError(f"{path}: referenced presets are unsupported")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = ASSIGNMENT.fullmatch(line)
        if not match:
            raise ValueError(f"{path}: malformed preset line: {line}")
        key = match.group(1)
        value = (match.group(2) if match.group(2) is not None else match.group(3)).strip()
        if key in entries:
            duplicates.add(key)
        entries[key] = value
    for key in duplicates:
        if key in ("shaders", "textures") or re.fullmatch(r"(?:shader|alias)[0-9]+", key):
            raise ValueError(f"{path}: duplicate entry {key}")
    count = entries.get("shaders", "")
    if not re.fullmatch(r"[0-9]+", count) or int(count) < 1:
        raise ValueError(f"{path}: invalid shader count {count!r}")
    count = int(count)
    for key in entries:
        match = re.fullmatch(r"(?:shader|alias)([0-9]+)", key)
        if match and (match.group(1) != str(int(match.group(1))) or int(match.group(1)) >= count):
            raise ValueError(f"{path}: invalid pass entry {key}")
    passes = []
    for index in range(count):
        shader = entries.get(f"shader{index}", "")
        alias = entries.get(f"alias{index}")
        if not shader or alias and not re.fullmatch(IDENTIFIER, alias):
            raise ValueError(f"{path}: invalid shader or alias for pass {index}")
        passes.append((relative_path(path.parent, shader), alias))
    textures = []
    if "textures" in entries:
        textures = [name.strip() for name in entries["textures"].split(";")]
        if textures and textures[-1] == "":
            textures.pop()
        if not textures or len(set(textures)) != len(textures):
            raise ValueError(f"{path}: invalid textures list")
        for name in textures:
            if not re.fullmatch(IDENTIFIER, name) or not entries.get(name) or name in duplicates:
                raise ValueError(f"{path}: missing or invalid texture entry {name!r}")
    return passes, textures


@lru_cache(maxsize=None)
def shader_info(path):
    """Expand staged includes and collect pass name and global sampler declarations."""
    def expand(source_path, stack):
        """Expand includes in source order, rejecting recursive dependencies."""
        source_path = source_path.resolve()
        if source_path in stack:
            raise ValueError(f"recursive shader include: {source_path}")
        text = clean_comments(source_path.read_text(encoding="utf-8"))
        output = []
        for line in text.splitlines():
            match = INCLUDE.fullmatch(line)
            if match:
                include = relative_path(source_path.parent, match.group(2))
                try:
                    output.append(expand(include, (*stack, source_path)))
                except FileNotFoundError:
                    if match.group(1) == "include" or include.exists():
                        raise
            elif re.match(r"^\s*#\s*(?:include\b|pragma\s+include_optional\b)", line):
                raise ValueError(f"{source_path}: unsupported include: {line}")
            else:
                output.append(line)
        return "\n".join(output)

    text = expand(path, ())
    names = []
    code = []
    directive_continuation = False
    for line in text.splitlines():
        directive = line.lstrip().startswith("#") or directive_continuation
        directive_continuation = directive and line.rstrip().endswith("\\")
        if directive and SAMPLER.search(line):
            raise ValueError(f"{path}: sampler declaration in preprocessor directive")
        match = NAME.fullmatch(line)
        if match:
            names.append(match.group(1))
        elif re.match(r"^\s*#\s*pragma\s+name\b", line):
            raise ValueError(f"{path}: invalid pragma name: {line}")
        if not directive:
            code.append(line)
    code = "\n".join(code)
    samplers = set()
    brace_depth = 0
    paren_depth = 0
    cursor = 0
    for match in SAMPLER.finditer(code):
        for char in code[cursor:match.start()]:
            if char == "{":
                brace_depth += 1
            elif char == "}":
                brace_depth -= 1
            elif char == "(":
                paren_depth += 1
            elif char == ")":
                paren_depth -= 1
        cursor = match.end()
        if paren_depth > 0:
            continue
        if brace_depth or paren_depth:
            raise ValueError(f"{path}: ambiguous sampler declaration in conditional or nested scope")
        end = code.find(";", cursor)
        if end < 0:
            raise ValueError(f"{path}: incomplete sampler declaration")
        declaration = code[cursor:end]
        for name in declaration.split(","):
            name = name.strip()
            if not re.fullmatch(IDENTIFIER, name):
                raise ValueError(f"{path}: unsupported sampler declaration {declaration!r}")
            samplers.add(name)
    return (names[-1] if names else None), samplers


def unresolved_samplers(preset):
    """Resolve all sampler declarations using librashader's semantic overwrite order."""
    passes, textures = read_preset(preset)
    info = [(path, alias, *shader_info(path)) for path, alias in passes]
    semantics = {}
    for index, (_, alias, name, _) in enumerate(info):
        for symbol in (alias, name):
            if symbol:
                semantics[symbol] = ("output", index)
                semantics[symbol + "Feedback"] = ("feedback", index)
    for texture in textures:
        semantics[texture] = ("texture", 0)
    failures = []
    for index, (path, _, _, samplers) in enumerate(info):
        for sampler in sorted(samplers):
            semantic = semantics.get(sampler)
            if semantic is None:
                if sampler in ("Source", "Original"):
                    continue
                match = re.fullmatch(r"(OriginalHistory|PassOutput|PassFeedback)([0-9]+)", sampler)
                if match:
                    kind = {"OriginalHistory": "history", "PassOutput": "output",
                            "PassFeedback": "feedback"}[match.group(1)]
                    semantic = (kind, int(match.group(2)))
            if semantic is None or (
                semantic[0] == "output" and semantic[1] >= index
            ) or (
                semantic[0] == "feedback" and semantic[1] >= len(info)
            ):
                failures.append(f"{preset}: pass {index}, shader {path}, sampler {sampler}")
    return failures


class SamplerBindingFixtures(unittest.TestCase):
    """Exercise graph semantics and parsing with small isolated presets."""

    def setUp(self):
        """Create an independent temporary package for each fixture."""
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        shader_info.cache_clear()

    def write(self, name, text):
        """Write one fixture relative to the temporary package."""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_graph_names_builtins_feedback_includes_and_textures(self):
        """Resolve aliases, pragma names, textures, built-ins and feedback."""
        self.write("shader files/first.slang", """
#pragma name FirstName
uniform sampler2D AliasFeedback, LastNameFeedback, PassFeedback1;
""")
        self.write("shader files/common.inc", "layout(binding=1) uniform\n sampler2D FirstName, Alias;\n")
        self.write("shader files/last.slang", """
#pragma name LastName
#include "common.inc"
#pragma include_optional "absent.inc"
// uniform sampler2D Comment;
/* uniform sampler2D BlockComment; */
void f(uniform sampler2D Parameter) {}
#pragma stage vertex
uniform sampler2D Source, Original, OriginalHistory12, PassOutput0;
#pragma stage fragment
uniform sampler2D BORDER, AliasFeedback, LastNameFeedback, PassFeedback1;
""")
        preset = self.write("graph.slangp", """
shaders = "2"
shader0 = "shader files\\first.slang"
alias0 = Alias
shader1 = "shader files/last.slang"
textures = "BORDER;"
BORDER = "border.png"
""")
        self.assertEqual(unresolved_samplers(preset), [])

    def test_missing_and_forward_references_report_all_context(self):
        """Report each unknown or noncausal sampler with its graph location."""
        self.write("first.slang", "uniform sampler2D Missing, Later, PassOutput1, PassFeedback9, NopeFeedback;")
        self.write("last.slang", "#pragma name Later\n")
        preset = self.write("graph.slangp", "shaders=2\nshader0=first.slang\nshader1=last.slang\n")
        failures = unresolved_samplers(preset)
        self.assertEqual(len(failures), 5)
        for name in ("Missing", "Later", "PassOutput1", "PassFeedback9", "NopeFeedback"):
            self.assertTrue(any(str(preset) in item and "pass 0" in item and
                                "first.slang" in item and f"sampler {name}" in item
                                for item in failures), name)

    def test_collision_order_and_exact_names_before_feedback_or_builtins(self):
        """Later pass names and texture names overwrite earlier semantics."""
        self.write("first.slang", "#pragma name Earlier\n")
        self.write("middle.slang", "uniform sampler2D Conflict, EarlierFeedback, Source, PassOutput0;\n")
        self.write("last.slang", "#pragma name Conflict\n")
        preset = self.write("graph.slangp", """
shaders=3
shader0=first.slang
alias0=Conflict
shader1=middle.slang
shader2=last.slang
alias2=EarlierFeedback
textures=Source;PassOutput0
Source=x.png
PassOutput0=y.png
""")
        failures = unresolved_samplers(preset)
        self.assertEqual(len(failures), 2)
        self.assertTrue(any("sampler Conflict" in item for item in failures))
        self.assertTrue(any("sampler EarlierFeedback" in item for item in failures))

    def test_invalid_inputs_and_missing_includes_fail(self):
        """Reject incomplete graphs, missing includes and malformed presets."""
        shader = self.write("shader.slang", '#include "missing.inc"\n')
        preset = self.write("graph.slangp", "shaders=1\nshader0=shader.slang\n")
        with self.assertRaises(FileNotFoundError):
            unresolved_samplers(preset)
        for text in ("#reference other.slangp\n", "# reference other.slangp\n", "shaders=1\n",
                     "shaders=1\nshader0=x\ntextures=BORDER\n", "shaders=1\nshader0=x\nshader0=y\n",
                     "shaders=1\nshader0=\"unterminated\n"):
            with self.subTest(text=text):
                preset.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_preset(preset)
        shader.unlink()
        preset.write_text("shaders=1\nshader0=shader.slang\n", encoding="utf-8")
        with self.assertRaises(FileNotFoundError):
            unresolved_samplers(preset)

    def test_conditional_declarations_are_not_silently_discarded(self):
        """Check sampler declarations in both sides of conditional code."""
        self.write("shader.slang", """
#if SOME_OPTION
uniform sampler2D MissingA;
#else
uniform sampler2D MissingB;
#endif
""")
        preset = self.write("graph.slangp", "shaders=1\nshader0=shader.slang\n")
        failures = unresolved_samplers(preset)
        self.assertEqual(len(failures), 2)
        self.assertTrue(any("MissingA" in item for item in failures))
        self.assertTrue(any("MissingB" in item for item in failures))

    def test_missing_nested_required_include_is_not_optional(self):
        """A missing required include inside an optional file still fails."""
        self.write("optional.inc", '#include "missing.inc"\n')
        self.write("shader.slang", '#pragma include_optional "optional.inc"\n')
        preset = self.write("graph.slangp", "shaders=1\nshader0=shader.slang\n")
        with self.assertRaises(FileNotFoundError):
            unresolved_samplers(preset)


class GeneratedPresetSamplerBindings(unittest.TestCase):
    """Generate one isolated production package and check every preset graph."""

    @classmethod
    def setUpClass(cls):
        """Generate the package once, keeping deletion inside a temporary directory."""
        cls.temporary = tempfile.TemporaryDirectory(prefix="sampler-graph-")
        cls.addClassCleanup(cls.temporary.cleanup)
        temporary = Path(cls.temporary.name).resolve()
        output = (temporary / "package").resolve()
        if output == temporary or not output.is_relative_to(temporary):
            raise ValueError(f"unsafe temporary output directory: {output}")
        with mock.patch.multiple(build, OUT=str(output), PRESETS_OUT=str(output / "presets")), quiet_build():
            build.prepare_out_folder()
            include = output / "shaders" / "include"
            build.generate_filter_taps(build.ROOT, str(include))
            build.generate_timing_profiles(build.ROOT, str(include))
            build.run_presetgen(jobs=build.default_workers())
            build.normalize_flat_preset_paths()
        cls.presets = sorted((output / "presets").rglob("*.slangp"))
        if not cls.presets:
            raise AssertionError(f"no generated presets in {output}")
        cls.addClassCleanup(shader_info.cache_clear)

    def test_generated_preset_sampler_bindings(self):
        """Check every generated preset and report all graph errors."""
        failures = []
        for preset in self.presets:
            try:
                failures.extend(unresolved_samplers(preset))
            except (OSError, UnicodeError, ValueError) as error:
                failures.append(f"{preset}: {error}")
        self.assertFalse(failures, "\n" + "\n".join(failures))


if __name__ == "__main__":
    unittest.main()
