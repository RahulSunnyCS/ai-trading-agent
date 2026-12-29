"""The week's orders planned ahead (owner, 2026-11-05 and 2026-12-25): the same plan the order day's
run makes, kept in `momentum_planned_orders` and shown on This week until the orders are made: no
orders row, no lot event, no pending lot. And the one Telegram of the order day."""

import time
from datetime import date

import pytest
from fastapi.testclient import TestClient
from test_lot_orders import (  # noqa: F401 - _ticking_clock is the module's autouse clock
    LOT1,
    OUTSIDE,
    OWNER,
    _everything_stored,
    _friday,
    _setup,
    _snapshot,
    _ticking_clock,
)

from momentum_backtesting import api, cli, holdings_store, live_rules, lots, notify, this_week
from momentum_backtesting.db_read import open_catalog

_WEEK = date(2026, 11, 6)


@pytest.fixture
def client():
    return TestClient(api.create_app())


def _paper_headline(client, monkeypatch):
    run = client.post(
        "/api/saved-runs",
        json={
            "dataset": "broad",
            "name": "Broad headline",
            "config": {"dataset": "broad", "signal_delay": 1},
            "kpis": {},
            "dates": [],
            "strategy": [],
        },
    ).json()
    client.patch(f"/api/saved-runs/{run['id']}", json={"active": True})
    prices = {"AAA": 100.0, "BBB": 200.0}
    symbols = {"AAA": "NSE:AAA-EQ", "BBB": "NSE:BBB-EQ"}
    signal = {
        "week": "2026-11-06",
        "weights": {},
        "target_weights": {"AAA": 0.5, "BBB": 0.5},
        "rows": [],
        "sleeves": [],
    }
    monkeypatch.setattr(api, "_orders_signal", lambda *a: (signal, "exact", None, ["ranking"]))
    monkeypatch.setattr(api, "_strategy_symbols", lambda rankings, today: (prices, symbols))
    monkeypatch.setattr(
        api,
        "_order_prices",
        lambda stored, symbols, names: ({n: prices[n] for n in names if n in prices}, "last close"),
    )
    return run


