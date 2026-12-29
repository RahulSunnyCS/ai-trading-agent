"""The rotation Telegram messages (BL-125): exact text of the evening layout, and of the morning
entry's printed text (`render_entry`; since 2026-11-09 nothing is sent in the morning)."""

from __future__ import annotations

from datetime import date

from option_backtesting.rotation import messages, tomorrow
from option_backtesting.rotation import result as rotation_result
from option_backtesting.rotation.result import DailyResult

DIR = ("SL21% · TSLnone · RECOST1 · MTMSL3000",)
WIDE = "SL115% · TSL15%/10% · REnone · MTMSL2500"
BUY = "SL25% · TSL1pt/1pt · RB09:17-09:27-high · MTMSL2000"


def _entry(day="2026-10-20", core=None, buy=(), track=None, **extra):
    core = core or ["N_p100_1202", "N_ditm1_0917", "N_wide_1117"]  # deliberately not in time order
    entry = {
        "day": day,
        "weekday": "Tue",
        "lists": {"C": {"core": core, "buy": list(buy)}},
        "hash": "f1a772478960abcd1111",
        "recorded_at": f"{day}T09:16:25+05:30",
        "before_first_entry": True,
        **extra,
    }
    if track:
        entry["track"] = track
    return entry


T1_CORE = ["N_ditm1-t1s36_0947", "N_p150-t1s11_0917", "N_p150-t1s11_1317"]

ADAPTIVE_NORMAL = f"""🎯 ADAPTIVE · Tue 20 Oct

1️⃣ 09:17  N_dir_ITM1
   {DIR[0]}
2️⃣ 11:17  N_widesl_OTM1
   {WIDE}
3️⃣ 12:02  N_widesl_p100
   {WIDE}"""

T1_NORMAL = """🎯 Tuned Adaptive

1️⃣ 09:17  N_widesl_p150
   SL60% · TSL15%/10% · REnone · MTMSL4000
2️⃣ 09:47  N_dir_ITM1
   SL20% · TSL10%/5% · RECOST2 · MTMSL4000
3️⃣ 13:17  N_widesl_p150
   SL60% · TSL15%/10% · REnone · MTMSL4000"""


def test_the_entry_text_on_a_normal_day_is_its_list_with_its_hash():
    assert messages.render_entry(_entry()) == f"{ADAPTIVE_NORMAL}\n\n🔒 f1a77247 · 09:16"
    t1 = _entry(core=T1_CORE, track="t1", hash="aaaaaaaa22222222")
    assert messages.render_entry(t1) == (
        T1_NORMAL.replace("🎯 Tuned Adaptive", "🎯 Tuned Adaptive · Tue 20 Oct", 1)
        + "\n\n🔒 aaaaaaaa · 09:16"
    )


def test_the_expiry_rule_has_one_line_and_the_optional_line_names_the_next_best():
    live = _entry(expiry_only="NIFTY")
    options = {"C": {"wide": "N_wide_1317", "dir": "N_ditm1_0947"}}
    text = messages.render_entry(live, options)
    assert text.splitlines()[:3] == [
        "🎯 ADAPTIVE · Tue 20 Oct",
        "⚡ Expiry day · NIFTY only",
        "",
    ]
    assert text.count("Expiry day") == 1
    assert "➕ Optional: Widesl 13:17 N_widesl_OTM1 · Dir 09:47 N_dir_ITM1" in text
    # no rule, no line; no options, no optional line
    plain = messages.render_entry(_entry())
    assert "Expiry day" not in plain and "Optional" not in plain


def test_a_buy_pick_is_listed_with_its_settings_and_when_it_buys():
    text = messages.render_entry(_entry(buy=["N_buy_0917"]))
    assert (
        "➕ Buy\n"
        "   09:17  N_buy_p50\n"
        f"   {BUY}\n"
        "   ⏳ buys only if the premium breaks the range high"
    ) in text


def test_a_late_entry_says_so_first_and_once():
    for entry in (
        _entry(before_first_entry=False),
        _entry(core=T1_CORE, track="t1", before_first_entry=False),
    ):
        text = messages.render_entry(entry)
        assert text.splitlines()[0] == "⚠️ LATE · not a forward entry"
        assert text.count("LATE") == 1


