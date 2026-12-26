#!/usr/bin/env python3
"""Convert dates between the solar and the Vietnamese lunar calendar (UTC+7). Standard library only.

Usage: lunar.py 2027-01-15 | lunar.py --lunar 8/12/2026 [--leap]
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from functools import cache
from math import floor, pi, sin
from typing import NamedTuple

JD_OF_ORDINAL_0 = 1721425  # Julian day number of date.fromordinal(n) is n + this
UTC_OFFSET_DAYS = 7 / 24
MEAN_MONTH = 29.530588853


class Lunar(NamedTuple):
    day: int
    month: int
    year: int
    leap: bool


def _sin(degrees: float) -> float:
    return sin(degrees * pi / 180)


@cache
def _new_moon(k: int) -> int:
    """Local day number of the k-th new moon since 1900-01-01 (Meeus, mean phase plus periodic terms)."""
    t = k / 1236.85
    jd = 2415020.75933 + 29.53058868 * k + 0.0001178 * t**2 - 0.000000155 * t**3
    jd += 0.00033 * _sin(166.56 + 132.87 * t - 0.009173 * t**2)
    sun = 359.2242 + 29.10535608 * k - 0.0000333 * t**2 - 0.00000347 * t**3
    moon = 306.0253 + 385.81691806 * k + 0.0107306 * t**2 + 0.00001236 * t**3
    node = 21.2964 + 390.67050646 * k - 0.0016528 * t**2 - 0.00000239 * t**3
    jd += (0.1734 - 0.000393 * t) * _sin(sun) + 0.0021 * _sin(2 * sun)
    jd += -0.4068 * _sin(moon) + 0.0161 * _sin(2 * moon) - 0.0004 * _sin(3 * moon)
    jd += 0.0104 * _sin(2 * node) - 0.0051 * _sin(sun + moon) - 0.0074 * _sin(sun - moon)
    jd += 0.0004 * _sin(2 * node + sun) - 0.0004 * _sin(2 * node - sun) - 0.0006 * _sin(2 * node + moon)
    jd += 0.0010 * _sin(2 * node - moon) + 0.0005 * _sin(2 * moon + sun)
    delta_t = -0.000278 + 0.000265 * t + 0.000262 * t**2
    return floor(jd - delta_t + 0.5 + UTC_OFFSET_DAYS)


def _solar_term(day_number: int) -> int:
    """Which 30-degree sector (0-11) the sun is in at local midnight starting that day."""
    t = (day_number - 2451545.5 - UTC_OFFSET_DAYS) / 36525
    anomaly = 357.52910 + 35999.05030 * t - 0.0001559 * t**2 - 0.00000048 * t**3
    longitude = 280.46645 + 36000.76983 * t + 0.0003032 * t**2
    longitude += (1.914600 - 0.004817 * t - 0.000014 * t**2) * _sin(anomaly)
    longitude += (0.019993 - 0.000101 * t) * _sin(2 * anomaly) + 0.000290 * _sin(3 * anomaly)
    return floor(longitude % 360 / 30)


@cache
def _month_11(year: int) -> int:
    """Index of the new moon that starts lunar month 11, the month holding the winter solstice."""
    k = floor((date(year, 12, 31).toordinal() + JD_OF_ORDINAL_0 - 2415021) / MEAN_MONTH)
    return k - 1 if _solar_term(_new_moon(k)) >= 9 else k


@cache
def _months(year: int) -> tuple[tuple[int, int, int, bool], ...]:
    """(first day number, month, lunar year, leap) from month 11 of year-1 up to month 11 of year."""
    first, last = _month_11(year - 1), _month_11(year)
    leap_at = None
    if last - first == 13:
        leap_at = next(
            k for k in range(first + 1, last) if _solar_term(_new_moon(k)) == _solar_term(_new_moon(k + 1))
        )
    months, number = [], 11
    for k in range(first, last):
        if k > first and k != leap_at:
            number = number % 12 + 1
        in_previous = number >= 11 and k - first < 3
        months.append((_new_moon(k), number, year - 1 if in_previous else year, k == leap_at))
    return tuple(months)


def to_lunar(d: date) -> Lunar:
    number = d.toordinal() + JD_OF_ORDINAL_0
    start, month, year, leap = [m for y in (d.year, d.year + 1) for m in _months(y) if m[0] <= number][-1]
    return Lunar(number - start + 1, month, year, leap)


def to_solar(day: int, month: int, year: int, leap: bool = False) -> date:
    months = [*_months(year), *_months(year + 1), *_months(year + 2)]
    for (start, m, y, is_leap), following in zip(months, months[1:], strict=False):
        if (m, y, is_leap) == (month, year, leap) and 1 <= day <= following[0] - start:
            return date.fromordinal(start - JD_OF_ORDINAL_0) + timedelta(days=day - 1)
    raise ValueError(f"no lunar date {day}/{month}/{year}{' (leap)' if leap else ''}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("solar", nargs="?", help="YYYY-MM-DD")
    parser.add_argument("--lunar", help="D/M/YYYY")
    parser.add_argument("--leap", action="store_true", help="the --lunar month is the leap month")
    args = parser.parse_args()
    if bool(args.solar) == bool(args.lunar):
        parser.error("give one date: a solar one, or --lunar")
    try:
        if args.lunar:
            day, month, year = (int(part) for part in args.lunar.split("/"))
            solar = to_solar(day, month, year, args.leap)
        else:
            solar = date.fromisoformat(args.solar)
    except ValueError as error:
        parser.error(str(error))
    day, month, year, leap = to_lunar(solar)
    weekday = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[solar.weekday()]
    print(f"{weekday} {solar} = {day}/{month}/{year} lunar{' (leap month)' if leap else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
