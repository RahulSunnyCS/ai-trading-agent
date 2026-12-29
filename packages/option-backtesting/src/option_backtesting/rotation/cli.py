"""`obt rotation …`: update | pick | verify | show | readout | base (BL-058); triggers,
triggers-show (BL-083); corr, corr-list, corr-pick (BL-090); update / pick --track t1 and
track-readout (the T1 parallel track); lot-plans (BL-135); algotest-export (BL-137);
quantiply-export (BL-139); live-compare (BL-141); live-board (BL-203)."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import typer

rotation_app = typer.Typer(
    no_args_is_help=True, help="The options rotation's forward paper journal (BL-058)."
)
IST = ZoneInfo("Asia/Kolkata")


def _day(text: str | None) -> date:
    return date.fromisoformat(text) if text else datetime.now(IST).date()


@rotation_app.command()
def update(
    day: str = typer.Option(None, "--day", help="YYYY-MM-DD; default: today (IST)."),
    track: str = typer.Option(
        None, "--track", help="A parallel track (t1): run only its extra variants."
    ),
    backfill: bool = typer.Option(
        False,
        "--backfill",
        help="With --track: kept for clarity; a track update always fills every missing day.",
    ),
    soft_fail: bool = typer.Option(
        False,
        "--soft-fail",
        help="With --track: on failure Telegram an alert and exit 0, so a scheduled chain is not "
        "failed and retried for it (the evening run; the 21:00 job remains the catch-up).",
    ),
) -> None:
    """Run all 298 variants over one collected day and store the results (idempotent)."""
    from .update import default_day, update_day, update_track
    from .variants import TRACK_DIRS

    if (backfill or soft_fail) and not track:
        typer.echo("--backfill and --soft-fail need --track", err=True)
        raise typer.Exit(2)
    if track:
        if track not in TRACK_DIRS:
            typer.echo(f"unknown track {track!r} (known: {', '.join(TRACK_DIRS)})", err=True)
            raise typer.Exit(2)
        # A parallel track's extra variants only: every day Core-298 has stored that the track
        # lacks (so a missed evening is filled the next time, never silently dropped), no base or
        # trigger scoring, never the live results or days.csv.
        problems: list[str] = []

        def err(message: str) -> None:
            problems.append(message)
            typer.echo(message, err=True)

        try:
            tried, failed = update_track(track, _day(day) if day else None, log=typer.echo, err=err)
        except Exception as error:  # noqa: BLE001 - reported below, like a failed day
            if not soft_fail:
                raise
            err(f"{type(error).__name__}: {error}")
            tried, failed = 1, 1
        if not tried:
            typer.echo(f"{track}: nothing to update (every Core-298 day is stored)")
            return
        if failed:
            if soft_fail:
                from ..notify import Notification, send

                send(
                    Notification(
                        source="options-rotation",
                        severity="error",
                        title=f"{track.upper()} TRACK update failed ({failed} day(s))",
                        body="\n".join(problems)[:1500]
                        + f"\nThe live results are stored. Fix, then: obt rotation update --track "
                        f"{track} (the 21:00 job retries it).",
                    )
                )
                typer.echo(f"{track}: {failed} day(s) failed; alerted, exiting 0 (--soft-fail)")
                return
            raise typer.Exit(2)
        return

    d = _day(day) if day else default_day()
    if d is None:
        typer.echo("nothing to update: the latest collected day is already stored")
        return
    r = update_day(d)
    if r["skipped"]:
        typer.echo(f"nothing written: {r['skipped']}", err=True)
        raise typer.Exit(2)
    if r["errors"]:
        for e in r["errors"][:10]:
            typer.echo(f"  {e}", err=True)
        raise typer.Exit(1)
    # BL-058 amendment: the owner's fixed base (its Dir ATM 09:24 leg). Isolated like the triggers.
    try:
        from . import base as base_mod

        base_mod.score_days(base_mod.pending_days(), log=typer.echo)
    except Exception as error:  # noqa: BLE001
        typer.echo(
            f"base scoring skipped ({type(error).__name__}: {error}); the update is stored",
            err=True,
        )
    # BL-083: score the day's intraday triggers. Isolated: a failure here never fails the update.
    try:
        from .triggers import score_pending

        score_pending(d, log=typer.echo)
    except Exception as error:  # noqa: BLE001
        typer.echo(
            f"trigger scoring skipped ({type(error).__name__}: {error}); the update is stored",
            err=True,
        )


@rotation_app.command()
def pick(
    day: str = typer.Option(None, "--day", help="YYYY-MM-DD; default: today (IST)."),
    vix_open: float = typer.Option(
        None, "--vix-open", help="Rank with this VIX instead of the evening's (testing)."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Score and print; write nothing."),
    telegram: bool = typer.Option(
        True, "--telegram/--no-telegram", help="Alert the owner if it fails (nothing else is sent)."
    ),
    track: str = typer.Option(None, "--track", help="A parallel track (t1): its own journal."),
    with_t1: bool = typer.Option(
        False, "--with-t1", help="Also record the T1 track (the morning job)."
    ),
) -> None:
    """Record today's entry for every list (before 09:17), hash-chained, from last evening's list:
    the evening is the source of truth (owner, 2026-11-09). Sends no message."""
    from .deliver import record_day
    from .variants import TRACK_DIRS

    if track and track not in TRACK_DIRS:
        typer.echo(f"unknown track {track!r} (known: {', '.join(TRACK_DIRS)})", err=True)
        raise typer.Exit(2)
    if track and with_t1:
        typer.echo("--with-t1 and --track are different modes: use one", err=True)
        raise typer.Exit(2)
    code = record_day(
        _day(day),
        vix_open=vix_open,
        dry_run=dry_run,
        telegram=telegram,
        track=track,
        with_t1=with_t1,
        echo=typer.echo,
        err=lambda message: typer.echo(message, err=True),
    )
    if code:
        raise typer.Exit(code)


@rotation_app.command("track-readout")
def track_readout(
    track: str = typer.Option("t1", "--track", help="The parallel track."),
) -> None:
    """A parallel track's Adaptive against the live Adaptive over the forward days (read-only)."""
    from .track import build, render

    typer.echo(render(build(track)))


