"""
`obt` — the option-backtesting CLI.

M-1 implements `ingest plan` and `ingest`. M-2 implements `validate`. M-3
implements `run` and `registry`. M-5 adds `walkforward`, `sweep` (with
`--overfit`), and `export-personality`. `fyers status|fetch` is the daily
1-minute Fyers collector (see `fyers/daily.py`); `legwise run` backtests
AlgoTest-style strategies over that data (see `legwise/`).
"""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import typer

from .data.ingest import DEFAULT_CACHE_DIR, ingest_date
from .data.providers.algotest import plan_requests
from .data.raw import DEFAULT_RAW_DIR

app = typer.Typer(no_args_is_help=True, add_completion=False)
ingest_app = typer.Typer(no_args_is_help=True)
app.add_typer(ingest_app, name="ingest")
fyers_app = typer.Typer(no_args_is_help=True, help="Daily 1-minute Fyers collector.")
app.add_typer(fyers_app, name="fyers")
mcx_forward_app = typer.Typer(
    no_args_is_help=True, help="BL-219: forward paper test of GOLDM Dir in the expiry week."
)
app.add_typer(mcx_forward_app, name="mcx-forward")
legwise_app = typer.Typer(no_args_is_help=True, help="AlgoTest-style leg-wise backtests.")
app.add_typer(legwise_app, name="legwise")

from .rotation.cli import rotation_app  # noqa: E402  (BL-058: the forward paper journal)

app.add_typer(rotation_app, name="rotation")

from .heatmap.cli import heatmap_app  # noqa: E402  (BL-094: the straddle heatmap)

app.add_typer(heatmap_app, name="heatmap")

from .ruletest.cli import rule_app  # noqa: E402  (BL-120: rule strategies and the tester)

app.add_typer(rule_app, name="rule")

from .realised.cli import realised_app  # noqa: E402  (BL-168: the contract notes, realised)

app.add_typer(realised_app, name="realised")

from .nse.cli import nse_app  # noqa: E402  (BL-226: NSE's daily F&O bhavcopy and ban list)

app.add_typer(nse_app, name="nse")


@app.callback()
def _load_env() -> None:
    """Fill unset env vars from the repo-root .env before any command. Without this only
    the commands that resolve Fyers credentials saw it, so `obt daily --no-fetch` or
    `obt legwise run` silently used the default TRADING_DATA_ROOT."""
    from .fyers.auth import load_dotenv

    load_dotenv()


def _underlyings(value: str) -> list[str]:
    return [u.strip().upper() for u in value.split(",") if u.strip()]


@ingest_app.command("plan")
def ingest_plan(
    date_: str = typer.Option(..., "--date", help="YYYY-MM-DD (single day; use --to for a range)"),
    to: str | None = typer.Option(None, "--to", help="End date YYYY-MM-DD for a range backfill"),
    underlying: str = typer.Option("NIFTY", "--underlying", help="Comma-separated: NIFTY,SENSEX"),
) -> None:
    """Print the AlgoTest MCP requests needed to cover a day or range —
    consumed by a Claude Code session (interactive or a scheduled Routine),
    which calls the MCP tools and writes raw JSON via data.raw.write_raw."""
    start = date.fromisoformat(date_)
    end = date.fromisoformat(to) if to else start
    all_requests = []
    for u in _underlyings(underlying):
        all_requests.extend(plan_requests(u, start, end))
    typer.echo(json.dumps(all_requests, indent=2))


@ingest_app.callback(invoke_without_command=True)
def ingest_main(
    ctx: typer.Context,
    date_: str = typer.Option(None, "--date", help="YYYY-MM-DD"),
    underlying: str = typer.Option("NIFTY", "--underlying"),
    raw_dir: Path = typer.Option(DEFAULT_RAW_DIR, "--raw-dir"),
    cache_dir: Path = typer.Option(DEFAULT_CACHE_DIR, "--cache-dir"),
) -> None:
    """Read raw JSON for --date and write quality-gated Parquet. Run
    `obt ingest plan` first and get a Claude Code session to populate the raw
    files before calling this."""
    if ctx.invoked_subcommand is not None:
        return
    if date_ is None:
        typer.echo(ctx.get_help())
        raise typer.Exit(code=1)
    day = date.fromisoformat(date_)
    total_bars = 0
    total_flags = []
    for u in _underlyings(underlying):
        result = ingest_date(u, day, raw_dir=raw_dir, cache_dir=cache_dir)
        total_bars += result.bars_written
        total_flags.extend(result.flags)
        typer.echo(f"{u} {day}: {result.bars_written} bars, {len(result.flags)} quality flag(s)")
        for f in result.flags:
            typer.echo(f"  [{f.severity}] {f.gate}: {f.message}")
    if any(f.severity == "error" for f in total_flags):
        raise typer.Exit(code=1)


@app.command()
def validate(strategy_path: Path) -> None:
    """Validate a strategy YAML against the DSL schema."""
    from .strategy.loader import StrategyValidationError, load_strategy

    try:
        loaded = load_strategy(strategy_path)
    except StrategyValidationError as e:
        typer.echo(f"INVALID: {strategy_path}")
        for err in e.errors:
            typer.echo(f"  {err}")
        raise typer.Exit(code=1) from None

    n_ladders = len(loaded.strategy.ladders)
    n_exits = len(loaded.strategy.exits)
    n_features = len(loaded.features)
    typer.echo(
        f"Valid. {loaded.strategy.id}: {n_features} feature(s), "
        f"{n_ladders} ladder(s), {n_exits} exit(s)."
    )


@app.command()
def run(
    strategy_path: Path,
    from_: str = typer.Option(..., "--from"),
    to: str = typer.Option(..., "--to"),
    cache_dir: Path = typer.Option(DEFAULT_CACHE_DIR, "--cache-dir"),
    bootstrap: bool = typer.Option(False, "--bootstrap", help="Print a session-level bootstrap CI"),
    bootstrap_resamples: int = typer.Option(2000, "--bootstrap-resamples"),
    seed: int = typer.Option(0, "--seed"),
) -> None:
    """Run a backtest over the cached window and record it in the run registry."""
    from trading_data.db import connect

    from .data.cache import Cache
    from .data.reference.loader import default_reference_data
    from .engine.loop import run_backtest
    from .engine.registry import record_run
    from .engine.result import aggregate, bootstrap_ci, render_bootstrap, render_report
    from .strategy.loader import StrategyValidationError, load_strategy

    try:
        loaded = load_strategy(strategy_path)
    except StrategyValidationError as e:
        typer.echo(f"INVALID: {strategy_path}")
        for err in e.errors:
            typer.echo(f"  {err}")
        raise typer.Exit(code=1) from None

    start = date.fromisoformat(from_)
    end = date.fromisoformat(to)
    cache = Cache(cache_dir)
    reference = default_reference_data()

    sessions = run_backtest(loaded, cache, reference, start, end)
    if not sessions:
        typer.echo(
            f"No cached sessions found for {loaded.strategy.universe.underlying} "
            f"in [{start}, {end}]."
        )
        raise typer.Exit(code=1)

    result = aggregate(sessions)
    typer.echo(render_report(result))

    from .engine.margin import compute_return_on_peak_margin, render_margin

    try:
        margin = compute_return_on_peak_margin(loaded.strategy, reference, result)
    except (NotImplementedError, ValueError) as e:
        margin = None
        typer.echo(f"\n(margin not computed: {e})")
    if margin is not None:
        typer.echo("")
        typer.echo(render_margin(margin))

    from .features.regime import regime_bucket_status

    regime = regime_bucket_status(sessions, loaded.strategy.universe.underlying)
    if regime.buckets is not None:
        typer.echo("\nRegime breakdown (lag-1):")
        for regime_name in sorted(regime.buckets):
            typer.echo(f"  {regime_name}: {regime.buckets[regime_name]:.0f}")
    elif regime.message:
        typer.echo(f"\n(regime breakdown not computed: {regime.status} — {regime.message})")

    with connect(views=()) as con:
        run_id = record_run(con, loaded.strategy, start, end, result, strategy_path.read_text())
    typer.echo(f"\nRecorded as run {run_id} in the shared catalog.")

    if bootstrap:
        ci = bootstrap_ci(
            [s.net for s in sessions],
            [s.lot_days for s in sessions],
            n_resamples=bootstrap_resamples,
            seed=seed,
        )
        typer.echo("")
        typer.echo(render_bootstrap(ci))


