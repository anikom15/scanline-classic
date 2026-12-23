#ifndef P64_REAL_INC
#define P64_REAL_INC

// Software binary64 value stored as two 32-bit words; `lo` contains bits 0-31
// and `hi` contains bits 32-63, including the sign and exponent.
struct P64Real {
    uint lo;
    uint hi;
};

// Constructs a value from its binary64 encoding.
//
// Parameters:
//   - `lo`: bits 0-31 of the encoding
//   - `hi`: bits 32-63 of the encoding
//
// Returns: the encoded `P64Real` value
P64Real p64_real_from_bits(uint lo, uint hi)
{
    return P64Real(lo, hi);
}

// Converts an unsigned 32-bit integer exactly to binary64.
//
// Parameters:
//   - `value`: unsigned integer to convert
//
// Returns: the exact nonnegative binary64 representation
P64Real p64_real_from_u32(uint value)
{
    if (value == 0u)
        return P64Real(0u, 0u);

    uint exponent = uint(findMSB(value));
    uint residual = value ^ (1u << exponent);
    uint fraction_low;
    uint fraction_high;
    int shift = 52 - int(exponent);
    if (shift >= 32) {
        fraction_low = 0u;
        fraction_high = residual << uint(shift - 32);
    } else {
        fraction_low = residual << uint(shift);
        fraction_high = residual >> uint(32 - shift);
    }
    return P64Real(
        fraction_low,
        (uint(1023 + int(exponent)) << 20u) | (fraction_high & 0x000fffffu)
    );
}

// Tests whether a value is a NaN.
//
// Parameters:
//   - `value`: value to classify
//
// Returns: true for any binary64 NaN encoding
bool p64_real_is_nan(P64Real value)
{
    return (value.hi & 0x7ff00000u) == 0x7ff00000u
        && ((value.hi & 0x000fffffu) != 0u || value.lo != 0u);
}

// Tests whether a value is positive or negative infinity.
//
// Parameters:
//   - `value`: value to classify
//
// Returns: true for either infinity encoding
bool p64_real_is_inf(P64Real value)
{
    return (value.hi & 0x7fffffffu) == 0x7ff00000u && value.lo == 0u;
}

// Tests whether a value is finite.
//
// Parameters:
//   - `value`: value to classify
//
// Returns: true for finite values, including signed zero and subnormals
bool p64_real_is_finite(P64Real value)
{
    return (value.hi & 0x7ff00000u) != 0x7ff00000u;
}

// Tests whether a value is either signed zero.
//
// Parameters:
//   - `value`: value to classify
//
// Returns: true when all magnitude bits are zero, regardless of sign
bool p64_real_is_zero(P64Real value)
{
    return (value.hi & 0x7fffffffu) == 0u && value.lo == 0u;
}

// Tests binary64 equality; NaNs are unequal and signed zeros compare equal.
//
// Parameters:
//   - `left`: first value
//   - `right`: second value
//
// Returns: true when the operands compare equal
bool p64_real_eq(P64Real left, P64Real right)
{
    if (p64_real_is_nan(left) || p64_real_is_nan(right))
        return false;

    return (p64_real_is_zero(left) && p64_real_is_zero(right))
        || (left.lo == right.lo && left.hi == right.hi);
}

// Tests the ordered less-than relation; comparisons with NaN are false.
//
// Parameters:
//   - `left`: value to compare
//   - `right`: comparison bound
//
// Returns: true when `left` is less than `right`
bool p64_real_lt(P64Real left, P64Real right)
{
    if (p64_real_is_nan(left) || p64_real_is_nan(right) || p64_real_eq(left, right))
        return false;

    bool left_negative = (left.hi & 0x80000000u) != 0u;
    bool right_negative = (right.hi & 0x80000000u) != 0u;
    if (left_negative != right_negative)
        return left_negative;

    uint left_magnitude = left.hi & 0x7fffffffu;
    uint right_magnitude = right.hi & 0x7fffffffu;
    bool magnitude_less = left_magnitude < right_magnitude
        || (left_magnitude == right_magnitude && left.lo < right.lo);
    bool magnitude_greater = left_magnitude > right_magnitude
        || (left_magnitude == right_magnitude && left.lo > right.lo);
    return left_negative ? magnitude_greater : magnitude_less;
}