@rotation_app.command("standing")
def standing_cmd(
    day: str | None = typer.Option(None, "--day", help="YYYY-MM-DD; default the newest T1 entry."),
    no_save: bool = typer.Option(False, "--no-save", help="Print only; do not rewrite the file."),
) -> None:
    """T1's drawdown now against the last two years, as the 16:00 message says it, and its daily
    series (net, running total and high, drawdown, picks) written to rotation/track_t1/standing.csv
    (owner, 2026-11-04). Paper, one lot per strategy, the message's slippage."""
    from . import messages, standing

    if day:
        d = _day(day)
    else:
        from .entries import read as read_entries

        entries = read_entries(None, standing.TRACK)
        if not entries:
            typer.echo("no T1 journal entry yet")
            raise typer.Exit(2)
        d = date.fromisoformat(entries[-1]["day"])
    s = standing.t1(d, keep=not no_save)
    if s is None:
        typer.echo(f"{d}: T1's results for the day are not all stored yet")
        raise typer.Exit(2)
    typer.echo("\n".join(messages.standing_lines(s, detail=True)))
    if not no_save:
        typer.echo(f"series: {standing.series_path()}")


@rotation_app.command("lot-plans")
def lot_plans_cmd(
    book: str = typer.Option("core", "--book", help="core (live Adaptive) or t1 (the T1 track)."),
    as_json: bool = typer.Option(False, "--json", help="The whole response as JSON."),
    last: int = typer.Option(10, "--last", help="Daily rows to print."),
) -> None:
    """As picked, Dir Boost and Duo for one book, forward from 2026-10-19 (BL-135, read-only)."""
    import json

    from .lot_plans import BOOKS, build, render

    if book not in BOOKS:
        raise typer.BadParameter(f"--book must be one of {', '.join(BOOKS)}")
    r = build(book)
    typer.echo(json.dumps(r, indent=2, default=str) if as_json else render(r, last))


@rotation_app.command("daytype")
def daytype_cmd(
    day: str | None = typer.Option(None, "--day", help="YYYY-MM-DD; default today (IST)."),
    next_session: bool = typer.Option(False, "--next", help="The session after --day."),
    write: bool = typer.Option(
        False,
        "--write",
        help="Keep it at rotation/day-type/<day>.json (the TypeScript jobs read it).",
    ),
    as_json: bool = typer.Option(False, "--json", help="One JSON object on one line."),
) -> None:
    """A session's day type (BL-211): its weekday and each index's weekdays to expiry, the facts a
    day-type rule in Settings › Automation is written on. Same labels as the 09:16 message."""
    import json

    from . import day_type

    d = _session_of(day, next_session)
    dt = day_type.ensure(d) if write else day_type.for_day(d)
    if as_json:
        typer.echo(json.dumps(dt.as_json()))
        return
    typer.echo(
        f"{dt.day} {dt.weekday}: NIFTY {dt.dte['NIFTY']} DTE · SENSEX {dt.dte['SENSEX']} DTE "
        f"({dt.source})"
    )


def _resolve_picks(day, book, preview, next_session, variants, wait, saved_only=False):
    """The day's picks for one book, the way both exports resolve them: --variants, --next /
    --preview (the evening's expected picks) or the recorded 09:16 entry (waiting up to `wait`
    seconds). Exits 2 when there is nothing to export yet."""
    import time

    from . import algtst_export as ax

    d = _day(day)
    if next_session:
        from .tomorrow import next_session as following

        d, preview = following(d), True
    if variants:
        names = [v.strip() for v in variants.split(",") if v.strip()]
        return ax.DayPicks(d, book, "given", names, [])
    if preview:
        picks = ax.preview_picks(d, book, saved_only=next_session or saved_only)
        if picks is None:
            why = (
                "the evening message has not saved its list yet"
                if next_session or saved_only
                else "results do not reach the session before it"
            )
            typer.echo(f"no expected picks for {d}: {why}")
            raise typer.Exit(2)
        return picks
    picks = ax.recorded_picks(d, book)
    deadline = time.monotonic() + wait
    while picks is None and time.monotonic() < deadline:
        time.sleep(2)
        picks = ax.recorded_picks(d, book)
    if picks is None:
        typer.echo(f"no recorded {book} entry for {d} (09:16); --preview: the expected picks")
        raise typer.Exit(2)
    return picks


def _picks_or_skip(
    day, book, preview, next_session, variants, wait, from_settings, saved_only=False
):
    """`_resolve_picks`, except that under --from-settings a list with nothing to export yet (a
    late T1 day) is skipped, so the other list still exports; `None` when skipped."""
    try:
        return _resolve_picks(
            day, book, preview, next_session, variants, wait, saved_only=saved_only
        )
    except typer.Exit as stop:
        if not from_settings or stop.exit_code != 2:
            raise
        typer.echo(f"{book}: not exported yet; the other lists go ahead")
        return None


def _without_addon(picks, platform: str, book: str, settings: dict | None):
    """BL-140 Phase 4: under --from-settings, the Buy add-on picks stay out of the export when no
    row that uploads this list wants them. The upload, deploy and checks all read the export, so
    leaving them out here is the one place it takes effect; an add-on already uploaded is then
    "no longer picked" and goes through the uploader's own delete rules."""
    if settings is None or not picks.buy:
        return picks
    from dataclasses import replace

    from . import automation_settings

    if automation_settings.addon_wanted(settings, platform, book):
        if automation_settings.addon_mixed(settings, platform, book):
            typer.echo(
                f"{platform} {book}: Buy add-on KEPT: one export serves every account and another "
                "account uploading this list wants it, so the account with it off gets it too"
            )
        return picks
    typer.echo(f"{platform} {book}: Buy add-on left out (Settings › Automation)")
    return replace(picks, buy=[])