@app.command()
def registry(
    limit: int = typer.Option(20, "--limit"),
) -> None:
    """List past backtest runs."""
    from trading_data.db import catalog_path, connect, data_root

    from .engine.registry import list_runs

    if not catalog_path(data_root()).exists():
        typer.echo("No runs recorded yet — no catalog at that path (run `tdata init` first).")
        return
    with connect(read_only=True, views=()) as con:
        runs = list_runs(con, limit=limit)
    if not runs:
        typer.echo("No runs recorded yet in the shared catalog.")
        return
    for r in runs:
        typer.echo(
            f"{r.run_id}  {r.strategy_id} (v{r.strategy_version})  "
            f"{r.date_from}..{r.date_to}  net={r.net_inr:.0f}  "
            f"win_days={r.win_days}  INR/lot-day={r.inr_per_lot_day:.0f}"
        )


@app.command()
def walkforward(
    strategy_path: Path,
    is_from: str = typer.Option(..., "--is-from"),
    is_to: str = typer.Option(..., "--is-to"),
    oos_from: str = typer.Option(..., "--oos-from"),
    oos_to: str = typer.Option(..., "--oos-to"),
    cache_dir: Path = typer.Option(DEFAULT_CACHE_DIR, "--cache-dir"),
) -> None:
    """Run a strategy, unchanged, over an in-sample window and a strictly
    later out-of-sample window; the OOS figures are the headline. No
    parameter re-fitting happens between windows — our strategies are
    hand-authored YAML, not tunable, so this is a same-strategy split-window
    comparison, not a re-optimizing walk-forward loop."""
    from .analytics.walkforward import render_walkforward, run_walkforward
    from .data.cache import Cache
    from .data.reference.loader import default_reference_data
    from .strategy.loader import StrategyValidationError, load_strategy

    try:
        loaded = load_strategy(strategy_path)
    except StrategyValidationError as e:
        typer.echo(f"INVALID: {strategy_path}")
        for err in e.errors:
            typer.echo(f"  {err}")
        raise typer.Exit(code=1) from None

    cache = Cache(cache_dir)
    reference = default_reference_data()

    try:
        result = run_walkforward(
            loaded,
            cache,
            reference,
            date.fromisoformat(is_from),
            date.fromisoformat(is_to),
            date.fromisoformat(oos_from),
            date.fromisoformat(oos_to),
        )
    except ValueError as e:
        typer.echo(str(e))
        raise typer.Exit(code=1) from None

    typer.echo(render_walkforward(result))


@app.command()
def sweep(
    strategy_path: Path,
    changes_path: Path = typer.Option(..., "--changes", help="JSON file: a list of change-dicts"),
    from_: str = typer.Option(..., "--from"),
    to: str = typer.Option(..., "--to"),
    cache_dir: Path = typer.Option(DEFAULT_CACHE_DIR, "--cache-dir"),
    overfit: bool = typer.Option(
        False, "--overfit", help="Also run CSCV/PBO + deflated Sharpe over the sweep results"
    ),
    n_blocks: int = typer.Option(4, "--n-blocks", help="CSCV block count (even, >=2)"),
) -> None:
    """Run `strategy_path` as the base, deep-merging each change-dict in
    `--changes` (a JSON array) over it, and report every configuration's
    result over the same window — the raw material for CSCV/PBO overfitting
    analysis (see `analytics.overfit`, `--overfit`)."""
    from .analytics.sweep import render_sweep, run_sweep
    from .data.cache import Cache
    from .data.reference.loader import default_reference_data

    changes_list = json.loads(changes_path.read_text())
    if not isinstance(changes_list, list):
        typer.echo(f"{changes_path} must contain a JSON array of change-dicts.")
        raise typer.Exit(code=1)

    cache = Cache(cache_dir)
    reference = default_reference_data()

    try:
        report = run_sweep(
            strategy_path.read_text(),
            changes_list,
            cache,
            reference,
            date.fromisoformat(from_),
            date.fromisoformat(to),
        )
    except ValueError as e:
        typer.echo(str(e))
        raise typer.Exit(code=1) from None

    typer.echo(render_sweep(report))

    if overfit:
        from .analytics.overfit import render_overfit, run_cscv, run_deflated_sharpe

        try:
            cscv = run_cscv(report, n_blocks=n_blocks)
            dsr = run_deflated_sharpe(report)
        except ValueError as e:
            typer.echo(f"\n(overfit analysis not computed: {e})")
            return
        typer.echo("")
        typer.echo(render_overfit(cscv, dsr))


@app.command(name="export-personality")
def export_personality_cmd(run_id: str) -> None:
    """Export a recorded run's strategy as a personality_configs candidate
    ({entryType, managementStyle, params}), with anything the DSL expresses
    that PersonalityConfigM2 has no field for listed under manual_review.
    Never writes to any database — prints JSON for a human to review."""
    from trading_data.db import catalog_path, connect, data_root

    from .engine.registry import get_run
    from .export.personality import export_personality
    from .strategy.loader import StrategyValidationError, load_strategy_from_source

    record = None
    if catalog_path(data_root()).exists():
        with connect(read_only=True, views=()) as con:
            record = get_run(con, run_id)
    if record is None:
        typer.echo(f"Unknown run_id {run_id!r} in the shared catalog.")
        raise typer.Exit(code=1)
    if record.strategy_yaml is None:
        typer.echo(
            f"Run {run_id} was recorded before strategy_yaml was tracked (pre-M-5) — "
            f"re-run `obt run` on this strategy to record it with export support."
        )
        raise typer.Exit(code=1)

    try:
        loaded = load_strategy_from_source(record.strategy_yaml, label=f"run {run_id}")
    except StrategyValidationError as e:
        typer.echo("Stored strategy_yaml failed to re-validate:")
        for err in e.errors:
            typer.echo(f"  {err}")
        raise typer.Exit(code=1) from None
    assert loaded.strategy is not None

    export = export_personality(loaded.strategy)
    output = {
        "source_run_id": run_id,
        "source_strategy_id": loaded.strategy.id,
        "entryType": export.entry_type,
        "managementStyle": export.management_style,
        "params": export.params,
        "manual_review": export.manual_review,
    }
    typer.echo(json.dumps(output, indent=2))


