"""The evening message's paper figures: the month so far (owner, 2026-10-30), from November 2026,
and the average of the last 10 and 30 market days (owner, 2026-12-16)."""

from __future__ import annotations

from datetime import date

import pytest

from option_backtesting.rotation import deliver, journal, messages, month, store, tomorrow

CORE = ["N_ditm1_0917", "N_wide_1117", "N_p100_1202"]
T1 = ["N_ditm1-t1s36_0947", "N_p150-t1s11_0917", "N_p150-t1s11_1317"]
NON_EXPIRY = {"NIFTY": "2", "SENSEX": "4"}


@pytest.fixture(autouse=True)
def groups(monkeypatch):
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123")
    monkeypatch.setenv("TELEGRAM_ROTATION_CHAT_ID", "-456")


def _day(root, day, values, core=CORE, track=None, dte=NON_EXPIRY, score=True):
    """One journal day; `values` is each pick's net, in `core` order."""
    journal.append(
        store.journal_path(root, track),
        {
            "day": day.isoformat(),
            "weekday": day.strftime("%a"),
            "before_first_entry": True,
            "dte": dte,
            "dte_basis": "weekdays",
            "lists": {"C": {"core": core, "buy": []}},
        },
    )
    if score:
        for name, value in zip(core, values, strict=True):
            store.append_result(name, {"day": day.isoformat(), "net": value, "gross": value}, root)


def test_nothing_before_november():
    assert month.month_start(date(2026, 10, 30)) is None
    assert month.paper(date(2026, 10, 30)) is None
    assert month.month_start(date(2026, 11, 3)) == date(2026, 11, 1)
    assert month.month_start(date(2026, 12, 9)) == date(2026, 12, 1)


def test_paper_counts_the_months_scored_days_and_leaves_out_one_still_scoring(tmp_path):
    root = tmp_path / "TradingData"
    _day(root, date(2026, 10, 30), [900, 900, 900])  # last month: not counted
    _day(root, date(2026, 11, 2), [400, -100, 100])  # +400, won
    _day(root, date(2026, 11, 3), [-300, -100, 100])  # -300, lost
    _day(root, date(2026, 11, 4), [0, 0, 0], score=False)  # not scored: left out, never zero
    m = month.paper(date(2026, 11, 4), root)
    assert (m.net, m.days, m.won, m.as_traded) == (100, 2, 1, None)
    assert month.paper(date(2026, 11, 2), root).days == 1  # never a later day


def test_a_dir_x2_list_adds_its_as_traded_month(tmp_path):
    root = tmp_path / "TradingData"
    _day(root, date(2026, 11, 2), [400, -100, 100])  # Dir at 2 lots: +800
    _day(root, date(2026, 11, 3), [-300, -100, 100], dte={"NIFTY": "0", "SENSEX": "2"})  # expiry
    m = month.paper(date(2026, 11, 3), root, boost=True)
    assert (m.net, m.as_traded) == (100, 800 - 300)  # the expiry day is not doubled


def test_recent_takes_the_last_scored_days_across_months(tmp_path):
    root = tmp_path / "TradingData"
    _day(root, date(2026, 10, 30), [900, 0, 0])
    _day(root, date(2026, 11, 2), [400, 0, 0])
    _day(root, date(2026, 11, 3), [-300, 0, 0])
    _day(root, date(2026, 11, 4), [0, 0, 0], score=False)  # not scored: an older day instead
    m = month.recent(date(2026, 11, 4), 2, root)
    assert (m.net, m.days, m.won, m.through) == (100, 2, 1, date(2026, 11, 3))
    assert month.recent(date(2026, 11, 4), 10, root).days == 3  # all there is
    assert month.recent(date(2026, 10, 29), 10, root) is None


def test_month_lines():
    m = month.Month(-17762, 10, 3, as_traded=-15000)
    ten = month.Month(-17762, 10, 3)
    thirty = month.Month(-24968, 30, 14)
    day = date(2026, 12, 15)
    assert messages.month_lines(day, m, ten, thirty, 850_000) == [
        "📅 Paper profit (% of ₹8.5 L)",
        "December so far:  −₹17,762 (−2.1%) · won 3 of 10",
        "As traded (Dir ×2): −₹15,000",
        "Last 10 days avg:  −₹1,776 a day (−0.2%) · won 3 of 10",
        "Last 30 days avg:  −₹832 a day (−0.1%) · won 14 of 30",
    ]
    assert messages.month_lines(day) == []
    assert messages.month_lines("2026-10-20", None, month.Month(0, 1, 0)) == [
        "📅 Paper profit",
        "Last 1 day avg:  ₹0 a day · won 0 of 1",
    ]


def _evening(root, monkeypatch, day):
    nxt = tomorrow.NextPicks(date(2026, 11, 4), "Wed", CORE, [], None, None)
    monkeypatch.setattr(tomorrow, "next_session_picks", lambda today, root=None, track=None: nxt)
    monkeypatch.setattr(deliver, "message_boost", lambda *_: {"adaptive": False, "t1": True})
    capital = {"adaptive": 850_000, "t1": 1_000_000, "total": 1_700_000}
    monkeypatch.setattr(deliver, "message_capital", lambda *_: capital)
    sent = []

    def send(text, severity="info", chat_id=None):
        sent.append((chat_id, text))
        return True

    code = deliver.send_result(
        day, root=root, send=send, echo=lambda m: None, alert=lambda title, body: None
    )
    return code, {chat: text for chat, text in sent}


def test_both_copies_get_the_tuned_paper_figures(tmp_path, monkeypatch):
    root = tmp_path / "TradingData"
    for d, v in ((date(2026, 11, 2), 300.0), (date(2026, 11, 3), -100.0)):
        _day(root, d, [v, v, v])
        _day(root, d, [v, v, v], core=T1, track="t1")
    code, sent = _evening(root, monkeypatch, date(2026, 11, 3))
    assert code == 0
    for text in (sent[None], sent["-456"]):
        assert "📅 Paper profit (% of ₹10 L)" in text
        assert "November so far:  +₹600 (+0.1%) · won 1 of 2" in text
        assert "As traded (Dir ×2): +₹800" in text  # T1 trades the Dir ×2 rule
        assert "Last 2 days avg:  +₹300 a day (0.0%) · won 1 of 2" in text
        assert "Your account" not in text and "Classic" not in text
        assert text.index("➡️ Wed 4 Nov") < text.index("📅 Paper profit")


def test_a_failure_leaves_the_figures_out_never_the_message(tmp_path, monkeypatch):
    root = tmp_path / "TradingData"
    _day(root, date(2026, 11, 2), [300.0, 300.0, 300.0], core=T1, track="t1")
    _day(root, date(2026, 11, 2), [300.0, 300.0, 300.0])

    def broken(*a, **k):
        raise OSError("disk gone")

    monkeypatch.setattr(month, "paper", broken)
    code, sent = _evening(root, monkeypatch, date(2026, 11, 2))
    assert code == 0
    assert "Tuned Adaptive   +₹900" in sent[None]
    # only the figure that failed is left out
    assert "so far" not in sent[None] and "Last 1 day avg" in sent[None]


def test_october_has_no_month_line(tmp_path, monkeypatch):
    root = tmp_path / "TradingData"
    _day(root, date(2026, 10, 30), [300.0, 300.0, 300.0], core=T1, track="t1")
    _day(root, date(2026, 10, 30), [300.0, 300.0, 300.0])
    code, sent = _evening(root, monkeypatch, date(2026, 10, 30))
    assert code == 0 and "so far" not in sent[None] and "Last 1 day avg" in sent[None]
