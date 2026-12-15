# Copilot Instructions for scanline-classic

## Project purpose and architecture
- This repo is a data-driven RetroArch shader/preset build system, not just shader source files.
- Core flow: `presetdata/input/*.json` (preset definitions) + `presetdata/pipelines/*.json` + `presetdata/params/*.json` -> `external/presetgen/presetgen.py` -> `.slangp` presets in `out/presets/<type>` (for example `arcade`, `consumer`, `professional`).
- Shader passes are modular; output-stage bezel integration is wired via pipeline JSON (example: `presetdata/pipelines/misc/post.json` uses `bezel`).

## Critical workflow commands
- Always run Python with the project virtual environment: `.\.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on other platforms. Do not use a system `python` command.
- Full build (recommended): `<venv-python> build.py --lint-shaders --strict-structure`.
- Trimmed distribution build: `<venv-python> build-trim.py` (expects `out/` already generated).
- Local install helper: `install.bat` copies `out/*` to a user-local RetroArch path.
- Libretro merge helper: `merge.bat` runs build + trim and copies `out-trim/*` into `../slang-shaders/bezel/scanline-classic`.
- Replace `<venv-python>` with the platform-specific executable above when running these commands.

## Where to edit for common tasks
- Edit shader behavior in `shaders/*.slang` and `shaders/*.inc`, and shared includes in `shaders/include/*.inc`.
- Edit user-facing parameter ranges/defaults in menu include files (example: `shaders/menus/parameters/output-bezel.inc`).
- Edit preset composition in `presetdata/input/**` (example: `presetdata/input/consumer/sfc.json`).
- Edit pipeline stage wiring in `presetdata/pipelines/**`.
- Edit reusable parameter packs in `presetdata/params/**`.

## Project-specific conventions
- Prefer changing source-of-truth inputs (`presetdata`, `shaders`, `scripts`) over generated outputs.
- Do not manually edit generated files in `out/` or `out-trim/` unless explicitly doing a one-off debug check.

## Pipeline architeture
- The pipeline is composed of several domains, each with its own timing and raster conventions.
- The meta domain is demarcated by a menu shader that simply declares all user-facing parameter lines in the desired order. This is why all user-facing parameter lines must be declared in `shaders/menus/parameters/`. The meta domain must also contain any send shaders that do not depend on the outputs of other pipeline stages.

## Dependency Contract
- A large amount of the project's functionality relies on the integration of several common dependencies, primarily related to timing. Shaders should not attempt to compute timing and/or phase information themselves, but should instead rely on the provided timing infrastructure and send textures.
- Send textures should be used for precomputations that either depend on other send textures or are used by several shaders across the pipeline.
- Functions that fetch information from send textures are referred to as 'contract fetches'.
- Vertex precomputations should be used in favor of performing the same computations in the fragment stage, so long as contract fetches are not required for those computations, and so long as those precomputations are not used by many shaders across the pipeline.
- Functions that supply information for vertex precomputation are referred to as 'contract functions'.
- Certain dependencies may require computation to be performed at the fragment stage, such as requiring positional information. In such cases, computations that are performed by multipled shaders should be defined in an include file. These are referred to as 'contract raster functions'.
- The dependencies provided by contract fetches, contract functions, and contract raster functions should be placed into a state structure whose definition is shared across the relevant shaders and include files. Shaders should not reuse state structures that require irrelevant dependencies.
- After the state structures are defined, they may be used in two ways: passed directly to a rendering procedure, or transformed by subprocedures. Renderers and subprocedures should be defined when they can be reused, or if the amount of code they contain would be considered long (e.g. more than a couple dozen lines).
- Rendering procedures and subprocedures call pure functions, which take normal arguments, provide an output, and do not have side effects.
- Following this structural convention ensures that dependencies are clearly defined, shaders are easier to understand and maintain, code reusue is maximized, side effects are minimized, state changes are encapsulated, video cards can effectively execute the rendering pipeline, and tests are easier to write and update correctly, leading to a more robust and maintainable codebase.
- If this contract needs to be extended or modified, the changes should be carefully reviewed to ensure that the structural conventions are still followed as best as possible and that dependencies remain clearly defined.
- It's better to break backwards compatibility than to compromise the clarity and maintainability of the codebase.

### Guidance on contract fetches, contract functions, and contract raster functions
- Contract fetches, contract functions, and contract raster functions should be able to be called independently, without relying on side effects or external state, and without requiring a specific order of execution.
- They should also have clearly defined inputs and outputs, making it easy to understand what data they require and what data they produce.
- Their behavior should be predictable and consistent, ensuring that the same inputs always yield the same outputs.
- They should not produce side effects that affect other parts of the system, maintaining isolation and reducing the risk of unintended interactions.
- Their implementation should be modular and reusable, allowing them to be easily integrated into different parts of the rendering pipeline without modification.
- They should be well-documented, with clear explanations of their purpose, inputs, outputs, and any assumptions or constraints, to facilitate understanding and correct usage by other developers.
- They should be tested independently, with unit tests that verify their behavior under various conditions, ensuring reliability and correctness.
- Any changes to these functions should be carefully reviewed to ensure that they continue to adhere to these principles and do not introduce unintended dependencies or side effects.

## Integration and dependency boundaries
- `external/presetgen/` is a vendored dependency used by `build.py`; keep compatibility with its schemas and CLI behavior.
- JSON schema expectations live in `external/presetgen/*.schema.json`; invalid preset/pipeline/param JSON will break generation.
- `build.py` runs generation in parallel (`ThreadPoolExecutor`), so avoid introducing non-thread-safe shared mutable state in scripts.
- `presetgen` is maintained by the same team as this project. Changes to it should be offered if it can improve functionality of both `presetgen` and this project.

## Validation expectations for AI edits
- If touching preset generation or scripts, run at least: `<venv-python> build.py`.
- If changing shader code or shader-related scripts, run at least: `<venv-python> build.py --lint-shaders --strict-structure`.
- If touching trim logic, also run: `<venv-python> build-trim.py`.


## Copilot shader authoring expectations
- Include guards using `#ifndef` work in RetroArch. Guard shared helper includes; leave parameter includes unguarded unless their inclusion semantics require otherwise.
- Keep stage includes containing `main` in `shaders/`, and shared helpers in `shaders/include/`.
- General file structure for `.slang` files:

    #version 450
    // Filename: <filename>
    //
    // Copyright and license information
    //
    // Description of the file's purpose and contents

    #pragma name Name
    #pragma format FORMAT

    #pragma include_optional <cfg_filename>
    
    #include "menus/parameters/<parameter_filename>"

    #include "include/<include_filename>"

    #pragma parameter DEBUG_<NAME>_HEADER " —— Debug <description> —— " 0.0 0.0 0.0 0.0
    // All other parameters for debug only

    // Shader code

- General file structure for `.inc` files:

    // Filename: <filename>
    //
    // Copyright and license information
    //
    // Description of the file's purpose and contents

    // Include dependencies
    #include "<dependency_filename>"

    // Include guards
    #ifndef <INCLUDE_GUARD>
    #define <INCLUDE_GUARD>

    // Shared code

    #endif // <INCLUDE_GUARD>

- `shaders/include/filter-taps.inc`, `shaders/include/rf-taps.inc`, and `shaders/include/timing-profiles.inc` are IDE-only prototypes. Update their declarations when the corresponding generator API changes; runtime includes are generated in `out/shaders/include/`, and prototypes must not be copied into the output.
- Keep included functions' data dependencies explicit: pass shader state through parameters rather than accessing external variables. Includes may depend on other includes, but must explicitly `#include` their dependencies outside their include guards and all other preprocessor conditional blocks.
- Favor structured designs and ordinary functions over preprocessor-based branching and macro-driven shader variants. Keep necessary compile-time decisions in consumers.
- Before finalizing shader edits in `shaders/*.slang` or `shaders/*.inc`, run `<venv-python> scripts/lint_shaders.py --strict-structure` and address reported issues for touched files when feasible.
- Preserve shader flow and declaration conventions documented in `doc/SHADER_AUTHORING_CHECKLIST.md`.
- For shader changes, prefer proposing edits that keep lint-compatible ordering and stage structure rather than post-hoc cleanup.

## Test architecture
- Unit tests of pure functions are mandatory.
- Test by using a GLSL/Vulkan harness to validate shader behavior in isolation. Include files can be tested by including them in minimal shader programs that exercise their functionality. Slang shaders must be parsed into vertex and fragment stages and tested separately. The harness should be minimal, providing only the necessary context and inputs for the shader under test.
- Integration tests should be written per pipeline, ensuring that the interactions between stages produce the expected overall behavior. The harness should be minimal, providing only the necessary context and inputs for the stages under test. Integration tests should not evaluate visual output; they should focus on the correctness of the data flow and processing logic.
- Compilation tests verify that output presets compile using a real RetroArch setup.

## Function documentation
- doc comments in Python code are mandatory
- doc comments in shader code (`.slang` and `.inc`) are mandatory; this means a comment block describing the purpose, inputs, outputs, and side-effects of the shader, type, global variables, macros, functions, procedures, or anything else of global scope.

### 1D raster domains
- The pixel domain is demarcated by `shaders/frameh.slang` and serves as the canonical start of the framed DSP section. It derives invariant timing/geometry values from send textures and contract functions, and it produces the horizontally framed raster that downstream stages consume. The 1D raster signal is stored in an arbitrary size 2D layout, meaning downstream stages must interpret the layout correctly and cannot assume a fixed width or height until the physical domain.
- The pixel domain's sampling rate is defined to be the pixel clock rate of the current timing mode.
- The Working DSP domain is demarcated by `shaders/sys-bandlimit*` and encompasses the stages that operate at a fixed working sample rate, defined independently of the pixel clock. For SD video applications, this is 32 MHz by default.
- The Output DSP domain follows the working DSP domain and is demarcated by `shaders/display-rgb-filter*` or `shaders/display-ybr-filter*` and encompasses the stages that operate at a fixed output sample rate, defined as a divisor of the working sample rate. For SD video applications, this divisor is 2, for a working sample rate of 16 MHz.
- Signal data types in this domain include digital color values, analog RGB values, YCC values, sync signal values, RF IQ values, and other representations of the signal. Color values are intentionally left gamma-corrected to preserve the behavior of video DSP processes of the time.
- At the end of the output DSP domain, the signal is linearized to remove gamma correction and prepare it for physical display simulation. This signal format is referred to as YrYgYb, where each component represents the linearized luminance of the corresponding color channel.

### 2D raster domain
- The 2D raster domain is demarcated by `shaders/framev.slang` and encompasses the stages that operate on a vertically framed raster. The storage of samples is in a 2D layout where each row corresponds to a horizontal line of the frame, including vertical blanking lines, and blank space representing the physical gap between active lines.

### Physical domain
- The physical domain represents the stage where physical display simulation occurs. It is demarcated by `shaders/crt-beam.slang` and encompasses the stages that simulate the appearance and behavior of the display device. Processes can cause the average signal level to vary. The alpha channel is used to bookkeep makeup gain for the presentation domain.

### Presentation domain
- The presentation domain represents the stage where the final image is prepared for display, taking into account the characteristics of the output display device. It includes `shaders/color.slang` and `shaders/bezel.slang`. The final output of this stage is either sRGB RGB data, wide color RGB data, or PQ RGB data.
- The presentation domain applies makeup gain as requested by shaders in the physical domain.