@fyers_app.command("status")
def fyers_status() -> None:
    """Where today's Fyers token comes from and where data is written (never prints the token)."""
    from .fyers.auth import FyersCredentialsError, resolve_credentials
    from .fyers.daily import data_dir

    typer.echo(f"data dir: {data_dir()}")
    try:
        creds = resolve_credentials()
    except FyersCredentialsError as error:
        typer.echo(f"token: not ready - {error}")
        raise typer.Exit(1) from None
    expiry = f", expires {creds.expires_at:%Y-%m-%d %H:%M %Z}" if creds.expires_at else ""
    typer.echo(f"token: ok, from {creds.source}{expiry}")


@fyers_app.command("fetch")
def fyers_fetch(
    day: str = typer.Option(date.today().isoformat(), "--date", help="Trading day, YYYY-MM-DD."),
    underlyings: str = typer.Option(
        "NIFTY,BANKNIFTY,MIDCPNIFTY,FINNIFTY,SENSEX", help="Comma-separated underlyings."
    ),
    premium_floor: float = typer.Option(
        2.0, help="Keep walking outward while the OTM leg's intraday high is at least this (Rs)."
    ),
    max_extra: int = typer.Option(
        60, help="Cap on strikes fetched beyond the day's range, per side."
    ),
    force: bool = typer.Option(False, help="Re-fetch underlyings already collected for this day."),
) -> None:
    """Collect one day's 1-minute index, VIX, future and option candles. Run it the same
    evening: contracts expiring that day cannot be fetched once they have expired."""

    from .fyers.auth import FyersCredentialsError

    try:
        errors = _collect(date.fromisoformat(day), underlyings, premium_floor, max_extra, force)
    except FyersCredentialsError as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(1) from None
    if errors:
        raise typer.Exit(2)


angel_app = typer.Typer(no_args_is_help=True, help="Angel One 1-minute collector (BL-079).")
app.add_typer(angel_app, name="angel")


@angel_app.command("status")
def angel_status() -> None:
    """Whether the Angel One credentials are present (never prints one; the client code masked)."""
    from .angelone.auth import AngelCredentialsError, load_credentials, mask_client
    from .angelone.check import current_env
    from .fyers.daily import data_dir

    typer.echo(f"data dir: {data_dir()}")
    try:
        creds = load_credentials(current_env())
    except AngelCredentialsError as error:
        typer.echo(f"credentials: not ready - {error}")
        raise typer.Exit(1) from None
    typer.echo(f"credentials: ok for client {mask_client(creds.client_code)}")


@angel_app.command("test")
def angel_test(
    scheduled: bool = typer.Option(
        False,
        "--scheduled",
        help="Run as the 08:00 scheduler job: wait for a check or collection in flight and out "
        "the cool-down instead of refusing.",
    ),
) -> None:
    """ONE Angel One SmartAPI login, to check the fallback data source works (nothing fetched,
    the session dropped). Shares the dashboard's Test connection guard (one at a time, a 60 s
    cool-down, no repeat of a refused login with the same settings for 15 minutes) and records
    the result it shows. Exit 0 = logged in; 1 = the login failed, or it was held after a refusal;
    3 = refused by the guard without a login: in the cool-down or another check running (a
    manual run), or the lock still held after 3 minutes (`--scheduled`)."""
    from .angelone.check import CheckRefused, run_check

    try:
        result = run_check("scheduled" if scheduled else "manual", wait=scheduled)
    except CheckRefused as refused:
        typer.echo(f"Angel One login not attempted: {refused}")
        raise typer.Exit(1 if refused.kind == "held" else 3) from None
    except (OSError, RuntimeError) as error:
        typer.echo(f"Angel One login not attempted: {error}")
        raise typer.Exit(1) from None
    took = f"{result.duration_ms / 1000:.1f} s"
    who = f" as {result.client}" if result.client else ""
    if result.ok:
        typer.echo(f"Angel One login: ok{who} at {result.checked_at} ({took})")
        return
    typer.echo(
        f"Angel One login failed ({result.reason}){who} at {result.checked_at}: {result.message}"
    )
    raise typer.Exit(1)


@angel_app.command("funds")
def angel_funds(
    as_json: bool = typer.Option(False, "--json", help="One JSON line (for the margin check)."),
) -> None:
    """BL-143: the Angel One account's free margin, read-only: ONE guarded SmartAPI login (the
    same guard as Test connection: one at a time, the 60 s cool-down waited out, a refused login
    held 15 minutes), one `getRMS` read, the session dropped. Never a token or PIN printed.
    Exit 0 = read; 1 = the login or the read failed, or a refused login holds it."""
    import json as _json

    from .angelone.auth import AngelCredentialsError
    from .angelone.check import session
    from .angelone.funds import read_funds

    try:
        with session(source="margin") as sess:
            funds = read_funds(sess)
    except (AngelCredentialsError, OSError, RuntimeError) as error:
        if as_json:
            typer.echo(_json.dumps({"ok": False, "error": str(error)[:200]}))
        else:
            typer.echo(f"Angel One funds not read: {error}")
        raise typer.Exit(1) from None
    if as_json:
        typer.echo(_json.dumps({"ok": True, **funds.as_dict()}))
    else:
        typer.echo(f"Angel One free margin (net): {funds.net:,.0f}")


@angel_app.command("fetch")
def angel_fetch(
    day: str = typer.Option(date.today().isoformat(), "--date", help="Trading day, YYYY-MM-DD."),
    underlyings: str = typer.Option(
        "NIFTY,BANKNIFTY,MIDCPNIFTY,FINNIFTY,SENSEX", help="Comma-separated underlyings."
    ),
    premium_floor: float = typer.Option(
        2.0, help="Keep walking outward while the OTM leg's intraday high is at least this (Rs)."
    ),
    max_extra: int = typer.Option(60, help="Cap on strikes fetched beyond the day's range."),
    force: bool = typer.Option(False, help="Re-fetch underlyings already collected for this day."),
) -> None:
    """Collect one day from Angel One instead of Fyers (same lake layout; the run is recorded
    with source `angelone` and the day's gaps under details.flags)."""
    from .fyers.auth import FyersCredentialsError
    from .legwise.evening import UnknownUnderlying, collect

    try:
        errors = collect(
            date.fromisoformat(day),
            _underlyings(underlyings),
            premium_floor=premium_floor,
            max_extra=max_extra,
            force=force,
            log=typer.echo,
            source="angelone",
        )
    except UnknownUnderlying as error:
        raise typer.BadParameter(str(error)) from None
    except FyersCredentialsError as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(1) from None
    if errors:
        raise typer.Exit(2)


