#
# Copyright (C) 2025-2026 W. M. Martinez
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Validate timing profile data and generate shared shader selection code."""

import copy
import json
import math
import re
from fractions import Fraction
from pathlib import Path
import struct


STANDARDS = {
    'ntsc': (1, 3_579_545),
    'pal': (2, 4_433_618.75),
    'palm': (3, 3_575_611),
    'paln': (6, 3_582_056.25),
    'off': (5, 0),
}
RULE_INPUTS = {
    'fps': 'fps',
    'width': 'size.x',
    'height': 'size.y',
    'area': '(size.x * size.y)',
}


def _number(value, name, minimum=None):
    """Validate a finite numeric value.

    Args:
        value: Value to validate. Python ``bool`` values are rejected.
        name: Field name used in validation errors.
        minimum: Optional inclusive lower bound.

    Returns:
        The original ``value`` unchanged.

    Raises:
        ValueError: If the value is non-numeric/non-finite or below ``minimum``.
    """
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f'{name} must be finite')
    if minimum is not None and value < minimum:
        raise ValueError(f'{name} must be at least {minimum}')
    return value


def _glsl(value):
    """Format a Python number as a GLSL floating literal."""
    text = str(value)
    return text if '.' in text or 'e' in text.lower() else text + '.0'


def _binary64_words(value):
    """Return the low and high 32-bit words of a rounded binary64 value."""
    bits = struct.unpack('<Q', struct.pack('<d', float(value)))[0]
    return bits & 0xffffffff, bits >> 32


def _reference_clock(value, name):
    """Return a declared square-pixel reference clock as an exact fraction.

    Args:
        value: Positive integer hertz, or a positive ``[numerator, denominator]``.
        name: Profile and mode used in the error message.

    Returns:
        The clock in hertz, at most 500 MHz.

    Raises:
        ValueError: If the value is malformed or out of range.
    """
    parts = value if isinstance(value, list) else [value, 1]
    if (len(parts) != 2 or any(type(part) is not int or part <= 0 for part in parts)
            or not 1 <= Fraction(*parts) <= 500_000_000):
        raise ValueError(f'Invalid reference clock for {name}')
    return Fraction(*parts)


def _field_clocks(value, name):
    """Validate and convert integer or rational field-clocks data.

    Args:
        value: A positive integer or two-item ``[numerator, denominator]`` list.
        name: Field name used in validation errors.

    Returns:
        An exact ``fractions.Fraction`` representation.

    Raises:
        ValueError: If the value is not an accepted integer/rational form, has
            non-positive parts, or exceeds the documented exact shader limits.
    """
    if type(value) is int:
        numerator, denominator = value, 1
    elif isinstance(value, list) and len(value) == 2:
        numerator, denominator = value
    else:
        raise ValueError(f'{name} must be an integer or [numerator, denominator]')
    if (type(numerator) is not int or type(denominator) is not int or
            numerator <= 0 or denominator <= 0):
        raise ValueError(f'{name} must be a positive rational')
    fraction = Fraction(numerator, denominator)
    if fraction.numerator >= 2**52 or fraction.denominator > 2**20:
        raise ValueError(f'{name} exceeds exact shader arithmetic limits')
    return fraction


def _line_clock_sum(mode, scan, parity, line):
    """Render a GLSL expression for the cumulative clocks through a line index.

    ``line`` is expected to be a GLSL expression. Odd/even line pairs and
    per-line overrides are represented directly in the generated expression.

    Args:
        mode: Decoded timing mode containing clock and override fields.
        scan: Scan name used to select line overrides.
        parity: Field parity used to select line overrides.
        line: GLSL expression identifying the current line.

    Returns:
        A GLSL arithmetic expression, not a numeric value.
    """
    pair = mode.get('line_clocks')
    if pair:
        result = (f'(floor({line} / 2.0) * {_glsl(pair["odd"] + pair["even"])}'
                  f' + ({line} - floor({line} / 2.0) * 2.0) * {_glsl(pair["odd"])})')
    else:
        result = f'({line} * {_glsl(mode["clocks_per_line"])})'
    for override in mode.get('line_overrides', []):
        if override['scan'] == scan and override['field'] == parity:
            original = (pair['odd' if override['line'] % 2 else 'even']
                        if pair else mode['clocks_per_line'])
            delta = override['clocks'] - original
            result += f' + ({line} >= {_glsl(override["line"])} ? {_glsl(delta)} : 0.0)'
    return result


def _storage_clock_sum(mode, scan, parity):
    """Evaluate the generated storage clock-sum expression for one field.

    Args:
        mode: Validated timing mode containing field lines and clock overrides.
        scan: ``progressive`` or ``interlaced`` field selection.
        parity: ``even`` or ``odd`` field selection.

    Returns:
        The binary64-rounded cumulative clock value used by storage generation.
    """
    line = float(mode['field_lines'][scan][parity])
    pair = mode.get('line_clocks')
    if pair:
        half_lines = math.floor(line / 2.0)
        result = half_lines * (pair['odd'] + pair['even'])
        result += (line - half_lines * 2.0) * pair['odd']
        baseline = pair
    else:
        result = line * mode['clocks_per_line']
        baseline = {
            'odd': mode['clocks_per_line'],
            'even': mode['clocks_per_line'],
        }
    for override in mode.get('line_overrides', []):
        if (override['scan'] == scan and override['field'] == parity
                and line >= override['line']):
            result += override['clocks'] - baseline[
                'odd' if override['line'] % 2 else 'even']
    return result


def _sd_sample_width(nominal, clock, requested_hz):
    """Return the generated binary32 width for a fixed SD sample rate."""
    width = max(1.0, float(nominal) * requested_hz / float(clock))
    return struct.unpack('<f', struct.pack('<f', width))[0]


def _max_field_line_clocks(mode, scan, parity):
    """Find the largest clocks-per-line value for one scan/field configuration.

    Args:
        mode: Validated timing mode containing base clocks and optional overrides.
        scan: Scan key selecting a field-line count in ``mode``.
        parity: Field key selecting the line count and matching line overrides.

    Returns:
        The largest effective clock count among overridden lines and remaining
        odd/even lines. The mode is expected to have passed schema validation.
    """
    count = math.ceil(mode['field_lines'][scan][parity])
    changes = [entry for entry in mode.get('line_overrides', [])
               if entry['scan'] == scan and entry['field'] == parity]
    pair = mode.get('line_clocks')
    candidates = [entry['clocks'] for entry in changes]
    for line_parity, total in (('odd', (count + 1) // 2), ('even', count // 2)):
        overridden = sum(entry['line'] % 2 == (line_parity == 'odd') for entry in changes)
        if total > overridden:
            candidates.append(pair[line_parity] if pair else mode['clocks_per_line'])
    return max(candidates)


def generate_source(data):
    """Generate the complete timing API for shader-derived tests."""
    return generate_source_parts(data)[0]


def generate_source_parts(data, include_reference=False):
    """Validate timing profile JSON and generate the timing shader includes.

    Args:
        data: Decoded timing-profile document containing ``profiles`` and modes.
        include_reference: Also generate binary64 lookup data for test oracles.

    Returns:
        A complete GLSL include and focused runtime includes, plus the
        test-only reference include when requested.

    Raises:
        ValueError: For missing profiles, duplicate or out-of-range IDs, invalid
            clock values, unsupported field combinations, or invalid sample modes.

    Side effects:
        None; generated text is returned rather than written.
    """
    profiles = data['profiles']
    if not isinstance(profiles, list) or not profiles:
        raise ValueError('At least one timing profile is required')
    ids = set()
    names = set()
    mode_indices = {}
    modes = []
    for profile in profiles:
        profile_id = profile['id']
        name = profile['name']
        if type(profile_id) is not int or not 1 <= profile_id <= 16_777_216 or profile_id in ids:
            raise ValueError(f'Invalid or duplicate profile ID: {profile_id}')
        if not isinstance(name, str) or not re.fullmatch(r'[a-z][a-z0-9_]*', name) or name in names:
            raise ValueError(f'Invalid or duplicate profile name: {name}')
        ids.add(profile_id)
        names.add(name)
        local_names = set()
        if not isinstance(profile['modes'], list) or not profile['modes']:
            raise ValueError(f'{name} must contain at least one mode')
        if len(profile['modes']) > 8:
            raise ValueError(f'{name} exceeds the TIMING_MODE menu limit of eight modes')
        for mode in profile['modes']:
            mode_name = mode['name']
            if not isinstance(mode_name, str) or not re.fullmatch(r'[a-z][a-z0-9_]*', mode_name) or mode_name in local_names:
                raise ValueError(f'Invalid or duplicate mode name in {name}: {mode_name}')
            local_names.add(mode_name)
            mode = copy.deepcopy(mode)
            standard = mode.get('standard', 'off')
            if (standard not in STANDARDS or
                    (standard == 'off' and 'subcarrier_hz' in mode) or
                    (standard != 'off' and mode.get('subcarrier_hz') != STANDARDS[standard][1])):
                raise ValueError(f'Invalid standard or subcarrier for {name}/{mode_name}')
            if 'standard' not in mode:
                mode['standard'] = 'off'
            line_standard = mode.get('line_standard')
            if type(line_standard) is not int or line_standard not in (525, 625):
                raise ValueError(f'Line standard must be 525 or 625 for {name}/{mode_name}')
            if 'reference_clock_hz' in mode:
                _reference_clock(mode['reference_clock_hz'], f'{name}/{mode_name}')
            if ('pixel_clock_multiplier' in mode) == ('pixel_clock_hz' in mode):
                raise ValueError(f'Exactly one pixel clock specification is required for {name}/{mode_name}')
            if 'pixel_clock_hz' in mode:
                clock = mode['pixel_clock_hz']
                if type(clock) is not int or not 1 <= clock <= 500_000_000:
                    raise ValueError(f'Invalid fixed pixel clock for {name}/{mode_name}')
            else:
                parts = mode['pixel_clock_multiplier']
                if (standard == 'off' or not isinstance(parts, list) or len(parts) != 2 or
                        any(type(part) is not int or part <= 0 for part in parts)):
                    raise ValueError(f'Invalid clock multiplier for {name}/{mode_name}')
                multiplier = Fraction(*parts)
                if multiplier > 500 or multiplier.numerator > 2**24 or multiplier.denominator > 2**24:
                    raise ValueError(f'Clock multiplier exceeds shader limits for {name}/{mode_name}')
            if type(mode['clocks_per_line']) is not int or mode['clocks_per_line'] <= 0:
                raise ValueError(f'Invalid clocks_per_line for {name}/{mode_name}')
            pair = mode.get('line_clocks')
            if pair is not None and (not isinstance(pair, dict) or set(pair) != {'odd', 'even'}
                    or any(type(value) is not int or not 1 <= value <= mode['clocks_per_line']
                           for value in pair.values())
                    or max(pair.values()) != mode['clocks_per_line']):
                raise ValueError(f'Invalid alternating line clocks for {name}/{mode_name}')
            raster = mode['raster']
            if 'interlace_height_threshold' in raster:
                if _number(raster['interlace_height_threshold'], f'{name}/{mode_name} interlace height threshold') <= 0:
                    raise ValueError(f'Invalid interlace height threshold for {name}/{mode_name}')
            else:
                raster['interlace_height_threshold'] = 2147483647
            progressive_lines = mode['field_lines'].get('progressive')
            progressive_clocks = mode['field_clocks'].get('progressive')
            if not isinstance(progressive_lines, dict) or set(progressive_lines) != {'even', 'odd'}:
                raise ValueError(f'Missing progressive field lines for {name}/{mode_name}')
            if not isinstance(progressive_clocks, dict) or set(progressive_clocks) != {'even', 'odd'}:
                raise ValueError(f'Missing progressive field clocks for {name}/{mode_name}')
            if 'interlaced' not in mode['field_lines']:
                mode['field_lines']['interlaced'] = copy.deepcopy(progressive_lines)
            if 'interlaced' not in mode['field_clocks']:
                mode['field_clocks']['interlaced'] = copy.deepcopy(progressive_clocks)
            porch_keys = {'horizontal_front_porch_cycles', 'horizontal_back_porch_cycles'} & raster.keys()
            if len(porch_keys) != 1:
                raise ValueError(f'Exactly one horizontal porch is required for {name}/{mode_name}')
            for key in ('vertical_sync_lines', 'vertical_back_porch_lines',
                        'horizontal_sync_cycles', *porch_keys):
                if type(raster[key]) is not int or raster[key] < 0:
                    raise ValueError(f'Invalid {key} for {name}/{mode_name}')
            left_blank = raster['horizontal_sync_cycles'] + raster.get('horizontal_back_porch_cycles', 0)
            top_blank = raster['vertical_sync_lines'] + raster['vertical_back_porch_lines']
            minimum_line = min(pair.values()) if pair else mode['clocks_per_line']
            if left_blank >= minimum_line:
                raise ValueError(f'Left blanking exceeds line length for {name}/{mode_name}')
            clamp_porch = raster.get('horizontal_clamp_back_porch_cycles')
            if 'horizontal_clamp_back_porch_cycles' in raster and (
                    type(clamp_porch) is not int or clamp_porch < 0
                    or raster['horizontal_sync_cycles'] + clamp_porch >= minimum_line
                    or ('horizontal_back_porch_cycles' in raster
                        and clamp_porch > raster['horizontal_back_porch_cycles'])):
                raise ValueError(f'Invalid clamp back porch for {name}/{mode_name}')
            if ('horizontal_modes_fit' in raster and
                    (type(raster['horizontal_modes_fit']) is not bool
                     or 'horizontal_modes' not in raster)):
                raise ValueError(f'Invalid horizontal mode selection for {name}/{mode_name}')
            if 'horizontal_front_porch_cycles' in raster:
                if type(raster['active_field_lines']) is not int or raster['active_field_lines'] <= 0:
                    raise ValueError(f'Invalid active raster for {name}/{mode_name}')
            if 'horizontal_modes' in raster or 'horizontal_front_porch_cycles' in raster:
                horizontal_modes = raster.get('horizontal_modes')
                if not isinstance(horizontal_modes, list) or not horizontal_modes:
                    raise ValueError(f'Invalid active raster for {name}/{mode_name}')
                previous_width = 0
                for output in horizontal_modes:
                    if (not isinstance(output, dict) or set(output) != {'width', 'clock_factor'}
                            or type(output['width']) is not int or output['width'] <= previous_width
                            or type(output['clock_factor']) is not int or output['clock_factor'] <= 0
                            or output['width'] * output['clock_factor'] + raster['horizontal_sync_cycles']
                            + raster.get('horizontal_front_porch_cycles', raster.get('horizontal_back_porch_cycles', 0))
                            > minimum_line):
                        raise ValueError(f'Invalid horizontal mode for {name}/{mode_name}')
                    previous_width = output['width']
            for scan in ('progressive', 'interlaced'):
                for parity in ('even', 'odd'):
                    if _number(mode['field_lines'][scan][parity], f'{name}/{mode_name} {scan} {parity} lines') <= 0:
                        raise ValueError(f'Invalid field lines for {name}/{mode_name}')
                    if top_blank >= mode['field_lines'][scan][parity]:
                        raise ValueError(f'Top blanking exceeds field length for {name}/{mode_name}')
                    if pair and type(mode['field_lines'][scan][parity]) is not int:
                        raise ValueError(f'Alternating line clocks require whole field lines for {name}/{mode_name}')
                    if ('active_field_lines' in raster and
                            top_blank + raster['active_field_lines'] > mode['field_lines'][scan][parity]):
                        raise ValueError(f'Active picture exceeds field length for {name}/{mode_name}')
                    _field_clocks(mode['field_clocks'][scan][parity], f'{name}/{mode_name} {scan} {parity}')
            overrides = mode.get('line_overrides', [])
            if not isinstance(overrides, list):
                raise ValueError(f'Invalid line overrides for {name}/{mode_name}')
            seen_lines = set()
            for override in overrides:
                if not isinstance(override, dict) or set(override) != {'scan', 'field', 'line', 'clocks'}:
                    raise ValueError(f'Invalid line override for {name}/{mode_name}')
                scan, parity, line, clocks = (override[key] for key in ('scan', 'field', 'line', 'clocks'))
                if (scan not in ('progressive', 'interlaced') or parity not in ('even', 'odd')
                        or type(line) is not int or type(clocks) is not int
                        or line <= 0 or line > mode['field_lines'][scan][parity]
                        or not left_blank < clocks <= 2**24 or (scan, parity, line) in seen_lines):
                    raise ValueError(f'Invalid line override for {name}/{mode_name}')
                seen_lines.add((scan, parity, line))
            for scan in ('progressive', 'interlaced'):
                for parity in ('even', 'odd'):
                    changes = [entry for entry in overrides if entry['scan'] == scan and entry['field'] == parity]
                    if changes or pair:
                        count = mode['field_lines'][scan][parity]
                        expected = (count // 2 * (pair['odd'] + pair['even']) + count % 2 * pair['odd']
                                    if pair else mode['clocks_per_line'] * count)
                        expected += sum(entry['clocks'] - (pair['odd' if entry['line'] % 2 else 'even']
                                                           if pair else mode['clocks_per_line'])
                                        for entry in changes)
                        if _field_clocks(mode['field_clocks'][scan][parity], 'field clocks') != expected:
                            raise ValueError(f'Line overrides contradict field clocks for {name}/{mode_name}')
            if mode['first_field'] not in ('even', 'odd'):
                raise ValueError(f'Invalid first field for {name}/{mode_name}')
            if type(mode['field_adjustment']) is not bool:
                raise ValueError(f'Invalid field adjustment for {name}/{mode_name}')
            _number(mode['initial_phase_degrees'], 'initial phase')
            modes.append(mode)
            mode_indices[(name, mode_name)] = len(modes)
        if profile['default'] not in local_names:
            raise ValueError(f'Missing default mode in {name}')
        if profile['primary'] not in local_names:
            raise ValueError(f'Missing primary mode in {name}')
        primary = next(mode for mode in profile['modes'] if mode['name'] == profile['primary'])
        if primary['initial_phase_degrees'] != 0:
            raise ValueError(f'Primary mode in {name} must start at zero phase')
        output_modes = set()
        for output in profile['output_modes']:
            size = output['size']
            targets = output['timing_modes']
            interlaced = output.get('interlaced', False)
            if (not isinstance(size, list) or len(size) != 2 or
                    any(type(value) is not int or value <= 0 for value in size) or
                    type(interlaced) is not bool or
                    not isinstance(targets, list) or not targets or
                    any(not isinstance(target, str) for target in targets) or
                    len(set(targets)) != len(targets) or not set(targets) <= local_names):
                raise ValueError(f'Invalid output mode in {name}')
            for target in targets:
                mode = next(mode for mode in profile['modes'] if mode['name'] == target)
                mode_interlaced = 'interlace_height_threshold' in mode['raster']
                if (not mode_interlaced and interlaced) or (
                        mode_interlaced and interlaced !=
                        (size[1] > mode['raster']['interlace_height_threshold'])):
                    raise ValueError(f'Output mode contradicts {name}/{target} field capacity')
                key = (target, *size)
                if key in output_modes:
                    raise ValueError(f'Duplicate output mode in {name}: {key}')
                output_modes.add(key)
        if {key[0] for key in output_modes} != local_names:
            raise ValueError(f'Each timing mode in {name} needs an output mode')
        priorities = set()
        for rule in profile['rules']:
            if rule['mode'] not in local_names or type(rule['priority']) is not int or rule['priority'] in priorities:
                raise ValueError(f'Invalid mode or ambiguous priority in {name}')
            priorities.add(rule['priority'])
            conditions = set(rule) - {'mode', 'priority'}
            if not conditions or not conditions <= {f'{bound}_{key}' for key in RULE_INPUTS for bound in ('min', 'max')}:
                raise ValueError(f'Invalid selection conditions in {name}')
            for key in RULE_INPUTS:
                lower = rule.get(f'min_{key}')
                upper = rule.get(f'max_{key}')
                if lower is not None:
                    _number(lower, f'min_{key}', 0)
                if upper is not None:
                    _number(upper, f'max_{key}', 0)
                if lower is not None and upper is not None and lower > upper:
                    raise ValueError(f'Inverted {key} bounds in {name}')
        remapped_modes = set()
        for remap in profile['remaps']:
            if (remap['from'] not in local_names or remap['to'] not in local_names or
                    remap['from'] in remapped_modes or
                    remap.get('region_select') not in ('525', '625') or
                    type(remap.get('value')) is not int or
                    not 0 <= remap['value'] <= (2 if remap.get('region_select') == '525' else 5)):
                raise ValueError(f'Invalid region remap in {name}')
            remapped_modes.add(remap['from'])

    lines = [
        '// Generated by scripts/generate_timing_profiles.py; do not edit.',
        '// Mode 0 retains unprofiled parameters; -1 is invalid.',
        '#ifndef TIMING_PROFILES_INC',
        '#define TIMING_PROFILES_INC',
        'float timing_profile_resolve_region_525(float region_override)',
        '{',
        '    float invalid = uintBitsToFloat(0x7fc00000u);',
        '    if (region_override < 0.0 || region_override > 3.0',
        '        || region_override != floor(region_override))',
        '        return invalid;',
        '    if (region_override > 0.5)',
        '        return region_override - 1.0;',
        '#ifdef OPTION_DEFAULT_REGION_525',
        '    if (OPTION_DEFAULT_REGION_525 < 0 || OPTION_DEFAULT_REGION_525 > 2',
        '        || float(OPTION_DEFAULT_REGION_525) != floor(float(OPTION_DEFAULT_REGION_525)))',
        '        return invalid;',
        '    return float(OPTION_DEFAULT_REGION_525);',
        '#else',
        '    return 0.0;',
        '#endif',
        '}',
        'float timing_profile_resolve_region_625(float region_override)',
        '{',
        '    float invalid = uintBitsToFloat(0x7fc00000u);',
        '    if (region_override < 0.0 || region_override > 6.0',
        '        || region_override != floor(region_override))',
        '        return invalid;',
        '    if (region_override > 0.5)',
        '        return region_override - 1.0;',
        '#ifdef OPTION_DEFAULT_REGION_625',
        '    if (OPTION_DEFAULT_REGION_625 < 0 || OPTION_DEFAULT_REGION_625 > 5',
        '        || float(OPTION_DEFAULT_REGION_625) != floor(float(OPTION_DEFAULT_REGION_625)))',
        '        return invalid;',
        '    return float(OPTION_DEFAULT_REGION_625);',
        '#else',
        '    return 0.0;',
        '#endif',
        '}',
        'int timing_profile_select(float profile_id, vec2 size, float fps, float region_525, float region_625, float timing_mode)',
        '{',
        '    if (profile_id == 0.0)',
        '        return timing_mode == 0.0 ? 0 : -1;',
        '    if (!(size.x > 0.0 && size.y > 0.0 && fps > 0.0)',
        '        || isinf(size.x) || isinf(size.y) || isinf(fps))',
        '        return -1;',
        '    if (!(timing_mode >= 0.0 && timing_mode <= 8.0 && timing_mode == floor(timing_mode)))',
        '        return -1;',
        '    float effective_region_525 = timing_profile_resolve_region_525(region_525);',
        '    if (effective_region_525 < 0.0 || effective_region_525 > 2.0',
        '        || effective_region_525 != floor(effective_region_525))',
        '        return -1;',
        '    float effective_region_625 = timing_profile_resolve_region_625(region_625);',
        '    if (effective_region_625 < 0.0 || effective_region_625 > 5.0',
        '        || effective_region_625 != floor(effective_region_625))',
        '        return -1;',
    ]
    for profile in profiles:
        name = profile['name']
        lines += [f"    if (profile_id == {_glsl(profile['id'])}) {{",
                  '        if (timing_mode > 0.0) {']
        for index, mode in enumerate(profile['modes'], 1):
            lines += [f"            if (timing_mode == {_glsl(index)})",
                      f"                return {mode_indices[(name, mode['name'])]};"]
        lines += ['            return -1;',
                  '        }',
                  f"        int mode = {mode_indices[(name, profile['default'])]};"]
        for rule in sorted(profile['rules'], key=lambda item: item['priority'], reverse=True):
            conditions = []
            for key, expression in RULE_INPUTS.items():
                for bound, op in (('min', '>='), ('max', '<=')):
                    if f'{bound}_{key}' in rule:
                        conditions.append(f'{expression} {op} {_glsl(rule[f"{bound}_{key}"])}')
            lines += [f"        if ({' && '.join(conditions)})",
                      f"            mode = {mode_indices[(name, rule['mode'])]};"]
        for remap in profile['remaps']:
            family = remap['region_select']
            fps_test = 'fps > 55.0' if family == '525' else 'fps <= 55.0'
            lines += [f"        if ({fps_test} && effective_region_{family} == {_glsl(remap['value'])} && mode == {mode_indices[(name, remap['from'])]})",
                      f"            mode = {mode_indices[(name, remap['to'])]};",
                      ]
        lines += ['        return mode;', '    }']
    lines += ['    return -1;', '}', '']

    scans = (('progressive', 'even'), ('progressive', 'odd'),
             ('interlaced', 'even'), ('interlaced', 'odd'))
    exception_sets = {}
    exceptions = []
    for mode in modes:
        pair = mode.get('line_clocks')
        for scan, parity in scans:
            changes = tuple(
                (entry['line'], entry['clocks'] -
                 (pair['odd' if entry['line'] % 2 else 'even'] if pair else mode['clocks_per_line']))
                for entry in mode.get('line_overrides', [])
                if entry['scan'] == scan and entry['field'] == parity
            )
            if changes and changes not in exception_sets:
                exception_sets[changes] = len(exceptions)
                exceptions.extend(changes)
    if not exceptions:
        exceptions.append((0, 0))
    lines += ['// Timing-send consumers may replace entry zero within a shader invocation.',
              'ivec2 TIMING_RASTER_EXCEPTIONS[] = ivec2[](']
    lines += [f'    ivec2({line}, {delta}){"," if i + 1 < len(exceptions) else ""}'
              for i, (line, delta) in enumerate(exceptions)]
    lines += [');', '',
              'void timing_profile_raster_descriptor(int mode, float height, uint frame_count, float field_odd,',
              '    out vec4 pattern, out ivec2 exception_span)', '{',
              '    if (mode == 0) {',
              '        pattern = vec4(1.0, 1.0, 1.0, 0.0);',
              '        exception_span = ivec2(-1, 0);',
              '        return;', '    }']

    def descriptor_output(mode, scan, parity):
        """Return the generated raster pattern and exception span for one case."""
        pair = mode.get('line_clocks')
        odd_clocks = pair['odd'] if pair else mode['clocks_per_line']
        even_clocks = pair['even'] if pair else mode['clocks_per_line']
        changes = tuple(
            (entry['line'], entry['clocks'] -
             (pair['odd' if entry['line'] % 2 else 'even'] if pair else mode['clocks_per_line']))
            for entry in mode.get('line_overrides', [])
            if entry['scan'] == scan and entry['field'] == parity
        )
        offset = exception_sets[changes] if changes else 0
        count = _glsl(mode['field_lines'][scan][parity])
        pattern = f'vec4({_glsl(odd_clocks)}, {_glsl(even_clocks)}, ' \
            f'{_glsl(mode["clocks_per_line"])}, {count})'
        return pattern, f'ivec2({offset}, {len(changes)})'

    def append_descriptor_return(output, indent):
        """Append assignments and a return for one descriptor result."""
        lines.extend([
            f'{indent}pattern = {output[0]};',
            f'{indent}exception_span = {output[1]};',
            f'{indent}return;',
        ])

    def append_descriptor_pair(outputs, indent):
        """Emit only parity dispatch required by a scan's distinct outputs."""
        odd_output, even_output = outputs
        if odd_output == even_output:
            append_descriptor_return(odd_output, indent)
            return
        lines.append(f'{indent}if (odd_field) {{')
        append_descriptor_return(odd_output, indent + '    ')
        lines.append(f'{indent}}}')
        append_descriptor_return(even_output, indent)

    for index, mode in enumerate(modes, 1):
        threshold = _glsl(mode['raster']['interlace_height_threshold'])
        first = 1 if mode['first_field'] == 'odd' else 0
        outputs = {
            scan: (
                descriptor_output(mode, scan, 'odd'),
                descriptor_output(mode, scan, 'even'),
            )
            for scan in ('interlaced', 'progressive')
        }
        needs_parity = any(odd_output != even_output for odd_output, even_output in outputs.values())
        lines.append(f'    if (mode == {index}) {{')
        if needs_parity:
            lines.append(
                f'        bool odd_field = ((frame_count % 2u + {first}u '
                '+ (field_odd > 0.5 ? 1u : 0u)) % 2u) != 0u;'
            )
        if outputs['interlaced'] == outputs['progressive']:
            lines.append(f'        if (height > {threshold} || height <= {threshold}) {{')
            append_descriptor_pair(outputs['interlaced'], '            ')
            lines.append('        }')
        else:
            lines.append(f'        if (height > {threshold}) {{')
            append_descriptor_pair(outputs['interlaced'], '            ')
            lines.append('        }')
            lines.append(f'        if (height <= {threshold}) {{')
            append_descriptor_pair(outputs['progressive'], '            ')
            lines.append('        }')
        lines += ['    }']
    lines += ['    pattern = vec4(uintBitsToFloat(0x7fc00000u));',
              '    exception_span = ivec2(-2, 0);',
              '}', '']

    def profile_pixel_clock(mode):
        """Return the exact pixel clock from a frequency or carrier multiplier."""
        if 'pixel_clock_hz' in mode:
            return Fraction(mode['pixel_clock_hz'])
        return Fraction(str(mode['subcarrier_hz'])) * Fraction(*mode['pixel_clock_multiplier'])

    direct_properties = (
        ('subcarrier_hz', 3579545.0, lambda mode: mode.get('subcarrier_hz', 0)),
        ('pixel_clock_hz', 13500000.0, profile_pixel_clock),
        ('clocks_per_line', 858.0, lambda mode: mode['clocks_per_line']),
        ('horizontal_frequency_hz', 13500000.0 / 858.0,
         lambda mode: profile_pixel_clock(mode) / (
             Fraction(sum(mode['line_clocks'].values()), 2)
             if 'line_clocks' in mode else mode['clocks_per_line'])),
    )
    for prop, fallback, value in direct_properties:
        lines += [f'float timing_profile_{prop}(int mode)', '{',
                  '    switch (mode) {',
                  f'    case 0: return {_glsl(fallback)};']
        for index, mode in enumerate(modes, 1):
            lines += [f'    case {index}: return {_glsl(float(value(mode)))};']
        lines += ['    default: return uintBitsToFloat(0x7fc00000u);',
                  '    }', '}', '']
    properties = (
        ('top_blank_lines', lambda mode: _glsl(mode['raster']['vertical_sync_lines'] + mode['raster']['vertical_back_porch_lines'])),
        ('left_blank_cycles', lambda mode: _glsl(mode['raster']['horizontal_sync_cycles'] + mode['raster']['horizontal_back_porch_cycles'])
         if 'horizontal_back_porch_cycles' in mode['raster'] else 'unprofiled_value'),
        ('vertical_sync_lines', lambda mode: _glsl(mode['raster']['vertical_sync_lines'])),
        ('horizontal_sync_cycles', lambda mode: _glsl(mode['raster']['horizontal_sync_cycles'])),
        ('horizontal_clamp_porch_end', lambda mode: _glsl(
            mode['raster']['horizontal_sync_cycles'] + mode['raster']['horizontal_clamp_back_porch_cycles'])
         if 'horizontal_clamp_back_porch_cycles' in mode['raster'] else 'unprofiled_value'),
        ('first_field_odd', lambda mode: '1.0' if mode['first_field'] == 'odd' else '0.0'),
        ('initial_phase', lambda mode: _glsl(mode['initial_phase_degrees'])),
        ('pal', lambda mode: '1.0' if mode['standard'] in ('pal', 'palm', 'paln') else '0.0'),
        ('centered_overscan', lambda mode: '1.0' if 'horizontal_front_porch_cycles' in mode['raster'] else '0.0'),
        ('active_left_tracks_line', lambda mode: '1.0'
         if 'horizontal_front_porch_cycles' in mode['raster'] and 'line_clocks' not in mode
         and mode.get('line_overrides') else '0.0'),
    )
    for prop, value in properties:
        lines += [f'float timing_profile_{prop}(int mode, float unprofiled_value)', '{',
                  '    switch (mode) {', '    case 0: return unprofiled_value;']
        for index, mode in enumerate(modes, 1):
            lines += [f'    case {index}: return {value(mode)};']
        lines += ['    default: return uintBitsToFloat(0x7fc00000u);',
                  '    }', '}', '']
    for prop in ('nominal_width', 'clock_factor'):
        if prop == 'clock_factor':
            lines += ['float timing_profile_clock_factor(int mode, float width)', '{',
                      '    if (mode == 0)', '        return 1.0;']
        else:
            lines += ['float timing_profile_nominal_width(int mode, float width, float unprofiled_value)', '{',
                      '    if (mode == 0)', '        return unprofiled_value;']
        for index, mode in enumerate(modes, 1):
            outputs = mode['raster'].get('horizontal_modes')
            lines += [f'    if (mode == {index}) {{']
            if outputs:
                fit = mode['raster'].get('horizontal_modes_fit', False)
                candidates = outputs[:-1] if fit else reversed(outputs[1:])
                for output in candidates:
                    value = output['width' if prop == 'nominal_width' else 'clock_factor']
                    comparison = '<=' if fit else '>='
                    lines += [f'        if (width {comparison} {_glsl(output["width"])})', f'            return {_glsl(value)};']
                value = outputs[-1 if fit else 0]['width' if prop == 'nominal_width' else 'clock_factor']
                lines += [f'        return {_glsl(value)};']
            elif prop == 'clock_factor':
                raster = mode['raster']
                pair = mode.get('line_clocks')
                line = sum(pair.values()) / 2 if pair else mode['clocks_per_line']
                minimum_line = min(pair.values()) if pair else mode['clocks_per_line']
                available = minimum_line - raster['horizontal_sync_cycles'] - raster['horizontal_back_porch_cycles']
                lines += ['        float safe_width = width > 1.0 ? width : 1.0;',
                          f'        float estimate = round({_glsl(line)} * 0.828 / safe_width);',
                          f'        float fit = floor({_glsl(available)} / safe_width);',
                          '        float factor = estimate < fit ? estimate : fit;',
                          '        return factor > 1.0 ? factor : 1.0;']
            else:
                lines += ['        return unprofiled_value;']
            lines += ['    }']
        lines += ['    return uintBitsToFloat(0x7fc00000u);', '}', '']
    # Mode 0 keeps the unprofiled 13.5 MHz, 858-clock raster, which is 525-line.
    line_standard_start = len(lines)
    lines += ['float timing_profile_line_standard(int mode)', '{',
              '    switch (mode) {', '    case 0: return 525.0;']
    for index, mode in enumerate(modes, 1):
        lines += [f"    case {index}: return {_glsl(float(mode['line_standard']))};"]
    lines += ['    default: return uintBitsToFloat(0x7fc00000u);',
              '    }', '}', '']
    line_standard_end = len(lines)
    # Square-pixel sampling clocks of one progressive field's line grid. A mode
    # may declare its own (monitor classes beyond the broadcast standards).
    # Otherwise it follows the line standard, except that modes without fixed
    # horizontal divisors only estimate a clock factor and report zero.
    reference_clocks = {525: Fraction(135_000_000, 22), 625: Fraction(7_375_000)}
    lines += ['float timing_profile_reference_clock_hz(int mode)', '{',
              '    switch (mode) {', '    case 0: return 0.0;']
    for index, mode in enumerate(modes, 1):
        if 'reference_clock_hz' in mode:
            reference = _reference_clock(mode['reference_clock_hz'], mode['name'])
        elif mode['raster'].get('horizontal_modes'):
            reference = reference_clocks[mode['line_standard']]
        else:
            reference = Fraction(0)
        lines += [f'    case {index}: return {_glsl(float(reference))};']
    lines += ['    default: return uintBitsToFloat(0x7fc00000u);',
              '    }', '}', '']
    lines += ['float timing_profile_active_top(int mode, float source_height, float unprofiled_value)', '{',
              '    if (mode == 0)', '        return unprofiled_value;']
    for index, mode in enumerate(modes, 1):
        raster = mode['raster']
        lines += [f'    if (mode == {index})']
        if 'active_field_lines' in raster:
            top = raster['vertical_sync_lines'] + raster['vertical_back_porch_lines']
            lines += [f"        return {_glsl(top)} + floor(({_glsl(raster['active_field_lines'])} - source_height) * 0.5);"]
        else:
            lines += ['        return unprofiled_value;']
    lines += ['    return uintBitsToFloat(0x7fc00000u);', '}', '']
    lines += ['float timing_profile_active_left(int mode, float line_width, float source_width,',
              '    float clock_factor, float unprofiled_value)', '{', '    if (mode == 0)', '        return unprofiled_value;']
    front_porch_modes = []
    for index, mode in enumerate(modes, 1):
        raster = mode['raster']
        if 'horizontal_front_porch_cycles' in raster:
            front_porch_modes.append((index, mode))
        else:
            lines += [f'    if (mode == {index})', '        return unprofiled_value;']
    lines += [
        '    float nominal_width = timing_profile_nominal_width(mode, source_width, source_width);',
        '    float active_width = nominal_width',
        '        + (source_width > nominal_width',
        '           ? 0.0',
        '           : (source_width - nominal_width) * 0.5);',
    ]
    for index, mode in front_porch_modes:
        raster = mode['raster']
        reference_width = _glsl(mode['line_clocks']['odd']) if 'line_clocks' in mode else 'line_width'
        lines += [
            f'    if (mode == {index})',
            f"        return {reference_width} - {_glsl(raster['horizontal_front_porch_cycles'])}",
            '            - active_width * clock_factor;',
        ]
    lines += ['    return uintBitsToFloat(0x7fc00000u);', '}', '']
    lines += ['float timing_profile_v_mode(int mode, float height, float unprofiled_value)', '{',
              '    if (mode == 0)', '        return unprofiled_value;']
    for index, mode in enumerate(modes, 1):
        threshold = _glsl(mode['raster']['interlace_height_threshold'])
        lines += [f'    if (mode == {index})', f'        return height > {threshold} ? 6.0 : 5.0;']
    lines += ['    return uintBitsToFloat(0x7fc00000u);', '}', '']
    lines += ['float timing_profile_v_freq(int mode, float height, uint frame_count, float field_odd, float unprofiled_value)', '{',
              '    if (mode == 0)', '        return unprofiled_value;']
    for index, mode in enumerate(modes, 1):
        threshold = _glsl(mode['raster']['interlace_height_threshold'])
        first = 1 if mode['first_field'] == 'odd' else 0
        prog = mode['field_lines']['progressive']
        inter = mode['field_lines']['interlaced']
        lines += [f'    if (mode == {index}) {{',
                  f'        bool odd = ((frame_count % 2u + {first}u + (field_odd > 0.5 ? 1u : 0u)) % 2u) != 0u;',
                  f"        return height > {threshold} ? (odd ? {_glsl(inter['odd'])} : {_glsl(inter['even'])})",
                  f"            : (odd ? {_glsl(prog['odd'])} : {_glsl(prog['even'])});", '    }']
    lines += ['    return uintBitsToFloat(0x7fc00000u);', '}', '']
    lines += ['float timing_profile_full_frame_height(int mode, float height, float unprofiled_value)', '{',
              '    if (mode == 0)', '        return unprofiled_value;']
    for index, mode in enumerate(modes, 1):
        threshold = _glsl(mode['raster']['interlace_height_threshold'])
        inter = mode['field_lines']['interlaced']
        lines += [f'    if (mode == {index})',
                  f"        return height > {threshold} ? {_glsl(inter['even'] + inter['odd'])} : unprofiled_value;"]
    lines += ['    return uintBitsToFloat(0x7fc00000u);', '}', '']
    for part in ('numerators', 'denominators'):
        lines += [f'uvec4 timing_profile_field_clock_{part}(int mode)', '{',
                  '    if (mode == 0)', '        return uvec4(0u);']
        for index, mode in enumerate(modes, 1):
            fractions = [
                _field_clocks(mode['field_clocks'][scan][parity], 'field clocks')
                for scan in ('progressive', 'interlaced') for parity in ('even', 'odd')
            ]
            if any(fraction.denominator != 1 for fraction in fractions):
                raise ValueError(
                    'Fractional field clocks are unsupported by the generated phase contract')
            if mode['initial_phase_degrees'] != 0:
                raise ValueError(
                    'Nonzero profile phase offsets are unsupported by the generated phase contract')
            values = [fraction.numerator if part == 'numerators' else fraction.denominator
                      for fraction in fractions]
            if any(value >= 2**32 for value in values):
                raise ValueError(
                    f'{part.capitalize()} exceed the generated 32-bit phase representation')
            args = ', '.join(f'{value}u' for value in values)
            lines += [f'    if (mode == {index})', f'        return uvec4({args});']
        lines += ['    return uvec4(0u);', '}', '']
    raster_start = len(lines)
    presentation_start = raster_start
    lines += ['#include "fp32x-scaling.inc"', '',
              'vec2 timing_profile_line_range(int mode, float height, uint frame_count, float field_odd,',
              '    float line, float width)', '{',
              '    float first_clock = 0.0;',
              '    float last_clock = 0.0;',
              '    float nominal = 0.0;']
    for index, mode in enumerate(modes, 1):
        threshold = _glsl(mode['raster']['interlace_height_threshold'])
        first = 1 if mode['first_field'] == 'odd' else 0
        scale = _glsl(mode['clocks_per_line'])
        lines += [f'    if (mode == {index}) {{',
                  f'        bool odd = ((frame_count % 2u + {first}u + (field_odd > 0.5 ? 1u : 0u)) % 2u) != 0u;']
        for scan, parity in scans:
            condition = f"height {'>' if scan == 'interlaced' else '<='} {threshold} && {'odd' if parity == 'odd' else '!odd'}"
            start = _line_clock_sum(mode, scan, parity, 'line')
            end = _line_clock_sum(mode, scan, parity, '(line + 1.0)')
            lines += [f'        if ({condition}) {{',
                      f'            first_clock = {start};',
                      f'            last_clock = {end};',
                      f'            nominal = {scale};', '        }']
        lines += ['    }']
    lines += ['    if (nominal > 0.0) {',
              '        float start;',
              '        float end;',
              '        if (!fp32x_ceil_scaled(first_clock, width, nominal, start)',
              '            || !fp32x_ceil_scaled(last_clock, width, nominal, end))',
              '            return vec2(uintBitsToFloat(0x7fc00000u));',
              '        return vec2(start, end - start);', '    }',
              '    if (mode == 0) {',
              '        float start;',
              '        float end;',
              '        if (!fp32x_ceil_product(line, width, start)',
              '            || !fp32x_ceil_product(line + 1.0, width, end))',
              '            return vec2(uintBitsToFloat(0x7fc00000u));',
              '        return vec2(start, end - start);', '    }',
              '    return vec2(uintBitsToFloat(0x7fc00000u));', '}', '']
    # RGB and YCC setup already resolves the selected scan, parity, line pattern,
    # and exceptions. Their callers pass the maximum row clock count, avoiding
    # profile dispatch and line-range logic in D3D entry points; the general
    # helper below retains its per-line fallback for other callers.
    lines += [
        '// Uses a caller-computed maximum row; the general helper retains its line-scan fallback.',
        'bool timing_profile_presentation_fits_maximum(float width, float base_width,',
        '    float field_height, vec2 texture_size, float maximum)', '{',
        '    if (!(width > 0.0) || !(base_width > 0.0) || !(field_height > 0.0)',
        '        || !(texture_size.y >= ceil(field_height)))',
        '        return false;',
        '    float lines = ceil(field_height);',
        '    if (!(maximum > 0.0) || !(lines * maximum <= 16777216.0))',
        '        return false;',
        '    float fit;',
        '    return fp32x_ceil_scaled(maximum, width, base_width, fit) && fit <= texture_size.x;',
        '}', '',
    ]
    lines += ['bool timing_profile_presentation_fits(int mode, float height, uint frame_count, float field_odd,',
              '    float width, float base_width, float field_height, vec2 texture_size)', '{',
              '    if (!(width > 0.0) || !(base_width > 0.0) || !(field_height > 0.0) || !(texture_size.y >= ceil(field_height)))',
              '        return false;',
              '    float selected_clocks = -1.0;']
    for index, mode in enumerate(modes, 1):
        scale = mode['clocks_per_line']
        threshold = _glsl(mode['raster']['interlace_height_threshold'])
        first = 1 if mode['first_field'] == 'odd' else 0
        lines += [f'    if (mode == {index} && base_width == {_glsl(scale)}) {{',
                  f'        bool odd = ((frame_count % 2u + {first}u + (field_odd > 0.5 ? 1u : 0u)) % 2u) != 0u;']
        for scan, parity in scans:
            count = math.ceil(mode['field_lines'][scan][parity])
            max_line = _max_field_line_clocks(mode, scan, parity)
            # The existing line scan accumulates clock positions in floats.
            if count * max_line > 2**24:
                continue
            condition = f"height {'>' if scan == 'interlaced' else '<='} {threshold} && {'odd' if parity == 'odd' else '!odd'}"
            lines += [f'        if ({condition} && ceil(field_height) == {_glsl(count)})',
                      f'            selected_clocks = {_glsl(max_line)};']
        lines += ['    }']
    lines += [
              '    if (selected_clocks >= 0.0) {',
              '        float fit;',
              '        return fp32x_ceil_scaled(selected_clocks, width, base_width, fit) && fit <= texture_size.x;',
              '    }',
              '    for (int line = 0; line < int(ceil(field_height)); ++line) {',
              '        vec2 range = timing_profile_line_range(mode, height, frame_count, field_odd, float(line), base_width);',
              '        float line_width;',
              '        if (!fp32x_ceil_scaled(range.y, width, base_width, line_width)',
              '            || !(texture_size.x >= line_width))',
              '            return false;',
              '    }',
              '    return true;', '}', '']
    presentation_end = len(lines)
    profile_data_start = len(lines)
    lines += [
        '// Fixed SD working/output widths and effective sample rates.',
        'vec4 timing_profile_sd_sample_geometry(int mode)', '{',
    ]
    for index, (clock, nominal) in enumerate(
            [(Fraction(13500000), 858)]
            + [(profile_pixel_clock(mode), mode['clocks_per_line']) for mode in modes]):
        values = []
        for requested_hz in (32000000, 16000000):
            rounded_width = _sd_sample_width(nominal, clock, requested_hz)
            width_bits = struct.unpack('<I', struct.pack('<f', rounded_width))[0]
            effective = rounded_width * float(clock) / float(nominal)
            rate_bits = struct.unpack('<I', struct.pack('<f', effective))[0]
            values.extend((width_bits, rate_bits))
        bits = ', '.join(f'0x{value:08x}u' for value in values)
        lines += [f'    if (mode == {index}) return uintBitsToFloat(uvec4({bits}));']
    lines += ['    return vec4(uintBitsToFloat(0x7fc00000u));', '}', '']
    reference_lines = []
    if include_reference:
        unprofiled_clock_lo, unprofiled_clock_hi = _binary64_words(13500000.0)
        reference_lines += [
            '// Returns exact binary64 clock bits; invalid modes return a quiet NaN encoding.',
            'uvec2 timing_profile_pixel_clock_exact_bits(int mode)', '{',
            f'    if (mode == 0) return uvec2({unprofiled_clock_lo}u, {unprofiled_clock_hi}u);',
        ]
        for index, mode in enumerate(modes, 1):
            clock_lo, clock_hi = _binary64_words(profile_pixel_clock(mode))
            reference_lines += [
                f'    if (mode == {index}) return uvec2({clock_lo}u, {clock_hi}u);'
            ]
        reference_lines += [
            '    return uvec2(0u, 0x7ff80000u);', '}', '',
            '// Returns the exact factors selected by the storage-length profile branch.',
            'bool timing_profile_storage_factors_bits(int mode, float height, uint frame_count,',
            '    float field_odd, out uvec2 clocks, out uvec2 scale)', '{',
        ]
        for index, mode in enumerate(modes, 1):
            threshold = _glsl(mode['raster']['interlace_height_threshold'])
            first = 1 if mode['first_field'] == 'odd' else 0
            reference_lines += [
                f'    if (mode == {index}) {{',
                f'        bool odd = ((frame_count % 2u + {first}u + (field_odd > 0.5 ? 1u : 0u)) % 2u) != 0u;',
            ]
            for scan, height_condition in (
                ('interlaced', f'height > {threshold}'),
                ('progressive', f'height <= {threshold}'),
            ):
                for parity in ('odd', 'even'):
                    parity_condition = 'odd' if parity == 'odd' else '!odd'
                    condition = f'{height_condition} && {parity_condition}'
                    clock_bits = _binary64_words(_storage_clock_sum(mode, scan, parity))
                    scale_bits = _binary64_words(float(mode['clocks_per_line']))
                    reference_lines += [
                        f'        if ({condition}) {{',
                        f'            clocks = uvec2({clock_bits[0]}u, {clock_bits[1]}u);',
                        f'            scale = uvec2({scale_bits[0]}u, {scale_bits[1]}u);',
                        '            return true;',
                        '        }',
                    ]
            reference_lines += ['    }']
        reference_lines += ['    clocks = uvec2(0u);', '    scale = uvec2(0u);', '    return false;', '}']
    lines += ['',
              '// Selects precomputed storage geometry for the generated profile field.',
              '//',
              '// Parameters:',
              '//   - `mode`: generated timing mode',
              '//   - `height`: source height selecting progressive or interlaced timing',
              '//   - `frame_count`: frame index used for field parity',
              '//   - `field_odd`: values greater than one half toggle parity',
              '//',
              '// Returns: field clocks, twice the nominal-line equivalent (zero unless integral),',
              '//   and fixed 32/16 MHz lengths; invalid modes or heights return NaNs',
              'vec4 timing_profile_storage_geometry(int mode, float height, uint frame_count,',
              '    float field_odd)', '{']

    def storage_geometry_output(mode_index, mode, scan, parity):
        """Return one exact storage-geometry tuple from the timing catalog."""
        clocks = _storage_clock_sum(mode, scan, parity)
        nominal = mode['clocks_per_line']
        if not (0 < clocks < 2**24 and clocks == int(clocks)
                and 0 < nominal < 2**24 and nominal == int(nominal)):
            raise ValueError(f'Unsupported storage geometry in mode {mode_index}: {scan} {parity}')
        twice_lines = Fraction(int(clocks) * 2, int(nominal))
        half_lines = twice_lines.numerator if twice_lines.denominator == 1 else 0
        lengths = [
            math.ceil((clocks * _sd_sample_width(
                nominal, profile_pixel_clock(mode), rate)) / nominal)
            for rate in (32000000, 16000000)
        ]
        if any(not 0 < length < 2**24 for length in lengths):
            raise ValueError(f'Unsupported fixed storage length in mode {mode_index}: {scan} {parity}')
        return ', '.join(_glsl(value) for value in (clocks, half_lines, *lengths))

    def append_storage_return(outputs, indent):
        """Emit only parity dispatch required by distinct storage tuples."""
        odd_output, even_output = outputs
        if odd_output == even_output:
            lines.append(f'{indent}return vec4({odd_output});')
            return
        lines.append(f'{indent}if (odd) return vec4({odd_output});')
        lines.append(f'{indent}return vec4({even_output});')

    for index, mode in enumerate(modes, 1):
        threshold = _glsl(mode['raster']['interlace_height_threshold'])
        first = 1 if mode['first_field'] == 'odd' else 0
        outputs = {
            scan: (
                storage_geometry_output(index, mode, scan, 'odd'),
                storage_geometry_output(index, mode, scan, 'even'),
            )
            for scan in ('interlaced', 'progressive')
        }
        needs_parity = any(odd_output != even_output for odd_output, even_output in outputs.values())
        lines.append(f'    if (mode == {index}) {{')
        if needs_parity:
            lines.append(
                f'        bool odd = ((frame_count % 2u + {first}u '
                '+ (field_odd > 0.5 ? 1u : 0u)) % 2u) != 0u;'
            )
        if outputs['interlaced'] == outputs['progressive']:
            lines.append(f'        if (height > {threshold} || height <= {threshold}) {{')
            append_storage_return(outputs['interlaced'], '            ')
            lines.append('        }')
        else:
            lines.append(f'        if (height > {threshold}) {{')
            append_storage_return(outputs['interlaced'], '            ')
            lines.append('        }')
            lines.append(f'        if (height <= {threshold}) {{')
            append_storage_return(outputs['progressive'], '            ')
            lines.append('        }')
        lines.append('    }')
    lines += ['    return vec4(uintBitsToFloat(0x7fc00000u));', '}', '',
              '// Returns carrier ticks as two integer limbs; false means mode is invalid.',
              'bool timing_profile_subcarrier_ticks_parts(int mode, out uvec2 ticks)', '{']
    unprofiled_ticks = 357954500000
    lines += [
        f'    if (mode == 0) {{ ticks = uvec2({unprofiled_ticks & 0xffffffff}u, {unprofiled_ticks >> 32}u); return true; }}'
    ]
    for index, mode in enumerate(modes, 1):
        ticks = Fraction(str(mode.get('subcarrier_hz', 0))) * 100000
        if ticks.denominator != 1 or ticks.numerator >= 2**53:
            raise ValueError('Subcarrier frequency cannot be represented in phase ticks')
        lines += [
            f'    if (mode == {index}) {{ ticks = uvec2({ticks.numerator & 0xffffffff}u, {ticks.numerator >> 32}u); return true; }}'
        ]
    lines += ['    ticks = uvec2(0u);', '    return false;', '}', '',
              '// Relative ratio between pixel clock and carrier frequency.',
              'const uint TIMING_PIXEL_RATIO_RELATIVE = 0u;',
              '// Fixed pixel clock in Hz.',
              'const uint TIMING_PIXEL_RATIO_FIXED = 1u;',
              '// Unprofiled pixel-clock sentinel.',
              'const uint TIMING_PIXEL_RATIO_LEGACY = 2u;',
              '// Invalid profile identifier.',
              'const uint TIMING_PIXEL_RATIO_INVALID = 3u;',
              '',
              '// Looks up the pixel-clock ratio record for a timing profile.',
              '//',
              '// Parameters:',
              '//   - `mode`: generated timing mode; zero selects the unprofiled sentinel',
              '//',
              '// Returns: ratio tag, numerator, denominator and a reserved zero word',
              'uvec4 timing_profile_pixel_ratio_components(int mode)', '{',
              '    if (mode == 0) return uvec4(TIMING_PIXEL_RATIO_LEGACY, 0u, 1u, 0u);']
    for index, mode in enumerate(modes, 1):
        if 'pixel_clock_hz' in mode:
            lines += [
                f"    if (mode == {index}) return uvec4(TIMING_PIXEL_RATIO_FIXED, 0u, {mode['pixel_clock_hz']}u, 0u);"
            ]
        else:
            ratio = Fraction(*mode['pixel_clock_multiplier'])
            if ratio.numerator >= 2**32 or ratio.denominator >= 2**32:
                raise ValueError('Pixel ratio components exceed the generated 32-bit representation')
            lines += [
                f'    if (mode == {index}) return uvec4(TIMING_PIXEL_RATIO_RELATIVE, {ratio.numerator}u, {ratio.denominator}u, 0u);'
            ]
    lines += ['    return uvec4(TIMING_PIXEL_RATIO_INVALID, 0u, 0u, 0u);', '}', '',
              '// Returns precomputed binary32 field rates for catalog clocks and 1-16 subframes.',
              'uint timing_profile_subframe_field_rate_bits(int mode, uint field_clocks,',
              '    uint subframes)', '{',
              '    if (subframes < 1u || subframes > 16u) return 0x7fc00000u;']
    field_rate_rows = []
    field_rate_offsets = {}
    field_rate_branches = []
    for index, mode in enumerate(modes, 1):
        pixel_clock = float(profile_pixel_clock(mode))
        clocks = sorted({
            value.numerator
            for scan in mode['field_clocks'].values()
            for raw_value in scan.values()
            for value in [_field_clocks(raw_value, 'field clocks')]
            if value.denominator == 1 and 0 < value.numerator < 2**24
        })
        field_rate_branches.append(f'    if (mode == {index}) {{')
        for field_clock in clocks:
            rate = float(Fraction.from_float(pixel_clock) / field_clock)
            row = tuple(
                f'0x{struct.unpack("<I", struct.pack("<f", rate * subframes))[0]:08x}u'
                for subframes in range(1, 17)
            )
            offset = field_rate_offsets.get(row)
            if offset is None:
                offset = len(field_rate_rows)
                field_rate_offsets[row] = offset
                field_rate_rows.extend(row)
            field_rate_branches.append(
                f'        if (field_clocks == {field_clock}u)'
                f' return timing_profile_field_rate_values[{offset}u + subframes - 1u];'
            )
        field_rate_branches.append('    }')
    lines += [
        f'const uint timing_profile_field_rate_values[{len(field_rate_rows)}] =',
        f'    uint[{len(field_rate_rows)}](',
        '        ' + ',\n        '.join(field_rate_rows) + ');',
        *field_rate_branches,
        '    return 0x7fc00000u;',
        '}',
    ]
    profile_data_end = len(lines)
    lines += ['', '#endif  // TIMING_PROFILES_INC', '']
    complete = '\n'.join(lines)
    def standalone(section, guard):
        """Wrap generated shader declarations in a standalone include guard."""
        return '\n'.join([
            '// Generated by scripts/generate_timing_profiles.py; do not edit.',
            f'#ifndef {guard}', f'#define {guard}',
            *section, f'#endif  // {guard}', '',
        ])

    def section_start(needles):
        """Find the first generated line matching one of a list of exact markers."""
        for index, line in enumerate(lines):
            if any(needle in line for needle in needles):
                return index
        raise ValueError(f'Missing generated timing section marker: {needles}')

    def section_end(start, needles):
        """Find the first marker after a section start."""
        for index in range(start, len(lines)):
            if any(needle in lines[index] for needle in needles):
                return index
        raise ValueError(f'Missing generated timing section end: {needles}')

    selection_end = section_start(['// Timing-send consumers may replace entry zero'])
    raster_start = selection_end
    raster_end = section_start(['float timing_profile_subcarrier_hz(int mode)'])
    properties_start = raster_end
    properties_end = section_start(['#include "fp32x-scaling.inc"'])
    line_range_start = properties_end
    fast_start = section_start([
        '// Uses a caller-computed maximum row',
    ])
    fast_end = section_start(['bool timing_profile_presentation_fits(int mode,'])
    general_end = presentation_end
    sample_start = section_start(['vec4 timing_profile_sd_sample_geometry(int mode)'])
    sample_end = section_start(['// Selects precomputed storage geometry'])
    storage_end = section_start(['// Returns carrier ticks'])
    carrier_start = storage_end
    field_start = section_start([
        '// Returns precomputed binary32 field rates',
    ])

    selection_lines = [
        line for line in lines[:selection_end]
        if line not in (
            '#ifndef TIMING_PROFILES_INC',
            '#define TIMING_PROFILES_INC',
        )
    ]
    selection = standalone(
        selection_lines, 'TIMING_SELECTION_INC')
    raster = standalone(
        lines[raster_start:raster_end], 'TIMING_RASTER_INC')
    # Line standard is emitted inside the properties section but shipped on its
    # own so consumers can take it without the substantial property tables.
    line_standard = standalone(
        lines[line_standard_start:line_standard_end], 'TIMING_LINE_STANDARD_INC')
    properties = standalone(
        ['#include "timing-line-standard.inc"', '',
         *lines[properties_start:line_standard_start],
         *lines[line_standard_end:properties_end]],
        'TIMING_PROPERTIES_INC')
    general = standalone(
        ['#include "fp32x-scaling.inc"', '',
         *lines[line_range_start + 2:fast_start],
         *lines[fast_end:general_end]],
        'TIMING_PRESENTATION_INC')
    fast = standalone(
        ['#include "fp32x-scaling.inc"', '',
         *lines[fast_start:fast_end]],
        'TIMING_PRESENTATION_FAST_INC')
    sample_data = standalone(
        lines[sample_start:sample_end], 'TIMING_SAMPLE_DATA_INC')
    storage_data = standalone(
        lines[sample_end:storage_end], 'TIMING_STORAGE_DATA_INC')
    carrier_data = standalone(
        lines[carrier_start:field_start], 'TIMING_CARRIER_DATA_INC')
    field_data = standalone(
        lines[field_start:profile_data_end], 'TIMING_FIELD_RATE_INC')

    sources = {
        'timing-selection.inc': selection,
        'timing-raster.inc': raster,
        'timing-line-standard.inc': line_standard,
        'timing-properties.inc': properties,
        'timing-presentation-fast.inc': fast,
        'timing-presentation.inc': general,
        'timing-sample-data.inc': sample_data,
        'timing-storage-data.inc': storage_data,
        'timing-carrier-data.inc': carrier_data,
        'timing-field-rate.inc': field_data,
    }
    if include_reference:
        sources['timing-profile-reference.inc'] = standalone(
            reference_lines, 'TIMING_PROFILE_REFERENCE_INC')
    return complete, sources


def generate_timing_profiles(root, output_dir=None):
    """Read timing profiles and write the generated timing includes.

    Args:
        root: Repository root containing ``presetdata/timing-profiles.json``.
        output_dir: Destination directory; defaults to ``root/out/shaders/include``.

    Side effects:
        Creates the destination and writes the generated shader includes.
        Raises no source-validation exceptions when the timing document is valid.
    """
    root = Path(root)
    data = json.loads((root / 'presetdata' / 'timing-profiles.json').read_text(encoding='utf-8'))
    _, sources = generate_source_parts(data)
    output_dir = Path(output_dir) if output_dir is not None else root / 'out' / 'shaders' / 'include'
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, content in sources.items():
        (output_dir / name).write_text(content, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    generate_timing_profiles(Path(__file__).resolve().parent.parent)
