"""BL-200: the rebalance log built over the fills reconciliation (pure)."""

from __future__ import annotations

from momentum_backtesting import rebalance_log as rl

START = "2026-10-16"


def _row(symbol, status, *, shares=None, side="buy", plan=None, price=None, avg=None):
    return {
        "symbol": symbol,
        "status": status,
        "side": side,
        "shares": shares,
        "shares_first_day": shares,
        "avg_first_day": avg,
        "shares_later": None,
        "avg_later": None,
        "plan_shares": plan,
        "plan_price": price,
        "model_shares": None,
        "friday_close": None,
    }


def _rebalance(week, lot, sleeve, rows, session=None):
    return {
        "week": week,
        "lot": lot,
        "sleeve_id": sleeve,
        "rows": rows,
        "next_session": session,
        "new_lot": True,
        "first_trade_day": week,
        "orders_at": None,
        "totals": {"real_charges": 10.0},
    }


def _build(rebalances, *, through="2026-11-10", events=None, **kw):
    groups = [{"group_id": "g", "name": "Four", "rebalances": rebalances, "outside_lots": []}]
    out = rl.build(
        groups,
        {"g": events or []},
        paper_start=START,
        notes_through=through,
        lots_per_group={"g": 4},
        **kw,
    )
    return {b["week"]: b for b in out["groups"][0]["blocks"]}


def test_week_numbers_count_fridays_from_the_paper_start():
    assert rl.week_number("2026-10-16", START) == 1
    assert rl.week_number("2026-10-23", START) == 2
    assert rl.week_number("2026-11-13", START) == 5


def test_status_done_partly_and_the_lines_net_per_stock():
    blocks = _build(
        [
            _rebalance("2026-10-16", "Lot 1", "a", [_row("ALPHA", "done", shares=33, avg=400)]),
            _rebalance(
                "2026-10-23",
                "Lot 2",
                "b",
                [
                    _row("BRAVO", "done", shares=42, avg=310),
                    _row("CHARLIE", "missed", plan=21, price=578),
                    _row("LIMA", "held"),
                ],
            ),
        ]
    )
    assert blocks["2026-10-16"]["status"] == rl.DONE
    week2 = blocks["2026-10-23"]
    assert week2["status"] == rl.PARTLY
    # only what was traded: the suggested CHARLIE is counted, never listed; held is no trade
    assert [line["symbol"] for line in week2["lines"]] == ["BRAVO"]
    assert week2["lines"][0]["value"] == 42 * 310
    assert week2["not_traded"] == 1
    assert week2["bought"] == 42 * 310


def test_nothing_traded_waits_for_the_monday_notes_then_is_not_done_and_folded():
    rebalance = _rebalance("2026-10-30", "Lot 3", "c", [_row("ALPHA", "missed", plan=23)])
    waiting = _build([rebalance], through="2026-11-01")["2026-10-30"]
    assert waiting["status"] == rl.WAITING and waiting["folded_into"] is None
    missed = _build([rebalance], through="2026-11-02")["2026-10-30"]
    assert missed["status"] == rl.NOT_DONE
    assert missed["lines"] == [] and missed["not_traded"] == 1
    # no later due week stored yet: the lot's next turn, four Fridays on
    assert missed["folded_into"] == {"week": "2026-11-27", "week_no": 7, "scheduled": True}


def test_a_missed_week_folds_into_the_lots_next_stored_due_week():
    blocks = _build(
        [
            _rebalance("2026-10-30", "Lot 3", "c", [_row("ALPHA", "missed", plan=23)]),
            _rebalance("2026-11-27", "Lot 3", "c", [_row("ALPHA", "done", shares=23, avg=1)]),
        ]
    )
    assert blocks["2026-10-30"]["folded_into"] == {
        "week": "2026-11-27",
        "week_no": 7,
        "scheduled": False,
    }


def test_holding_after_is_the_ledger_before_the_friday_plus_the_weeks_fills():
    events = [
        {"sleeve_id": "a", "symbol": "ALPHA", "delta": 33, "at": "2026-10-23T14:20"},
        {"sleeve_id": "a", "symbol": "BRAVO", "delta": 40, "at": "2026-10-23T14:20"},
        {"sleeve_id": "b", "symbol": "JULIET", "delta": 5, "at": "2026-10-23T14:20"},
        {"sleeve_id": "a", "symbol": "KILO", "delta": 9, "at": "2026-11-13T14:30"},
    ]
    week5 = _rebalance(
        "2026-11-13",
        "Lot 1",
        "a",
        [
            _row("BRAVO", "done", shares=40, side="sell", avg=330),
            _row("INDIA", "done", shares=10, avg=370),
        ],
    )
    block = _build([week5], events=events)["2026-11-13"]
    assert block["holding_after"] == [
        {"symbol": "ALPHA", "shares": 33.0},
        {"symbol": "INDIA", "shares": 10},
    ]
    assert block["sold"] == 40 * 330 and block["bought"] == 10 * 370


