"""
Filename: colormatrixcalc.py
Ported from colormatrixcalc.R
"""

import numpy as np


def build_color_matrices(r_xyz, g_xyz, b_xyz, w_xyz):
    """Build the RGB/XYZ and sRGB conversion matrices."""
    sRGB = np.array([
        [0.4124, 0.3576, 0.1805],
        [0.2126, 0.7152, 0.0722],
        [0.0193, 0.1192, 0.9505]
    ])
    sRGB_inv = np.array([
        [ 3.2406, -1.5372, -0.4986],
        [-0.9689,  1.8758,  0.0415],
        [ 0.0557, -0.2040,  1.0570]
    ])

    w_XYZ = (1.0 / w_xyz[1]) * w_xyz
    A = np.column_stack((r_xyz, g_xyz, b_xyz))
    b = np.linalg.solve(A, w_XYZ)
    M = A @ np.diag(b)
    M_inv = np.linalg.inv(M)

    return M, M_inv, M_inv @ sRGB, sRGB_inv @ M


def calculate_color_matrices():
    """Calculate RGB to XYZ and other color matrices."""
    try:
        r_x = float(input("Enter red x coordinate: "))
        r_y = float(input("Enter red y coordinate: "))
        g_x = float(input("Enter green x coordinate: "))
        g_y = float(input("Enter green y coordinate: "))
        b_x = float(input("Enter blue x coordinate: "))
        b_y = float(input("Enter blue y coordinate: "))
        w_x = float(input("Enter white point x coordinate: "))
        w_y = float(input("Enter white point y coordinate: "))
    except ValueError as e:
        print(f"Error: Invalid input. {e}")
        return

    r_xyz = np.array([r_x, r_y, 1 - r_x - r_y])
    g_xyz = np.array([g_x, g_y, 1 - g_x - g_y])
    b_xyz = np.array([b_x, b_y, 1 - b_x - b_y])
    w_xyz = np.array([w_x, w_y, 1 - w_x - w_y])

    M, M_inv, sRGB_to_RGB, RGB_to_sRGB = build_color_matrices(
        r_xyz, g_xyz, b_xyz, w_xyz
    )

    print("RGB to XYZ Matrix")
    print(np.round(M, 5))
    print("XYZ to RGB Matrix")
    print(np.round(M_inv, 5))
    print("sRGB to RGB Matrix")
    print(np.round(sRGB_to_RGB, 5))
    print("RGB to sRGB Matrix")
    print(np.round(RGB_to_sRGB, 5))

if __name__ == "__main__":
    calculate_color_matrices()
