"""F0/G4 nightly runner: add every pending edition safely; push only with --publish (gh-pages).

One run: for each pending weekday, oldest first (today only after 18:00 IST) fetch its bhavcopy
(polite, one request per 3 s) -> validate the zip -> ingest -> build the date. A day with no file is
logged and skipped. Then ONE site build into site_next/, ONE checks pass, ONE swap of site_next/
for site/, and with publish=True ONE push of the Pages build to gh-pages alone (fast-forward,
never forced, never master). Any failure leaves site/ and gh-pages untouched."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import urllib.error
import zipfile
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from volsurface import config
from volsurface.fetch import fetch_one, file_name, load_manifest, save_manifest, sha256
from volsurface.ingest import ingest
from volsurface.rates import write_manifest
from volsurface.web.checks import check_site

Fetch = Callable[[date, Path], str]
Checks = Callable[[Path, Path, datetime], list[str]]
LOCK_STALE_S = 3 * 3600
_last_request = [0.0]  # monotonic time of the last NSE request: at most one per REQUEST_INTERVAL_S


def fetch_today(d: date, raw: Path) -> str:
    """'cached' | 'downloaded' | 'missing'; two honest attempts, then raise."""
    raw.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(raw)
    if not (raw / file_name(d)).exists():  # a cached day makes no request
        time.sleep(max(0.0, _last_request[0] + config.REQUEST_INTERVAL_S - time.monotonic()))
    for attempt in range(2):
        try:
            _last_request[0] = time.monotonic()
            status = fetch_one(d, raw, manifest)
            save_manifest(raw, manifest)
            return status
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt:
                raise
            time.sleep(config.REQUEST_INTERVAL_S * 2)
    raise AssertionError("unreachable")


def run_checks(root: Path, nxt: Path, now: datetime) -> list[str]:
    """The site checks on the new site, then the full test suite."""
    bad = check_site(nxt, now.date())
    if bad:
        return bad
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    return [] if r.returncode == 0 else ["test suite failed:\n" + r.stdout[-3000:]]


def _log(root: Path, d: date, msg: str) -> None:
    p = root / "logs" / "nightly" / f"{d}.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now(config.IST).isoformat(timespec='seconds')} {msg}\n")


def _valid_zip(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            return z.testzip() is None and any(n.endswith(".csv") for n in z.namelist())
    except zipfile.BadZipFile:
        return False


def _up_to_date(root: Path, d: date, sha: str) -> bool:
    """Built from this very file and already on the site: a rerun changes nothing."""
    import json

    sj = root / config.STORE_DIR / "surface" / str(d) / "surface.json"
    if not sj.is_file() or not (root / "site" / "data" / f"{d}.json").is_file():
        return False
    srcs = json.loads(sj.read_text(encoding="utf-8")).get("source_files", [])
    return any(s.get("source_sha256") == sha for s in srcs)


def _git(cwd: Path, *args: str, ok: bool = False) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode and not ok:
        raise RuntimeError(f"git {args[0]} failed: {r.stderr.strip()[-300:]}")
    return r


def _rmtree(p: Path) -> None:
    def force(fn: Callable[[str], object], path: str, _exc: object) -> None:
        os.chmod(path, 0o700)  # git packs are read-only on Windows
        fn(path)

    shutil.rmtree(p, onexc=force) if p.exists() else None


def publish_pages(root: Path, now: datetime, remote: str | None = None) -> str:
    """Build the site under the Pages base-url and push ONLY it to the remote's gh-pages branch.
    Returns 'pushed' or 'unchanged'. A diverged remote (not fast-forward) raises; no force."""
    if remote is None:
        remote = _git(root, "remote", "get-url", "origin").stdout.strip()
    from volsurface.web.site import build_site  # lazy: the site imports this module

    pub, repo = root / "site_pages", root / "site_pub_repo"
    for p in (pub, repo):
        _rmtree(p)
    try:
        build_site(root, pub, now, config.PAGES_BASE_URL)
        bad = check_site(pub, _latest_built(root, now))
        if bad:
            raise RuntimeError(f"pages build failed its checks: {bad[0]}")
        repo.mkdir()
        _git(repo, "init", "-q")
        _git(repo, "remote", "add", "origin", remote)
        if _git(repo, "fetch", "-q", "origin", "gh-pages", ok=True).returncode == 0:
            _git(repo, "checkout", "-q", "-B", "gh-pages", "FETCH_HEAD")
        else:  # first publish: the branch does not exist yet
            _git(repo, "checkout", "-q", "--orphan", "gh-pages")
        for f in repo.iterdir():
            if f.name != ".git":
                _rmtree(f) if f.is_dir() else f.unlink()
        shutil.copytree(pub, repo, dirs_exist_ok=True)
        (repo / ".nojekyll").write_text("", encoding="utf-8")
        _git(repo, "add", "-A")
        if _git(repo, "diff", "--cached", "--quiet", ok=True).returncode == 0:
            return "unchanged"
        who = ["-c", "user.name=volsurface-nightly", "-c", "user.email=nightly@localhost"]
        if _git(root, "config", "user.email", ok=True).stdout.strip():
            who = []  # the user's own identity is configured: use it
        _git(repo, *who, "commit", "-q", "-m", f"Edition {now.date()}")
        _git(repo, "push", "-q", "origin", "HEAD:refs/heads/gh-pages")  # no --force
        return "pushed"
    finally:
        for p in (pub, repo):
            _rmtree(p)


def _publish(root: Path, now: datetime, remote: str | None) -> int:
    d = now.date()
    try:
        status = publish_pages(root, now, remote)
    except Exception as e:  # the live Pages site is untouched unless the push itself succeeded
        _log(root, d, f"FAILED publish: {type(e).__name__}: {e}")
        print(f"{d}: publish failed: {type(e).__name__}: {e}")
        return 1
    _log(root, d, f"publish: {status}")
    print(f"{d}: publish {status}")
    return 0


def _built(root: Path) -> list[date]:
    """Trade dates that have a built surface (the store is the source of truth)."""
    sd = root / config.STORE_DIR / "surface"
    return sorted(date.fromisoformat(p.name) for p in sd.iterdir()) if sd.is_dir() else []


def _latest_built(root: Path, now: datetime) -> date:
    """Newest built edition public by `now`: what the site's front page must show."""
    from volsurface.cli import build_cutoff

    return max(d for d in _built(root) if build_cutoff(d) <= now)