def test_blocks_are_newest_first_and_filtered_by_date():
    out = _build(
        [
            _rebalance("2026-10-16", "Lot 1", "a", [_row("N", "done", shares=1, avg=1)]),
            _rebalance("2026-10-23", "Lot 2", "b", [_row("N", "done", shares=1, avg=1)]),
        ],
        start="2026-10-20",
    )
    assert list(out) == ["2026-10-23"]


def test_notes_through_reads_the_kite_mailbox_check():
    cursor = {
        "me|kite/BZ1": {"checked_at": "2026-11-02T10:00:10.564Z"},  # 15:30 IST: not 2 Nov's note
        "me|angelone/R1": {"checked_at": "2026-11-03T10:00:00Z"},
    }
    assert rl.notes_through(cursor) == "2026-11-01"
    cursor["me|kite/BZ1"]["checked_at"] = "2026-11-02T18:30:00Z"  # 00:00 IST on 3 Nov
    assert rl.notes_through(cursor) == "2026-11-02"
    assert rl.notes_through({}, "2026-10-23") == "2026-10-23"


def test_no_paper_start_gives_no_groups():
    assert rl.build([], {}, paper_start=None, notes_through=None, lots_per_group={})["groups"] == []


def test_the_route_passes_the_dates_and_refuses_a_bad_one(monkeypatch):
    from fastapi.testclient import TestClient

    from momentum_backtesting import api, forward_run

    seen = {}

    def fake(start=None, end=None):
        seen.update(start=start, end=end)
        return {"paper_start": START, "notes_through": None, "groups": []}

    monkeypatch.setattr(forward_run, "rebalance_log", fake)
    client = TestClient(api.create_app())
    got = client.get("/api/lots/rebalances", params={"from": "2026-10-01", "to": "2026-11-30"})
    assert got.status_code == 200 and got.json()["groups"] == []
    assert seen == {"start": "2026-10-01", "end": "2026-11-30"}
    assert client.get("/api/lots/rebalances", params={"from": "Oct"}).status_code == 422


def test_kite_check_compares_the_snapshot_with_what_the_lots_hold_now():
    events = [{"sleeve_id": "c", "symbol": "GOLF", "delta": 4, "at": "2026-10-10T14:00"}]
    rebalances = [
        _rebalance("2026-10-16", "Lot 1", "a", [_row("ALPHA", "done", shares=33, avg=1)]),
        _rebalance("2026-10-23", "Lot 2", "b", [_row("ALPHA", "done", shares=33, avg=1)]),
    ]
    groups = [{"group_id": "g", "name": "F", "rebalances": rebalances, "outside_lots": []}]
    kite = {
        "synced_at": "2026-11-02T22:17",
        "cash": 40000.0,
        "holdings": {"ALPHA": 66, "GOLF": 4, "DELTA": 1},
    }
    out = rl.build(
        groups,
        {"g": events},
        paper_start=START,
        notes_through="2026-11-10",
        lots_per_group={"g": 4},
        kite=kite,
        start="2026-10-20",  # the date filter does not hide what a lot holds now
    )
    check = out["kite_check"]
    assert check["differences"] == [{"symbol": "DELTA", "kite": 1, "lots": 0.0, "outside": 0.0}]
    assert check["matches"] is False and check["cash"] == 40000.0
    assert rl.kite_check(None, {}) is None


def test_shares_that_differ_from_the_orders_leave_the_week_partly_done():
    block = _build(
        [
            _rebalance(
                "2026-10-23",
                "Lot 2",
                "b",
                [_row("INDIA", "shares differ", shares=30, plan=35, avg=1)],
            )
        ]
    )["2026-10-23"]
    assert block["status"] == rl.PARTLY


