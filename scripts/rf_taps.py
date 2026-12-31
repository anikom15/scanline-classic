#
# Copyright (C) 2026 W. M. Martinez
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

"""Design the fixed per-region RF channel filter tables."""

import cmath
import math
from dataclasses import dataclass


HAMMING_TRANSITION = 3.3
CONSUMER_SHELF_OFFSET_MHZ = 0.15
TRACKING_SCALE = 0.02
MAX_TRACKING = 100.0 * TRACKING_SCALE
# Edge order is kept low: higher orders steepen the edges but raise pole Q,
# which spreads the causal response through passband group-delay dispersion.
# 55 dB per edge still leaves margin over the 40 dB truncated-rejection floor.
CHEB_PASS_DB = 0.5
CHEB_STOP_DB = 55.0
# A causal all-pass flattens group delay through the luma band only; the edges
# stay dispersed, so their ringing still trails the edge instead of leading it.
# The band ends these margins inside the vestige and upper passband edges.
CHEB_EQ_SECTIONS = 3
CHEB_EQ_VESTIGE_MARGIN_MHZ = 0.25
CHEB_EQ_UPPER_MARGIN_MHZ = 0.75
CHEB_EQ_POINTS = 33
CHEB_EQ_MAX_RADIUS = 0.9
_DESIGN_EPS = 1.0e-6


@dataclass(frozen=True)
class RfRegionSet:
    """One RF channel: half-gain edges and transition widths in MHz."""
    name: str
    upper: float
    upper_rolloff: float
    vestige: float
    vestige_rolloff: float


# Vestige widths follow ITU-R BT.470; its -20 dB points sit about 0.5 MHz past
# each vestige edge. The order defines the shader's IQ_RF_SET_* indices.
RF_REGION_SETS = (
    RfRegionSet('M_N', 4.2, 0.55, 0.75, 0.5),
    RfRegionSet('B_G', 5.0, 1.066, 0.75, 0.5),
    RfRegionSet('H', 5.0, 1.066, 1.25, 0.5),
    RfRegionSet('I', 5.5, 1.25, 1.25, 0.5),
    RfRegionSet('D_K', 6.0, 0.57, 0.75, 0.5),
)


def hamming_taps(rolloff_mhz, fs_mhz):
    """Return the odd Hamming tap count for a transition width in MHz."""
    return math.ceil(HAMMING_TRANSITION * fs_mhz / rolloff_mhz) | 1


def _hamming(n, taps):
    """Hamming window centered on tap zero; zero outside its support."""
    if abs(n) > 0.5 * (taps - 1):
        return 0.0
    span = max(taps - 1.0, 1.0)
    return 0.54 - 0.46 * math.cos(2.0 * math.pi * (n + 0.5 * span) / span)


def hamming_kernel(offset, region, fs_mhz, vsb):
    """Return ``(base, shelf)`` complex taps at an integer offset.

    The consumer kernel is ``base + tracking * shelf``; VSB has no shelf.
    The real parts are even in ``offset`` and the imaginary parts are odd.
    """
    upper = region.upper / fs_mhz
    vestige = region.vestige / fs_mhz
    shelf = vestige + CONSUMER_SHELF_OFFSET_MHZ / fs_mhz
    upper_taps = hamming_taps(region.upper_rolloff, fs_mhz)
    vestige_taps = hamming_taps(region.vestige_rolloff, fs_mhz)
    if offset == 0:
        if vsb:
            return complex(2.0 * upper, 0.0), 0j
        return complex(upper + vestige, 0.0), complex(upper - shelf, 0.0)
    wu = _hamming(offset, upper_taps)
    wv = _hamming(offset, vestige_taps)
    w = 2.0 * math.pi * offset
    if vsb:
        return complex(math.sin(upper * w) * wu / (math.pi * offset),
                       (math.cos(vestige * w) * wv - math.cos(upper * w) * wu) / (math.pi * offset)), 0j
    base = complex((math.sin(upper * w) * wu + math.sin(vestige * w) * wv) / w,
                   (math.cos(vestige * w) * wv - math.cos(upper * w) * wu) / w)
    boost = complex((math.sin(upper * w) * wu - math.sin(shelf * w) * wv) / w,
                    (math.cos(shelf * w) * wv - math.cos(upper * w) * wu) / w)
    return base, boost