def _with_lots(picks, platform: str, book: str, settings: dict | None, flag: bool | None):
    """BL-183: the day's lots for this export. `--dir-boost` / `--no-dir-boost` decide a hand run;
    under --from-settings the rows that upload this list do (`dir_boost_wanted`: all of them on).
    When it is off the picks are returned untouched, so the export is exactly what it was."""
    from dataclasses import replace

    from . import automation_settings, live_lots

    if flag is None:
        if settings is None:
            return picks
        flag = automation_settings.dir_boost_wanted(settings, platform, book)
        if not flag and automation_settings.dir_boost_mixed(settings, platform, book):
            typer.echo(
                f"{platform} {book}: Dir ×2 OFF: one export serves every account and another "
                "account uploading this list has it off, so every pick stays at 1 lot"
            )
    if not flag:
        return picks
    lots = live_lots.lots_for_day(picks.core, picks.dte)
    why = live_lots.summary(picks.core, picks.dte) if picks.dte else "days to expiry not known"
    doubled = [f"{v} at {n} lots" for v, n in lots.items() if n > 1]
    typer.echo(f"{platform} {book}: Dir ×2 on: {', '.join(doubled) or f'every pick 1 lot ({why})'}")
    return replace(picks, lots=lots)


def _settings_layout(settings: dict) -> str:
    """What the AlgoTest export reads from Settings › Automation: the split switch, the uploads
    master, each AlgoTest row's list / upload / Dir ×2 / add-on / multiplier and the day-type rules.
    A save that changes none of it (capital, margin, a pause) leaves the export as it is."""
    import hashlib
    import json

    rows = {
        key: {k: row.get(k) for k in ("upload", "list", "dirBoost", "addon", "multiplier")}
        for key, row in (settings.get("rows") or {}).items()
        if key.startswith("algotest.")
    }
    layout = {
        "split": bool(settings.get("splitT1")),
        "uploads": (settings.get("masters") or {}).get("uploads"),
        "rows": rows,
        "rules": settings.get("rules") or [],
    }
    return hashlib.sha1(json.dumps(layout, sort_keys=True).encode()).hexdigest()[:16]


def _stamp_settings(folder, settings: dict) -> None:
    """Record the Settings › Automation version (and the layout it read) an export was made under
    in its manifest, so the morning activation (and `--only-missing`) can tell an export older
    than a change to what it holds."""
    import json

    path = folder / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["settings_version"] = settings.get("version")
    manifest["settings_layout"] = _settings_layout(settings)
    path.write_text(json.dumps(manifest, indent=2) + "\n")


def _with_split(picks, book: str, settings: dict | None):
    """BL-209: under --from-settings, T1 split across the two AlgoTest accounts when Settings ›
    Automation has the switch on and both AlgoTest rows upload T1 (`split_t1`); each account's
    own lots (its row's Dir ×2) go into the split. Returns None when it does not apply."""
    from dataclasses import replace

    from . import account_split, automation_settings, live_lots

    brokers = automation_settings.split_t1(settings) if settings and book == "t1" else None
    if brokers is None:
        if settings and settings.get("splitT1") and book == "t1":
            typer.echo("algotest t1: split OFF: it needs both AlgoTest rows uploading T1")
        return None
    rows = settings["rows"]
    own = {
        b: live_lots.lots_for_day(picks.core, picks.dte, on=rows[f"algotest.{b}"]["dirBoost"])
        for b in brokers
    }
    accounts = account_split.split(picks.core, own, lead=brokers[0])
    names = automation_settings.BROKER_NAMES
    for b, book_lots in accounts.items():
        lots = " · ".join(f"{v} ×{n}" if n > 1 else v for v, n in book_lots.items())
        typer.echo(f"algotest t1: split: {names.get(b, b)}: {lots}")
    if accounts == own:
        typer.echo("algotest t1: split: this day's picks are not split (each account trades all)")
    return replace(picks, lots=None, accounts=accounts, alone=own)


def _morning(picks, book: str, folder):
    """BL-172 Phase 4: the recorded picks under the owner's 09:17 rule, against the list the
    evening uploaded to `folder`. With no evening upload there (nothing of it is on the platform),
    the recorded picks as they are. Returns (picks, manifest extra)."""
    from . import morning
    from . import quantiply_export as qx

    evening = qx.evening_of(folder)
    if evening is None:
        typer.echo(f"{book}: no evening upload for {picks.day}: the 09:16 picks as recorded")
        return picks, None
    m = morning.morning_list(picks.day, book, evening)
    lines = [f"added {', '.join(m.added)}"] if m.added else []
    if m.removed:
        lines.append(f"taken off {', '.join(m.removed)}")
    lines += m.notes
    typer.echo(f"{book} 09:16 rule: {'; '.join(lines) or 'no change'}")
    extra = {
        "evening": {"core": evening.core, "buy": evening.buy},
        "morning": {
            "added": m.added,
            "removed": m.removed,
            "not_made": m.not_made,
            "notes": m.notes,
        },
    }
    from dataclasses import replace

    return replace(m.picks, dte=picks.dte), extra


def _has_export(
    book: str,
    day: str | None,
    next_session: bool,
    preview: bool,
    settings: dict | None = None,
) -> bool:
    """Whether `latest-<book>.json` already points at an existing export of that session's
    expected picks (`--only-missing`). With `settings` (--from-settings), only one made under the
    same layout of Settings › Automation: an export older than a change to what it holds (the
    split, a row's list or Dir ×2, the add-on) is exported again, never kept (2026-11-06: the
    08:11 activation used one made before the owner's split and put every strategy on both
    accounts)."""
    import json

    from . import store

    d = _day(day)
    if next_session:
        from .tomorrow import next_session as following

        d, preview = following(d), True
    if not preview:
        return False  # recorded picks are always exported afresh
    pointer = store.rotation_dir() / "algotest" / f"latest-{book}.json"
    try:
        record = json.loads(pointer.read_text())
    except (OSError, ValueError):
        return False
    from pathlib import Path

    manifest = Path(str(record.get("dir", ""))) / "manifest.json"
    if not (
        record.get("day") == d.isoformat()
        and record.get("source") == "preview"
        and manifest.exists()
    ):
        return False
    try:
        made = json.loads(manifest.read_text())
    except (OSError, ValueError):
        return False
    from . import algtst_export as ax

    if not ax.matches_saved(made, d, book):
        typer.echo(f"{book}: the export differs from the list the message sent; exporting again")
        return False
    if not settings:
        return True
    if made.get("settings_layout") != _settings_layout(settings):
        return False  # a change to what is exported: the split, a row's list, Dir x2, the add-on
    if made.get("settings_version") != settings.get("version"):
        # a save that changed nothing the export reads (capital, margin): the same picks stay,
        # so the list uploaded at 16:40 is the list that trades; only the stamp moves
        made["settings_version"] = settings.get("version")
        manifest.write_text(json.dumps(made, indent=2) + "\n")
    return True