// Tests the ordered less-than-or-equal relation.
//
// Parameters:
//   - `left`: value to compare
//   - `right`: comparison bound
//
// Returns: true when `left` is less than or equal to `right`
bool p64_real_le(P64Real left, P64Real right)
{
    return p64_real_eq(left, right) || p64_real_lt(left, right);
}

// Tests the ordered greater-than relation; comparisons with NaN are false.
//
// Parameters:
//   - `left`: value to compare
//   - `right`: comparison bound
//
// Returns: true when `left` is greater than `right`
bool p64_real_gt(P64Real left, P64Real right)
{
    return p64_real_lt(right, left);
}

// Tests the ordered greater-than-or-equal relation.
//
// Parameters:
//   - `left`: value to compare
//   - `right`: comparison bound
//
// Returns: true when `left` is greater than or equal to `right`
bool p64_real_ge(P64Real left, P64Real right)
{
    return p64_real_eq(left, right) || p64_real_gt(left, right);
}

// Shifts a two-word value right while jamming discarded nonzero bits into bit 0.
//
// Parameters:
//   - `value`: unsigned two-word value to shift
//   - `shift`: number of bit positions; nonpositive values leave `value` unchanged
//
// Returns: the shifted value with a sticky bit in bit 0 when any bits were lost
P64Real p64_real_shift_right_jam(P64Real value, int shift)
{
    if (shift <= 0)
        return value;

    uint low;
    uint high;
    bool lost;
    if (shift < 32) {
        uint count = uint(shift);
        low = (value.lo >> count) | (value.hi << uint(32 - shift));
        high = value.hi >> count;
        lost = (value.lo << uint(32 - shift)) != 0u;
    } else if (shift == 32) {
        low = value.hi;
        high = 0u;
        lost = value.lo != 0u;
    } else if (shift < 64) {
        uint count = uint(shift - 32);
        low = value.hi >> count;
        high = 0u;
        lost = value.lo != 0u || (value.hi << uint(32 - count)) != 0u;
    } else {
        low = 0u;
        high = 0u;
        lost = value.lo != 0u || value.hi != 0u;
    }

    return P64Real(low | (lost ? 1u : 0u), high);
}

// Shifts a two-word value left by one bit.
//
// Parameters:
//   - `value`: unsigned two-word value to shift
//
// Returns: the low 64 bits of the shifted value
P64Real p64_real_shift_left_one(P64Real value)
{
    return P64Real(value.lo << 1u, (value.hi << 1u) | (value.lo >> 31u));
}

// Reads one 32-bit word of an unsigned 128-bit product.
//
// Parameters:
//   - `product`: four-word value, least-significant word first
//   - `word_index`: zero-based word index
//
// Returns: the requested word, or zero when the index is outside [0, 3]
uint p64_real_product_word(uvec4 product, int word_index)
{
    if (word_index < 0 || word_index >= 4)
        return 0u;
    return product[word_index];
}

// Reads one bit of an unsigned 128-bit product.
//
// Parameters:
//   - `product`: four-word value, least-significant word first
//   - `bit_index`: zero-based bit index
//
// Returns: the requested bit, or zero when the index is outside [0, 127]
uint p64_real_product_bit(uvec4 product, int bit_index)
{
    if (bit_index < 0 || bit_index >= 128)
        return 0u;
    return (p64_real_product_word(product, bit_index / 32)
        >> uint(bit_index % 32)) & 1u;
}

// Returns the low word of a right-shifted unsigned 128-bit product.
//
// Parameters:
//   - `product`: four-word value, least-significant word first
//   - `shift`: nonnegative bit count
//
// Returns: the low 32 bits of `product >> shift`, or zero for shifts at least 128
uint p64_real_product_shift_right_low(uvec4 product, int shift)
{
    if (shift <= 0)
        return product.x;

    int word_index = shift / 32;
    if (word_index >= 4)
        return 0u;
    int bit_shift = shift % 32;
    uint result = p64_real_product_word(product, word_index) >> uint(bit_shift);
    if (bit_shift != 0)
        result |= p64_real_product_word(product, word_index + 1)
            << uint(32 - bit_shift);
    return result;
}

