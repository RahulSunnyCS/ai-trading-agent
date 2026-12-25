"""The Friday price fallback fills sessions an earlier sync missed (128 stocks, 7-11 Dec 2026)."""

from datetime import date

import pandas as pd
import pytest
from trading_data import db

from momentum_backtesting.stocks import fyers_topup

DAYS = [date(2026, 12, d) for d in (10, 11, 17, 18)]


def _bars(days):
    index = pd.DatetimeIndex([pd.Timestamp(d) for d in days])
    return pd.DataFrame(
        {"open": 1.0, "high": 2.0, "low": 1.0, "close": 9.0, "volume": 10}, index=index
    )


@pytest.fixture
def market(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADING_DATA_ROOT", str(tmp_path / "root"))
    monkeypatch.setattr(fyers_topup.time, "sleep", lambda s: None)
    monkeypatch.setattr(
        "momentum_backtesting.categories.broad.total_market_members_by_year",
        lambda d: {2026: {"AAA", "BBB"}},
    )
    asked: list[tuple[str, date]] = []
    refuse: dict[str, int] = {}

    def daily(symbol, start, end, creds):
        name = symbol[4:-3]
        asked.append((name, start))
        if refuse.get(name, 0) > 0:
            refuse[name] -= 1
            raise RuntimeError("rate limited")
        return _bars([d for d in DAYS if start <= d <= end])

    monkeypatch.setattr(fyers_topup.fyers, "daily_ohlcv", daily)

    def sync(day):
        return fyers_topup.run_fyers_topup_total_market(None, tmp_path, now=day)

    def stored():
        with db.connect(tmp_path / "root") as con:
            return con.execute(
                "SELECT i.symbol, b.date FROM bars_1d_stock b JOIN instruments i "
                "USING (instrument_id) ORDER BY 1, 2"
            ).fetchall()

    return sync, stored, asked, refuse


def test_a_stock_refused_once_is_asked_again_in_the_same_sync(market):
    sync, stored, _asked, refuse = market
    refuse["BBB"] = 1
    assert sync(date(2026, 12, 11)).symbols_skipped == []
    assert stored() == [(s, d) for s in ("AAA", "BBB") for d in DAYS[:2]]


def test_the_next_sync_fills_the_week_a_stock_missed(market):
    sync, stored, asked, refuse = market
    refuse["BBB"] = 2
    assert sync(date(2026, 12, 11)).symbols_skipped == ["BBB"]
    asked.clear()
    sync(date(2026, 12, 18))
    assert dict(asked) == {"AAA": date(2026, 12, 12), "BBB": date(2026, 12, 10)}
    assert stored() == [(s, d) for s in ("AAA", "BBB") for d in DAYS]


def test_a_sync_on_current_data_asks_only_for_the_holes(market):
    sync, stored, asked, refuse = market
    refuse["BBB"] = 2
    sync(date(2026, 12, 11))
    asked.clear()
    sync(date(2026, 12, 11))
    assert asked == [("BBB", date(2026, 12, 10))]
    assert len(stored()) == 4
    assert sync(date(2026, 12, 11)) is None


def test_a_hole_is_not_filled_with_prices_restated_for_a_split():
    gap = {date(2026, 12, 11)}
    bars = _bars(DAYS)  # closes 9.0
    assert fyers_topup._fillable(gap, {date(2026, 12, 10): 9.1}, bars) == gap
    assert fyers_topup._fillable(gap, {date(2026, 12, 10): 18.0}, bars) == set()
    assert fyers_topup._fillable(gap, {}, bars) == gap