@fyers_app.command("history")
def fyers_history(
    underlying: str = typer.Option(
        "NIFTY", help="Underlying whose index (and India VIX) to backfill."
    ),
    from_: str = typer.Option(
        "", "--from", help="Oldest day to fetch, YYYY-MM-DD. Blank = as far back as Fyers serves."
    ),
    to: str = typer.Option("", "--to", help="Newest day, YYYY-MM-DD. Blank = yesterday."),
    force: bool = typer.Option(False, help="Rewrite days already in the lake."),
    symbol: str = typer.Option(
        "", help="Instead: one Fyers symbol, e.g. NSE:NIFTYIT-INDEX or NSE:RELIANCE-EQ (BL-153)."
    ),
    name: str = typer.Option("", help="With --symbol: the lake name, e.g. NIFTYIT or RELIANCE."),
    asset: str = typer.Option("index", help="With --symbol: index or stock."),
) -> None:
    """Backfill the index + India VIX 1-minute history (walks back from yesterday in
    95-day chunks until Fyers has no more). Index bars never expire, so unlike option
    contracts this can be done any time, and re-running only fills what is missing.
    Feeds the Options Lab's market-regime study. With --symbol/--name/--asset, backfills
    that one symbol instead (another index, or a share as asset=stock)."""

    from .fyers.auth import FyersCredentialsError, resolve_credentials
    from .fyers.client import FyersClient
    from .fyers.daily import UNDERLYINGS, data_dir
    from .fyers.history import LAKE_NAME, backfill_index, backfill_symbol

    if symbol and (not name or asset not in ("index", "stock")):
        raise typer.BadParameter("--symbol needs --name and --asset index|stock")
    if symbol and not LAKE_NAME.match(name):
        raise typer.BadParameter(f"--name {name!r} must be capitals, digits, & - _ (a folder name)")
    if symbol and underlying != "NIFTY":
        raise typer.BadParameter("--underlying and --symbol are alternatives: give one")
    if not symbol and underlying not in UNDERLYINGS:
        raise typer.BadParameter(f"unknown underlying {underlying}; known: {sorted(UNDERLYINGS)}")
    window = {
        "start": date.fromisoformat(from_) if from_ else None,
        "end": date.fromisoformat(to) if to else None,
        "force": force,
        "log": typer.echo,
    }
    try:
        client = FyersClient(resolve_credentials())
        if symbol:
            result = backfill_symbol(client, data_dir(), name, symbol, asset, **window)
        else:
            result = backfill_index(client, data_dir(), underlying, **window)
    except FyersCredentialsError as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(1) from None
    typer.echo(
        f"done: {client.calls} requests; wrote {result['written_days']} days"
        f"{f', oldest {result["oldest"]}' if result['oldest'] else ''}; "
        f"{len(result['short_days'])} short days skipped -> {data_dir()}"
    )


@fyers_app.command("expired-options")
def fyers_expired_options(
    from_: str = typer.Option(..., "--from", help="Oldest trading day, YYYY-MM-DD."),
    to: str = typer.Option(..., "--to", help="Newest trading day, YYYY-MM-DD."),
    underlyings: str = typer.Option(
        "NIFTY,SENSEX", help="Comma-separated index underlyings to repair."
    ),
    plan: bool = typer.Option(
        False,
        "--plan",
        help="Inventory metadata and print request counts without downloading candles.",
    ),
    all_days: bool = typer.Option(
        False,
        "--all-days",
        help="Also top up days that already have an option file (default: only days with none).",
    ),
    max_requests: int | None = typer.Option(
        None, "--max-requests", help="Stop cleanly after this many candle requests (resume later)."
    ),
    only_expiry: str | None = typer.Option(
        None, "--only-expiry", help="Fetch just this expiry, YYYY-MM-DD."
    ),
    retry_refused: bool = typer.Option(
        False,
        "--retry-refused",
        help="Ask Fyers again for contracts whose cached answer is a refusal.",
    ),
    allow_short: bool = typer.Option(
        False,
        "--allow-short",
        help="Also merge days that may need an expiry not expired yet (written without it).",
    ),
) -> None:
    """Backfill expired 1-minute option contracts with Fyers Prime.

    Raw responses are cached per contract, making the command resumable; a day is merged only
    once every expiry it needs is cached, and not while one it may need has yet to expire.
    Existing lake rows win on overlap, so a thin vendor day gains missing rows without changing
    vendor prices. A contract Fyers refuses (an unknown symbol, no data) is listed and skipped;
    a rate limit, no access to the API, a run of refusals, a rejected token or repeated network
    errors stop the run (exit 2, or 1 for the token) after the merged days are judged, and a
    rerun resumes. Afterwards, `obt legwise rerun` (and `obt rotation update --day D` for the
    repaired days) bring the stored results up to date.
    """
    from .fyers.auth import FyersCredentialsError, resolve_credentials
    from .fyers.client import FyersClient
    from .fyers.daily import data_dir
    from .fyers.expired import run_backfill

    try:
        # Prime allows 10/s, 500/min and blocks the account for the day after repeated
        # per-minute breaches: at most 8/s (the gap) and 450 in any 60 s (the cap, which is
        # the one that binds over a minute), and stop at the second 429.
        client = FyersClient(
            resolve_credentials(), min_interval_s=0.125, per_minute=450, max_rate_limit_hits=2
        )
        result = run_backfill(
            client,
            data_dir(),
            _underlyings(underlyings),
            date.fromisoformat(from_),
            date.fromisoformat(to),
            plan_only=plan,
            missing_only=not all_days,
            max_requests=max_requests,
            only_expiry=date.fromisoformat(only_expiry) if only_expiry else None,
            retry_refused=retry_refused,
            allow_short=allow_short,
            log=typer.echo,
        )
    except FyersCredentialsError as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(1) from None
    except (RuntimeError, ValueError) as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(2) from None
    typer.echo(json.dumps(result, indent=2, default=str))
    if result.get("stopped") == "credentials":
        raise typer.Exit(1)
    if result.get("stopped") in (
        "rate_limited",
        "retryable",
        "blocked",
        "refused_streak",
        "refused_unconfirmed",
    ):
        raise typer.Exit(2)


def _mcx_roots(value: str) -> tuple[str, ...]:
    from .fyers.mcx import MCX_ROOTS

    if value.strip().lower() == "all":
        return MCX_ROOTS
    names = tuple(n.strip().upper() for n in value.split(",") if n.strip())
    unknown = [n for n in names if n not in MCX_ROOTS]
    if unknown:
        raise typer.BadParameter(f"not an MCX root: {unknown}; known: {', '.join(MCX_ROOTS)}")
    return names


def _mcx_client():
    from .fyers.auth import resolve_credentials
    from .fyers.client import FyersClient
    from .fyers.mcx import MIN_INTERVAL_S, PER_MINUTE

    # Prime: 10/s and 500/min, repeated breaches block the account for the day; stay under
    # both and stop at the second 429.
    return FyersClient(
        resolve_credentials(),
        min_interval_s=MIN_INTERVAL_S,
        per_minute=PER_MINUTE,
        max_rate_limit_hits=2,
    )