// Tests whether any of the least-significant product bits are set.
//
// Parameters:
//   - `product`: four-word value, least-significant word first
//   - `bit_count`: number of low bits to inspect
//
// Returns: true if any inspected bit is set; nonpositive counts return false
bool p64_real_product_any_low_bits(uvec4 product, int bit_count)
{
    if (bit_count <= 0)
        return false;
    if (bit_count >= 128)
        return any(notEqual(product, uvec4(0u)));

    int full_words = bit_count / 32;
    for (int i = 0; i < full_words; ++i) {
        if (p64_real_product_word(product, i) != 0u)
            return true;
    }
    int remaining_bits = bit_count % 32;
    return remaining_bits != 0
        && (p64_real_product_word(product, full_words)
            & ((1u << uint(remaining_bits)) - 1u)) != 0u;
}

// Adds two unsigned two-word values.
//
// Parameters:
//   - `left`: first addend
//   - `right`: second addend
//
// Returns: the low 64 bits of the sum
P64Real p64_real_add_words(P64Real left, P64Real right)
{
    uint low = left.lo + right.lo;
    uint carry = low < left.lo ? 1u : 0u;
    return P64Real(low, left.hi + right.hi + carry);
}

// Subtracts unsigned two-word values; callers must provide `left >= right`.
//
// Parameters:
//   - `left`: minuend, not smaller than `right`
//   - `right`: subtrahend
//
// Returns: the two-word difference
P64Real p64_real_sub_words(P64Real left, P64Real right)
{
    uint borrow = left.lo < right.lo ? 1u : 0u;
    return P64Real(left.lo - right.lo, left.hi - right.hi - borrow);
}

// Compares two unsigned two-word values.
//
// Parameters:
//   - `left`: first value
//   - `right`: second value
//
// Returns: true when `left` is greater than or equal to `right`
bool p64_real_words_greater_equal(P64Real left, P64Real right)
{
    return left.hi > right.hi || (left.hi == right.hi && left.lo >= right.lo);
}

// Emits one quotient bit from a normalized long-division remainder.
//
// Parameters:
//   - `remainder`: in/out remainder, initially less than `divisor`
//   - `divisor`: positive unsigned significand
//
// Returns: the next quotient bit; the updated remainder remains less than divisor
uint p64_real_division_step(inout P64Real remainder, P64Real divisor)
{
    remainder = p64_real_shift_left_one(remainder);
    if (!p64_real_words_greater_equal(remainder, divisor))
        return 0u;
    remainder = p64_real_sub_words(remainder, divisor);
    return 1u;
}

// Forms the integer significand of a binary64 value.
//
// Parameters:
//   - `value`: encoded value supplying the fraction bits
//   - `exponent`: raw 11-bit binary64 exponent field
//
// Returns: the 53-bit significand; the implicit leading bit is omitted for subnormals
P64Real p64_real_significand(P64Real value, uint exponent)
{
    uint high = value.hi & 0x000fffffu;
    if (exponent != 0u)
        high |= 0x00100000u;
    return P64Real(value.lo, high);
}

// Compares the magnitudes of non-NaN binary64 values.
//
// Parameters:
//   - `left`: first value
//   - `right`: second value
//
// Returns: true when `left` has the greater magnitude; sign bits are ignored
bool p64_real_magnitude_greater(P64Real left, P64Real right)
{
    uint left_exponent = (left.hi >> 20u) & 0x7ffu;
    uint right_exponent = (right.hi >> 20u) & 0x7ffu;
    if (left_exponent != right_exponent)
        return left_exponent > right_exponent;
    uint left_high = left.hi & 0x000fffffu;
    uint right_high = right.hi & 0x000fffffu;
    return left_high > right_high || (left_high == right_high && left.lo > right.lo);
}

