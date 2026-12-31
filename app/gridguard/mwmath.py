"""Megawatt arithmetic at three decimal places.

Setpoints, capacities, ramp rates, and caps travel as decimal
strings so a value like 0.100 never picks up binary float noise.
This module owns the parsing rules and the rendering rule; every
other module asks here instead of formatting numbers by hand.
"""

from decimal import Decimal, InvalidOperation

MW_QUANT = Decimal("0.001")
ZERO_MW = Decimal("0.000")
MAX_DECIMALS = 3


def parse_mw(value):
    """Parse a megawatt amount into Decimal, or None when invalid.

    Booleans and floats are refused outright, the amount must be
    finite and non negative, and at most three decimal places may
    be spelled out.
    """
    if isinstance(value, bool) or isinstance(value, float):
        return None
    if isinstance(value, Decimal):
        amount = value
    else:
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, ValueError):
            return None
    if not amount.is_finite() or amount < 0:
        return None
    if amount.as_tuple().exponent < -MAX_DECIMALS:
        return None
    return amount.quantize(MW_QUANT)


def format_mw(amount):
    """Render a Decimal amount with exactly three decimals."""
    return format(Decimal(amount).quantize(MW_QUANT), "f")


def normalize_mw(value):
    """Return the three decimal spelling of a value, or None."""
    parsed = parse_mw(value)
    return format_mw(parsed) if parsed is not None else None


def sum_mw(amounts):
    """Return the Decimal sum of an iterable of amounts."""
    total = ZERO_MW
    for amount in amounts:
        total += Decimal(amount)
    return total.quantize(MW_QUANT)


def ratio(part, whole):
    """Return part over whole as a Decimal, zero when whole is zero."""
    whole = Decimal(whole)
    if whole == 0:
        return Decimal("0")
    return Decimal(part) / whole


def move_mw(previous, current):
    """Return the absolute setpoint move between two amounts."""
    return abs(Decimal(current) - Decimal(previous))


def allowed_move(ramp_per_min, minutes):
    """Return the largest move a ramp rate allows over minutes."""
    return Decimal(ramp_per_min) * Decimal(str(minutes))


def clamp_mw(amount, ceiling):
    """Return amount capped at ceiling, both Decimal values."""
    return min(Decimal(amount), Decimal(ceiling))