@fyers_app.command("mcx-inventory")
def fyers_mcx_inventory(
    from_: str = typer.Option("2024-10-21", "--from", help="First day of the history."),
    to: str = typer.Option(..., "--to", help="Last day, YYYY-MM-DD (yesterday at most)."),
    roots: str = typer.Option("all", help="Comma-separated MCX option roots, or all."),
    refresh: bool = typer.Option(
        False,
        "--refresh",
        help="Ask Fyers again and freeze a new manifest (default: show the last).",
    ),
) -> None:
    """BL-148: list every MCX option contract Fyers holds for the window (expiry and contract
    APIs, metadata only: no candle request), freeze it as a manifest under
    raw/fyers-expired/mcx/, and print the request count, time and free disk the pull needs."""
    from .fyers.auth import FyersCredentialsError
    from .fyers.daily import data_dir
    from .fyers.mcx import discover, inventory, load_manifest, save_manifest

    root = data_dir()
    try:
        if refresh:
            manifest = discover(
                _mcx_client(),
                _mcx_roots(roots),
                date.fromisoformat(from_),
                date.fromisoformat(to),
                typer.echo,
            )
            typer.echo(f"manifest: {save_manifest(root, manifest)}")
        else:
            manifest = load_manifest(root)
    except FyersCredentialsError as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(1) from None
    except RuntimeError as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(2) from None
    typer.echo(json.dumps(inventory(manifest, root), indent=2))


@fyers_app.command("mcx-pull")
def fyers_mcx_pull(
    roots: str = typer.Option(..., help="Comma-separated MCX option roots, e.g. CRUDEOIL."),
    expiries: int | None = typer.Option(None, help="Only the first N expiries of each root."),
    only_expiry: str | None = typer.Option(None, "--only-expiry", help="One expiry, YYYY-MM-DD."),
    max_requests: int | None = typer.Option(None, "--max-requests", help="Stop cleanly after N."),
    retry_refused: bool = typer.Option(False, "--retry-refused"),
) -> None:
    """BL-148: cache the raw expired-F&O response of every contract in the frozen manifest for
    the chosen roots and expiries (one request per contract, up to 100 days). Resumable: a
    contract already cached for its window is not asked again. Writes nothing to the lake yet."""
    from .fyers.auth import FyersCredentialsError
    from .fyers.daily import data_dir
    from .fyers.mcx import load_manifest, pull_raw

    try:
        result = pull_raw(
            _mcx_client(),
            data_dir(),
            load_manifest(data_dir()),
            _mcx_roots(roots),
            only_expiry=date.fromisoformat(only_expiry) if only_expiry else None,
            first_n=expiries,
            max_requests=max_requests,
            retry_refused=retry_refused,
            log=typer.echo,
        )
    except FyersCredentialsError as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(1) from None
    except RuntimeError as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(2) from None
    typer.echo(json.dumps(result, indent=2, default=str))
    if result["stopped"] == "credentials":
        raise typer.Exit(1)
    if result["stopped"] in (
        "rate_limited",
        "retryable",
        "blocked",
        "refused_streak",
        "refused_unconfirmed",
    ):
        raise typer.Exit(2)


@fyers_app.command("mcx-futures")
def fyers_mcx_futures(
    roots: str = typer.Option(..., help="Comma-separated MCX option roots, e.g. CRUDEOILM."),
    pull_only: bool = typer.Option(
        False, "--pull-only", help="Fill the raw cache only; write nothing to the catalog or lake."
    ),
) -> None:
    """BL-218: the future each MCX option settles on (its symbol's month), one request per
    option expiry of the frozen manifest, cached under raw/fyers-expired/mcx-futures/ and
    written to lake/bars_1m/asset=future/underlying=<ROOT>, plus the contract calendar the
    legwise engine reads (mcx/calendar-<ROOT>.json). Resumable; a rerun asks nothing already
    cached and rewrites only these futures' rows."""
    from .fyers.auth import FyersCredentialsError
    from .fyers.daily import data_dir
    from .fyers.mcx import load_manifest, reference_futures
    from .fyers.mcx_futures import (
        futures_expiries,
        listed_futures,
        plan,
        pull,
        register_futures,
        write_calendar,
        write_lake,
    )

    names = _mcx_roots(roots)
    root = data_dir()
    manifest = load_manifest(root)
    try:
        client = _mcx_client()
        lo, hi = date.fromisoformat(manifest["from"]), date.fromisoformat(manifest["to"])
        expiries = futures_expiries(client, reference_futures(names, date.today()), lo, hi)
        for name, live in listed_futures(names, date.today()).items():
            expiries[name] = sorted(set(expiries.get(name, [])) | set(live))
        plans = plan(manifest, names, expiries)
        result = pull(client, root, plans, log=typer.echo)
        out: dict = {"plans": len(plans), "pull": result}
        if result["stopped"] is None and not pull_only:
            for name in names:
                mine = [p for p in plans if p.root == name]
                out[name] = write_lake(root, mine, register_futures(root, mine))
                out[name]["calendar"] = str(write_calendar(root, manifest, name, mine))
    except FyersCredentialsError as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(1) from None
    typer.echo(json.dumps(out, indent=2, default=str))
    if result["stopped"] is not None:
        raise typer.Exit(1 if result["stopped"] == "credentials" else 2)


@fyers_app.command("mcx-daily")
def fyers_mcx_daily(
    session: str | None = typer.Option(
        None, "--session", help="The session to collect, YYYY-MM-DD (default: the one last held)."
    ),
    roots: str = typer.Option("all", help="Comma-separated MCX option roots, or all."),
    expiries: int = typer.Option(2, help="How many of each root's nearest expiries to collect."),
    wait: bool = typer.Option(
        True,
        "--wait/--no-wait",
        help="Wait for the session to end: 23:31 IST, then 23:56 if a future still trades.",
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="List what would be asked; ask nothing."),
    source: str = typer.Option(
        "fyers",
        "--source",
        help="fyers (default) or angelone (go straight to Angel One, e.g. to test the fallback).",
    ),
    angel: bool = typer.Option(
        True,
        "--angel/--no-angel",
        help="When Fyers cannot be used (no token, or a refused one), collect from Angel One "
        "instead: up to 3 days back, never replacing a day already stored.",
    ),
) -> None:
    """BL-148 Phase 4: collect the session's 1-minute bars (with open interest) of every strike of
    each MCX root's nearest expiries from Fyers' /data/history, from each contract's last stored
    day, into the lake. Idempotent: it replaces only the rows of the contracts it fetched and
    never touches an expired contract. With no usable Fyers token it collects from Angel One
    (one guarded login; its bars approximate Fyers' and are overwritten by the next Fyers run
    for contracts still listed). Exit 0 done (or no session), 1 failed, 2 no source could log in."""
    from .fyers.auth import FyersCredentialsError, resolve_credentials
    from .fyers.client import FyersClient
    from .fyers.daily import data_dir
    from .fyers.mcx_daily import default_session, run
    from .fyers.symbols import IST

    if source not in ("fyers", "angelone"):
        raise typer.BadParameter("--source must be fyers or angelone")
    day = date.fromisoformat(session) if session else default_session(datetime.now(IST))
    common = {
        "session": day,
        "roots": _mcx_roots(roots),
        "expiries": expiries,
        "wait": wait,
        "log": typer.echo,
    }

    def from_angel_one() -> dict:
        from .angelone import check
        from .angelone.mcx import AngelMcxClient

        with check.session() as sess:
            return run(
                AngelMcxClient(sess), data_dir(), source="angelone", inclusive=False,
                lookback=3, **common,
            )  # fmt: skip

    fell_back = None
    if dry_run:  # nothing is asked of either source, so nothing logs in
        result = run(None, data_dir(), dry_run=True, source=source, **common)
    elif source == "angelone":
        try:
            result = from_angel_one()
        except FyersCredentialsError as angel_error:  # Angel One's errors subclass Fyers'
            typer.echo(f"stopped: Angel One: {angel_error}")
            raise typer.Exit(2) from None
    else:
        try:
            result = run(FyersClient(resolve_credentials()), data_dir(), **common)
        except FyersCredentialsError as error:
            if not angel:
                typer.echo(f"stopped: {error}")
                raise typer.Exit(2) from None
            fell_back = str(error)[:200]
            typer.echo(f"Fyers cannot be used ({fell_back}); collecting from Angel One")
            try:
                result = from_angel_one()
            except FyersCredentialsError as angel_error:
                typer.echo(f"stopped: Fyers: {fell_back}; Angel One: {angel_error}")
                raise typer.Exit(2) from None
    if fell_back:
        result["fell_back_from_fyers"] = fell_back
    typer.echo(json.dumps(result, indent=2, default=str))
    if result["status"] == "failed":
        raise typer.Exit(1)