// Multiplies binary64 values and rounds once to nearest, ties-to-even.
//
// Parameters:
//   - `left`: first factor
//   - `right`: second factor
//
// Returns: the rounded product with signed-zero, infinity, NaN, underflow and
//   overflow handling; NaN results use a canonical quiet-NaN encoding
P64Real p64_real_mul(P64Real left, P64Real right)
{
    bool negative = ((left.hi ^ right.hi) & 0x80000000u) != 0u;
    bool left_nan = p64_real_is_nan(left);
    bool right_nan = p64_real_is_nan(right);
    if (left_nan || right_nan)
        return P64Real(0u, 0x7ff80000u);

    bool left_zero = p64_real_is_zero(left);
    bool right_zero = p64_real_is_zero(right);
    bool left_inf = p64_real_is_inf(left);
    bool right_inf = p64_real_is_inf(right);
    if ((left_inf && right_zero) || (right_inf && left_zero))
        return P64Real(0u, 0x7ff80000u);
    if (left_inf || right_inf)
        return P64Real(0u, (negative ? 0x80000000u : 0u) | 0x7ff00000u);
    if (left_zero || right_zero)
        return P64Real(0u, negative ? 0x80000000u : 0u);

    uint left_exponent_bits = (left.hi >> 20u) & 0x7ffu;
    uint right_exponent_bits = (right.hi >> 20u) & 0x7ffu;
    int left_exponent = left_exponent_bits == 0u
        ? -1022 : int(left_exponent_bits) - 1023;
    int right_exponent = right_exponent_bits == 0u
        ? -1022 : int(right_exponent_bits) - 1023;
    P64Real left_significand = p64_real_significand(left, left_exponent_bits);
    P64Real right_significand = p64_real_significand(right, right_exponent_bits);
    while ((left_significand.hi & 0x00100000u) == 0u) {
        left_significand = p64_real_shift_left_one(left_significand);
        --left_exponent;
    }
    while ((right_significand.hi & 0x00100000u) == 0u) {
        right_significand = p64_real_shift_left_one(right_significand);
        --right_exponent;
    }

    uint left_limbs[4];
    uint right_limbs[4];
    left_limbs[0] = left_significand.lo & 0xffffu;
    left_limbs[1] = left_significand.lo >> 16u;
    left_limbs[2] = left_significand.hi & 0xffffu;
    left_limbs[3] = left_significand.hi >> 16u;
    right_limbs[0] = right_significand.lo & 0xffffu;
    right_limbs[1] = right_significand.lo >> 16u;
    right_limbs[2] = right_significand.hi & 0xffffu;
    right_limbs[3] = right_significand.hi >> 16u;

    uint product_limbs[8];
    for (int i = 0; i < 8; ++i)
        product_limbs[i] = 0u;
    for (int i = 0; i < 4; ++i) {
        uint carry = 0u;
        for (int j = 0; j < 4; ++j) {
            int index = i + j;
            uint partial = left_limbs[i] * right_limbs[j]
                + product_limbs[index] + carry;
            product_limbs[index] = partial & 0xffffu;
            carry = partial >> 16u;
        }
        int index = i + 4;
        while (carry != 0u && index < 8) {
            uint partial = product_limbs[index] + carry;
            product_limbs[index] = partial & 0xffffu;
            carry = partial >> 16u;
            ++index;
        }
    }

    uvec4 product = uvec4(
        product_limbs[0] | (product_limbs[1] << 16u),
        product_limbs[2] | (product_limbs[3] << 16u),
        product_limbs[4] | (product_limbs[5] << 16u),
        product_limbs[6] | (product_limbs[7] << 16u)
    );
    int top_bit = 96 + findMSB(product.w);
    int exponent = left_exponent + right_exponent + top_bit - 104;
    int significand_shift = top_bit - 52;
    uint rounded_low = p64_real_product_shift_right_low(product, significand_shift);
    uint rounded_high = p64_real_product_shift_right_low(product, significand_shift + 32)
        & 0x001fffffu;
    bool guard = p64_real_product_bit(product, significand_shift - 1) != 0u;
    bool sticky = p64_real_product_any_low_bits(product, significand_shift - 1);
    if (guard && (sticky || (rounded_low & 1u) != 0u)) {
        ++rounded_low;
        if (rounded_low == 0u)
            ++rounded_high;
    }

    if (exponent >= -1022) {
        if ((rounded_high & 0x00200000u) != 0u) {
            rounded_low = (rounded_low >> 1u) | (rounded_high << 31u);
            rounded_high >>= 1u;
            ++exponent;
        }
        if (exponent > 1023)
            return P64Real(0u, (negative ? 0x80000000u : 0u) | 0x7ff00000u);
        return P64Real(
            rounded_low,
            (negative ? 0x80000000u : 0u)
                | (uint(exponent + 1023) << 20u)
                | (rounded_high & 0x000fffffu)
        );
    }

    int subnormal_shift = -left_exponent - right_exponent - 970;
    rounded_low = p64_real_product_shift_right_low(product, subnormal_shift);
    rounded_high = p64_real_product_shift_right_low(product, subnormal_shift + 32)
        & 0x001fffffu;
    guard = p64_real_product_bit(product, subnormal_shift - 1) != 0u;
    sticky = p64_real_product_any_low_bits(product, subnormal_shift - 1);
    if (guard && (sticky || (rounded_low & 1u) != 0u)) {
        ++rounded_low;
        if (rounded_low == 0u)
            ++rounded_high;
    }
    if ((rounded_high & 0x00100000u) != 0u)
        return P64Real(0u, (negative ? 0x80000000u : 0u) | 0x00100000u);
    return P64Real(rounded_low, (negative ? 0x80000000u : 0u) | rounded_high);
}