def test_an_owners_correction_after_the_block_counts_in_the_kite_check():
    events = [
        # booked after the Friday: a seed books the week's own fills (already counted)...
        {
            "sleeve_id": "a",
            "symbol": "ALPHA",
            "delta": 33,
            "at": "2026-10-21T08:55",
            "kind": "seed",
        },
        # ...an assignment is the owner's correction, and clears the difference
        {
            "sleeve_id": "a",
            "symbol": "DELTA",
            "delta": 1,
            "at": "2026-11-03T09:00",
            "kind": "assigned",
        },
    ]
    rebalances = [_rebalance("2026-10-16", "Lot 1", "a", [_row("ALPHA", "done", shares=33, avg=1)])]
    groups = [{"group_id": "g", "name": "F", "rebalances": rebalances, "outside_lots": []}]
    kite = {"synced_at": "x", "cash": 1.0, "holdings": {"ALPHA": 33, "DELTA": 1}}
    out = rl.build(
        groups,
        {"g": events},
        paper_start=START,
        notes_through="2026-11-10",
        lots_per_group={"g": 4},
        kite=kite,
    )
    assert out["kite_check"]["matches"] is True


def test_every_fill_of_the_week_shows_even_when_no_lot_claims_it():
    rebalances = [
        _rebalance("2026-10-16", "Lot 1", "a", [_row("ALPHA", "done", shares=33, avg=400)]),
        _rebalance("2026-10-23", "Lot 2", "b", [_row("DELTA", "done", shares=1, avg=7065)]),
    ]
    outside = [
        # bought Monday, sold Wednesday: both inside week 1 (16 Oct 14:00 to 23 Oct 14:00)
        {
            "day": "2026-10-19",
            "time": "10:00:00",
            "symbol": "ECHO",
            "side": "buy",
            "qty": 20,
            "price": 200,
        },
        {
            "day": "2026-10-19",
            "time": "10:00:00",
            "symbol": "ECHO",
            "side": "buy",
            "qty": 30,
            "price": 200,
        },
        {
            "day": "2026-10-21",
            "time": "11:00:00",
            "symbol": "ECHO",
            "side": "sell",
            "qty": 50,
            "price": 190,
        },
        # Friday 23 Oct after 14:00: week 2
        {
            "day": "2026-10-23",
            "time": "15:00:00",
            "symbol": "DELTA",
            "side": "buy",
            "qty": 1,
            "price": 1000,
        },
        # Friday 30 Oct before 14:00: still week 2's
        {
            "day": "2026-10-30",
            "time": "10:00:00",
            "symbol": "INDIA",
            "side": "sell",
            "qty": 5,
            "price": 100,
        },
        # a week with no block at all
        {
            "day": "2026-11-11",
            "time": "11:00:00",
            "symbol": "HOTEL",
            "side": "buy",
            "qty": 2,
            "price": 50,
        },
    ]
    groups = [{"group_id": "g", "name": "F", "rebalances": rebalances, "outside_lots": outside}]
    out = rl.build(
        groups, {"g": []}, paper_start=START, notes_through="2026-11-20", lots_per_group={"g": 4}
    )
    blocks = {b["week"]: b for b in out["groups"][0]["blocks"]}
    week1 = blocks["2026-10-16"]
    # ECHO was bought and sold inside the week: netted away (owner, 2026-11-05), no line
    assert [x["symbol"] for x in week1["lines"]] == ["ALPHA"]
    assert week1["status"] == rl.DONE  # the lot's own orders decide the status
    assert week1["holding_after"] == [{"symbol": "ALPHA", "shares": 33.0}]
    assert week1["bought"] == 33 * 400 and week1["sold"] == 0
    week2 = blocks["2026-10-23"]
    # the lot's DELTA buy and the outside DELTA buy stay two lines: an outside trade never
    # changes the lot's line
    assert [
        (x["symbol"], x["side"], x["shares"]) for x in week2["lines"] if x["status"] == "done"
    ] == [("DELTA", "buy", 1.0)]
    assert [(x["symbol"], x["side"]) for x in week2["lines"] if x["status"] == rl.OUTSIDE] == [
        ("DELTA", "buy"),
        ("INDIA", "sell"),
    ]
    alone = blocks["2026-11-06"]
    assert alone["lot"] is None and alone["status"] == rl.NO_LOT and alone["week_no"] == 4


