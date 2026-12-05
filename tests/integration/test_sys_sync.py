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

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shader_test_support import ROOT, shader_function


class SysSyncTests(unittest.TestCase):
    def test_sync_blanks_input_color_before_encoding(self):
        compiler = shutil.which('g++')
        if compiler is None:
            self.skipTest('g++ is required to exercise shader functions')

        shader = (ROOT / 'shaders' / 'sys-sync.slang').read_text(encoding='utf-8')
        fragment = shader.split('#pragma stage fragment', 1)[1]
        main = shader_function(fragment, 'void main()').replace('void main()', 'void render()')
        main = main.replace('config.OutputSize.xy', 'config.OutputSize.xy()')
        main = main.replace('sample_in.rgb', 'sample_in.rgb()')
        harness = r'''
#include <algorithm>
#include <cmath>
#include <stdexcept>
using std::ceil; using std::floor; using std::max;
float max(float a, double b) { return std::max(a, float(b)); }
struct vec2 {
    float x, y;
    vec2(float x = 0, float y = 0) : x(x), y(y) {}
};
vec2 operator*(vec2 a, vec2 b) { return vec2(a.x * b.x, a.y * b.y); }
struct vec3 {
    float r, g, b;
    vec3(float v) : r(v), g(v), b(v) {}
    vec3(float r, float g, float b) : r(r), g(g), b(b) {}
};
struct vec4 {
    float r, g, b, a;
    vec4(float v = 0) : r(v), g(v), b(v), a(v) {}
    vec4(float r, float g, float b, float a) : r(r), g(g), b(b), a(a) {}
    vec4(vec3 v, float a) : r(v.r), g(v.g), b(v.b), a(a) {}
    vec2 xy() const { return vec2(r, g); }
    vec3 rgb() const { return vec3(r, g, b); }
};
struct ivec2 { int x, y; };
struct {
    vec2 OriginalSize = vec2(80, 80);
    vec4 OutputSize = vec4(100, 100, 0, 0);
} config;
struct SyncState {
    float base_frame_width, frame_height, active_left_base, active_top;
    float active_source_height, clock_factor, clocks_per_line;
    float data_length, packed_width, texture_fits;
} vSyncState = {100, 100, 10, 10, 80, 1, 100, 10000, 100, 1};
vec2 vTexCoord, SyncDimensions(5, 3), raster;
vec4 vRasterPattern, FragColor;
ivec2 vRasterExceptions;
int TIMING_PROFILE_MODE = 1;
float SYS_SYNC_TYPE = 0;
const float BLANKING_APPROX_FRACTION = 0.07f;
vec4 fetch_source_texel(int, int) { return vec4(0.7f, 0.2f, 0.9f, 0.3f); }
vec2 raster_position(vec4, ivec2, float, double) { return raster; }
'''
        checks = r'''
void near(float actual, float expected) {
    if (std::abs(actual - expected) > 1e-5f) throw std::runtime_error("sync output mismatch");
}
void check(float mode, float x, float y, bool blanked, bool sync) {
    SYS_SYNC_TYPE = mode;
    raster = vec2(x, y);
    render();
    near(FragColor.r, blanked ? 0 : 0.7f);
    near(FragColor.g, blanked ? (sync && mode == 2 ? -0.4f : 0) : 0.2f);
    near(FragColor.b, blanked ? 0 : 0.9f);
    near(FragColor.a, sync ? (mode == 0 ? -0.4f : mode == 1 ? -1.4f : 0) : 0);
}
int main() {
    for (float mode : {0.0f, 1.0f, 2.0f}) {
        TIMING_PROFILE_MODE = 1;
        check(mode, 4, 20, true, true);
        check(mode, 20, 2, true, true);
        check(mode, 4, 2, true, false);
        check(mode, 5, 2, true, true);
        check(mode, 4, 3, true, true);
        check(mode, 5, 3, false, false);
        check(mode, 20, 20, false, false);
        TIMING_PROFILE_MODE = 0;
        check(mode, 6, 20, true, true);
        check(mode, 20, 6, true, true);
        check(mode, 6, 6, true, false);
        check(mode, 7, 6, true, true);
        check(mode, 6, 7, true, true);
        check(mode, 7, 7, false, false);
        check(mode, 20, 20, false, false);
    }
    vSyncState.texture_fits = 0;
    render();
    near(FragColor.r, 1); near(FragColor.g, 0); near(FragColor.b, 1); near(FragColor.a, 1);
}
'''
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'sys-sync.cpp'
            executable = Path(temp) / 'sys-sync-test'
            source.write_text(harness + main + checks, encoding='utf-8')
            subprocess.run([compiler, '-std=c++17', '-O0', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)