// Divides binary64 values with bounded significand long division.
//
// Parameters:
//   - `left`: dividend
//   - `right`: divisor
//
// Returns: the quotient rounded to nearest, ties-to-even, with signed-zero,
//   infinity, NaN, underflow and overflow handling
P64Real p64_real_div(P64Real left, P64Real right)
{
    bool negative = ((left.hi ^ right.hi) & 0x80000000u) != 0u;
    bool left_nan = p64_real_is_nan(left);
    bool right_nan = p64_real_is_nan(right);
    if (left_nan || right_nan)
        return P64Real(0u, 0x7ff80000u);

    bool left_zero = p64_real_is_zero(left);
    bool right_zero = p64_real_is_zero(right);
    bool left_inf = p64_real_is_inf(left);
    bool right_inf = p64_real_is_inf(right);
    if ((left_inf && right_inf) || (left_zero && right_zero))
        return P64Real(0u, 0x7ff80000u);
    if (left_inf || right_zero)
        return P64Real(0u, (negative ? 0x80000000u : 0u) | 0x7ff00000u);
    if (right_inf || left_zero)
        return P64Real(0u, negative ? 0x80000000u : 0u);

    uint left_exponent_bits = (left.hi >> 20u) & 0x7ffu;
    uint right_exponent_bits = (right.hi >> 20u) & 0x7ffu;
    int exponent = (left_exponent_bits == 0u
        ? -1022 : int(left_exponent_bits) - 1023)
        - (right_exponent_bits == 0u
            ? -1022 : int(right_exponent_bits) - 1023);
    P64Real dividend = p64_real_significand(left, left_exponent_bits);
    P64Real divisor = p64_real_significand(right, right_exponent_bits);
    while ((dividend.hi & 0x00100000u) == 0u) {
        dividend = p64_real_shift_left_one(dividend);
        --exponent;
    }
    while ((divisor.hi & 0x00100000u) == 0u) {
        divisor = p64_real_shift_left_one(divisor);
        ++exponent;
    }
    if (!p64_real_words_greater_equal(dividend, divisor)) {
        dividend = p64_real_shift_left_one(dividend);
        --exponent;
    }

    P64Real remainder = p64_real_sub_words(dividend, divisor);
    uint quotient_low = 0u;
    uint quotient_high = 0u;
    bool guard;
    bool sticky;

    if (exponent >= -1022) {
        for (int i = 0; i < 52; ++i) {
            uint carry = quotient_low >> 31u;
            quotient_low = (quotient_low << 1u) | p64_real_division_step(remainder, divisor);
            quotient_high = (quotient_high << 1u) | carry;
        }
        quotient_high |= 0x00100000u;
        guard = p64_real_division_step(remainder, divisor) != 0u;
        sticky = remainder.lo != 0u || remainder.hi != 0u;
        if (guard && (sticky || (quotient_low & 1u) != 0u)) {
            ++quotient_low;
            if (quotient_low == 0u)
                ++quotient_high;
        }
        if ((quotient_high & 0x00200000u) != 0u) {
            quotient_low = (quotient_low >> 1u) | (quotient_high << 31u);
            quotient_high >>= 1u;
            ++exponent;
        }
        if (exponent > 1023)
            return P64Real(0u, (negative ? 0x80000000u : 0u) | 0x7ff00000u);
        return P64Real(
            quotient_low,
            (negative ? 0x80000000u : 0u)
                | (uint(exponent + 1023) << 20u)
                | (quotient_high & 0x000fffffu)
        );
    }

    int subnormal_shift = -1022 - exponent;
    if (subnormal_shift >= 53) {
        if (subnormal_shift == 53 && (remainder.lo != 0u || remainder.hi != 0u))
            return P64Real(1u, negative ? 0x80000000u : 0u);
        return P64Real(0u, negative ? 0x80000000u : 0u);
    }

    int fraction_bits = 52 - subnormal_shift;
    for (int i = 0; i < fraction_bits; ++i) {
        uint carry = quotient_low >> 31u;
        quotient_low = (quotient_low << 1u) | p64_real_division_step(remainder, divisor);
        quotient_high = (quotient_high << 1u) | carry;
    }
    if (fraction_bits < 32)
        quotient_low |= 1u << uint(fraction_bits);
    else
        quotient_high |= 1u << uint(fraction_bits - 32);
    guard = p64_real_division_step(remainder, divisor) != 0u;
    sticky = remainder.lo != 0u || remainder.hi != 0u;
    if (guard && (sticky || (quotient_low & 1u) != 0u)) {
        ++quotient_low;
        if (quotient_low == 0u)
            ++quotient_high;
    }
    if ((quotient_high & 0x00100000u) != 0u)
        return P64Real(0u, (negative ? 0x80000000u : 0u) | 0x00100000u);
    return P64Real(quotient_low, (negative ? 0x80000000u : 0u) | quotient_high);
}