@fyers_app.command("mcx-compare")
def fyers_mcx_compare(
    roots: str = typer.Option("all", help="Comma-separated MCX option roots, or all."),
    expiry: list[str] = typer.Option(
        [], "--expiry", help="One expired expiry, YYYY-MM-DD (repeat)."
    ),
    from_expiry: str | None = typer.Option(
        None, "--from-expiry", help="Every expired expiry of the manifest on or after this day."
    ),
    since: str | None = typer.Option(
        None, "--since", help="First day to compare (default: the first night the collector ran)."
    ),
) -> None:
    """BL-148 Phase 5: for expired expiries whose raw expired-API answers are cached (`mcx-pull`,
    NOT imported), compare them minute by minute and field by field with the bars the nightly
    collector stored from /data/history (days from the Angel One fallback left out). Writes
    compare-<root>-<expiry>.json/.csv beside the manifest; nothing goes into the lake."""
    from .fyers.daily import data_dir
    from .fyers.mcx import load_manifest, plan_expiries
    from .fyers.mcx_compare import compare_expiry, write_report

    root, manifest = data_dir(), load_manifest(data_dir())
    from .fyers.symbols import IST

    today = datetime.now(IST).date()
    wanted = {date.fromisoformat(e) for e in expiry}
    floor = date.fromisoformat(from_expiry) if from_expiry else None
    if not wanted and floor is None:
        raise typer.BadParameter("give --expiry D (repeatable) or --from-expiry D")
    for name in _mcx_roots(roots):
        for _n, item in plan_expiries(manifest, (name,)):
            if item.expiry >= today or not (
                item.expiry in wanted or (floor and item.expiry >= floor)
            ):
                continue
            result = compare_expiry(
                root,
                manifest,
                name,
                item.expiry,
                since=date.fromisoformat(since) if since else None,
            )
            path = write_report(root, result)
            typer.echo(
                f"{name} {item.expiry}: {result['contracts_compared']} contracts, "
                f"{result['rows_both']} rows on both sides, {result['rows_only_lake']} only in "
                f"History, {result['rows_only_expired']} only expired, identical "
                f"{result['share_identical_rows']}  -> {path}"
            )


@fyers_app.command("mcx-import")
def fyers_mcx_import(
    roots: str = typer.Option(..., help="Comma-separated MCX option roots, e.g. CRUDEOIL."),
    expiries: int | None = typer.Option(None, help="Only the first N expiries of each root."),
    only_expiry: str | None = typer.Option(None, "--only-expiry", help="One expiry, YYYY-MM-DD."),
    keep_staging: bool = typer.Option(False, "--keep-staging", help="Keep the staged expiries."),
) -> None:
    """BL-148: write the raw cache of the chosen roots into the lake (asset=option, one file a
    day), register the instruments and judge the days. Only fully cached expiries are staged,
    and a day is written only when every expiry that could hold rows of it is staged; rerunning
    adds only missing contract-minutes and never changes a row."""
    from .fyers.daily import data_dir
    from .fyers.mcx import load_manifest
    from .fyers.mcx_lake import import_root

    root, manifest = data_dir(), load_manifest(data_dir())
    out = {}
    for name in _mcx_roots(roots):
        result = import_root(
            root,
            manifest,
            name,
            only_expiry=date.fromisoformat(only_expiry) if only_expiry else None,
            first_n=expiries,
            keep_staging=keep_staging,
            log=typer.echo,
        )
        out[name] = result.summary()
    typer.echo(json.dumps(out, indent=2, default=str))


@fyers_app.command("mcx-audit")
def fyers_mcx_audit(
    roots: str = typer.Option("all", help="Comma-separated MCX option roots, or all."),
    sample: int = typer.Option(200, help="Contracts per root compared raw cache against lake."),
) -> None:
    """BL-148 Phase 3: audit the MCX history in the lake (read-only): duplicate or out-of-order
    minutes, impossible bars, negative values, bars outside the MCX session or after expiry,
    a seeded raw-to-lake comparison, and per-contract coverage written as CSV beside the
    manifest. Exit 1 when an invariant fails or a sampled contract differs."""
    from .fyers.daily import data_dir
    from .fyers.mcx import load_manifest
    from .fyers.mcx_audit import audit

    result = audit(data_dir(), load_manifest(data_dir()), _mcx_roots(roots), sample=sample)
    typer.echo(json.dumps(result, indent=2, default=str))
    if not result["passed"]:
        raise typer.Exit(1)


@fyers_app.command("mcx-report")
def fyers_mcx_report(
    roots: str = typer.Option("all", help="Comma-separated MCX option roots, or all."),
    no_parquet: bool = typer.Option(False, "--no-parquet", help="Skip the Parquet size estimate."),
) -> None:
    """BL-148: what the raw cache holds per root and expiry (states, rows, bytes, windows that
    may have cut a contract off) and a size projection for the whole manifest."""
    from .fyers.daily import data_dir
    from .fyers.mcx import load_manifest, report

    typer.echo(
        json.dumps(
            report(
                data_dir(),
                load_manifest(data_dir()),
                _mcx_roots(roots),
                estimate_parquet=not no_parquet,
            ),
            indent=2,
        )
    )


def _collect(
    trading_day: date, underlyings: str, premium_floor: float, max_extra: int, force: bool
) -> int:
    """`fyers fetch`: collect one day, return the per-symbol error count. A token problem
    raises FyersCredentialsError for the caller to report."""
    from .legwise.evening import UnknownUnderlying, collect

    try:
        return collect(
            trading_day,
            _underlyings(underlyings),
            premium_floor=premium_floor,
            max_extra=max_extra,
            force=force,
            log=typer.echo,
        )
    except UnknownUnderlying as error:
        raise typer.BadParameter(str(error)) from None


@fyers_app.command("migrate")
def fyers_migrate(
    from_: Path = typer.Option(
        Path(__file__).parent.parent.parent / "data" / "fyers",
        "--from",
        help="The old FYERS_DATA_DIR layout (1m/, symbols/, manifest/, results/).",
    ),
) -> None:
    """One-off: copy the pre-database Fyers data into TRADING_DATA_ROOT (lake + catalog).
    Copies, never deletes — remove the old folder yourself once `tdata status` looks right."""
    from .fyers.daily import data_dir, migrate_legacy

    if not from_.exists():
        raise typer.BadParameter(f"{from_} does not exist")
    n = migrate_legacy(from_, data_dir(), log=typer.echo)
    typer.echo(f"done: {n} day(s) migrated into {data_dir()}")