def test_a_t1_entry_that_follows_on_its_own_uses_the_t1_layout_and_its_own_hash():
    t1 = _entry(core=T1_CORE, track="t1", hash="aaaaaaaa22222222", expiry_only="NIFTY")
    text = messages.render_entry(t1, {"C": {"wide": "N_wide_1117", "dir": "N_ditm1_0917"}})
    assert text.splitlines()[:3] == [
        "🎯 Tuned Adaptive · Tue 20 Oct",
        "⚡ Expiry day · NIFTY only",
        "",
    ]
    assert text.endswith("\n\n🔒 aaaaaaaa · 09:16")
    assert "ADAPTIVE" not in text


def test_a_dry_run_has_no_hash_to_show():
    assert messages.footer({"hash": "(dry run)", "recorded_at": "2026-10-20T09:16:25+05:30"}) == (
        "🔒 dry run · 09:16"
    )


def test_a_strategy_with_no_file_is_shown_by_its_id_without_a_params_line():
    text = messages.render_entry(_entry(core=["N_wide_9999", "N_wide_1117", "N_ditm1_0917"]))
    assert "1️⃣ 09:17  N_dir_ITM1\n" in text
    assert "3️⃣ N_wide_9999" in text  # shown as given: no time, no params line
    assert text.count("MTMSL") == 2


def test_money_is_signed_with_a_real_minus():
    assert messages.rupees(1240) == "+₹1,240"
    assert messages.rupees(-460.4) == "−₹460"
    assert messages.rupees(0) == "₹0"
    assert messages.rupees(-0.2) == "₹0"


# -- evening ------------------------------------------------------------------------------------

T1_ROWS = [("N_ditm1-t1s36_0947", -280.0), ("N_p150-t1s11_0917", -30.0)]


def _next(
    day=date(2026, 10, 21),
    core=None,
    buy=(),
    options=None,
    expiry_only=None,
    dte=None,
    dte_source=None,
):
    return tomorrow.NextPicks(
        day,
        day.strftime("%a"),
        core or ["N_wide_1117", "N_ditm1_0917", "N_p100_1202"],
        list(buy),
        options,
        expiry_only,
        dte,
        dte_source,
    )


def test_the_evening_message_for_a_normal_day():
    month_block = ["📅 Paper profit", "October so far:  +₹10 · won 1 of 1"]
    text = messages.render_result(
        date(2026, 10, 20),
        (-310.0, T1_ROWS),
        _next(core=T1_CORE),
        month=month_block,
        private=["✅ Margin for Wed, Shoonya: fits, ₹1 L spare"],
    )
    assert (
        text
        == """📊 Tue 20 Oct · Tuned Adaptive   −₹310

🔴 09:17  N_widesl_p150   −₹30
🔴 09:47  N_dir_ITM1   −₹280
1 lot each, after costs

━━━━━━━━━━━━━━━
➡️ Wed 21 Oct

1️⃣ 09:17 · N_widesl_p150
SL 60% · TSL 15%/10%
No re-entry · MTM stop ₹4,000

2️⃣ 09:47 · N_dir_ITM1
SL 20% · TSL 10%/5%
2 re-entries at cost · MTM stop ₹4,000

3️⃣ 13:17 · N_widesl_p150
SL 60% · TSL 15%/10%
No re-entry · MTM stop ₹4,000

━━━━━━━━━━━━━━━
📅 Paper profit
October so far:  +₹10 · won 1 of 1

━━━━━━━━━━━━━━━
🔒 Only for you
✅ Margin for Wed, Shoonya: fits, ₹1 L spare"""
    )


def test_settings_are_put_into_words_and_an_unknown_one_is_kept():
    assert messages.setting_lines("SL21% · TSLnone · RECOST1 · MTMSL3000") == [
        "SL 21% · No trail",
        "1 re-entry at cost · MTM stop ₹3,000",
    ]
    assert messages.setting_lines("SL1% · REASAP2 · MTMSLnone · MTMTP500 · ROLL30") == [
        "SL 1%",
        "2 re-entries at once · No MTM stop · MTM target ₹500 · ROLL30",
    ]
    assert messages.setting_lines("") == []


def test_a_buy_row_is_in_the_result_and_in_the_total_and_tomorrow_lists_it_in_full():
    rows = [*T1_ROWS, ("N_buy_0917", -100.0), ("N_wide_1117", 500.0)]
    text = messages.render_result(
        date(2026, 10, 20),
        (90.0, rows),
        _next(buy=["N_buy_0917"], options={"wide": "N_wide_1317", "dir": None}),
    )
    assert text.startswith("📊 Tue 20 Oct · Tuned Adaptive   +₹90\n")
    assert "🟢 11:17  N_widesl_OTM1   +₹500" in text
    assert "🔴 ➕ 09:17  N_buy_p50   −₹100" in text
    assert "➕ Buy\n09:17  N_buy_p50\nSL 25%" in text and "⏳ buys only if" in text
    assert "➕ Optional: Widesl 13:17 N_widesl_OTM1" in text