// Adds binary64 values using round-to-nearest, ties-to-even.
//
// Parameters:
//   - `left`: first addend
//   - `right`: second addend
//
// Returns: the rounded sum, including IEEE-style zero and infinity handling;
//   NaN results use a canonical quiet-NaN encoding
P64Real p64_real_add(P64Real left, P64Real right)
{
    bool left_nan = p64_real_is_nan(left);
    bool right_nan = p64_real_is_nan(right);
    if (left_nan || right_nan)
        return P64Real(0u, 0x7ff80000u);

    bool left_inf = p64_real_is_inf(left);
    bool right_inf = p64_real_is_inf(right);
    bool left_negative = (left.hi & 0x80000000u) != 0u;
    bool right_negative = (right.hi & 0x80000000u) != 0u;
    if (left_inf || right_inf) {
        if (left_inf && right_inf && left_negative != right_negative)
            return P64Real(0u, 0x7ff80000u);
        return left_inf ? left : right;
    }

    bool left_zero = p64_real_is_zero(left);
    bool right_zero = p64_real_is_zero(right);
    if (left_zero && right_zero)
        return P64Real(0u, left_negative && right_negative ? 0x80000000u : 0u);
    if (left_zero)
        return right;
    if (right_zero)
        return left;

    P64Real larger = left;
    P64Real smaller = right;
    if (!p64_real_magnitude_greater(left, right)) {
        larger = right;
        smaller = left;
    }

    uint larger_exponent = (larger.hi >> 20u) & 0x7ffu;
    uint smaller_exponent = (smaller.hi >> 20u) & 0x7ffu;
    uint exponent = max(larger_exponent, 1u);
    int exponent_distance = int(exponent) - int(max(smaller_exponent, 1u));
    P64Real larger_significand = p64_real_significand(larger, larger_exponent);
    P64Real smaller_significand = p64_real_significand(smaller, smaller_exponent);
    P64Real larger_extended = P64Real(
        larger_significand.lo << 3u,
        (larger_significand.hi << 3u) | (larger_significand.lo >> 29u)
    );
    P64Real smaller_extended = P64Real(
        smaller_significand.lo << 3u,
        (smaller_significand.hi << 3u) | (smaller_significand.lo >> 29u)
    );
    smaller_extended = p64_real_shift_right_jam(smaller_extended, exponent_distance);

    bool result_negative = (larger.hi & 0x80000000u) != 0u;
    bool same_sign = left_negative == right_negative;
    P64Real extended = same_sign
        ? p64_real_add_words(larger_extended, smaller_extended)
        : p64_real_sub_words(larger_extended, smaller_extended);
    if (extended.lo == 0u && extended.hi == 0u)
        return P64Real(0u, 0u);

    if (same_sign && (extended.hi & 0x01000000u) != 0u) {
        extended = p64_real_shift_right_jam(extended, 1);
        ++exponent;
    } else if (!same_sign) {
        while (exponent > 1u && (extended.hi & 0x00800000u) == 0u) {
            extended = p64_real_shift_left_one(extended);
            --exponent;
        }
    }

    uint rounded_low = (extended.lo >> 3u) | (extended.hi << 29u);
    uint rounded_high = extended.hi >> 3u;
    bool guard = (extended.lo & 4u) != 0u;
    bool round_or_sticky = (extended.lo & 3u) != 0u;
    if (guard && (round_or_sticky || (rounded_low & 1u) != 0u)) {
        ++rounded_low;
        if (rounded_low == 0u)
            ++rounded_high;
    }
    if ((rounded_high & 0x00200000u) != 0u) {
        rounded_low = (rounded_low >> 1u) | (rounded_high << 31u);
        rounded_high >>= 1u;
        ++exponent;
    }

    if (exponent >= 0x7ffu)
        return P64Real(0u, (result_negative ? 0x80000000u : 0u) | 0x7ff00000u);
    uint encoded_exponent = (rounded_high & 0x00100000u) != 0u ? exponent : 0u;
    return P64Real(
        rounded_low,
        (result_negative ? 0x80000000u : 0u)
            | (encoded_exponent << 20u)
            | (rounded_high & 0x000fffffu)
    );
}

