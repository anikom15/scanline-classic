"""Swap hexadecimal byte digits in text read from standard input."""

import re
import string
import sys


def swap_hex_digits(value):
    """Swap the bytes of a four-digit hexadecimal token."""
    value = value.strip()
    if len(value) != 4 or any(digit not in string.hexdigits for digit in value):
        raise ValueError("Input must be exactly four hexadecimal digits.")
    return value[2:] + value[:2]


def main():
    """Process standard input and swap four-digit hexadecimal tokens."""

    for line_number, line in enumerate(sys.stdin, start=1):
        line_ending = '\n' if line.endswith('\n') else ''
        value = line[:-1] if line_ending else line

        if not value.strip():
            sys.stdout.write(line)
            continue

        for token in re.split(r'(\s+)', value):
            if not token or token.isspace():
                sys.stdout.write(token)
                continue

            try:
                swapped = swap_hex_digits(token)
            except ValueError as error:
                print(f"Line {line_number}: {error}", file=sys.stderr)
                return 1

            sys.stdout.write(swapped)

        sys.stdout.write(line_ending)
    return 0


if __name__ == "__main__":
    sys.exit(main())