def hamming_radius(fs_mhz):
    """Largest half-length over all region sets."""
    return max((hamming_taps(min(r.upper_rolloff, r.vestige_rolloff), fs_mhz) - 1) // 2
               for r in RF_REGION_SETS)


def hamming_tables(fs_mhz):
    """Return ``(radius, tables, shelf_gains)`` for the half kernels.

    ``tables[region][kind]`` lists ``(base, shelf)`` complex taps for offsets
    ``0..radius``; kinds are receiver, consumer transmitter, and VSB
    transmitter. Taps are divided by the untracked DC gain, so the consumer
    output is normalized by ``1 + tracking * shelf_gains[region]``.
    """
    radius = hamming_radius(fs_mhz)
    tables = []
    shelf_gains = []
    for region in RF_REGION_SETS:
        if not (0.0 < region.vestige < region.upper and
                min(region.upper_rolloff, region.vestige_rolloff) >= 0.25 and
                region.upper + 0.5 * region.upper_rolloff < 0.5 * fs_mhz):
            raise ValueError(f"Invalid RF region set {region.name}")
        kinds = []
        for vsb in (False, True):
            taps = [hamming_kernel(k, region, fs_mhz, vsb) for k in range(radius + 1)]
            gain = taps[0][0].real + 2.0 * sum(t[0].real for t in taps[1:])
            boost = taps[0][1].real + 2.0 * sum(t[1].real for t in taps[1:])
            if gain <= _DESIGN_EPS or gain + MAX_TRACKING * boost <= _DESIGN_EPS:
                raise ValueError(f"RF region set {region.name} has no carrier gain")
            kinds.append([(b / gain, s / gain) for b, s in taps])
            if not vsb:
                shelf_gains.append(boost / gain)
        consumer, vsb_taps = kinds
        receiver = [(b, 0j) for b, _ in consumer]
        tables.append((receiver, consumer, vsb_taps))
    return radius, tables, shelf_gains


def chebyshev_edge(rolloff_mhz, fs_mhz):
    """Design a real Chebyshev-II lowpass with edges around fs/4.

    Returns biquad ``(b0, b1, b2, a1, a2)`` sections, each DC-normalized.
    """
    pass_edge = math.tan(math.pi * (0.25 - 0.5 * rolloff_mhz / fs_mhz))
    stop_edge = math.tan(math.pi * (0.25 + 0.5 * rolloff_mhz / fs_mhz))
    stop_power = 10.0 ** (CHEB_STOP_DB / 10.0) - 1.0
    pass_power = 10.0 ** (CHEB_PASS_DB / 10.0) - 1.0
    v = math.acosh(math.sqrt(stop_power / pass_power))
    order = math.ceil(v / math.acosh(stop_edge / pass_edge))
    warp = pass_edge * math.cosh(v / order)
    mu = math.asinh(math.sqrt(stop_power)) / order
    sections = []
    for m in range(1 if order % 2 == 0 else 2, order, 2):
        theta = math.pi * m / (2.0 * order)
        analog_pole = -1.0 / complex(math.sinh(mu) * math.cos(theta), math.cosh(mu) * math.sin(theta))
        pole = (1.0 + warp * analog_pole) / (1.0 - warp * analog_pole)
        analog_zero = complex(0.0, 1.0 / math.sin(theta))
        zero = (1.0 + warp * analog_zero) / (1.0 - warp * analog_zero)
        a1 = -2.0 * pole.real
        a2 = abs(pole) ** 2
        b1 = -2.0 * zero.real
        gain = (1.0 + a1 + a2) / (2.0 + b1)
        sections.append((gain, gain * b1, gain, a1, a2))
    if order % 2:
        analog_pole = -1.0 / math.sinh(mu)
        pole = (1.0 + warp * analog_pole) / (1.0 - warp * analog_pole)
        gain = 0.5 * (1.0 - pole)
        sections.append((gain, gain, 0.0, -pole, 0.0))
    return sections


def _cascade_gain(sections, phase):
    """Response of a cascade at the carrier after modulation by ``phase``."""
    z = cmath.exp(1j * phase)
    gain = 1.0 + 0j
    for b0, b1, b2, a1, a2 in sections:
        gain *= (b0 + b1 * z + b2 * z * z) / (1.0 + a1 * z + a2 * z * z)
    return gain