def test_shares_bought_outside_any_lot_count_in_the_kite_check():
    rebalances = [
        _rebalance("2026-10-23", "Lot 2", "b", [_row("ECHO", "done", shares=1, avg=7000)]),
    ]
    outside = [
        # the same stock bought once more that week, for no lot
        {
            "day": "2026-10-23",
            "time": "14:33:42",
            "symbol": "ECHO",
            "side": "buy",
            "qty": 1,
            "price": 7100,
        },
        {
            "day": "2026-10-27",
            "time": "10:00:00",
            "symbol": "FOX",
            "side": "buy",
            "qty": 5,
            "price": 10,
        },
        {
            "day": "2026-10-28",
            "time": "10:00:00",
            "symbol": "FOX",
            "side": "sell",
            "qty": 5,
            "price": 11,
        },
    ]
    groups = [{"group_id": "g", "name": "F", "rebalances": rebalances, "outside_lots": outside}]

    def check(holdings):
        return rl.build(
            groups,
            {"g": []},
            paper_start=START,
            notes_through="2026-11-10",
            lots_per_group={"g": 4},
            kite={"synced_at": "x", "cash": 1.0, "holdings": holdings},
        )["kite_check"]

    both = check({"ECHO": 2})
    assert both["matches"] is True
    assert both["not_in_lots"] == [{"symbol": "ECHO", "shares": 1.0}]  # FOX was sold again
    short = check({"ECHO": 3})
    assert short["differences"] == [{"symbol": "ECHO", "kite": 3, "lots": 1, "outside": 1.0}]

    # once the owner books that share to a lot, it is the lot's, not counted twice
    assign = {
        "sleeve_id": "b",
        "symbol": "ECHO",
        "delta": 1,
        "at": "2026-11-03T09:00",
        "kind": "assigned",
    }
    booked = rl.build(
        groups,
        {"g": [assign]},
        paper_start=START,
        notes_through="2026-11-10",
        lots_per_group={"g": 4},
        kite={"synced_at": "x", "cash": 1.0, "holdings": {"ECHO": 2}},
    )["kite_check"]
    assert booked["matches"] is True and booked["not_in_lots"] == []


def test_the_kite_sync_route_reads_kite_whatever_the_holdings_source(monkeypatch):
    from fastapi.testclient import TestClient

    from momentum_backtesting import api, holdings_sync, kite

    seen = []
    monkeypatch.setattr(holdings_sync, "sync", lambda source: seen.append(source) or {"rows": []})
    client = TestClient(api.create_app())
    assert client.post("/api/kite/sync").json() == {"rows": []}
    assert seen == ["kite"]

    def refused(source):
        raise kite.KiteCredentialsError("expired")

    monkeypatch.setattr(holdings_sync, "sync", refused)
    assert client.post("/api/kite/sync").status_code == 409


def test_a_lots_buys_and_sells_of_one_stock_in_a_week_show_as_one_net_line():
    """Owner, 2026-11-05: 6 bought and 2 sold is "buy 4"; 50 bought and 50 sold is no line."""
    blocks = _build(
        [
            _rebalance(
                "2026-10-30",
                "Lot 3",
                "c",
                [
                    _row("AETHER", "done", shares=6, avg=1800),
                    _row("AETHER", "extra", shares=2, side="sell", avg=1790),
                    _row("MICRON", "extra", shares=50, avg=188),
                    _row("MICRON", "extra", shares=50, side="sell", avg=182),
                ],
            )
        ]
    )
    week = blocks["2026-10-30"]
    assert [(x["symbol"], x["side"], x["shares"], x["status"]) for x in week["lines"]] == [
        ("AETHER", "buy", 4.0, "done")
    ]
    assert week["lines"][0]["value"] == 6 * 1800 - 2 * 1790
    assert week["bought"] == 6 * 1800 - 2 * 1790 and week["sold"] == 0


def test_a_morning_trade_belongs_to_the_week_whose_orders_it_came_from(monkeypatch):
    """Orders are made in the morning from the week of 1 Jan 2027, on the Thursday before a holiday
    Friday; the weeks before it kept 14:00."""
    from datetime import date

    from momentum_backtesting import holdings_store

    monkeypatch.setattr(holdings_store, "_holidays", lambda root: frozenset({date(2027, 3, 26)}))
    of = rl._friday_of
    assert of("2026-12-18", "10:00:00") == "2026-12-11"
    assert of("2026-12-18", "15:00:00") == "2026-12-18"
    assert of("2027-01-01", "09:50:00") == "2027-01-01"
    assert of("2026-12-31", "15:00:00") == "2026-12-25"
    assert of("2027-03-25", "09:50:00") == "2027-03-26"  # Good Friday is shut
    assert of("2027-03-24", "09:50:00") == "2027-03-19"
