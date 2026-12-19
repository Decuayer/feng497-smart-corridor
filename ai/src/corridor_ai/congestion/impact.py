"""What a strategy could save in a year, from the simulated peaks (for RECOMMENDATION.md).

Deliberately a lower bound in time: only the two simulated 90-minute peak windows of a working day
count, nothing is extrapolated to the rest of the day. Every input is a (low, high) range, and the
result is the range over all of them together with the confidence interval of the simulation.
"""

from __future__ import annotations

from dataclasses import dataclass

Range = tuple[float, float]


@dataclass(frozen=True)
class Peak:
    """Savings in one simulated window against today's plans; positive = saved."""

    delay_veh_h: Range  # 95 % confidence interval
    co2_g_per_km: Range
    fuel_l_per_100km: Range
    vehicle_km: float  # driven under today's plans: extra trips served are not a saving


def ci(diff: float, half: float) -> Range:
    """The interval of a saving from a difference new - base (negative = less)."""
    return (-diff - half, -diff + half)


def _add(rs: list[Range]) -> Range:
    return (sum(r[0] for r in rs), sum(r[1] for r in rs))


def _mul(*rs: Range) -> Range:
    """Range of a product; correct also when a saving may be negative."""
    lo = hi = 1.0
    for a, b in rs:
        c = (lo * a, lo * b, hi * a, hi * b)
        lo, hi = min(c), max(c)
    return lo, hi


def per_year(
    peaks: list[Peak], days: Range, persons_per_vehicle: Range, tl_per_person_h: Range,
    tl_per_litre: Range,
) -> dict[str, Range]:  # fmt: skip
    hours = _add([p.delay_veh_h for p in peaks])
    co2_t = _add([_mul(p.co2_g_per_km, (p.vehicle_km / 1e6,) * 2) for p in peaks])
    fuel_l = _add([_mul(p.fuel_l_per_100km, (p.vehicle_km / 100,) * 2) for p in peaks])
    return {
        "delay_veh_h_per_day": hours,
        "co2_t_per_day": co2_t,
        "delay_veh_h": _mul(hours, days),
        "co2_t": _mul(co2_t, days),
        "fuel_l": _mul(fuel_l, days),
        "time_tl": _mul(hours, days, persons_per_vehicle, tl_per_person_h),
        "fuel_tl": _mul(fuel_l, days, tl_per_litre),
    }
