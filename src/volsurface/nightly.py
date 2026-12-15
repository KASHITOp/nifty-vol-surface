"""F0 nightly runner: add tonight's edition safely. Pushes only with --publish, and only gh-pages.

One run, in order: not public before 18:00 IST -> fetch today's bhavcopy (one polite request) ->
validate the zip -> ingest, build the date -> build the site into site_next/ -> run the checks ->
swap site_next/ for site/ only if everything passed. Anything else leaves site/ untouched.
G3: with publish=True the swapped edition is rebuilt under the Pages base-url and pushed to the
gh-pages branch alone (fast-forward, never forced, never master)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import urllib.error
import zipfile
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

from volsurface import config
from volsurface.fetch import fetch_one, file_name, load_manifest, save_manifest, sha256
from volsurface.ingest import ingest
from volsurface.rates import write_manifest
from volsurface.web.checks import check_site

Fetch = Callable[[date, Path], str]
Checks = Callable[[Path, Path, datetime], list[str]]
LOCK_STALE_S = 3 * 3600


def fetch_today(d: date, raw: Path) -> str:
    """'cached' | 'downloaded' | 'missing'; two honest attempts, then raise."""
    raw.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(raw)
    for attempt in range(2):
        try:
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
        bad = check_site(pub, now.date())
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


def nightly(
    root: Path,
    now: datetime | None = None,
    base_url: str | None = None,
    fetch: Fetch = fetch_today,
    checks: Checks = run_checks,
    publish: bool = False,
    remote: str | None = None,
) -> int:
    """0 = nothing to do or success, 1 = failure (site/ untouched, details in logs/nightly)."""
    from volsurface.cli import build, build_cutoff  # lazy: cli imports the site code
    from volsurface.web.site import build_site

    now = now or datetime.now(config.IST)
    d = now.date()
    if now < build_cutoff(d):
        print(f"{d}: not public yet (before {config.AVAILABLE_AT_TIME} IST)")
        return 0
    if d.weekday() >= 5:
        print(f"{d}: no file (weekend)")
        return 0
    lock = root / "logs" / "nightly" / ".lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists() and time.time() - lock.stat().st_mtime < LOCK_STALE_S:
        print(f"{d}: another nightly run is in progress")
        return 0
    lock.write_text(str(os.getpid()))
    nxt = root / "site_next"
    try:
        raw = root / config.RAW_DIR
        try:
            status = fetch(d, raw)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            _log(root, d, f"FAILED fetch: {e}")
            print(f"{d}: fetch failed: {e}")
            return 1
        if status == "missing":
            _log(root, d, "no file (holiday or late)")
            print(f"{d}: no file (holiday or late)")
            return 0
        path = raw / file_name(d)
        if not _valid_zip(path):  # never build a partial day: drop it so the next trigger refetches
            path.unlink(missing_ok=True)
            manifest = load_manifest(raw)
            manifest.pop(path.name, None)
            save_manifest(raw, manifest)
            _log(root, d, "FAILED: the downloaded file is not a valid zip; removed")
            print(f"{d}: downloaded file is not a valid zip; removed, will refetch")
            return 1
        if _up_to_date(root, d, sha256(path)):
            print(f"{d}: up to date")
            return _publish(root, now, remote) if publish else 0
        st = config.load_settings(root / "volsurface.toml")
        ingest(raw, root / config.STORE_DIR)
        rates = root / st.rates_path
        if rates.exists():
            write_manifest(rates)
        build(root, d, build_cutoff(d), st)
        if nxt.exists():
            shutil.rmtree(nxt)
        build_site(root, nxt, now, base_url)
        bad = checks(root, nxt, now)
        if bad:
            shutil.rmtree(nxt, ignore_errors=True)
            for b in bad:
                _log(root, d, f"FAILED check: {b}")
            print(
                f"{d}: {len(bad)} check(s) failed; site/ left as it was. See logs/nightly/{d}.log"
            )
            return 1
        live, old = root / "site", root / "site_old"
        if (live / "_shots").is_dir():  # screenshots are not part of the build
            shutil.move(str(live / "_shots"), str(nxt / "_shots"))
        shutil.rmtree(old, ignore_errors=True)
        if live.exists():
            os.replace(live, old)
        os.replace(nxt, live)
        shutil.rmtree(old, ignore_errors=True)
        _log(root, d, "ok: site swapped")
        print(f"{d}: edition added; site/ swapped")
        return _publish(root, now, remote) if publish else 0
    except Exception as e:
        shutil.rmtree(nxt, ignore_errors=True)
        _log(root, d, f"FAILED: {type(e).__name__}: {e}")
        print(f"{d}: failed: {type(e).__name__}: {e}")
        return 1
    finally:
        lock.unlink(missing_ok=True)
