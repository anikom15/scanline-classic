"""
Filename: phosphorweights.py
Ported from phosphorweights.R
"""

import numpy as np

def calculate_phosphor_weights():
    """Calculate luminance weights based on phosphor coordinates."""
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

    # b = 1 / w_xyz[2] * w_xyz
    # In the R script, w_xyz[2] is the 3rd element (index 2)
    # Note: R is 1-indexed, Python is 0-indexed.
    # R: w_xyz[2] -> Python: w_xyz[2] (which is the 3rd element)
    # Wait, in R, w_xyz[2] is the 2nd element. 
    # Let's re-examine the R script.
    # r_xyz <- c(r_x, r_y, 1 - r_x - r_y)
    # ...
    # b <- 1 / w_xyz[2] * w_xyz
    # In R:
    # w_xyz[1] = w_x
    # w_xyz[2] = w_y
    # w_xyz[3] = 1 - w_x - w_y
    # So b <- 1 / w_y * [w_x, w_y, 1 - w_x - w_y]
    
    # Correcting for Python 0-indexing:
    # w_xyz[1] is w_y.
    b_vec = (1.0 / w_xyz[1]) * w_xyz
    
    A = np.column_stack((r_xyz, g_xyz, b_xyz))
    x = np.linalg.solve(A, b_vec)

    Y = np.array([r_y, g_y, b_y]) * x
    
    print(f"Luminance Weights")
    print(f"Red:   {Y[0]:.6f}")
    print(f"Green: {Y[1]:.6f}")
    print(f"Blue:  {Y[2]:.6f}")

if __name__ == "__main__":
    calculate_phosphor_weights()