def chebyshev_impulse(region, fs_mhz, length):
    """Return untracked and shelf impulse responses of the causal consumer filter.

    The band is two complex-modulated Chebyshev-II edges, normalized to unit
    carrier gain; tracking adds a one-pole upper-sideband shelf, so the full
    response is ``base + tracking * shelf``.
    """
    upper = chebyshev_edge(region.upper_rolloff, fs_mhz)
    lower = chebyshev_edge(region.vestige_rolloff, fs_mhz)
    upper_phase = 2.0 * math.pi * (region.upper / fs_mhz - 0.25)
    lower_phase = 2.0 * math.pi * (0.25 - region.vestige / fs_mhz)
    gain = _cascade_gain(upper, upper_phase) * _cascade_gain(lower, lower_phase)
    if abs(gain) <= _DESIGN_EPS:
        raise ValueError(f"RF region set {region.name} has no Chebyshev carrier gain")
    center = 0.5 * (region.upper + region.vestige + CONSUMER_SHELF_OFFSET_MHZ)
    shelf_pole = 0.45 * cmath.exp(2j * math.pi * center / fs_mhz)
    z = cmath.exp(-2j * math.pi * 0.85 * region.upper / fs_mhz)
    shelf_gain = (1.0 - shelf_pole * z) / (1.0 - z)

    states = [[0j, 0j] for _ in upper + lower]
    previous = highpass = 0j
    base, shelf = [], []
    for n in range(length):
        value = 1.0 + 0j if n == 0 else 0j
        for sections, phase, offset in ((upper, upper_phase, 0), (lower, lower_phase, len(upper))):
            rotation = cmath.exp(1j * phase * n)
            value *= rotation.conjugate()
            for i, (b0, b1, b2, a1, a2) in enumerate(sections):
                state = states[offset + i]
                output = b0 * value + state[0]
                state[0] = b1 * value - a1 * output + state[1]
                state[1] = b2 * value - a2 * output
                value = output
            value *= rotation
        highpass = value - previous + shelf_pole * highpass
        previous = value
        base.append(value / gain)
        shelf.append(shelf_gain * highpass / gain)
    return base, shelf


def equalizer_band(region):
    """Return the ``(low, high)`` baseband MHz range the all-pass flattens."""
    low = -(region.vestige - 0.5 * region.vestige_rolloff - CHEB_EQ_VESTIGE_MARGIN_MHZ)
    high = region.upper - 0.5 * region.upper_rolloff - CHEB_EQ_UPPER_MARGIN_MHZ
    return low, high


def group_delay(taps, omega, step=1.0e-4):
    """Group delay in samples of causal complex taps at ``omega``."""
    return -cmath.phase(response(taps, omega + step) / response(taps, omega - step)) / (2.0 * step)


def _allpass_delay(pole, omega):
    """Return the first-order all-pass group delay at angular frequency omega."""
    r = abs(pole)
    return (1.0 - r * r) / (1.0 - 2.0 * r * math.cos(omega - cmath.phase(pole)) + r * r)


def _solve(matrix, vector):
    """Solve a small dense linear system by Gaussian elimination."""
    n = len(vector)
    rows = [row[:] + [value] for row, value in zip(matrix, vector)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda i: abs(rows[i][col]))
        rows[col], rows[pivot] = rows[pivot], rows[col]
        for i in range(col + 1, n):
            factor = rows[i][col] / rows[col][col]
            for j in range(col, n + 1):
                rows[i][j] -= factor * rows[col][j]
    result = [0.0] * n
    for i in range(n - 1, -1, -1):
        result[i] = (rows[i][n] - sum(rows[i][j] * result[j] for j in range(i + 1, n))) / rows[i][i]
    return result


