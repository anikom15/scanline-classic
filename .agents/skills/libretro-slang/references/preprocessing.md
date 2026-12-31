# RetroArch Slang preprocessing

## Documented frontend behavior

Source: [Libretro Slang shader specification](https://docs.libretro.com/development/shader/slang-shaders/#initial-pre-process-of-slang-files).

- A `.slang` source begins with `#version`; the specification recommends a
  recent Vulkan GLSL version such as `450` or `310 es`.
- `#include` is handled by the frontend before GLSL compilation. The documented
  include scope is the including file's directory and its children. Absolute
  and parent-relative paths (for example, `../x`) are unsupported and have
  undefined behavior. Nested includes are supported; cycles are not.
- `#pragma include_optional "path"` is a frontend extension. It has the
  include behavior without an error when the target file is missing.
- Include and pragma discovery does not evaluate GLSL conditionals. An include
  inside a false `#if` branch is still resolved, and a pragma there is still
  discovered. A GLSL conditional is therefore not a guard for a Slang include
  or pragma.
- `#pragma stage vertex` and `#pragma stage fragment` split one source file
  into stage sources. Text before the first stage pragma is included in both
  stages; following text belongs to the selected stage until another stage
  pragma.

These are frontend preprocessing rules, not general GLSL rules. Do not assume
that a standard GLSL preprocessor recognizes these directives or applies the
same ordering.

## Observed implementation caveat

The checked-in `shaders/display-input-rgb.slang` contains
`#pragma include_optional "../config/options.cfg"`. This is a repository
example, not portable guidance: it conflicts with the official documented
include scope. Treat it as an observed exception, not evidence that
parent-relative includes are supported by every frontend. RetroArch's
`gfx/drivers_shader/glslang_util.c` resolves includes before GLSL compilation;
that implementation detail does not change the specification.
