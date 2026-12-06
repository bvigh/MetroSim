"""Unit helpers.

Inside the simulation everything is in SI units: metres, seconds, metres per
second (m/s) and metres per second squared (m/s²).  People prefer km/h, so
these two helpers convert at the edges.
"""

from __future__ import annotations


def kmh_to_ms(kmh: float) -> float:
    """Convert kilometres per hour to metres per second."""
    return kmh / 3.6


def ms_to_kmh(ms: float) -> float:
    """Convert metres per second to kilometres per hour."""
    return ms * 3.6


def clamp(value: float, low: float, high: float) -> float:
    """Return ``value`` limited to the range ``low`` .. ``high``."""
    return max(low, min(high, value))


def approach(value: float, target: float, max_step: float) -> float:
    """Move ``value`` towards ``target`` by at most ``max_step``."""
    if value < target:
        return min(target, value + max_step)
    return max(target, value - max_step)


def format_clock(seconds: float) -> str:
    """Format a number of seconds since midnight as ``HH:MM:SS``."""
    total = int(seconds) % 86400
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def format_delta(seconds: float) -> str:
    """Format a time difference as ``+0:12`` (late) or ``-0:05`` (early)."""
    sign = "+" if seconds >= 0 else "-"
    total = int(round(abs(seconds)))
    return f"{sign}{total // 60}:{total % 60:02d}"
