"""The evening message's paper figures over time: the month so far (owner, 2026-10-30) and the
average of the last 10 and 30 market days (owner, 2026-12-16). Paper only. The month is from
`MONTH_FROM` (November 2026) on.

Paper = the result message's own figures (`result.calculate`, one lot per strategy, after
costs and `slippage.SLIPPAGE_PCT` % slippage on every fill) summed over the month's journal
entries; a day whose results are not complete, or with no entry, is left out, never counted as
zero. A list that trades the Dir ×2 rule also gets its
as-traded total (`result.as_traded`, from the setting, as the day's line).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..fyers.daily import data_dir
from . import result, slippage
from .entries import read as read_entries

MONTH_FROM = date(2026, 11, 1)


@dataclass(frozen=True)
class Month:
    """A month so far: the net, the days counted and the days won (net above zero)."""

    net: float
    days: int
    won: int
    #: the list's as-traded net (BL-183) when its accounts trade the Dir ×2 rule, else None
    as_traded: float | None = None
    #: the last day counted
    through: date | None = None
    #: the % slippage on every fill the paper figures carry (`slippage.apply`)
    slippage_pct: float | None = None


def month_start(day: date) -> date | None:
    """The first day the month so far counts from, or None before `MONTH_FROM`."""
    if day < MONTH_FROM:
        return None
    return max(day.replace(day=1), MONTH_FROM)


def paper(
    day: date,
    root: Path | None = None,
    track: str | None = None,
    boost: bool = False,
    today: result.DailyResult | None = None,
    slip: float | None = None,
) -> Month | None:
    """A list's paper month up to and including `day` (None before `MONTH_FROM`, or with no day
    counted), each day after `slip` % slippage. `today` is the day's result when the caller
    already has it. Raises when a day cannot be slipped: the month is left out, never mixed."""
    slip = slippage.SLIPPAGE_PCT if slip is None else slip
    start = month_start(day)
    if start is None:
        return None
    root = root or data_dir()
    days = [d for d in _journal_days(day, root, track) if d >= start]
    return _sum(days, root, track, boost, today, slip)


def recent(
    day: date,
    count: int,
    root: Path | None = None,
    track: str | None = None,
    today: result.DailyResult | None = None,
    slip: float | None = None,
) -> Month | None:
    """A list's last `count` market days up to and including `day` (owner, 2026-12-16), on the same
    basis as `paper`; a day with no complete result is left out, so an older one takes its place.
    Fewer days when the journal holds fewer; None with none."""
    slip = slippage.SLIPPAGE_PCT if slip is None else slip
    root = root or data_dir()
    days = _journal_days(day, root, track)
    return _sum(days[::-1], root, track, False, today, slip, limit=count)


def _journal_days(day: date, root: Path, track: str | None) -> list[date]:
    return sorted(
        {
            date.fromisoformat(e["day"])
            for e in read_entries(root, track)
            if str(e.get("day", "")) and str(e["day"]) <= day.isoformat()
        }
    )


def _sum(days, root, track, boost, today, slip, limit=None) -> Month | None:
    net = traded = 0.0
    counted = won = 0
    last = None
    for d in days:
        if limit is not None and counted == limit:
            break
        if today is not None and d == today.day:
            r = today
        else:
            try:
                r = result.calculate(d, root, track)
            except result.ResultUnavailable:
                continue
        r = slippage.apply(r, root, slip)
        gain = r.gains[result.RESULT_KEYS[0]]
        net += gain
        counted += 1
        won += gain > 0
        last = d if last is None else max(last, d)
        if boost:
            as_traded = result.as_traded(r)
            traded += gain if as_traded is None else as_traded[1]
    if not counted:
        return None
    return Month(net, counted, won, traded if boost else None, last, slip or None)