def _end_missing(missing: list[str], books: list[str]) -> None:
    """Exit 2 (the scheduler retries) only when no list could be exported. With some exported,
    exit 0 so the uploads run; the uploader refuses a list whose export is stale and says so."""
    if missing and len(missing) == len(books):
        raise typer.Exit(2)
    if missing:
        typer.echo(f"not exported yet: {', '.join(missing)}")


def _session_of(day: str | None, next_session: bool):
    """The session an export is for: `--day` (default today, IST), the one after it under
    `--next`. The day-type rules of Settings › Automation (BL-211) are read for this day."""
    d = _day(day)
    if next_session:
        from .tomorrow import next_session as following

        d = following(d)
    return d


def _settings_books(platform: str, session) -> tuple[list[str], dict]:
    """BL-140: the lists the dashboard's Settings › Automation gives `platform` (empty: none), and
    the settings they came from (read once, so the add-on decision is of the same version).
    BL-211: as they stand on `session`; a day-type rule that cannot be decided stops the export."""
    from . import automation_settings

    try:
        settings, source = automation_settings.read_for_session(session)
    except (automation_settings.DayTypeUnknown, OSError, RuntimeError) as error:
        # a rule cannot be decided, or the day-type file cannot be kept (data root not mounted)
        typer.echo(f"not exported: {type(error).__name__}: {error}")
        raise typer.Exit(1) from error
    books = automation_settings.upload_books(settings, platform)
    typer.echo(f"{platform}: {', '.join(books) or 'nothing to upload'} ({source})")
    return books, settings


_DIR_BOOST_HELP = (
    "BL-183: the picked Dir at 2 lots (its MTM SL doubled) on a non-expiry day. Default: off, or "
    "under --from-settings what Settings › Automation says (every row uploading the list on)."
)

_FROM_SETTINGS_HELP = (
    "Export every list the dashboard's Settings › Automation uploads to this platform "
    "(BL-140), instead of --book; nothing when it uploads none."
)


@rotation_app.command("algotest-export")
def algotest_export(
    day: str | None = typer.Option(None, "--day", help="The session; default: today (IST)."),
    book: str = typer.Option("t1", "--book", help="t1 (the T1 track) or core (live Adaptive)."),
    from_settings: bool = typer.Option(False, "--from-settings", help=_FROM_SETTINGS_HELP),
    preview: bool = typer.Option(
        False, "--preview", help="The expected picks for that session, not the recorded ones."
    ),
    next_session: bool = typer.Option(
        False, "--next", help="The session after --day (default today): its expected picks."
    ),
    variants: str | None = typer.Option(
        None, "--variants", help="Comma-separated variant ids instead of the day's picks."
    ),
    out: str | None = typer.Option(
        None, "--out", help="Folder; default TRADING_DATA_ROOT/rotation/algotest/<day>/<book>."
    ),
    wait: int = typer.Option(
        0, "--wait", help="Seconds to wait for the day's recorded entry (the 09:16 jobs)."
    ),
    dir_boost: bool | None = typer.Option(None, "--dir-boost/--no-dir-boost", help=_DIR_BOOST_HELP),
    only_missing: bool = typer.Option(
        False,
        "--only-missing",
        help=(
            "Skip a list whose latest export already holds that session's expected picks (the "
            "16:40 run made it); exit 3 when nothing was missing. The morning catch-up for a row "
            "switched to another list after 16:40 (2026-11-05)."
        ),
    ),
) -> None:
    """The day's Adaptive picks as AlgoTest .algtst files plus a zip (BL-137; uploads nothing)."""
    from pathlib import Path

    from ..legwise.algtst import Unmappable
    from . import algtst_export as ax
    from . import store

    books, settings = (
        _settings_books("algotest", _session_of(day, next_session))
        if from_settings
        else ([book], None)
    )
    for b in books:
        if b not in ax.BOOKS:
            raise typer.BadParameter(f"--book must be one of {', '.join(ax.BOOKS)}")
    if from_settings and out and len(books) > 1:
        raise typer.BadParameter("--out takes one list; the settings give several")
    missing = []
    skipped = []
    for b in books:
        if only_missing and _has_export(
            b, day, next_session, preview, settings if from_settings else None
        ):
            skipped.append(b)
            continue
        picks = _picks_or_skip(
            day, b, preview, next_session, variants, wait, from_settings, saved_only=only_missing
        )
        if picks is None:
            missing.append(b)
            continue
        picks = _without_addon(picks, "algotest", b, settings)
        split = _with_split(picks, b, settings) if dir_boost is None else None
        picks = split or _with_lots(picks, "algotest", b, settings, dir_boost)
        try:
            exports = ax.build(picks)
        except (Unmappable, FileNotFoundError) as error:
            typer.echo(f"not exported: {error}")
            raise typer.Exit(1) from error
        folder = Path(out) if out else store.rotation_dir() / "algotest" / picks.day.isoformat() / b
        try:
            zip_path = ax.write(picks, exports, folder)
        except FileExistsError as error:
            typer.echo(f"not exported: {error}")
            raise typer.Exit(1) from error
        if from_settings and settings:
            _stamp_settings(folder, settings)
        if not out:  # the uploader (BL-137) reads the newest default export through this pointer
            ax.write_latest(store.rotation_dir() / "algotest", picks, folder)
        typer.echo(ax.render(picks, exports, zip_path))
    if skipped:
        typer.echo(f"already exported for the session: {', '.join(skipped)}")
    if only_missing and len(skipped) == len(books):
        raise typer.Exit(3)  # nothing was missing: the catch-up's upload and setup are not needed
    _end_missing(missing, [b for b in books if b not in skipped])