@legwise_app.command("run")
def legwise_run(
    strategies: list[Path] = typer.Argument(..., help="Leg-wise strategy YAML file(s)."),
    from_: str | None = typer.Option(None, "--from", help="First day, YYYY-MM-DD."),
    to: str | None = typer.Option(None, "--to", help="Last day, YYYY-MM-DD."),
    trades: bool = typer.Option(False, "--trades", help="List every trade."),
    include_excluded: bool = typer.Option(
        False,
        "--include-excluded",
        help="Also run days data_quality excludes (special/short sessions, thin chains, no spot).",
    ),
    bars: str = typer.Option(
        "1m",
        "--bars",
        help="1m: the raw 1-minute lake. 5m: the 5-minute chain snapshots (tdata derived "
        "rebuild) — much faster; strategy times must be on 5-minute marks.",
    ),
) -> None:
    """Backtest leg-wise strategies over the lake's days (vendor history and Fyers)."""
    from .fyers.daily import data_dir
    from .legwise.engine import run_legwise, skipped_summary
    from .legwise.market import UnsupportedOn5m
    from .legwise.report import day_table
    from .legwise.schema import load_legwise

    start = date.fromisoformat(from_) if from_ else None
    end = date.fromisoformat(to) if to else None
    for path in strategies:
        strategy = load_legwise(path)
        skipped: dict[date, str] = {}
        try:
            days = run_legwise(
                strategy,
                data_dir(),
                start,
                end,
                include_excluded=include_excluded,
                skipped=skipped,
                bars=bars,
            )
        except UnsupportedOn5m as error:
            raise typer.BadParameter(str(error)) from error
        typer.echo(day_table(strategy.id, days, show_trades=trades))
        if skipped:
            typer.echo(skipped_summary(skipped))
        typer.echo("")


@legwise_app.command("compare")
def legwise_compare(
    strategy_path: Path = typer.Argument(..., help="Leg-wise strategy YAML."),
    algotest_csv: Path = typer.Argument(..., help="AlgoTest trade-log export (Download Report)."),
    from_: str | None = typer.Option(None, "--from", help="First day, YYYY-MM-DD."),
    to: str | None = typer.Option(None, "--to", help="Last day, YYYY-MM-DD."),
    out: Path | None = typer.Option(None, "--out", help="Write the Markdown report here."),
) -> None:
    """Run a strategy over the days of an AlgoTest backtest export and compare trade by trade:
    strikes, exit reasons, minutes, prices, P&L (BL-009 Phase 1)."""
    from .fyers.daily import data_dir
    from .legwise.algotest import compare, load_algotest_csv, report
    from .legwise.engine import run_legwise
    from .legwise.schema import load_legwise

    strategy = load_legwise(strategy_path)
    theirs = load_algotest_csv(algotest_csv)
    start = date.fromisoformat(from_) if from_ else None
    end = date.fromisoformat(to) if to else None
    theirs = [d for d in theirs if not ((start and d.day < start) or (end and d.day > end))]
    if not theirs:
        raise typer.BadParameter("no AlgoTest days in that range")
    skipped: dict[date, str] = {}
    ours = run_legwise(
        strategy,
        data_dir(),
        theirs[0].day,
        theirs[-1].day,
        include_excluded=True,
        skipped=skipped,
        only_days={d.day for d in theirs},
    )
    text = report(compare(theirs, ours, strategy, skipped), strategy)
    if out:
        out.write_text(text)
        typer.echo(f"wrote {out}")
    typer.echo(text if not out else text.split("## Days that differ")[0])


@legwise_app.command("rerun")
def legwise_rerun(
    from_: str | None = typer.Option(None, "--from", help="First day, YYYY-MM-DD."),
    to: str | None = typer.Option(None, "--to", help="Last day, YYYY-MM-DD."),
    strategies_dir: Path = typer.Option(
        Path(__file__).parent.parent.parent / "strategies" / "legwise",
        help="Folder of leg-wise strategy YAMLs.",
    ),
) -> None:
    """Re-run every strategy over every collected day and save the daily results — after
    editing a strategy (its old days show as stale until re-run), or to rebuild results."""
    from .fyers.daily import data_dir
    from .legwise.daily import load_strategy_files, run_day
    from .legwise.market import available_days

    root = data_dir()
    files = load_strategy_files(strategies_dir)
    days = sorted({d for f in files for d in available_days(root, f.strategy.underlying)})
    start = date.fromisoformat(from_) if from_ else None
    end = date.fromisoformat(to) if to else None
    days = [d for d in days if not ((start and d < start) or (end and d > end))]
    for d in days:
        records = run_day(d, root, files)
        done = sum(1 for r in records if "skipped" not in r)
        typer.echo(f"{d}: {done}/{len(files)} strategies saved")
    typer.echo(f"done: {len(days)} day(s)")


def _last_closed_session(now: datetime) -> date:
    """The latest trading day whose session (and Fyers' 15:40 F&O close) has ended, in IST."""
    from .data.reference.loader import default_reference_data

    reference = default_reference_data()
    day = now.date() if now.time() >= time(15, 45) else now.date() - timedelta(days=1)
    while not reference.is_trading_day(day):
        day -= timedelta(days=1)
    return day


@app.command()
def daily(
    day: str | None = typer.Option(
        None, "--date", help="Trading day (default: the last session that has closed, IST)."
    ),
    fetch: bool = typer.Option(True, "--fetch/--no-fetch", help="Collect the day's data first."),
    strategies_dir: Path = typer.Option(
        Path(__file__).parent.parent.parent / "strategies" / "legwise",
        help="Folder of leg-wise strategy YAMLs to run.",
    ),
    underlyings: str = typer.Option(
        "NIFTY,BANKNIFTY,MIDCPNIFTY,FINNIFTY,SENSEX", help="Underlyings to collect."
    ),
    telegram: bool = typer.Option(
        True, "--telegram/--no-telegram", help="Send the summary to Telegram (TELEGRAM_* in .env)."
    ),
) -> None:
    """The evening routine: collect the day's 1-minute data, judge it (data_quality) and build
    its derived tables (5-minute snapshots, IV), run every leg-wise strategy on it, save the
    results, print the day's P&L with running totals, the data verdicts and the IV percentile,
    and send it to Telegram."""
    from .fyers.auth import FyersCredentialsError
    from .legwise.daily import telegram_failure
    from .legwise.evening import UnknownUnderlying, run_daily
    from .notify import send

    ist = timezone(timedelta(hours=5, minutes=30))
    trading_day = date.fromisoformat(day) if day else _last_closed_session(datetime.now(ist))
    try:
        run_daily(
            trading_day,
            _underlyings(underlyings),
            strategies_dir,
            fetch=fetch,
            telegram=telegram,
            log=typer.echo,
        )
    except UnknownUnderlying as error:
        raise typer.BadParameter(str(error)) from None
    except FyersCredentialsError as error:
        typer.echo(f"stopped: {error}")
        if telegram:
            send(telegram_failure(trading_day, str(error)))
        raise typer.Exit(1) from None