def chebyshev_equalizer(taps, region, fs_mhz):
    """Fit complex first-order all-pass poles that flatten the luma-band delay.

    Levenberg-Marquardt minimizes the spread of the total group delay over
    ``equalizer_band``; poles stay within ``CHEB_EQ_MAX_RADIUS``.
    """
    low, high = equalizer_band(region)
    if not low < high:
        raise ValueError(f"RF region set {region.name} has no equalizer band")
    omegas = [2.0 * math.pi * (low + (high - low) * i / (CHEB_EQ_POINTS - 1)) / fs_mhz
              for i in range(CHEB_EQ_POINTS)]
    delays = [group_delay(taps, w) for w in omegas]

    def poles(x):
        """Convert unconstrained optimizer values into bounded complex poles."""
        return [cmath.rect(CHEB_EQ_MAX_RADIUS / (1.0 + math.exp(-x[2 * i])), x[2 * i + 1])
                for i in range(CHEB_EQ_SECTIONS)]

    def residuals(x):
        """Measure each equalized delay's deviation from the mean."""
        total = [d + sum(_allpass_delay(p, w) for p in poles(x)) for d, w in zip(delays, omegas)]
        mean = sum(total) / len(total)
        return [t - mean for t in total]

    x = []
    for i in range(CHEB_EQ_SECTIONS):
        x += [0.5, omegas[0] + (omegas[-1] - omegas[0]) * (i + 0.5) / CHEB_EQ_SECTIONS]
    damping = 1.0e-3
    error = residuals(x)
    cost = sum(e * e for e in error)
    for _ in range(200):
        jacobian = []
        for k in range(len(x)):
            shifted = x[:]
            shifted[k] += 1.0e-6
            jacobian.append([(a - b) / 1.0e-6 for a, b in zip(residuals(shifted), error)])
        normal = [[sum(a * b for a, b in zip(jk, jl)) for jl in jacobian] for jk in jacobian]
        gradient = [sum(a * e for a, e in zip(jk, error)) for jk in jacobian]
        for k in range(len(x)):
            normal[k][k] *= 1.0 + damping
        trial = [v - d for v, d in zip(x, _solve(normal, gradient))]
        trial_error = residuals(trial)
        trial_cost = sum(e * e for e in trial_error)
        if trial_cost < cost:
            converged = cost - trial_cost < 1.0e-12 * (1.0 + cost)
            x, error, cost = trial, trial_error, trial_cost
            damping *= 0.3
            if converged:
                break
        else:
            damping *= 10.0
    return poles(x)


def apply_equalizer(taps, poles):
    """Filter causal taps through the all-pass poles with unit carrier gain."""
    for pole in poles:
        previous_in = previous_out = 0j
        output = []
        for value in taps:
            previous_out = -pole.conjugate() * value + previous_in + pole * previous_out
            previous_in = value
            output.append(previous_out)
        # A complex all-pass rotates the carrier; restore its real unit gain.
        rotation = (1.0 - pole) / (1.0 - pole.conjugate())
        taps = [value * rotation for value in output]
    return taps


def response(taps, omega):
    """DTFT of causal complex taps at ``omega`` radians per sample."""
    step = cmath.exp(-1j * omega)
    z = 1.0 + 0j
    total = 0j
    for tap in taps:
        total += tap * z
        z *= step
    return total


def stopband_peak(taps, region, fs_mhz, points=2048):
    """Largest stopband magnitude relative to the carrier response."""
    carrier = abs(response(taps, 0.0))
    low = -region.vestige - 0.5 * region.vestige_rolloff
    high = region.upper + 0.5 * region.upper_rolloff
    frequencies = [low, high] + [-0.5 * fs_mhz + fs_mhz * i / points for i in range(points)]
    return max(abs(response(taps, 2.0 * math.pi * f / fs_mhz)) / carrier
               for f in frequencies if f <= low or f >= high)


