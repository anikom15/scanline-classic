float experiment_deskew_offset(float clocks, float nominal, float width, float stored)
{
    precise float line = roundEven(clocks / nominal);
    precise float remainder = fma(-line, nominal, clocks);
    precise float major = fma(line, width, -stored);
    precise float ratio = width / nominal;
    return fma(remainder, ratio, major);
}
