#
# Copyright (C) 2026 W. M. Martinez
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

import hashlib
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shader_test_support import ROOT, shader_function


class PceLookupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shader = (ROOT / 'shaders' / 'special-pce.slang').read_text(encoding='utf-8')
        table = cls.shader.split('const uint PCE_LUT[512] = uint[](', 1)[1].split(');', 1)[0]
        cls.values = re.findall(r'0x([0-9a-f]{4})u', table)

    def test_table_matches_source(self):
        self.assertEqual(len(self.values), 512)
        digest = hashlib.sha256(''.join(self.values).encode('ascii')).hexdigest()
        self.assertEqual(digest, '8b864d4210895babbc7ec16ea8d74b65fa120d962fdedb8c3c2de676d8f5127b')

    def test_lookup_all_inputs_and_quantization_boundaries(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')
        table = ', '.join('0x' + value for value in self.values)
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using uint = unsigned int;
using std::floor;
float clamp(float x, float lo, float hi) { return std::max(lo, std::min(x, hi)); }
struct vec3 {
    float r, g, b;
    vec3(float x, float y, float z): r(x), g(y), b(z) {}
};
vec3 operator/(vec3 v, float d) { return {v.r/d, v.g/d, v.b/d}; }
const uint PCE_LUT[512] = {''' + table + r'''};
'''
        checks = r'''
void check(vec3 input, uint packed) {
    vec3 actual = pce_lookup(input);
    if (std::abs(actual.r - float(packed & 31u)/31.0f) > 1e-6f ||
        std::abs(actual.g - float((packed >> 10) & 31u)/31.0f) > 1e-6f ||
        std::abs(actual.b - float((packed >> 5) & 31u)/31.0f) > 1e-6f)
        throw std::runtime_error("incorrect PCE lookup");
}
int main() {
    for (uint g = 0; g < 8; ++g)
        for (uint r = 0; r < 8; ++r)
            for (uint b = 0; b < 8; ++b)
                check(vec3(r/7.0f, g/7.0f, b/7.0f), PCE_LUT[(g << 6) | (r << 3) | b]);
    for (uint n = 0; n < 7; ++n) {
        float boundary = (n + 0.5f)/7.0f;
        check(vec3(boundary - 0.00001f, 0, 0), PCE_LUT[n << 3]);
        check(vec3(boundary + 0.00001f, 0, 0), PCE_LUT[(n + 1) << 3]);
        check(vec3(0, boundary - 0.00001f, 0), PCE_LUT[n << 6]);
        check(vec3(0, boundary + 0.00001f, 0), PCE_LUT[(n + 1) << 6]);
        check(vec3(0, 0, boundary - 0.00001f), PCE_LUT[n]);
        check(vec3(0, 0, boundary + 0.00001f), PCE_LUT[n + 1]);
    }
    check(vec3(-1, 2, -1), PCE_LUT[7 << 6]);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'pce.cpp'
            executable = Path(temp) / 'pce'
            source.write_text(harness + shader_function(self.shader, 'vec3 pce_lookup(') + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)