def _plan(root: Path, now: datetime) -> list[date]:
    """Weekdays still to do, oldest first: from the newest built edition (looking back a short
    window, so a file published late for an earlier skipped day is picked up) through today.
    Today is left out until 18:00 IST. Capped at config.CATCHUP_MAX_DATES."""
    from volsurface.cli import build_cutoff

    d0, built = now.date(), _built(root)
    start = max(built[0], built[-1] - timedelta(days=config.CATCHUP_LOOKBACK_DAYS)) if built else d0
    raw = root / config.RAW_DIR
    todo: list[date] = []
    d = start
    while d <= d0:
        if d.weekday() < 5:
            f = raw / file_name(d)
            if now < build_cutoff(d):
                _log(root, d0, f"{d}: not public yet (before {config.AVAILABLE_AT_TIME} IST)")
                print(f"{d}: not public yet (before {config.AVAILABLE_AT_TIME} IST)")
            elif not (f.is_file() and _up_to_date(root, d, sha256(f))):
                todo.append(d)
        d += timedelta(days=1)
    if len(todo) > config.CATCHUP_MAX_DATES:
        msg = f"capped at {config.CATCHUP_MAX_DATES} dates this run; {len(todo)} pending"
        _log(root, d0, msg)
        print(msg)
        todo = todo[: config.CATCHUP_MAX_DATES]
    return todo


def _swap_site(root: Path, now: datetime, base_url: str | None, checks: Checks, why: str) -> bool:
    """Build site_next/, run the checks, swap it for site/. False (site/ untouched) on any failed
    check. Shared by the nightly runner and `site --publish`."""
    from volsurface.web.site import build_site

    d0, nxt = now.date(), root / "site_next"
    edition = datetime.combine(_latest_built(root, now), config.AVAILABLE_AT_TIME, config.IST)
    if nxt.exists():
        shutil.rmtree(nxt)
    build_site(root, nxt, now, base_url)
    bad = checks(root, nxt, edition)
    if bad:
        shutil.rmtree(nxt, ignore_errors=True)
        for b in bad:
            _log(root, d0, f"FAILED check: {b}")
        print(f"{d0}: {len(bad)} check(s) failed; site/ left as it was. See logs/nightly/{d0}.log")
        return False
    live, old = root / "site", root / "site_old"
    if (live / "_shots").is_dir():  # screenshots are not part of the build
        shutil.move(str(live / "_shots"), str(nxt / "_shots"))
    shutil.rmtree(old, ignore_errors=True)
    if live.exists():
        os.replace(live, old)
    os.replace(nxt, live)
    shutil.rmtree(old, ignore_errors=True)
    _log(root, d0, f"ok: site swapped, {why}")
    print(f"{d0}: {why}; site/ swapped")
    return True


