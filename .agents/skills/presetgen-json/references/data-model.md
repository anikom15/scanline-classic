# PresetGen JSON data model

## Authority and input types

PresetGen's schemas and implementation are in `external/presetgen/`. The
schemas use JSON Schema Draft 7, but several allow `additionalProperties`.
Schema acceptance alone does not establish that a property affects generated
output; check `external/presetgen/presetgen.py` and `data.py`.

- Global generator config: `presetdata/presetgen.json` supplies
  `root_path`, `pipeline_root`, and `parameter_root`. PresetGen resolves these
  relative to the config file. Optional `menu_shader_*` entries configure the
  generated menu pass. `build.py` stages the shader tree and passes PresetGen
  a temporary config during normal repository builds.
- Preset descriptions: `presetdata/input/**/*.json`, validated by
  `external/presetgen/preset.schema.json`. Required fields are `filename`,
  `type`, `title`, `description`, and ordered `pipelines`; `parameter_sets`
  is an ordered list of parameter-set paths.
- Pipelines: `presetdata/pipelines/**/*.json`, validated by
  `external/presetgen/pipelines/pipeline.schema.json`. `shaders` maps stage
  keys to shader names. `options` is keyed by those same stage keys;
  `textures`, `texture_options`, and `parameters` provide LUT declarations,
  their options, and shader parameter values.
- Parameter sets: `presetdata/params/**/*.json`, validated by
  `external/presetgen/params/params.schema.json`. A `parameters` object maps
  shader parameter identifiers to values.

Verified examples: `presetdata/input/consumer/sfc.json` lists send, system,
display, and post pipeline inputs in order;
`presetdata/pipelines/send/sys/timing.json` maps the `timing` stage to
`send-timing`; and `presetdata/params/sys/ttl-sync.json` provides a parameter
value.

## Generation semantics and traps

Source: `external/presetgen/presetgen.py`, the schemas, and the examples above.

- Preset pipeline order is preserved during generation; pipeline stage keys
  are mapped to shader paths and assigned sequential shader indices. A shader
  extension is appended when the path has none.
- Pipeline options are looked up by the corresponding `shaders` stage key.
  The schema defines `scale_type` as one or two values from `absolute`,
  `source`, or `viewport`, and `scale` as one or two numbers. Omitted
  `scale_type` defaults to `source`; omitted scale is emitted as `1.0`.
- `textures` is emitted as a semicolon-separated name list. Each
  `texture_options` entry should name a texture in that list; the generator
  warns when an entry has no matching texture.
- Pipeline `parameters` are emitted after shader options, followed by each
  preset `parameter_sets` file in listed order. Do not assume a general
  override/merge rule beyond what the implementation explicitly performs.
- `parameter_overrides` is allowed by `preset.schema.json` and appears in
  checked-in preset JSON, but the current PresetGen implementation does not
  read or emit it. Do not rely on it to set generated preset values. Use
  supported pipeline or parameter-set inputs unless the generator is changed
  and validated.
- The schemas allow additional properties in several objects. Unknown fields
  may pass schema validation but be ignored; inspect generator code before
  relying on them.
- The pipeline schema forbids a top-level `root_path`; the generator also
  rejects it as deprecated. Keep roots in the global config.

For project-specific send placement and payload/image contracts, consult
`doc/cfetch/CONTRACT_FETCH_MIGRATION_PLAN.md`; those graph contracts are
separate from PresetGen's JSON syntax.

## Validation

Validate one changed file with its schema type:

```powershell
.\.venv\Scripts\python.exe external\presetgen\validate_preset.py preset presetdata\input\consumer\sfc.json
.\.venv\Scripts\python.exe external\presetgen\validate_preset.py pipeline presetdata\pipelines\send\sys\timing.json
.\.venv\Scripts\python.exe external\presetgen\validate_preset.py params presetdata\params\sys\ttl-sync.json
```

Then run `.\.venv\Scripts\python.exe build.py` to exercise PresetGen against
repository inputs and produce the generated presets. Schema validation alone
does not verify path references or generated output. For shader/pipeline
changes, compile the affected generated preset with the RetroArch harness;
configuration, selectors, and limitations are documented in
`doc/RETROARCH_COMPILATION_TESTING.md`.
