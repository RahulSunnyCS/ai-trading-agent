"""Orders on incomplete stock data (25 Dec 2026: 435 stocks had no price for the week, and the plan
dropped the holdings among them)."""

from types import SimpleNamespace

import pandas as pd
import pytest

from momentum_backtesting import api

NAN = float("nan")
WEEKS = pd.date_range("2026-09-18", periods=15, freq="W-FRI")


def _ranking(**over):
    prices = pd.DataFrame({"OLD": 5.0, "OLD#2": 100.0, "UP": 10.0, "GONE": 20.0}, index=WEEKS)
    base = {
        "prices": prices,
        "raw_prices": None,
        "column_to_base_symbol": {"OLD": "OLD", "OLD#2": "OLD", "UP": "UP", "GONE": "GONE"},
        "stale_columns": {"OLD": WEEKS[2], "OLD#2": WEEKS[-2]},
        "global_ranks": pd.DataFrame(1.0, index=WEEKS, columns=[f"S{i}" for i in range(100)]),
    }
    return SimpleNamespace(**{**base, **over})


def test_a_held_stock_without_a_rank_or_a_price_this_week_is_still_known(monkeypatch):
    monkeypatch.setattr(
        api.rebalance, "persisted_broad_prices", lambda r, d: ({"UP": 11.0}, {"UP": "NSE:UP-EQ"})
    )
    stored, symbols = api._strategy_symbols([_ranking()], None)
    assert symbols == {"UP": "NSE:UP-EQ", "OLD#2": "NSE:OLD-EQ", "GONE": "NSE:GONE-EQ"}
    assert stored == {"UP": 11.0, "OLD#2": 100.0, "GONE": 20.0}


@pytest.mark.parametrize(("missing", "refused"), [(0, False), (9, False), (16, True), (64, True)])
def test_a_week_with_too_few_ranked_stocks_is_refused(missing, refused):
    ranking = _ranking()
    ranking.global_ranks.iloc[-1, :missing] = NAN
    reason = api._incomplete_data(ranking)
    assert (reason is not None) is refused
    if refused:
        assert f"{100 - missing} stocks" in reason and "mbt stocks sync" in reason