def _wait(jobs):
    for _ in range(200):
        job = jobs.latest()
        if job and job["status"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("the job did not finish")


def test_tentative_orders_plan_the_paper_portfolio_and_make_no_orders(client, monkeypatch):
    _paper_headline(client, monkeypatch)
    _friday(monkeypatch, 2026, 11, 5)  # a Thursday: the coming Friday is the 6th

    payload = api.tentative_orders()
    assert payload["tentative"] is True and payload["made_at"].startswith("2026-11-05")
    assert payload["week"] == "2026-11-06" and payload["kind"] == "exact"
    assert "created_at" not in payload
    bought = {r["symbol"] for r in payload["plan"]["rows"] if r["quantity"]}
    assert bought == {"AAA", "BBB"}
    with open_catalog() as con:
        assert holdings_store.orders_for(con, OWNER, "2026-11-06") == []
    saved = api.read_tentative("2026-11-06")
    assert saved["week"] == "2026-11-06" and saved["tentative"] is True

    # This week reads it beside the (empty) orders of the week, and only for that week.
    view = client.get("/api/orders").json()
    assert view["orders"] == [] and view["tentative"]["week"] == "2026-11-06"
    assert api.read_tentative("2026-11-13") is None

    # The page's button runs the same plan as a background job.
    started = client.post("/api/orders/tentative/run")
    assert started.status_code == 202 and started.json()["started"] is True
    job = _wait(api.TENTATIVE_JOBS)
    assert job["status"] == "done", job["error"]
    assert client.get("/api/orders").json()["tentative_job"]["status"] == "done"


def test_no_saved_plan_is_no_tentative_orders(client):
    assert api.read_tentative("2026-11-06") is None
    assert client.get("/api/orders").json()["tentative"] is None


def test_a_tentative_lot_plan_books_nothing_and_leaves_the_friday_run_unchanged(
    client, monkeypatch
):
    """The Kite + lots path: on the Friday itself a real run would book Kite's top-up to lot 1,
    move the pending lot and save the orders. The tentative plan shows the same lots and the
    booking it would make, and writes none of it; the real run afterwards does exactly what it
    would have done."""
    gid, ids = _setup(client, monkeypatch, 1, "2026-10-23")
    with open_catalog() as con:
        lots.append(
            con,
            OWNER,
            gid,
            [
                {"sleeve_id": ids[0], "symbol": r["symbol"], "delta": r["quantity"], "kind": "seed"}
                for r in LOT1
            ],
            "2026-10-20T12:25:13+05:30",
        )
        lots.set_pending(con, OWNER, gid, ids[0], "2026-10-20T12:25:13+05:30")
    _friday(monkeypatch, 2026, 10, 23)
    _snapshot([{**r, "quantity": r["quantity"] + 2} for r in LOT1] + OUTSIDE, 60_000.0)
    before = _everything_stored()

    payload = api.tentative_orders(save=False)
    assert payload["tentative"] is True and "created_at" not in payload
    assert {lot["label"] for lot in payload["lots"]} == {"Lot 1", "Lot 2"}
    assert {(e["sleeve_id"], e["symbol"]) for e in payload["ledger"]["booked"]} == {
        (ids[0], r["symbol"]) for r in LOT1
    }
    assert _everything_stored() == before
    with open_catalog() as con:
        assert lots.pending(con, OWNER, gid) == ids[0]
        assert holdings_store.orders_for(con, OWNER, "2026-10-23") == []
    assert api.read_tentative("2026-10-23") is None

    payload = api._compute_orders("scheduled")
    assert {(e["sleeve_id"], e["symbol"]) for e in payload["ledger"]["booked"]} == {
        (ids[0], r["symbol"]) for r in LOT1
    }
    with open_catalog() as con:
        assert lots.pending(con, OWNER, gid) == ids[1]
        assert len(holdings_store.orders_for(con, OWNER, "2026-10-23")) == 1


# ---- the one Momentum message of the week (owner, 2026-12-25)


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(notify, "send", out.append)
    monkeypatch.setattr("momentum_backtesting.config.load_repo_env", lambda: None)
    return out


def _run(*args):
    from typer.testing import CliRunner

    return CliRunner().invoke(cli.app, ["orders", *args])


def _rules(week, breached=False):
    report = live_rules.Report(stage=1, week=week, weeks=9)
    report.findings = [
        live_rules.Finding("drawdown", "breach", "Drawdown 21 %", "detail", "Cut to half")
    ] * breached
    this_week.state_dir().mkdir(parents=True, exist_ok=True)
    live_rules.save_last(report, "info", "Live rules", this_week.state_dir())


def test_the_order_day_sends_one_message_with_the_orders_and_what_changed(
    client, monkeypatch, sent
):
    _paper_headline(client, monkeypatch)
    _friday(monkeypatch, 2026, 11, 5)
    _rules("2026-10-30", breached=True)
    planned = api.tentative_orders()
    got = _run("run", "--send")
    assert got.exit_code == 0, got.output
    assert len(sent) == 1
    assert sent[0].title.startswith("Today's Momentum orders")
    assert "BUY AAA" in sent[0].body and "Same stocks as decided on" in sent[0].body
    assert "Live-money rule: Drawdown 21 %. Cut to half" in sent[0].body
    # a stock the saved plan had and today's orders do not is said
    planned["plan"]["rows"][0]["symbol"] = "GONE"
    with open_catalog() as con:
        holdings_store.save_planned(con, OWNER, planned)
        saved = holdings_store.orders_for(con, OWNER, "2026-11-06")
    assert "no longer BUY GONE" in api.order_day_message(saved[0]).body


def test_a_busy_catalog_never_holds_back_the_message(client, monkeypatch, sent):
    _paper_headline(client, monkeypatch)
    _friday(monkeypatch, 2026, 11, 5)

    def busy(week):
        raise RuntimeError("catalog busy")

    monkeypatch.setattr(api, "read_tentative", busy)
    assert _run("run", "--send").exit_code == 0
    assert len(sent) == 1 and "BUY AAA" in sent[0].body


def test_a_run_that_plans_nothing_keeps_the_saved_plan(client, monkeypatch):
    _paper_headline(client, monkeypatch)
    _friday(monkeypatch, 2026, 11, 5)
    api.tentative_orders()
    monkeypatch.setattr(api, "_orders_signal", lambda *a: (None, "unavailable", "old data", None))
    assert api.tentative_orders().get("plan") is None
    assert api.read_tentative("2026-11-06")["plan"]["rows"]


def test_an_order_day_that_fails_says_why_once_with_the_saved_plan(client, monkeypatch, sent):
    _paper_headline(client, monkeypatch)
    _friday(monkeypatch, 2026, 11, 5)
    planned = api.tentative_orders(save=False)
    tries = []

    def broken():
        tries.append(1)
        raise RuntimeError("Kite holdings could not be read (no login today)")

    monkeypatch.setattr(cli, "_sync_broker", broken)
    monkeypatch.setattr("momentum_backtesting.weekly.week_ending_on_or_before", lambda d: _WEEK)
    with open_catalog() as con:
        holdings_store.save_planned(con, OWNER, planned)
    got = _run("run", "--send")
    assert got.exit_code == 1 and len(tries) == 1
    assert [n.title.split(" — ")[0] for n in sent] == ["Today's Momentum orders are not ready"]
    assert "no login today" in sent[0].body and "BUY AAA" in sent[0].body


def test_a_failed_try_is_repeated_until_the_deadline(monkeypatch):
    import datetime as dt

    clock = [dt.datetime(2026, 11, 6, 9, 35, tzinfo=notify.IST)]

    class Fixed(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return clock[0]

    monkeypatch.setattr(dt, "datetime", Fixed)
    monkeypatch.setattr(
        time, "sleep", lambda s: clock.__setitem__(0, clock[0] + dt.timedelta(seconds=s))
    )
    tries = []

    def attempt():
        tries.append(f"{clock[0]:%H:%M}")
        if len(tries) < 3:
            raise RuntimeError("busy")
        return "ok"

    assert cli._attempts(attempt, "10:00") == ("ok", None)
    assert tries == ["09:35", "09:40", "09:45"]
    tries.clear()

    def never():
        tries.append(1)
        raise RuntimeError("still busy")

    clock[0] = dt.datetime(2026, 11, 6, 9, 35, tzinfo=notify.IST)
    assert cli._attempts(never, "10:00") == (None, "still busy")
    assert f"{clock[0]:%H:%M}" == "09:50"  # another run could end after 10:00
    tries.clear()
    clock[0] = dt.datetime(2026, 11, 6, 12, 0, tzinfo=notify.IST)  # caught up after a sleep
    assert cli._attempts(never, "10:00") == (None, "still busy") and len(tries) == 1


@pytest.mark.parametrize("trouble", [None, "breach", "stale", "plan"])
def test_friday_evening_saves_next_weeks_plan_and_speaks_only_when_needed(
    client, monkeypatch, sent, trouble
):
    _paper_headline(client, monkeypatch)
    monkeypatch.setattr(
        "momentum_backtesting.weekly.week_ending_on_or_before", lambda d: date(2026, 10, 30)
    )
    _rules("2026-10-23" if trouble == "stale" else "2026-10-30", breached=trouble == "breach")
    if trouble == "plan":
        monkeypatch.setattr(
            api, "_orders_signal", lambda *a: (None, "unavailable", "The stock data is old.", None)
        )
    got = _run("next", "--send")
    assert got.exit_code == (1 if trouble == "plan" else 0), got.output
    assert api.read_tentative("2026-11-06")["week"] == "2026-11-06"
    words = {"breach": "Drawdown 21 %", "stale": "not checked", "plan": "The stock data is old."}
    assert len(sent) == (0 if trouble is None else 1)
    if trouble:
        assert words[trouble] in sent[0].body