def test_tomorrow_being_a_rule_day_is_one_short_line():
    day = date(2026, 10, 16)
    text = messages.render_result(
        day, (10.0, T1_ROWS[:1]), _next(date(2026, 10, 19), expiry_only="NIFTY")
    )
    assert "➡️ Mon 19 Oct\n⚡ NIFTY only\n\n1️⃣" in text
    assert "Expiry day" not in text
    plain = messages.render_result(day, (10.0, T1_ROWS[:1]), _next())
    assert "only" not in plain.replace("Adaptive", "")


def test_t1_that_is_not_ready_is_one_line_and_its_tomorrow_follows_suit():
    text = messages.render_result(
        date(2026, 10, 20),
        "🎯 Tuned Adaptive · result not ready",
        "🎯 Tuned Adaptive · not ready",
    )
    assert text == (
        "📊 Tue 20 Oct\n🎯 Tuned Adaptive · result not ready\n\n━━━━━━━━━━━━━━━\n"
        "🎯 Tuned Adaptive · not ready"
    )


def test_no_tomorrow_means_no_section():
    text = messages.render_result(date(2026, 10, 20), (-310.0, T1_ROWS))
    assert "➡️" not in text and text.endswith("1 lot each, after costs")


def test_the_t1_followup_is_a_message_of_its_own():
    done = DailyResult(date(2026, 10, 20), "Tue", {"C": -310.0}, "h", {"C": T1_ROWS}, track="t1")
    text = rotation_result.render_t1_followup(done, _next(core=T1_CORE))
    assert text.startswith("📊 Tue 20 Oct · Tuned Adaptive   −₹310\n")
    assert "➡️ Wed 21 Oct\n\n1️⃣ 09:17 · N_widesl_p150" in text


# -- DTE (2026-10-23) and the next day's list, no longer tentative (2026-11-09) ---------------

DTE = {"NIFTY": "2", "SENSEX": "4"}


def test_the_evening_next_day_is_not_tentative_and_adaptive_says_its_dte():
    """Owner, 2026-11-09: the evening's list is what trades, so it is not called tentative."""
    text = messages.render_result(date(2026, 10, 20), (-310.0, T1_ROWS), _next(dte=DTE))
    assert "➡️ Wed 21 Oct\nNIFTY 2 DTE · SENSEX 4 DTE\n\n1️⃣" in text
    assert "Tentative" not in text and "tentative" not in text
    assert messages.dte_text({"NIFTY": "7+", "SENSEX": "unknown"}) == "NIFTY 7+ DTE"
    assert messages.dte_text(None) == ""


def test_the_evening_heading_says_when_its_dte_is_the_calendars():
    """The listed contracts could not be read, so the list was ranked on the reference calendar,
    which can be a bucket off in a holiday week (2026-11-04): the heading says so."""
    text = messages.render_result(
        date(2026, 10, 20), (-310.0, T1_ROWS), _next(dte=DTE, dte_source="calendar")
    )
    assert "NIFTY 2 DTE · SENSEX 4 DTE · calendar DTE\n\n1️⃣" in text
    listed = messages.render_result(
        date(2026, 10, 20), (-310.0, T1_ROWS), _next(dte=DTE, dte_source="master")
    )
    assert "calendar" not in listed


def test_the_evening_lists_are_kept_and_the_t1_followup_adds_to_them(tmp_path):
    sent_on = date(2026, 10, 20)
    rotation_result.save_tentative(
        sent_on, _next(dte=DTE), "🎯 Tuned Adaptive · not ready", tmp_path
    )
    doc = rotation_result.read_tentative("2026-10-21", tmp_path)
    assert doc == {
        "adaptive": {
            "day": "2026-10-21",
            "sent_on": "2026-10-20",
            "core": ["N_wide_1117", "N_ditm1_0917", "N_p100_1202"],
            "buy": [],
            "dte": DTE,  # for the live board before the entry is written (2026-11-09)
        }
    }
    rotation_result.save_tentative(sent_on, None, _next(core=T1_CORE), tmp_path)
    doc = rotation_result.read_tentative(date(2026, 10, 21), tmp_path)
    assert doc["t1"]["core"] == T1_CORE and doc["adaptive"]["core"][0] == "N_wide_1117"
    assert rotation_result.read_tentative("2026-10-22", tmp_path) == {}