def main() -> None:
    app()


if __name__ == "__main__":
    main()


def _forward_session(value: str | None):
    from .fyers.mcx_daily import default_session
    from .fyers.symbols import IST

    return date.fromisoformat(value) if value else default_session(datetime.now(IST))


def _forward_rules(key: str | None, *, default_all: bool):
    """The rules a command acts on: the named one, else every rule (score, status) or gold alone
    (spread: each rule has its own snapshot minute, so a bare spread never reads another's)."""
    from . import mcx_forward as mf

    if key is None:
        return list(mf.RULES.values()) if default_all else [mf.GOLD]
    if key not in mf.RULES:
        raise typer.BadParameter(f"unknown rule {key!r}; one of {', '.join(mf.RULES)}")
    return [mf.RULES[key]]


_RULE_OPTION = typer.Option(
    None, "--rule", help="goldm-dir or silverm-dir-before (default: see each command)."
)


@mcx_forward_app.command("score")
def mcx_forward_score(
    session: str | None = typer.Option(
        None, "--session", help="The session just closed, YYYY-MM-DD (default: the last held)."
    ),
    no_telegram: bool = typer.Option(False, "--no-telegram"),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Simulate and print; write no future bars and no journal line."
    ),
    rule_key: str | None = _RULE_OPTION,
) -> None:
    """BL-219 / BL-242: for each rule (default: all), extend its root's contract calendar, then
    score (journal) every window session that has its option bars and no line yet. Exit 0 done /
    nothing due, 2 no Fyers token, 1 failed. Nothing here places an order."""
    from . import mcx_forward as mf
    from .fyers.auth import FyersCredentialsError
    from .fyers.daily import data_dir
    from .notify import Notification, send
    from .rotation import journal

    root = data_dir()
    last = _forward_session(session)
    failed = 0
    try:
        client = _mcx_client()
        for rule in _forward_rules(rule_key, default_all=True):
            try:
                cal = mf.extend_calendar(root, last, rule=rule)
                typer.echo(
                    f"{rule.key}: calendar {len(cal['expiries'])} {rule.root} expiries, "
                    f"added {cal['added']}"
                )
            except Exception as error:  # noqa: BLE001 - only needed for new expiries
                typer.echo(f"{rule.key}: calendar not extended ({error}); using the one on disk")
            due = mf.sessions_to_score(root, last, rule)
            if dry_run:
                for day, expiry in due:
                    typer.echo(f"{rule.key}: would score {day} (expiry {expiry})")
                continue
            for day, expiry in due:
                try:
                    entry = mf.score_session(root, client, day, expiry, rule=rule)
                except journal.AlreadyRecorded:
                    continue
                except FyersCredentialsError:
                    raise
                except Exception as error:  # noqa: BLE001 - one bad session must not stop others
                    typer.echo(f"{rule.key} {day}: not scored: {type(error).__name__}: {error}")
                    failed += 1
                    continue
                line = mf.telegram_line(entry, mf.summary(root, rule), rule)
                typer.echo(line)
                if not no_telegram:
                    send(
                        Notification(source="mcx-forward", severity="info", title=line, plain=True)
                    )
            missing = mf.expected_without_data(root, last, rule)
            if missing:
                if not no_telegram:
                    send(
                        Notification(
                            source="mcx-forward",
                            severity="warn",
                            title=f"{rule.label}: no {rule.root} option bars for {missing}",
                            body="A holiday, or the nightly collector has not delivered. Said "
                            "once; a later night scores it if it was a session.",
                        )
                    )
                    mf.mark_alerted(root, missing, rule)
                typer.echo(
                    f"{rule.key}: no {rule.root} option bars for {missing} "
                    "(a holiday, or not collected yet)"
                )
            if not due and not missing:
                typer.echo(f"{rule.key}: nothing due")
    except FyersCredentialsError as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(2) from None
    if failed:
        raise typer.Exit(1)


@mcx_forward_app.command("spread")
def mcx_forward_spread(
    day: str | None = typer.Option(None, "--day", help="YYYY-MM-DD (default: today)."),
    rule_key: str | None = _RULE_OPTION,
    angel: bool = typer.Option(
        True,
        "--angel/--no-angel",
        help="When Fyers cannot be used (no token, or a refused one), read the quotes from Angel "
        "One instead (one guarded login; the snapshot says which source it came from).",
    ),
) -> None:
    """BL-219 / BL-242: the read-only quotes of the future and the entry contracts (bid, ask,
    spread %), written under mcx-forward/<rule>/spread/. Run at the rule's entry minute (gold
    18:00, silver 17:05); without --rule it reads gold's. Does nothing outside the rule's window
    (and logs in nowhere). Exit 0 done or not due, 2 no source could be used."""
    from . import mcx_forward as mf
    from .fyers.auth import FyersCredentialsError
    from .fyers.daily import data_dir
    from .fyers.symbols import IST

    today = date.fromisoformat(day) if day else datetime.now(IST).date()
    rule = _forward_rules(rule_key, default_all=False)[0]
    if mf.spread_due(data_dir(), today, rule) is None:
        typer.echo(f"{today}: not in the {rule.key} window")
        return
    try:
        out = mf.spread_snapshot(data_dir(), _mcx_client(), today, rule=rule)
    except FyersCredentialsError as error:
        fyers_error = str(error)[:200]
        if not angel:
            typer.echo(f"stopped: {fyers_error}")
            raise typer.Exit(2) from None
        typer.echo(f"Fyers cannot be used ({fyers_error}); reading the quotes from Angel One")
        from .angelone import check
        from .angelone.auth import AngelNetworkError
        from .angelone.mcx import AngelMcxClient

        try:
            with check.session() as sess:
                # SmartAPI's quote call allows about one a second
                out = mf.spread_snapshot(
                    data_dir(), AngelMcxClient(sess, min_interval_s=1.1), today, rule=rule
                )
        except AngelNetworkError as angel_error:  # unreachable / 5xx: transient, so retried
            typer.echo(f"stopped: Fyers: {fyers_error}; Angel One: {angel_error}")
            raise typer.Exit(1) from None
        except FyersCredentialsError as angel_error:  # Angel One's errors subclass Fyers'
            typer.echo(f"stopped: Fyers: {fyers_error}; Angel One: {angel_error}")
            raise typer.Exit(2) from None
    typer.echo(json.dumps(out, indent=2))


@mcx_forward_app.command("status")
def mcx_forward_status(rule_key: str | None = _RULE_OPTION) -> None:
    """BL-219 / BL-242: each rule's running totals, by expiry, against its registered pass rule;
    verifies each journal's hash chain."""
    from . import mcx_forward as mf
    from .fyers.daily import data_dir
    from .rotation import journal

    root = data_dir()
    broken = False
    for rule in _forward_rules(rule_key, default_all=True):
        problems = journal.verify(mf.journal_path(root, rule))
        typer.echo(f"{rule.key}: " + json.dumps(mf.summary(root, rule), indent=2))
        typer.echo(
            f"{rule.key} journal chain: " + ("intact" if not problems else "; ".join(problems))
        )
        broken = broken or bool(problems)
    if broken:
        raise typer.Exit(1)
