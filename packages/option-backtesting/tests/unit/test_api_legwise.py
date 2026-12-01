import time
from datetime import date, timedelta

import pytest
import yaml
from fastapi.testclient import TestClient

from option_backtesting.api import legwise_routes
from option_backtesting.api.app import create_app

STRATEGY = {
    "id": "t1",
    "underlying": "NIFTY",
    "entry_time": "09:20",
    "exit_time": "15:00",
    "legs": [
        {
            "id": "ce",
            "lots": 1,
            "position": "sell",
            "option_type": "CE",
            "strike": {"closest_premium": 60},
            "stop_loss": {"percent": 50},
            "trail_sl": {"points": [10, 5]},
        }
    ],
    "overall": {"stop_loss_inr": 2000},
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(legwise_routes, "LEGWISE_DIR", tmp_path / "strategies")
    monkeypatch.setenv("TRADING_DATA_ROOT", str(tmp_path / "data"))
    return TestClient(create_app(tmp_path / "cache"))


def test_save_writes_validated_yaml_and_lists_it(client, tmp_path):
    assert client.put("/legwise/strategies/my_one", json={"strategy": STRATEGY}).status_code == 200
    saved = yaml.safe_load((tmp_path / "strategies" / "my_one.yaml").read_text())
    assert saved["strategy"]["legs"][0]["trail_sl"] == {"points": [10, 5]}
    [listed] = client.get("/legwise/strategies").json()
    assert listed["name"] == "my_one" and listed["strategy"]["id"] == "t1"


@pytest.mark.parametrize("name", ["Bad-Name", "a.b", "x" * 65])
def test_save_rejects_unsafe_names_before_touching_disk(client, tmp_path, name):
    response = client.put(f"/legwise/strategies/{name}", json={"strategy": STRATEGY})
    assert response.status_code == 422 and "error" in response.json()
    assert not (tmp_path / "strategies").exists()


def test_invalid_strategy_is_reported_not_saved(client, tmp_path):
    bad = {**STRATEGY, "exit_time": "09:00"}
    assert client.post("/legwise/validate", json={"strategy": bad}).json()["valid"] is False
    assert client.put("/legwise/strategies/x", json={"strategy": bad}).status_code == 422
    assert not (tmp_path / "strategies" / "x.yaml").exists()


def test_backtest_without_collected_days_is_a_clear_404(client):
    response = client.post("/legwise/backtest", json={"strategy": STRATEGY})
    assert response.status_code == 404
    assert "no collected NIFTY days" in response.json()["error"]


def _capture_run(monkeypatch, result=None, raises=None, skip=None):
    """Replace the engine run with one that records how it was called."""
    calls = []

    def fake(strategy, root, start=None, end=None, **kwargs):
        calls.append(kwargs)
        if skip:
            kwargs["skipped"].update(skip)
        if raises is not None:
            raise raises
        return result or []

    monkeypatch.setattr(legwise_routes, "run_legwise", fake)
    return calls


def test_backtest_defaults_keep_one_minute_bars_and_skip_excluded_days(client, monkeypatch):
    calls = _capture_run(monkeypatch)
    assert client.post("/legwise/backtest", json={"strategy": STRATEGY}).status_code == 404
    assert calls[0]["bars"] == "1m" and calls[0]["include_excluded"] is False


def test_backtest_passes_bars_and_include_excluded_to_the_engine(client, monkeypatch):
    calls = _capture_run(monkeypatch)
    client.post(
        "/legwise/backtest",
        json={"strategy": STRATEGY, "bars": "5m", "include_excluded": True},
    )
    assert calls[0]["bars"] == "5m" and calls[0]["include_excluded"] is True


def test_backtest_refuses_an_unknown_bar_size_before_running(client, monkeypatch):
    calls = _capture_run(monkeypatch)
    response = client.post("/legwise/backtest", json={"strategy": STRATEGY, "bars": "15m"})
    assert response.status_code == 422 and "bars must be one of" in response.json()["error"]
    assert calls == []


def test_days_that_exist_but_could_not_run_are_not_called_an_empty_range(client, monkeypatch):
    skip = {
        date(2014, 3, 3): "no 5-minute snapshot (tdata derived rebuild)",
        date(2014, 3, 4): "no 5-minute snapshot (tdata derived rebuild)",
    }
    _capture_run(monkeypatch, skip=skip)
    response = client.post("/legwise/backtest", json={"strategy": STRATEGY, "bars": "5m"})
    assert response.status_code == 404
    error = response.json()["error"]
    assert error.startswith("no collected NIFTY days in that range")  # the old text still leads
    assert "2 days skipped" in error and "no 5-minute snapshot" in error


def test_a_strategy_five_minute_bars_cannot_run_is_a_422_with_the_reason(client, monkeypatch):
    from option_backtesting.legwise.market import UnsupportedOn5m

    _capture_run(monkeypatch, raises=UnsupportedOn5m("09:22 is not on a 5-minute mark"))
    response = client.post("/legwise/backtest", json={"strategy": STRATEGY, "bars": "5m"})
    assert response.status_code == 422
    assert "not on a 5-minute mark" in response.json()["error"]


def test_daily_job_runs_in_background_and_reports_its_log(client, monkeypatch):
    sent = []
    monkeypatch.setattr("option_backtesting.notify.send", lambda n: (sent.append(n), (True, ""))[1])
    client.put("/legwise/strategies/my_one", json={"strategy": STRATEGY})
    started = client.post("/legwise/daily", json={"date": "2026-09-29", "fetch": False}).json()
    assert started == {"state": "running", "day": "2026-09-29"}
    for _ in range(600):  # judging the (empty) day in data_quality takes a few seconds
        job = client.get("/legwise/daily").json()
        if job["state"] != "running":
            break
        time.sleep(0.05)
    assert job["state"] == "done"
    assert any("skipped" in line for line in job["log"])  # no data collected in tmp
    [message] = sent
    assert message.severity == "warn" and "skipped" in message.body


def test_daily_job_runs_the_same_routine_as_obt_daily(client, monkeypatch):
    """The dashboard's evening run used to skip refresh_day: the day was never judged in
    data_quality, no derived tables were built and the summary had no data verdicts."""
    from option_backtesting.legwise import daily, evening

    calls = {}

    def collect(day, underlyings, **_kwargs):
        calls["collect"] = (day, underlyings)
        return evening.Collection(3, "fyers")

    def refresh(_root, day, underlyings, log):
        calls["refresh"] = (day, underlyings)
        log("refresh ran")
        return daily.DayCheck(["data usable: NIFTY"], problems=False)

    def telegram_summary(*args, **_kwargs):
        calls["telegram"] = args
        return "message"

    monkeypatch.setattr(evening, "collect_with_fallback", collect)
    monkeypatch.setattr(evening, "refresh_day", refresh)
    monkeypatch.setattr(evening, "run_day", lambda _day, _root, _files: [])
    monkeypatch.setattr(evening, "telegram_summary", telegram_summary)
    monkeypatch.setattr("option_backtesting.notify.send", lambda _n: (True, ""))
    monkeypatch.setattr(legwise_routes, "_job", legwise_routes._Job(state="running"))

    legwise_routes._run_daily(date(2026, 9, 29), fetch=True, telegram=True)

    underlyings = list(legwise_routes.UNDERLYINGS)
    assert calls["collect"] == (date(2026, 9, 29), underlyings)
    assert calls["refresh"] == (date(2026, 9, 29), underlyings)
    *_, errors, check, notes = calls["telegram"]
    assert (
        notes == [] and errors == 3 and check.lines == ["data usable: NIFTY"]
    )  # verdicts reach Telegram
    assert legwise_routes._job.state == "done"
    assert "refresh ran" in legwise_routes._job.log
    assert any("data usable: NIFTY" in line for line in legwise_routes._job.log)


def test_source_endpoint_lists_angel_one_days_for_the_banner(client, monkeypatch):
    from option_backtesting.legwise import source as day_source

    today = date.today()
    earlier = today - timedelta(days=1)  # never `today` itself, unlike the 1st of the month
    fake = {
        today: day_source.DaySource(today, "angelone", {"NIFTY": {"index_missing_minutes": 14}}),
        earlier: day_source.DaySource(earlier, "fyers"),
    }
    monkeypatch.setattr(day_source, "day_sources", lambda root, since, until: fake)
    body = client.get("/legwise/source").json()
    assert body["attention"] == [today.isoformat()]
    angel = next(r for r in body["days"] if r["source"] == "angelone")
    assert angel["lines"] == ["NIFTY: index minutes 15:15-15:28 missing (14)"]
    assert next(r for r in body["days"] if r["source"] == "fyers")["lines"] == []
