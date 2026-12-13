# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A decimal setting written as text the way the app writes it (JavaScript's String(number)).

The app's form starts a field at String(default). Python's str() writes 2.0 as "2.0" and 1e-07 as
"1e-07" where the app writes "2" and "1e-7", so the same plugin would get a different config line
from the printer than from the app. The digits come from repr(), which like JavaScript picks the
shortest digits that read back as the same double; only where the point and the exponent go follows
JavaScript's rules. A whole number is not a double in Python and is written in full by its caller.
"""

import math
from decimal import Decimal

# JavaScript writes a number without an exponent while at most this many digits come before its
# point, and while at most five zeros sit between the point and the first digit, a point position
# of -5 (ECMAScript Number::toString).
_LONGEST_PLAIN_INTEGER_DIGITS = 21
_SMALLEST_PLAIN_POINT_POSITION = -5


def decimal_as_text(decimal: float) -> str:
    if not math.isfinite(decimal):
        return _non_finite_text(decimal)
    if decimal == 0:
        return "0"
    sign = "-" if decimal < 0 else ""
    return sign + _positive_decimal_text(abs(decimal))


def _non_finite_text(non_finite: float) -> str:
    if math.isnan(non_finite):
        return "NaN"
    return "Infinity" if non_finite > 0 else "-Infinity"


def _shortest_digits(positive: float) -> tuple[str, int]:
    """The shortest digits that read back as this double, and where the point goes: digits "125"
    with point position 1 is 1.25, with point position 0 it is 0.125."""
    parts = Decimal(repr(positive)).as_tuple()
    digits = "".join(str(digit) for digit in parts.digits).rstrip("0")
    trailing_zeros = len(parts.digits) - len(digits)
    exponent = int(parts.exponent) + trailing_zeros
    return digits, exponent + len(digits)


def _positive_decimal_text(positive: float) -> str:
    digits, point_position = _shortest_digits(positive)
    if len(digits) <= point_position <= _LONGEST_PLAIN_INTEGER_DIGITS:
        return digits + "0" * (point_position - len(digits))
    if 0 < point_position <= _LONGEST_PLAIN_INTEGER_DIGITS:
        return digits[:point_position] + "." + digits[point_position:]
    if _SMALLEST_PLAIN_POINT_POSITION <= point_position <= 0:
        return "0." + "0" * -point_position + digits
    return _exponent_text(digits, point_position - 1)


def _exponent_text(digits: str, exponent: int) -> str:
    mantissa = digits if len(digits) == 1 else digits[0] + "." + digits[1:]
    sign = "+" if exponent >= 0 else "-"
    return f"{mantissa}e{sign}{abs(exponent)}"