@rotation_app.command("quantiply-export")
def quantiply_export(
    day: str | None = typer.Option(None, "--day", help="The session; default: today (IST)."),
    book: str = typer.Option("core", "--book", help="core (live Adaptive) or t1 (the T1 track)."),
    from_settings: bool = typer.Option(False, "--from-settings", help=_FROM_SETTINGS_HELP),
    preview: bool = typer.Option(
        False, "--preview", help="The expected picks for that session, not the recorded ones."
    ),
    next_session: bool = typer.Option(
        False, "--next", help="The session after --day (default today): its expected picks."
    ),
    variants: str | None = typer.Option(
        None, "--variants", help="Comma-separated variant ids instead of the day's picks."
    ),
    out: str | None = typer.Option(
        None, "--out", help="Folder; default TRADING_DATA_ROOT/rotation/quantiply/<day>/<book>."
    ),
    wait: int = typer.Option(
        0, "--wait", help="Seconds to wait for the day's recorded entry (the 09:16 job)."
    ),
    dir_boost: bool | None = typer.Option(None, "--dir-boost/--no-dir-boost", help=_DIR_BOOST_HELP),
    morning_rule: bool = typer.Option(
        False,
        "--morning-rule",
        help=(
            "BL-172, the 09:19 top-up: the 09:16 pick changes only what starts after 09:17 (the "
            "evening's 09:17 strategy stays, a new 09:17 pick is not made, the rest chosen again "
            "by the 09:16 score)."
        ),
    ),
) -> None:
    """The day's Adaptive picks as Quantiply create bodies (BL-139; uploads nothing)."""
    from pathlib import Path

    from ..legwise.quantiply import Unmappable
    from . import quantiply_export as qx
    from . import store

    books, settings = (
        _settings_books("quantiply", _session_of(day, next_session))
        if from_settings
        else ([book], None)
    )
    for b in books:
        if b not in qx.BOOKS:
            raise typer.BadParameter(f"--book must be one of {', '.join(qx.BOOKS)}")
    if from_settings and out and len(books) > 1:
        raise typer.BadParameter("--out takes one list; the settings give several")
    missing = []
    for b in books:
        picks = _picks_or_skip(day, b, preview, next_session, variants, wait, from_settings)
        if picks is None:
            missing.append(b)
            continue
        folder = (
            Path(out) if out else store.rotation_dir() / "quantiply" / picks.day.isoformat() / b
        )
        extra = None
        if morning_rule and picks.source == "recorded":
            picks, extra = _morning(picks, b, folder)
        picks = _without_addon(picks, "quantiply", b, settings)
        picks = _with_lots(picks, "quantiply", b, settings, dir_boost)
        try:
            built = qx.build(picks)
        except (Unmappable, FileNotFoundError) as error:
            typer.echo(f"not exported: {error}")
            raise typer.Exit(1) from error
        try:
            manifest = qx.write(picks, built, folder, extra)
        except FileExistsError as error:
            typer.echo(f"not exported: {error}")
            raise typer.Exit(1) from error
        if not out:  # the uploader reads the newest default export through this pointer
            qx.write_latest(store.rotation_dir() / "quantiply", picks, folder)
        typer.echo(qx.render(picks, built, manifest))
    _end_missing(missing, books)


@rotation_app.command()
def result(
    day: str = typer.Option(None, "--day", help="YYYY-MM-DD; default: today (IST)."),
    telegram: bool = typer.Option(True, "--telegram/--no-telegram"),
    force: bool = typer.Option(False, "--force", help="Resend even if this result was sent."),
    tomorrow: bool = typer.Option(
        True, "--tomorrow/--no-tomorrow", help="Add tomorrow's strategies in full."
    ),
    wait_until: str = typer.Option(
        None,
        "--wait-until",
        help="HH:MM IST. While T1's results are incomplete before this time, send nothing and "
        "exit 2 (the scheduler retries); after it, send without T1 and deliver T1 later. "
        "Default: no waiting.",
    ),
    not_before: str = typer.Option(
        None,
        "--not-before",
        help="HH:MM IST. Earlier than this, send nothing and exit 0 (the scheduled result job "
        "sends). The evening run's last step, so a late retry still sends that evening.",
    ),
    soft_fail: bool = typer.Option(
        False,
        "--soft-fail",
        help="Never exit non-zero: report and alert instead, so a scheduled chain is not failed "
        "and retried for it (the evening run; the 21:00 job runs the result again).",
    ),
) -> None:
    """Send the completed day's net paper gain for Adaptive and the T1 track, and tomorrow's
    strategies. Idempotent: markers stop a retry sending twice, and a T1 result that was not
    ready follows on its own the next time this runs."""
    from datetime import time

    from .deliver import send_alert, send_result

    until = time.fromisoformat(wait_until) if wait_until else None
    earliest = time.fromisoformat(not_before) if not_before else None
    d = _day(day)
    try:
        code = send_result(
            d,
            telegram=telegram,
            force=force,
            with_tomorrow=tomorrow,
            wait_until=until,
            not_before=earliest,
            echo=typer.echo,
            err=lambda message: typer.echo(message, err=True),
        )
    except Exception as error:  # noqa: BLE001 - reported below
        if not soft_fail:
            raise
        typer.echo(f"result failed: {type(error).__name__}: {error}", err=True)
        code = 1
    if code and soft_fail:
        if telegram:
            send_alert(
                f"Rotation result for {d}: not everything was sent (exit {code})",
                "Already-sent parts are never sent again; what is missing is retried by the 16:00 "
                "result job's retries and the 21:00 job, or run `obt rotation result` by hand.",
            )
        typer.echo(f"result not sent (exit {code}); alerted, exiting 0 (--soft-fail)")
        return
    if code:
        raise typer.Exit(code)