def chebyshev_tables(fs_mhz, threshold):
    """Return ``(length, tables)`` of truncated causal Chebyshev taps.

    Each region is truncated where the worst-case tracked tail's L1 norm falls
    below ``threshold``; all regions share the longest length. Raises
    ``ValueError`` when a truncated response misses ``threshold`` rejection.
    """
    long_length = 8192
    responses = []
    length = 1
    for region in RF_REGION_SETS:
        base, shelf = chebyshev_impulse(region, fs_mhz, long_length)
        # Equalize at the default 50% tracking; the shelf shares the all-pass.
        nominal = [b + 0.5 * MAX_TRACKING * s for b, s in zip(base[:1024], shelf[:1024])]
        poles = chebyshev_equalizer(nominal, region, fs_mhz)
        base, shelf = apply_equalizer(base, poles), apply_equalizer(shelf, poles)
        tail = 0.0
        cut = long_length
        for n in range(long_length - 1, -1, -1):
            tail += abs(base[n]) + MAX_TRACKING * abs(shelf[n])
            if tail > threshold:
                break
            cut = n
        if cut >= long_length:
            raise ValueError(f"RF region set {region.name} Chebyshev response does not decay")
        length = max(length, cut)
        responses.append((base, shelf))
    tables = []
    for region, (base, shelf) in zip(RF_REGION_SETS, responses):
        base, shelf = base[:length], shelf[:length]
        for tracking in (0.0, 0.5 * MAX_TRACKING, MAX_TRACKING):
            taps = [b + tracking * s for b, s in zip(base, shelf)]
            if stopband_peak(taps, region, fs_mhz) > threshold:
                raise ValueError(f"RF region set {region.name} Chebyshev rejection below threshold")
        tables.append(list(zip(base, shelf)))
    return length, tables


def _vec4(values):
    """Format four numerical coefficients as a GLSL vec4 constructor."""
    return 'vec4(' + ', '.join(f'{v:.9e}' for v in values) + ')'


def render_rf_taps(fs_hz, threshold):
    """Render RF table includes and return ``(sources, summary)``."""
    fs_mhz = fs_hz / 1.0e6
    radius, hamming, shelf_gains = hamming_tables(fs_mhz)
    cheb_length, cheb = chebyshev_tables(fs_mhz, threshold)
    lines = ['// Generated by scripts/generate_filter_taps.py; do not edit.',
             '#ifndef RF_TAPS_INC',
             '#define RF_TAPS_INC',
             f'const int IQ_RF_SETS = {len(RF_REGION_SETS)};']
    for index, region in enumerate(RF_REGION_SETS):
        lines.append(f'const int IQ_RF_SET_{region.name} = {index};  // '
                     f'{region.upper}/{region.upper_rolloff} MHz upper, '
                     f'{region.vestige}/{region.vestige_rolloff} MHz vestige')
    lines.append(f'const int IQ_RF_HALF_TAPS = {radius + 1};')
    lines.append(f'const float IQ_RF_TRACKING_SCALE = {TRACKING_SCALE!r};')
    lines.append('const float IQ_RF_SHELF_GAIN[IQ_RF_SETS] = float[]('
                 + ', '.join(f'{g:.9e}' for g in shelf_gains) + ');')
    # Per set: receiver, consumer, then VSB halves; xy is the base and zw the shelf.
    entries = [_vec4((b.real, b.imag, s.real, s.imag))
               for kinds in hamming for kind in kinds for b, s in kind]
    lines.append(f'const vec4 IQ_RF_TAPS[{len(entries)}] = vec4[](\n    '
                 + ',\n    '.join(entries) + ');')
    lines.append('#endif  // RF_TAPS_INC')
    cheb_lines = ['// Generated by scripts/generate_filter_taps.py; do not edit.',
                  '#ifndef RF_CHEB_TAPS_INC', '#define RF_CHEB_TAPS_INC',
                  f'const int RF_CHEB_TAPS = {cheb_length};']
    # Group delay of the real output at DC is Re(sum n h[n]) for unit carrier gain.
    delays = [f'vec2({sum(n * b.real for n, (b, _) in enumerate(taps)):.9e}, '
              f'{sum(n * s.real for n, (_, s) in enumerate(taps)):.9e})' for taps in cheb]
    cheb_lines.append(f'const vec2 RF_CHEB_DELAY[{len(delays)}] = vec2[](' + ', '.join(delays) + ');')
    entries = [_vec4((b.real, b.imag, s.real, s.imag)) for taps in cheb for b, s in taps]
    cheb_lines.append(f'const vec4 RF_CHEB_RESPONSE[{len(entries)}] = vec4[](\n    '
                      + ',\n    '.join(entries) + ');')
    cheb_lines.append('#endif  // RF_CHEB_TAPS_INC')
    summary = {'Hamming half taps': radius + 1, 'Chebyshev causal taps': cheb_length}
    return {'rf-taps.inc': '\n'.join(lines) + '\n',
            'rf-cheb-taps.inc': '\n'.join(cheb_lines) + '\n'}, summary