// Subtracts binary64 values using round-to-nearest, ties-to-even.
//
// Parameters:
//   - `left`: minuend
//   - `right`: subtrahend
//
// Returns: the rounded difference; NaN results use a canonical quiet-NaN encoding
P64Real p64_real_sub(P64Real left, P64Real right)
{
    right.hi ^= 0x80000000u;
    return p64_real_add(left, right);
}

// Promotes a binary32 value exactly to the software binary64 representation.
//
// Parameters:
//   - `value`: binary32 input
//
// Returns: its binary64 encoding; NaNs are converted to a quiet NaN
P64Real p64_real_from_f32(float value)
{
    uint bits = floatBitsToUint(value);
    uint sign = bits & 0x80000000u;
    uint exponent = (bits >> 23u) & 0xffu;
    uint fraction = bits & 0x007fffffu;

    if (exponent == 0xffu) {
        if (fraction == 0u)
            return P64Real(0u, sign | 0x7ff00000u);
        return P64Real(0u, sign | 0x7ff80000u);
    }
    if (exponent != 0u)
        return P64Real(fraction << 29u, sign | ((exponent + 896u) << 20u) | (fraction >> 3u));
    if (fraction == 0u)
        return P64Real(0u, sign);

    int leading_bit = findMSB(fraction);
    uint residual = fraction ^ (1u << uint(leading_bit));
    int fraction_shift = 52 - leading_bit;
    uint fraction_lo;
    uint fraction_hi;
    if (fraction_shift >= 32) {
        fraction_lo = 0u;
        fraction_hi = residual << uint(fraction_shift - 32);
    } else {
        fraction_lo = residual << uint(fraction_shift);
        fraction_hi = residual >> uint(32 - fraction_shift);
    }
    uint double_exponent = uint(leading_bit + 874);
    return P64Real(fraction_lo, sign | (double_exponent << 20u) | (fraction_hi & 0x000fffffu));
}

// Extracts one bit from an unsigned two-word value.
//
// Parameters:
//   - `value`: source value
//   - `bit_index`: zero-based bit index in [0, 63]
//
// Returns: the selected bit; indices at least 64 return zero
uint p64_real_bit(P64Real value, int bit_index)
{
    if (bit_index < 32)
        return (value.lo >> uint(bit_index)) & 1u;
    if (bit_index < 64)
        return (value.hi >> uint(bit_index - 32)) & 1u;
    return 0u;
}

// Tests whether any of the least-significant `bit_count` bits are set.
//
// Parameters:
//   - `value`: source value
//   - `bit_count`: number of low bits to inspect
//
// Returns: true if any inspected bit is set; nonpositive counts return false
bool p64_real_any_low_bits(P64Real value, int bit_count)
{
    if (bit_count <= 0)
        return false;
    if (bit_count < 32)
        return (value.lo & ((1u << uint(bit_count)) - 1u)) != 0u;
    if (bit_count == 32)
        return value.lo != 0u;
    if (bit_count < 64)
        return value.lo != 0u
            || (value.hi & ((1u << uint(bit_count - 32)) - 1u)) != 0u;
    return value.lo != 0u || value.hi != 0u;
}

// Truncates finite values toward zero and reports whether fractional bits were removed.
//
// Parameters:
//   - `value`: value to truncate
//   - `has_fraction`: output flag set when truncation discards nonzero fractional bits
//
// Returns: the truncated value; non-finite values are returned unchanged
P64Real p64_real_truncate(P64Real value, out bool has_fraction)
{
    has_fraction = false;
    uint exponent_bits = (value.hi >> 20u) & 0x7ffu;
    if (exponent_bits == 0x7ffu)
        return value;

    int exponent = int(exponent_bits) - 1023;
    if (exponent < 0) {
        has_fraction = !p64_real_is_zero(value);
        return P64Real(0u, value.hi & 0x80000000u);
    }
    if (exponent >= 52)
        return value;

    int fractional_bits = 52 - exponent;
    has_fraction = p64_real_any_low_bits(value, fractional_bits);
    P64Real truncated = value;
    if (fractional_bits < 32) {
        truncated.lo &= ~((1u << uint(fractional_bits)) - 1u);
    } else {
        truncated.lo = 0u;
        if (fractional_bits > 32) {
            uint high_mask = (1u << uint(fractional_bits - 32)) - 1u;
            truncated.hi &= ~high_mask;
        }
    }
    return truncated;
}