@rotation_app.command("live-compare")
def live_compare_cmd(
    day: str = typer.Option(None, "--day", help="YYYY-MM-DD; default: today (IST)."),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """BL-141: the day's live results (the 15:40 capture, rotation/live/<day>.jsonl) beside the
    paper results, per lot: slippage = live − paper, signed (+ live did better). Read-only."""
    import json

    from . import live_compare, messages

    c = live_compare.compare(_day(day))
    if as_json:
        typer.echo(json.dumps(live_compare.to_json(c), indent=1, default=str))
    else:
        typer.echo(live_compare.render(c, messages.rupees))
    if not c.captured:
        raise typer.Exit(2)


live_board_app = typer.Typer(
    no_args_is_help=True,
    help="BL-203: today's Adaptive picks run live on Angel One's bars so far (refreshed every 5 "
    "minutes by the scheduler, or now).",
)
rotation_app.add_typer(live_board_app, name="live-board")


def _render_board(snap: dict, lots: bool = False) -> str:
    from .messages import rupees

    key = "yours" if lots else "per_lot"
    out = [
        f"{snap['day']} as at {snap['as_of']} ({snap['source']}, {snap.get('requests', '?')} "
        f"requests, {snap.get('took_s', '?')} s)"
    ]
    for name, s in snap.get("spot", {}).items():
        out.append(f"  {name} {s['last']:,.2f}")
    for b in snap["books"]:
        total = b[key]
        lots_text = f", {total['lots']} lots" if lots else ", a lot each"
        out.append(
            f"\n{b['name']}: {rupees(total['net'])} ({rupees(total['net_slipped'])} after "
            f"{snap['slippage_pct']}% slippage{lots_text})"
        )
        for p in b["picks"]:
            k = p.get("lots", 0) if lots else 1
            out.append(
                f"  {p['variant']:<22} {p['state']:<8} {rupees(k * p['net']):>10}  {p['label']}"
            )
            for leg in p["legs"]:
                end = leg["exit"] or "open"
                out.append(
                    f"      {leg['side']} {leg['contract']:<14} {leg['entry']} @ "
                    f"{leg['entry_price']:>8.2f} -> {end} @ {leg['price'] or 0:>8.2f} "
                    f"{leg['reason']:<10} {rupees(leg['pnl'])}"
                )
    for note in snap.get("notes", []):
        out.append(f"note: {note}")
    return "\n".join(out)


@live_board_app.command("refresh")
def live_board_refresh(
    lots: bool = typer.Option(False, "--lots", help="Show your lots instead of a lot each."),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """ONE refresh now: one guarded Angel One login, the picks' bars read, the snapshot written
    (TRADING_DATA_ROOT/rotation/live-board/<day>.json). When the 5-minute loop is running, asks
    it instead, so no second login is made. Exit 1 when no picks are recorded or it failed."""
    import json

    from ..angelone import check
    from ..angelone.auth import AngelCredentialsError, AngelNetworkError
    from . import live_board

    if live_board.loop_status()["running"]:
        live_board.request_refresh()
        typer.echo("the live-board loop is running: asked it to refresh now")
        return
    try:
        snap = live_board.Board(log=typer.echo).refresh(by="cli")
    except (AngelCredentialsError, AngelNetworkError, check.CheckRefused) as error:
        typer.echo(f"stopped: {error}")
        raise typer.Exit(1) from None
    if snap is None:
        typer.echo("no picks recorded for today yet")
        raise typer.Exit(1)
    typer.echo(json.dumps(snap, indent=1) if as_json else _render_board(snap, lots))


@live_board_app.command("show")
def live_board_show(
    day: str = typer.Option(None, "--day", help="YYYY-MM-DD; default: today (IST)."),
    lots: bool = typer.Option(False, "--lots", help="Show your lots instead of a lot each."),
) -> None:
    """The last snapshot written (no login, nothing read from Angel One)."""
    from . import live_board

    board = live_board.read_board(day=_day(day))
    if board["snapshot"] is None:
        typer.echo("no live-board snapshot yet")
        raise typer.Exit(1)
    typer.echo(_render_board(board["snapshot"], lots))


@live_board_app.command("run")
def live_board_run(
    every: int = typer.Option(300, "--every", help="Seconds between refreshes."),
    until: str = typer.Option("15:31", "--until", help="Stop after this IST time (HH:MM)."),
) -> None:
    """The scheduler's loop (trading days from 09:18): refresh every `--every` seconds and when
    the dashboard's Refresh button asks, until `--until`. One Angel One login for the day; a
    rejected session is logged in again once. Exit 3 = a refused login (never retried)."""
    from . import live_board

    code = live_board.run_loop(every_s=every, until=until, log=typer.echo)
    if code:
        raise typer.Exit(code)


@rotation_app.command()
def base(
    backfill: bool = typer.Option(
        False, "--backfill", help="Score every day the Widesl leg has and the Dir leg lacks."
    ),
    start: str = typer.Option(None, "--from", help="First day to score (with --backfill)."),
    end: str = typer.Option(None, "--to", help="Last day to score (with --backfill)."),
) -> None:
    """The fixed base reference: score its Dir ATM 09:24 leg, or show its series (BL-058)."""
    from . import base as base_mod

    if backfill:
        days = base_mod.pending_days()
        if start:
            days = [d for d in days if d >= date.fromisoformat(start)]
        if end:
            days = [d for d in days if d <= date.fromisoformat(end)]
        r = base_mod.score_days(days, log=typer.echo)
        for line in r["skipped"][:10]:
            typer.echo(f"  skipped {line}", err=True)
        return
    series = base_mod.base_per_lot()
    if not series:
        typer.echo("no base days yet: run `obt rotation base --backfill`")
        return
    vals = list(series.values())
    typer.echo(
        f"base: {len(vals)} days {min(series)} .. {max(series)}, "
        f"₹{sum(vals) / len(vals):,.0f} per lot-day, cumulative per lot ₹{sum(vals):,.0f}"
    )


@rotation_app.command("portfolio-warm")
def portfolio_warm(
    start: str = typer.Option(None, "--from", help="First day (default: the whole history)."),
    end: str = typer.Option(None, "--to", help="Last day (default: the latest)."),
) -> None:
    """Replay every list-day's baskets once so the Rotation page's portfolio stop is fast the
    first time you open it (BL-095). Read-only: it fills a disposable cache under
    ~/.cache/ai-trading-agent/portfolio-paths and changes no stored result."""
    import time

    from . import portfolio_log

    lo = date.fromisoformat(start) if start else None
    hi = date.fromisoformat(end) if end else None
    for source in ("reconstructed", "recorded"):
        t0 = time.monotonic()
        out = portfolio_log.days(lo, hi, None, None, source)
        n = sum(t["n"] for t in out["totals"].values())
        typer.echo(
            f"{source}: {len(out['rows'])} days, {n} list-days replayed "
            f"({len(out['errors'])} could not be) in {time.monotonic() - t0:.0f} s"
        )


@rotation_app.command("slippage-fill")
def slippage_fill(
    day: str = typer.Option(None, "--day", help="Only this day (default: every stored day)."),
) -> None:
    """Copy every stored result not yet in its 0.5% slippage copy (`slip_store`): what the Rotation
    pages read with their Slippage switch on, and the evening message's figures. `rotation update`
    copies each new day itself; run this once for the history, or after a missed copy. Never
    changes a stored result; exit 1 when a day or file could not be copied."""
    from . import slip_store

    out = slip_store.fill(days=[date.fromisoformat(day)] if day else None, log=typer.echo)
    for line in out["skipped"][:20]:
        typer.echo(f"  skipped: {line}", err=True)
    if out["skipped"]:
        raise typer.Exit(1)


@rotation_app.command()
def readout(
    start: str = typer.Option(None, "--from", help="First forward day."),
    end: str = typer.Option(None, "--to", help="Last forward day."),
    as_json: bool = typer.Option(False, "--json", help="The full read-out as JSON."),
    first: int = typer.Option(
        None, "--first", help="Only the first N scored sessions (60 = the registered read-out)."
    ),
) -> None:
    """The registered 60-day read-out: per list, against REF, the base and random baskets."""
    import json

    from . import readout as ro

    r = ro.build(
        start=date.fromisoformat(start) if start else None,
        end=date.fromisoformat(end) if end else None,
        first_n=first,
    )
    typer.echo(json.dumps(r, indent=1) if as_json else ro.render(r))


@rotation_app.command()
def verify(
    track: str = typer.Option(None, "--track", help="A parallel track's journal (t1)."),
) -> None:
    """Re-compute the hash chain (the live journal, or a track's); exit 1 on any problem."""
    from . import journal, store
    from .variants import TRACK_DIRS

    if track and track not in TRACK_DIRS:
        typer.echo(f"unknown track {track!r} (known: {', '.join(TRACK_DIRS)})", err=True)
        raise typer.Exit(2)
    path = store.journal_path(None, track)
    problems = journal.verify(path)
    n = len(journal.read(path))
    if problems:
        for p in problems:
            typer.echo(f"PROBLEM: {p}", err=True)
        raise typer.Exit(1)
    typer.echo(f"journal intact: {n} entries, head {journal.head(path)[:16]}")


@rotation_app.command()
def show(last: int = typer.Option(5, "--last", help="How many recent entries.")) -> None:
    """Print the recent entries and each list's P&L where the day is scored."""
    from . import store
    from .entries import read as read_entries
    from .lists import LOTS_PER
    from .variants import variant_names

    entries = read_entries()[-last:]
    m = store.load_matrix(variant_names()) if entries else None
    for e in entries:
        typer.echo(
            f"{e['day']} {e['weekday']} VIX {e['vix_open']} ({e['vix_band']}) "
            f"chain {e['hash'][:10]}"
            + (f"  expiry rule: {e['expiry_only']} only (Adaptive)" if e.get("expiry_only") else "")
        )
        day = date.fromisoformat(e["day"])
        for key, p in e["lists"].items():
            picked = p["core"] + p["buy"]
            pnl = ""
            if m is not None and day in m.days:
                row = m.values[m.days.index(day)]
                pnl = f"  P&L {LOTS_PER * sum(row[m.names.index(n)] for n in picked):>9,.0f}"
            typer.echo(f"  {key:3s} {', '.join(picked)}{pnl}")


# --- how the strategies move together (BL-090) -----------------------------------------------

_SELECTORS_HELP = (
    "Strategies: a name, a glob (N_*_0917), all, slot:0917, family:wide|dir|buy|p80, "
    "index:N|S, kind:legwise|variant; a+b is both (slot:0917+index:N). A rotation list is "
    "list:A|B|C|REF (Steady, Calendar, Adaptive, Baseline; built from the journal, about 8 s). "
    "Default slot:0917."
)


def _window(start: str | None, end: str | None) -> tuple[date | None, date | None]:
    try:
        return (
            date.fromisoformat(start) if start else None,
            date.fromisoformat(end) if end else None,
        )
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error


def _reconstructed(series, report) -> dict[str, int]:
    """Per rotation list: how many of the compared days were re-scored from history."""
    days = set(report.days)
    return {s.name: len(days & s.reconstructed) for s in series if s.kind == "list"}


def _list_notes(series, report) -> list[str]:
    """What a mixed comparison must say: the basis of a list's figures, and its re-scored days."""
    counts = _reconstructed(series, report)
    if not counts:
        return []
    out = [
        "Lists are gross per lot-day (the average one-lot gross of the picks); strategies are "
        "net per lot after costs. The header above says net."
    ]
    for name, n in counts.items():
        if n:
            out.append(
                f"{name}: {n} of {report.n_days} compared days were re-scored from history, "
                "not recorded forward."
            )
    return out


def _load(selectors: list[str], include_stale: bool):
    from . import journal
    from .series import SelectorError, load

    try:
        return load(selectors, include_stale=include_stale)
    except journal.JournalCorrupt as error:
        typer.echo(f"the rotation journal cannot be read: {error}", err=True)
        raise typer.Exit(2) from error
    except SelectorError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(2) from error


@rotation_app.command("corr-list")
def corr_list(
    kind: str = typer.Option(None, "--kind", help="variant | legwise | list"),
) -> None:
    """Every strategy that has daily results now, with its days and date range."""
    from .series import available, lists_available

    rows = [a for a in available() if kind is None or a.kind == kind]
    if kind == "list":  # built from the journal, so only when asked for
        rows = lists_available()
    if not rows:
        typer.echo("no strategy has results yet", err=True)
        raise typer.Exit(2)
    width = max(len(a.name) for a in rows)
    for a in rows:
        flag = "  STALE (file changed since)" if a.stale else ""
        typer.echo(
            f"{a.name:<{width}}  {a.kind:<8} {a.n_days:>4} days  {a.first} .. {a.last}{flag}"
        )
    typer.echo(f"{len(rows)} strategies")


@rotation_app.command()
def corr(
    selectors: list[str] = typer.Argument(None, help=_SELECTORS_HELP),
    start: str = typer.Option(None, "--from", help="First day, YYYY-MM-DD."),
    end: str = typer.Option(None, "--to", help="Last day, YYYY-MM-DD."),
    window: int = typer.Option(63, "--window", min=10, help="Trading days per rolling block."),
    include_stale: bool = typer.Option(False, "--include-stale"),
    min_days: int = typer.Option(
        40, "--min-days", min=3, help="Refuse fewer common days than this."
    ),
    json_path: str = typer.Option(None, "--json", help="Write the whole report as JSON."),
    csv_path: str = typer.Option(None, "--csv", help="Write one matrix as CSV."),
    matrix: str = typer.Option(
        "pearson", "--matrix", help="pearson | spearman | loss (for --csv)."
    ),
) -> None:
    """Correlation of the strategies' daily P&L, loss-day overlap, basket drawdown, drift."""
    import csv
    import json

    from ..analytics import correlation as c

    if matrix not in c.MEASURES:
        raise typer.BadParameter(f"--matrix must be one of {', '.join(c.MEASURES)}")
    a, b = _window(start, end)
    series = _load(selectors, include_stale)
    if len(series) < 2:
        typer.echo("need at least two strategies to correlate", err=True)
        raise typer.Exit(2)
    try:
        report = c.analyse(series, start=a, end=b, window=window, min_days=min_days)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(2) from error
    typer.echo(c.render_text(report))
    notes = _list_notes(series, report)
    for line in notes:
        typer.echo(line)
    if json_path:
        with open(json_path, "w") as f:
            json.dump({**c.to_json(report), "reconstructed": _reconstructed(series, report)}, f)
        typer.echo(f"wrote {json_path}")
    if csv_path:
        with open(csv_path, "w", newline="") as f:
            csv.writer(f).writerows(c.to_csv_rows(report, matrix))
        typer.echo(f"wrote {csv_path}")


@rotation_app.command("corr-pick")
def corr_pick(
    selectors: list[str] = typer.Argument(None, help=_SELECTORS_HELP),
    k: int = typer.Option(3, "--k", min=1, help="Strategies wanted."),
    max_corr: float = typer.Option(0.6, "--max-corr", help="Keep one only if below this."),
    measure: str = typer.Option("pearson", "--measure", help="pearson | spearman | loss"),
    require: list[str] = typer.Option([], "--require", help="A name that must be in the basket."),
    start: str = typer.Option(None, "--from"),
    end: str = typer.Option(None, "--to"),
    include_stale: bool = typer.Option(False, "--include-stale"),
    min_days: int = typer.Option(40, "--min-days", min=3),
    json_path: str = typer.Option(None, "--json"),
) -> None:
    """A basket of k strategies none of which are alike (diagnostic; changes no list)."""
    import json

    from ..analytics import correlation as c

    if measure not in c.MEASURES:
        raise typer.BadParameter(f"--measure must be one of {', '.join(c.MEASURES)}")
    a, b = _window(start, end)
    series = _load(selectors, include_stale)
    names = {s.name for s in series}
    missing = [n for n in require if n not in names]
    if missing:
        typer.echo(f"--require not among the strategies chosen: {', '.join(missing)}", err=True)
        raise typer.Exit(2)
    try:
        report = c.analyse(series, start=a, end=b, min_days=min_days)
        basket = c.pick_diverse(report, k, max_corr, measure=measure, require=require)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(2) from error
    typer.echo(
        f"{report.n_days} common days, {report.days[0]} to {report.days[-1]}; "
        f"{len(series)} candidates"
    )
    typer.echo(c.render_basket(basket))
    if json_path:
        with open(json_path, "w") as f:
            json.dump(c.basket_to_json(basket), f)
        typer.echo(f"wrote {json_path}")


@rotation_app.command()
def triggers(
    day: str = typer.Option(None, "--day", help="YYYY-MM-DD; default: today (IST)."),
) -> None:
    """Score one collected day's intraday triggers (BL-083): events and placebo simulations."""
    from .triggers import score_day

    r = score_day(_day(day), log=typer.echo)
    for s in r["skipped"]:
        typer.echo(f"skipped: {s}", err=True)


@rotation_app.command("triggers-show")
def triggers_show() -> None:
    """Event minus placebo per trigger and template over every scored day (BL-083, forward only)."""
    from .triggers import summary

    rows = summary()
    if not rows:
        typer.echo("no scored trigger events yet")
        return
    typer.echo(
        f"{'trigger':8s}{'template':9s}{'events':>7s}{'days':>6s}{'event':>9s}{'placebo':>9s}{'diff':>9s}{'t':>7s}"
    )
    for r in rows:
        t = "n/a" if r["t"] is None else f"{r['t']:.1f}"
        typer.echo(
            f"{r['trigger']:8s}{r['template']:9s}{r['events']:>7d}{r['days']:>6d}"
            f"{r['event']:>9,.0f}{r['placebo']:>9,.0f}{r['diff']:>9,.0f}{t:>7s}"
        )