def republish(
    root: Path,
    now: datetime | None = None,
    base_url: str | None = None,
    checks: Checks = run_checks,
    remote: str | None = None,
) -> int:
    """`site --publish`: rebuild from the built editions (no fetch) through the nightly's safe
    path: site_next/, checks, swap, then one fast-forward push of the Pages build to gh-pages.
    Any failure leaves site/ and gh-pages as they were. 0 = ok, 1 = failure."""
    now = now or datetime.now(config.IST)
    lock = root / "logs" / "nightly" / ".lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists() and time.time() - lock.stat().st_mtime < LOCK_STALE_S:
        print(f"{now.date()}: another nightly run is in progress")
        return 1
    lock.write_text(str(os.getpid()))
    try:
        if not _swap_site(root, now, base_url, checks, "site rebuilt"):
            return 1
        return _publish(root, now, remote)
    except Exception as e:
        shutil.rmtree(root / "site_next", ignore_errors=True)
        _log(root, now.date(), f"FAILED: {type(e).__name__}: {e}")
        print(f"{now.date()}: failed: {type(e).__name__}: {e}")
        return 1
    finally:
        lock.unlink(missing_ok=True)


def nightly(
    root: Path,
    now: datetime | None = None,
    base_url: str | None = None,
    fetch: Fetch = fetch_today,
    checks: Checks = run_checks,
    publish: bool = False,
    remote: str | None = None,
) -> int:
    """Catch-up (G4). Every pending weekday, oldest first: fetch -> zip check -> ingest -> build.
    A day with no file is logged and skipped (picked up by a later run if published late).
    Then ONE site rebuild, ONE checks pass, ONE swap, ONE gh-pages push for all new dates.
    0 = nothing to do or success, 1 = failure (site/ untouched, nothing pushed, logs/nightly)."""
    from volsurface.cli import build, build_cutoff  # lazy: cli imports the site code

    now = now or datetime.now(config.IST)
    d0 = now.date()
    lock = root / "logs" / "nightly" / ".lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists() and time.time() - lock.stat().st_mtime < LOCK_STALE_S:
        print(f"{d0}: another nightly run is in progress")
        return 0
    lock.write_text(str(os.getpid()))
    nxt = root / "site_next"
    d = d0
    try:
        raw = root / config.RAW_DIR
        st = config.load_settings(root / "volsurface.toml")
        new: list[date] = []
        for d in _plan(root, now):
            try:
                status = fetch(d, raw)
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                _log(root, d, f"FAILED fetch: {e}")
                print(f"{d}: fetch failed: {e}")
                return 1
            if status == "missing":
                _log(root, d, "no file (holiday or late)")
                print(f"{d}: no file (holiday or late)")
                continue
            path = raw / file_name(d)
            if not _valid_zip(path):  # never build a partial day: drop it, the next run refetches
                path.unlink(missing_ok=True)
                manifest = load_manifest(raw)
                manifest.pop(path.name, None)
                save_manifest(raw, manifest)
                _log(root, d, "FAILED: the downloaded file is not a valid zip; removed")
                print(f"{d}: downloaded file is not a valid zip; removed, will refetch")
                return 1
            ingest(raw, root / config.STORE_DIR, only=path)
            rates = root / st.rates_path
            if rates.exists():
                write_manifest(rates)
            build(root, d, build_cutoff(d), st)
            new.append(d)
            _log(root, d, "built")
            print(f"{d}: built")
        d = d0
        if not new:
            print(f"{d0}: up to date")
            return _publish(root, now, remote) if publish else 0
        if not _swap_site(root, now, base_url, checks, f"new editions {[str(x) for x in new]}"):
            return 1
        return _publish(root, now, remote) if publish else 0
    except Exception as e:
        shutil.rmtree(nxt, ignore_errors=True)
        _log(root, d, f"FAILED: {type(e).__name__}: {e}")
        print(f"{d}: failed: {type(e).__name__}: {e}")
        return 1
    finally:
        lock.unlink(missing_ok=True)