// Rounds a binary64 value toward negative infinity.
//
// Parameters:
//   - `value`: value to round
//
// Returns: the greatest integral binary64 value not greater than `value`;
//   NaNs and infinities are returned unchanged
P64Real p64_real_floor(P64Real value)
{
    bool has_fraction;
    P64Real truncated = p64_real_truncate(value, has_fraction);
    if (has_fraction && (value.hi & 0x80000000u) != 0u)
        return p64_real_sub(truncated, P64Real(0u, 0x3ff00000u));
    return truncated;
}

// Rounds a binary64 value toward positive infinity.
//
// Parameters:
//   - `value`: value to round
//
// Returns: the least integral binary64 value not less than `value`;
//   NaNs and infinities are returned unchanged
P64Real p64_real_ceil(P64Real value)
{
    bool has_fraction;
    P64Real truncated = p64_real_truncate(value, has_fraction);
    if (has_fraction && (value.hi & 0x80000000u) == 0u)
        return p64_real_add(truncated, P64Real(0u, 0x3ff00000u));
    return truncated;
}

// Computes the binary64 fractional part using `value - floor(value)`.
//
// Parameters:
//   - `value`: value whose fractional part is requested
//
// Returns: `value - floor(value)`; infinities produce NaN
P64Real p64_real_fract(P64Real value)
{
    return p64_real_sub(value, p64_real_floor(value));
}

// Shifts a two-word value right and returns its low 32 bits.
//
// Parameters:
//   - `value`: unsigned two-word value to shift
//   - `shift`: positive bit count
//
// Returns: the low 32 bits of the shifted result
uint p64_real_shift_right(P64Real value, int shift)
{
    if (shift < 32)
        return (value.lo >> uint(shift)) | (value.hi << uint(32 - shift));
    if (shift == 32)
        return value.hi;
    if (shift < 64)
        return value.hi >> uint(shift - 32);
    return 0u;
}

// Converts binary64 to binary32 using round-to-nearest, ties-to-even.
//
// Parameters:
//   - `value`: software binary64 input
//
// Returns: the rounded binary32 value; binary64 subnormals round to signed zero
//   and NaNs produce a canonical quiet NaN
float p64_real_to_f32(P64Real value)
{
    uint sign = value.hi & 0x80000000u;
    if (p64_real_is_nan(value))
        return uintBitsToFloat(sign | 0x7fc00000u);
    if (p64_real_is_inf(value))
        return uintBitsToFloat(sign | 0x7f800000u);

    uint exponent_bits = (value.hi >> 20u) & 0x7ffu;
    uint fraction_hi = value.hi & 0x000fffffu;
    if (exponent_bits == 0u)
        return uintBitsToFloat(sign);

    int exponent = int(exponent_bits) - 1023;
    P64Real significand = P64Real(value.lo, fraction_hi | 0x00100000u);
    uint rounded;
    if (exponent >= -126) {
        rounded = (significand.hi << 3u) | (significand.lo >> 29u);
        bool guard = (significand.lo & 0x10000000u) != 0u;
        bool sticky = (significand.lo & 0x0fffffffu) != 0u;
        if (guard && (sticky || (rounded & 1u) != 0u))
            ++rounded;
        if (rounded == 0x01000000u) {
            rounded >>= 1u;
            ++exponent;
        }
        if (exponent > 127)
            return uintBitsToFloat(sign | 0x7f800000u);
        return uintBitsToFloat(sign | (uint(exponent + 127) << 23u) | (rounded & 0x007fffffu));
    }

    int shift = -exponent - 97;
    rounded = p64_real_shift_right(significand, shift);
    bool guard = p64_real_bit(significand, shift - 1) != 0u;
    bool sticky = p64_real_any_low_bits(significand, shift - 1);
    if (guard && (sticky || (rounded & 1u) != 0u))
        ++rounded;
    return uintBitsToFloat(sign | rounded);
}

#endif
