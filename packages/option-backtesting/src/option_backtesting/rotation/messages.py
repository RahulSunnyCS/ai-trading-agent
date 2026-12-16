"""The text of the rotation Telegram messages (BL-125): pure functions from journal entries,
results and expected picks to a string. Nothing here reads or writes the store, scores, or touches
a hash, so the picks, the journal and the scoring are exactly what they were; only the wording
changes.

Evening (16:00): Tuned Adaptive only (owner, 2026-12-16): the day's result, tomorrow's strategies
in full (the list that session trades; since 2026-11-09 there is no 09:16 message, and
`render_entry` is the text the morning record prints, never sent) and the paper figures over time.
The owner and the friends' group get the same text, except the owner's live-vs-paper and margin
lines. Strategy names come from `labels.label`, so
every line says what the strategy does (`N_widesl_OTM1` and its stop loss, trail, re-entry and
overall stop) instead of an id.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date

from . import labels, live_lots
from .lists import DISPLAY_NAMES

ADAPTIVE_KEY = "C"
NUMBERS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣")
SEPARATOR = "━━━━━━━━━━━━━━━"
#: what the messages call the T1 track (owner, 2026-10-28); alerts and logs still say T1
T1_NAME = "Tuned Adaptive"
T1_HEAD = f"🎯 {T1_NAME}"
PRIVATE_HEAD = "🔒 Only for you"
T1_NOT_RECORDED = f"{T1_HEAD} · not recorded today"
#: the evening message's T1 notes
T1_RESULT_NOT_READY = f"{T1_HEAD} · result not ready"
T1_RESULT_NOT_RECORDED = T1_NOT_RECORDED
T1_TOMORROW_NOT_READY = f"{T1_HEAD} · not ready"
LATE_LINE = "⚠️ LATE · not a forward entry"
MINUS = "−"


def day_text(day: date | str) -> str:
    """`Mon 19 Oct`."""
    d = date.fromisoformat(day) if isinstance(day, str) else day
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"


def rupees(value: float) -> str:
    """`+₹1,240`, `−₹460` (a real minus sign), `₹0`."""
    rounded = round(value)
    sign = "+" if rounded > 0 else MINUS if rounded < 0 else ""
    return f"{sign}₹{abs(rounded):,}"


#: the line a T1 entry the BL-192 cap changed adds to the morning message
SL150_CAP_LINE = "✂️ One SL150% Widesl only (non-expiry day)"


def expiry_day_line(index: str) -> str:
    """The one line a BL-122 rule day adds to the morning message."""
    return f"⚡ Expiry day · {index} only"


def dte_text(dte: dict | None) -> str:
    """`NIFTY 2 DTE · SENSEX 4 DTE` (weekdays to each index's expiry), or '' when not known."""
    parts = [
        f"{index} {dte[index]} DTE"
        for index in ("NIFTY", "SENSEX")
        if dte and str(dte.get(index, "unknown")) != "unknown"
    ]
    return " · ".join(parts)


CALENDAR_DTE = "calendar DTE"


def _with_dte(head: str, dte: dict | None, source: str | None = None) -> str:
    """`source` is the evening list's `NextPicks.dte_source`: `calendar` marks a heading whose
    days to expiry are the reference calendar's because the listed contracts could not be read,
    so a list that disagrees with the next morning's pick is explained (2026-11-04)."""
    text = dte_text(dte)
    head = f"{head} · {text}" if text else head
    return f"{head} · {CALENDAR_DTE}" if source == "calendar" else head


def _at(name: str, head: str) -> str:
    """`09:17  N_dir_ITM1` (the head alone for an id with no entry time)."""
    when = labels.slot(name)
    return f"{when}  {head}" if when else head


def _by_time(names: Sequence[str]) -> list[str]:
    return sorted(names, key=lambda n: (labels.slot(n) or "99:99", n))


def pick_lines(
    core: Sequence[str],
    buy: Sequence[str] = (),
    options: dict[str, str | None] | None = None,
    lots: dict[str, int] | None = None,
) -> list[str]:
    """The numbered strategies (by entry time), the Buy add-on when there is one, and the optional
    next-best line. Each strategy is its time and head, with its full settings underneath; a pick
    traded at more than 1 lot (`lots`, BL-183) says so after its head."""
    lines: list[str] = []
    for i, name in enumerate(_by_time(core)):
        lab = labels.label(name)
        n = (lots or {}).get(name, 1)
        size = f" · {n} lots" if n > 1 else ""
        lines.append(f"{NUMBERS[i] if i < len(NUMBERS) else '▪️'} {_at(name, lab.head)}{size}")
        if lab.params:
            lines.append(f"   {lab.params}")
    if buy:
        lines.append("➕ Buy")
        for name in _by_time(buy):
            lab = labels.label(name)
            lines.append(f"   {_at(name, lab.head)}")
            if lab.params:
                lines.append(f"   {lab.params}")
            note = labels.breakout_note(name)
            if note:
                lines.append(f"   ⏳ {note}")
    extra = optional_line(options)
    if extra:
        lines.append(extra)
    return lines


def optional_line(options: dict[str, str | None] | None) -> str:
    """`➕ Optional: Widesl 13:17 N_widesl_OTM1 · Dir 09:47 N_dir_ITM1`, or ''."""
    parts = [
        f"{word} {labels.slot(options[kind])} {labels.label(options[kind]).head}"
        for kind, word in (("wide", "Widesl"), ("dir", "Dir"))
        if options and options.get(kind)
    ]
    return "➕ Optional: " + " · ".join(parts) if parts else ""


def lots_line(core: Sequence[str], dte: dict[str, str] | None) -> tuple[str, dict[str, int]]:
    """BL-183, for a list whose accounts trade the Dir ×2 rule: `🔢 4 lots · Dir ×2`, `🔢 3 lots ·
    expiry day` or `🔢 3 lots · no Dir picked`, and the lots per pick it describes."""
    lots = live_lots.lots_for_day(list(core), dte)
    return f"🔢 {sum(lots.values())} lots · {live_lots.summary(list(core), dte)}", lots


def footer(entry: dict) -> str:
    """`🔒 f1a77247 · 09:16`: the entry's chain hash and the minute it was recorded."""
    h = str(entry.get("hash", ""))
    witness = "dry run" if h.startswith("(") or not h else h[:8]
    return f"🔒 {witness} · {str(entry.get('recorded_at', ''))[11:16]}"


def _entry_picks(entry: dict) -> tuple[list[str], list[str]]:
    block = entry["lists"][ADAPTIVE_KEY]
    return list(block["core"]), list(block["buy"])


def _entry_lots(
    entry: dict, core: list[str], boost: bool
) -> tuple[list[str], dict[str, int] | None]:
    """The lots line and lots of an entry's picks when the list trades the Dir ×2 rule."""
    if not boost:
        return [], None
    from .dte import entry_labels

    line, lots = lots_line(core, entry_labels(entry))
    return [line], lots


def _adaptive_block(
    entry: dict,
    options: dict[str, str | None] | None,
    boost: bool = False,
) -> list[str]:
    head = f"🎯 {DISPLAY_NAMES.get(ADAPTIVE_KEY, 'Adaptive').upper()} · {day_text(entry['day'])}"
    lines = [_with_dte(head, entry.get("dte"))]
    if entry.get("expiry_only"):
        lines.append(expiry_day_line(entry["expiry_only"]))
    core, buy = _entry_picks(entry)
    sized, lots = _entry_lots(entry, core, boost)
    lines += sized
    return [*lines, "", *pick_lines(core, buy, options, lots)]


def _t1_block(
    entry: dict,
    options: dict[str, str | None] | None,
    *,
    dated: bool = False,
    boost: bool = False,
) -> list[str]:
    head = f"{T1_HEAD} · {day_text(entry['day'])}" if dated else T1_HEAD
    lines = [head]
    if entry.get("expiry_only"):  # BL-122 restricts T1 as well, so its block says so too
        lines.append(expiry_day_line(entry["expiry_only"]))
    if (entry.get("lists", {}).get(ADAPTIVE_KEY) or {}).get("sl150_capped"):  # BL-192
        lines.append(SL150_CAP_LINE)
    # inside the combined message; a T1 message of its own carries LATE as its first line instead
    if not dated and not entry.get("before_first_entry", True):
        lines.append(f"   {LATE_LINE}")
    core, buy = _entry_picks(entry)
    sized, lots = _entry_lots(entry, core, boost)
    lines += sized
    return [*lines, "", *pick_lines(core, buy, options, lots)]


def _late_prefix(entry: dict) -> list[str]:
    return [] if entry.get("before_first_entry", True) else [LATE_LINE]


def render_entry(
    entry: dict,
    options: dict[str, dict[str, str | None]] | None = None,
    boost: dict[str, bool] | None = None,
) -> str:
    """One journal entry as a message of its own: Adaptive's layout for the live entry, the T1
    layout for a track entry. `boost` ({'adaptive', 't1'}: whether that
    list's accounts trade the Dir ×2 rule, BL-183) adds its lots line."""
    own = (options or {}).get(ADAPTIVE_KEY)
    boost = boost or {}
    body = (
        _t1_block(entry, own, dated=True, boost=boost.get("t1", False))
        if entry.get("track")
        else _adaptive_block(entry, own, boost=boost.get("adaptive", False))
    )
    lines = [*_late_prefix(entry), *body, "", footer(entry)]
    return "\n".join(lines)


# -- evening ------------------------------------------------------------------------------------


def _mark(value: float) -> str:
    rounded = round(value)
    return "🟢" if rounded > 0 else "🔴" if rounded < 0 else "⚪"


def _result_rows(strategies: Sequence[tuple[str, float]]) -> list[str]:
    """One strategy a line. No column padding: Telegram's font is not fixed width."""
    rows = sorted(
        strategies, key=lambda s: (labels.buy_strategy(s[0]), labels.slot(s[0]) or "99:99", s[0])
    )
    out = []
    for name, value in rows:
        lead = "➕ " if labels.buy_strategy(name) else ""
        out.append(f"{_mark(value)} {lead}{_at(name, labels.label(name).head)}   {rupees(value)}")
    return out


def _setting(token: str) -> str:
    """One `labels` setting in words: `REnone` -> `No re-entry`, `MTMSL2500` -> `MTM stop ₹2,500`.
    A token with no wording here is shown as it is."""
    fixed = {"TSLnone": "No trail", "REnone": "No re-entry", "MTMSLnone": "No MTM stop"}
    if token in fixed:
        return fixed[token]
    if reentry := re.fullmatch(r"RE(COST|ASAP)(\d+)", token):
        mode, count = reentry.groups()
        how = "at cost" if mode == "COST" else "at once"
        return f"{count} re-{'entry' if count == '1' else 'entries'} {how}"
    if overall := re.fullmatch(r"MTM(SL|TP)([\d.]+)", token):
        what = "stop" if overall[1] == "SL" else "target"
        return f"MTM {what} ₹{float(overall[2]):,.0f}"
    if leg := re.fullmatch(r"(SL|TSL|TP)(\d.*)", token):
        return f"{leg[1]} {leg[2]}"
    return token


def setting_lines(params: str) -> list[str]:
    """A strategy's settings on two lines: the per-leg stop and trail, then the rest."""
    if not params:
        return []
    tokens = params.split(" · ")
    legs = [_setting(t) for t in tokens if t.startswith(("SL", "TSL"))]
    rest = [_setting(t) for t in tokens if not t.startswith(("SL", "TSL"))]
    return [" · ".join(part) for part in (legs, rest) if part]


def _next_lines(picks, boost: bool = False) -> list[str]:
    """Tomorrow's strategies by entry time, each with its settings; the Buy add-on and the
    optional next-best line when there are any."""
    lines: list[str] = []
    lots: dict[str, int] = {}
    if boost:
        line, lots = lots_line(picks.core, getattr(picks, "dte", None))
        lines.append(line)
    for i, name in enumerate(_by_time(picks.core)):
        lab = labels.label(name)
        n = lots.get(name, 1)
        size = f" · {n} lots" if n > 1 else ""
        number = NUMBERS[i] if i < len(NUMBERS) else "▪️"
        when = labels.slot(name)
        head = f"{when} · {lab.head}" if when else lab.head
        lines += ["", f"{number} {head}{size}", *setting_lines(lab.params)]
    if picks.buy:
        lines += ["", "➕ Buy"]
        for name in _by_time(picks.buy):
            lab = labels.label(name)
            lines += [_at(name, lab.head), *setting_lines(lab.params)]
            note = labels.breakout_note(name)
            if note:
                lines.append(f"⏳ {note}")
    extra = optional_line(picks.options)
    if extra:
        lines += ["", extra]
    return lines


def result_block(
    name: str,
    gain: float,
    strategies: Sequence[tuple[str, float]],
    traded: tuple[int, float] | None = None,
    day: str = "",
    slippage: float | None = None,
) -> list[str]:
    """The paper result at 1 lot a strategy, its total in the heading; `traded` (BL-183: (lots,
    rupees) on a day the accounts traded the Dir at 2 lots) adds what those lots made."""
    out = [f"📊 {day} · {name}   {rupees(gain)}", "", *_result_rows(strategies)]
    basis = "1 lot each, after costs"
    out.append(basis + (f" and {slippage:g}% slippage" if slippage else ""))
    if traded is not None:
        out.append(f"As traded (Dir ×2, {traded[0]} lots): {rupees(traded[1])}")
    return out


def lakhs(value: float) -> str:
    """`₹8.5 L`, `₹10 L`."""
    return f"₹{value / 100_000:.2f}".rstrip("0").rstrip(".") + " L"


def _share(value: float, capital: float | None) -> str:
    """` (+2.7%)`: `value` as a share of `capital`, one decimal; '' with no capital."""
    if not capital:
        return ""
    share = round(100 * value / capital, 1)
    sign = "+" if share > 0 else MINUS if share < 0 else ""
    return f" ({sign}{abs(share):.1f}%)"


def _ladder_line(steps) -> str:
    """`   25% of days −₹4,012 or deeper · 10% −₹9,100 · 5% −₹13,200`."""
    parts = [
        f"{p}% of days {rupees(-v)} or deeper" if i == 0 else f"{p}% {rupees(-v)}"
        for i, (p, v) in enumerate(steps)
    ]
    return "   " + " · ".join(parts)


def standing_lines(s, detail: bool = False) -> list[str]:
    """Tuned Adaptive's drawdown now against its own past (`standing.Standing`; owner,
    2026-11-04): two lines in the evening message, how far below which high and what share of the
    last two years' days were as bad or worse. `detail` (`obt rotation standing`) adds the share
    under water, the deepest, the 25 / 10 / 5 % ladder and the basis."""
    if s is None:
        return []
    since = ""
    if not s.window_full:
        first = f"{s.first_day.day} {s.first_day.strftime('%b %Y')}"
        since = f" (since {first}, all the data there is)"
    if s.drawdown < 0.5:
        lines = [f"📈 At a new high today{since}"]
    else:
        high = (
            f"the {s.high_day.day} {s.high_day.strftime('%b')} high" if s.high_day else "the start"
        )
        share = round(100 * s.at_least / s.days)
        lines = [
            f"📉 ₹{round(s.drawdown):,} below {high}",
            f"{share}% of days in the last 2 years were as bad or worse{since}",
        ]
    if not detail:
        return lines
    basis = "paper, 1 lot per strategy"
    if s.slippage_pct:
        basis += f", {s.slippage_pct:g}% slippage"
    if s.recorded_from is not None and s.first_day < s.recorded_from:
        basis += f"; picks before {day_text(s.recorded_from)} re-derived"
    if s.left_out:
        basis += f"; {s.left_out} day{'s' if s.left_out != 1 else ''} without results left out"
    deepest = f"deepest {rupees(-s.deepest)}"
    if s.deepest_day is not None:
        deepest += f" ({s.deepest_day.strftime('%b %Y')})"
    water = round(100 * s.under_water / s.days)
    lines += [f"   {s.days} trading days · below a high on {water}% · {deepest}"]
    if s.ladder:
        lines.append(_ladder_line(s.ladder))
    return [*lines, f"   {basis}"]


def month_lines(
    day: date | str, month=None, last10=None, last30=None, capital: float | None = None
) -> list[str]:
    """Paper profit over time (`month.Month`s; any may be None and is then left out): the month so
    far, and the average a market day over the last 10 and 30 (owner, 2026-12-16). `capital`
    (rupees) adds each figure as a share of it. No lines when there is nothing to show."""
    d = date.fromisoformat(day) if isinstance(day, str) else day
    rows: list[str] = []
    if month is not None:
        rows.append(
            f"{d.strftime('%B')} so far:  {rupees(month.net)}{_share(month.net, capital)}"
            f" · won {month.won} of {month.days}"
        )
        if month.as_traded is not None:
            rows.append(f"As traded (Dir ×2): {rupees(month.as_traded)}")
    for m in (last10, last30):
        if m is not None:
            average = m.net / m.days
            days = f"{m.days} day{'s' if m.days != 1 else ''}"
            rows.append(
                f"Last {days} avg:  {rupees(average)} a day{_share(average, capital)}"
                f" · won {m.won} of {m.days}"
            )
    if not rows:
        return []
    of = f" (% of {lakhs(capital)})" if capital else ""
    return [f"📅 Paper profit{of}", *rows]


def render_result(
    day: date | str,
    t1: tuple[float, Sequence[tuple[str, float]]] | str | None,
    tomorrow_t1=None,
    *,
    boost: bool = False,
    traded: tuple[int, float] | None = None,
    month: Sequence[str] | None = None,
    private: Sequence[str] | None = None,
    slippage: float | None = None,
) -> str:
    """The evening message (owner, 2026-12-16: Tuned Adaptive only). `t1` is (total,
    [(strategy, rupees)]) or a note (`T1_RESULT_NOT_READY`); `tomorrow_t1` is `tomorrow.NextPicks`
    or a note; `month` is `month_lines` and the drawdown; `private` (live vs paper, margin) is the
    owner's copy only. `boost` (BL-183) adds tomorrow's lots line, `traded` the day's as-traded
    line, `slippage` (%) says the figures carry that much on every fill."""
    if isinstance(t1, str) or t1 is None:
        sections = [[f"📊 {day_text(day)}", t1 or T1_RESULT_NOT_READY]]
    else:
        sections = [result_block(T1_NAME, *t1, traded, day=day_text(day), slippage=slippage)]
    if isinstance(tomorrow_t1, str):
        sections.append([tomorrow_t1])
    elif tomorrow_t1 is not None:
        head = [f"➡️ {day_text(tomorrow_t1.day)}"]
        dte = _with_dte("", tomorrow_t1.dte, getattr(tomorrow_t1, "dte_source", None))
        if dte := dte.removeprefix(" · "):
            head.append(dte)
        if tomorrow_t1.expiry_only:
            head.append(f"⚡ {tomorrow_t1.expiry_only} only")
        sections.append([*head, *_next_lines(tomorrow_t1, boost)])
    if month:
        sections.append(list(month))
    if private:
        sections.append([PRIVATE_HEAD, *private])
    return f"\n\n{SEPARATOR}\n".join("\n".join(s) for s in sections)
