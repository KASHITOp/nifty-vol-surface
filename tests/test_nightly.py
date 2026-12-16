"""F0: the nightly runner (fetch stubbed), the raw-row leak check and --base-url."""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import zipfile
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path

import pytest

from tests.conftest import D1, D2, fixture_zip
from tests.test_cli import REPO_RATES
from tests.test_site import CITED, REPO
from volsurface.cli import main
from volsurface.config import IST
from volsurface.fetch import file_name
from volsurface.nightly import nightly
from volsurface.web.checks import check_site, parse, raw_row_leaks, walk
from volsurface.web.site import build_site

TODAY = date(2026, 12, 9)
EVENING = datetime(2026, 12, 9, 19, 0, tzinfo=IST)


def tree_hash(p: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p.rglob("*")):
        if f.is_file():
            h.update(f.relative_to(p).as_posix().encode() + f.read_bytes())
    return h.hexdigest()


def day_zip(d: date) -> bytes:
    """The fixture file for 8/9 Dec; any other day is the 9 Dec file re-dated (TradDt/BizDt)."""
    if d == TODAY or d == date(2026, 12, 8):
        return fixture_zip(d.strftime("%Y%m%d")).read_bytes()
    src = zipfile.ZipFile(fixture_zip(D2))
    csv = src.read(src.namelist()[0]).decode().replace("2026-12-09,", f"{d},")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(file_name(d)[:-4], csv)
    return buf.getvalue()


class Feed:
    """Stands in for NSE: publishes a day's file, or nothing, or garbage (per day or for all)."""

    def __init__(
        self, mode: str = "file", missing: Iterable[date] = (), garbage: Iterable[date] = ()
    ) -> None:
        self.mode, self.missing, self.garbage = mode, set(missing), set(garbage)
        self.calls: list[date] = []

    def __call__(self, d: date, raw: Path) -> str:
        self.calls.append(d)
        dst = raw / file_name(d)
        if dst.exists():
            return "cached"
        if self.mode == "missing" or d in self.missing:
            return "missing"
        if self.mode == "garbage" or d in self.garbage:
            dst.write_bytes(b"not a zip")
        else:
            dst.write_bytes(day_zip(d))
        return "downloaded"


def good_checks(root: Path, nxt: Path, now: datetime) -> list[str]:
    return check_site(nxt, now.date())  # the real site checks, minus the whole test suite


def bad_checks(root: Path, nxt: Path, now: datetime) -> list[str]:
    return ["planted failing check"]


@pytest.fixture
def proj(tmp_path: Path) -> Path:
    (tmp_path / "data" / "raw").mkdir(parents=True)
    shutil.copy(fixture_zip(D1), tmp_path / "data" / "raw")  # yesterday is already cached
    (tmp_path / "data" / "rates").mkdir()
    shutil.copy(REPO_RATES, tmp_path / "data" / "rates" / "rates.csv")
    shutil.copy(REPO / "volsurface.toml", tmp_path / "volsurface.toml")
    for f in CITED:  # the study reports the site cites
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / f, tmp_path / f)
    assert main(["--root", str(tmp_path), "ingest"]) == 0
    assert main(["--root", str(tmp_path), "build", "--date", "2026-12-08"]) == 0
    (tmp_path / "site" / "data").mkdir(parents=True)
    (tmp_path / "site" / "data" / "2026-12-08.json").write_text("{}")  # 8 Dec is already live
    (tmp_path / "site" / "OLD.txt").write_text("previous site")
    (tmp_path / "site" / "_shots").mkdir()
    (tmp_path / "site" / "_shots" / "a.png").write_bytes(b"png")
    return tmp_path


def test_no_file_exits_zero_and_leaves_site_alone(proj: Path) -> None:
    before = tree_hash(proj / "site")
    assert nightly(proj, EVENING, fetch=Feed("missing"), checks=good_checks) == 0
    assert tree_hash(proj / "site") == before and not (proj / "site_next").exists()
    assert "no file" in (proj / "logs" / "nightly" / f"{TODAY}.log").read_text()


def test_success_swaps_in_the_new_edition_and_rerun_changes_nothing(proj: Path) -> None:
    assert nightly(proj, EVENING, fetch=Feed(), checks=good_checks) == 0
    live = proj / "site"
    assert (live / "e" / str(TODAY) / "index.html").is_file() and (live / "index.html").is_file()
    assert not (live / "OLD.txt").exists() and not (proj / "site_next").exists()
    assert (live / "_shots" / "a.png").is_file()  # screenshots survive the swap
    assert "2026-12-09" in (live / "archive.html").read_text(encoding="utf-8")
    assert raw_row_leaks(live) == []
    once, built = tree_hash(live), (live / "index.html").stat().st_mtime_ns
    feed = Feed()
    assert nightly(proj, EVENING, fetch=feed, checks=bad_checks) == 0  # would fail if it rebuilt
    assert tree_hash(live) == once and (live / "index.html").stat().st_mtime_ns == built


def test_failing_check_keeps_the_previous_site(proj: Path) -> None:
    before = tree_hash(proj / "site")
    assert nightly(proj, EVENING, fetch=Feed(), checks=bad_checks) == 1
    assert tree_hash(proj / "site") == before and not (proj / "site_next").exists()
    assert "planted failing check" in (proj / "logs" / "nightly" / f"{TODAY}.log").read_text()
    # the retry trigger: once the check passes, the same day builds
    assert nightly(proj, EVENING, fetch=Feed(), checks=good_checks) == 0
    assert (proj / "site" / "e" / str(TODAY)).is_dir()


def test_a_partial_download_is_dropped_never_built(proj: Path) -> None:
    before = tree_hash(proj / "site")
    assert nightly(proj, EVENING, fetch=Feed("garbage"), checks=good_checks) == 1
    assert not (proj / "data" / "raw" / file_name(TODAY)).exists()
    assert tree_hash(proj / "site") == before
    assert nightly(proj, EVENING, fetch=Feed(), checks=good_checks) == 0  # next trigger recovers


# ---------- G4: catch-up ----------

MON = datetime(
    2026, 12, 14, 19, 0, tzinfo=IST
)  # 9, 10, 11 and 14 Dec are pending (12, 13: weekend)
DAYS = [date(2026, 12, n) for n in (9, 10, 11, 14)]


def editions(root: Path) -> list[str]:
    return sorted(p.name for p in (root / "site" / "e").iterdir())


def test_gap_of_three_trading_days_builds_all_in_order_and_publishes_once(
    proj: Path, tmp_path: Path
) -> None:
    bare, feed = _bare(tmp_path), Feed()
    assert nightly(proj, MON, fetch=feed, checks=good_checks, publish=True, remote=str(bare)) == 0
    assert feed.calls == DAYS
    assert editions(proj) == ["2026-12-08", *map(str, DAYS)]
    assert len(_pages_commits(bare)) == 1  # one push for all the new dates, not one per date
    assert "2026-12-14" in (proj / "site" / "index.html").read_text(encoding="utf-8")


def test_a_holiday_in_the_middle_is_skipped_logged_and_picked_up_if_published_late(
    proj: Path, tmp_path: Path
) -> None:
    bare, hol = _bare(tmp_path), date(2026, 12, 10)
    r = str(bare)
    assert (
        nightly(proj, MON, fetch=Feed(missing=[hol]), checks=good_checks, publish=True, remote=r)
        == 0
    )
    assert editions(proj) == ["2026-12-08", "2026-12-09", "2026-12-11", "2026-12-14"]
    assert "no file (holiday or late)" in (proj / "logs" / "nightly" / f"{hol}.log").read_text()
    assert len(_pages_commits(bare)) == 1
    late = Feed()  # NSE publishes the missing day late: a later run picks it up, nothing else
    assert nightly(proj, MON, fetch=late, checks=good_checks, publish=True, remote=r) == 0
    assert editions(proj)[2] == "2026-12-10" and len(editions(proj)) == 5
    assert len(_pages_commits(bare)) == 2


def test_today_before_18_ist_is_skipped_and_earlier_dates_are_built(proj: Path) -> None:
    feed = Feed()
    assert (
        nightly(proj, datetime(2026, 12, 14, 17, 59, tzinfo=IST), fetch=feed, checks=good_checks)
        == 0
    )
    assert feed.calls == DAYS[:3] and editions(proj) == [
        "2026-12-08",
        "2026-12-09",
        "2026-12-10",
        "2026-12-11",
    ]
    assert nightly(proj, MON, fetch=Feed(), checks=good_checks) == 0  # after 18:00 today follows
    assert editions(proj)[-1] == "2026-12-14"


def test_failure_on_the_second_of_three_pushes_nothing_and_the_rerun_resumes(
    proj: Path, tmp_path: Path
) -> None:
    bare, r = _bare(tmp_path), str(_bare(tmp_path / "x"))
    bare = Path(r)
    before = tree_hash(proj / "site")
    bad_day = date(2026, 12, 10)
    assert (
        nightly(
            proj, MON, fetch=Feed(garbage=[bad_day]), checks=good_checks, publish=True, remote=r
        )
        == 1
    )
    assert _pages_commits(bare) == [] and tree_hash(proj / "site") == before
    assert (proj / "data" / "store" / "surface" / "2026-12-09").is_dir()  # day 1 stays built
    assert not (proj / "data" / "raw" / file_name(bad_day)).exists()  # the bad file is dropped
    feed = Feed()
    assert nightly(proj, MON, fetch=feed, checks=good_checks, publish=True, remote=r) == 0
    assert editions(proj) == ["2026-12-08", *map(str, DAYS)] and len(_pages_commits(bare)) == 1
    once = tree_hash(proj / "site")  # rerun: nothing built, nothing swapped, nothing pushed
    assert nightly(proj, MON, fetch=Feed(), checks=bad_checks, publish=True, remote=r) == 0
    assert tree_hash(proj / "site") == once and len(_pages_commits(bare)) == 1


def test_a_run_is_capped_and_says_so(proj: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("volsurface.config.CATCHUP_MAX_DATES", 2)
    assert nightly(proj, MON, fetch=Feed(), checks=good_checks) == 0
    assert editions(proj) == ["2026-12-08", "2026-12-09", "2026-12-10"]
    assert "capped" in (proj / "logs" / "nightly" / "2026-12-14.log").read_text()


# ---------- publish safety ----------


def test_raw_row_leak_check_catches_a_planted_row(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    ok = {"num": {"v": 1.5, "src": [{"file": "x.zip", "sha256": "ab", "trade_date": "2026-12-09"}]}}
    (tmp_path / "data" / "ok.json").write_text(json.dumps(ok))
    assert raw_row_leaks(tmp_path) == []
    row = {"TradDt": "2026-12-09", "TckrSymb": "NIFTY", "XpryDt": "2026-12-29", "StrkPric": "1"}
    (tmp_path / "data" / "leak.json").write_text(json.dumps([{"rows": [row]}]))
    assert any("leak.json" in m for m in raw_row_leaks(tmp_path))
    (tmp_path / "data" / "leak.json").unlink()
    (tmp_path / "p.html").write_text(
        '<script type="application/json" id="r">' + json.dumps(row) + "</script>"
    )
    assert any("p.html" in m for m in raw_row_leaks(tmp_path))


def test_real_site_has_no_raw_rows() -> None:
    site = Path(__file__).parents[1] / "site"
    if not (site / "data").is_dir():
        pytest.skip("site not built")
    assert raw_row_leaks(site) == []


@pytest.mark.parametrize("base", ["/", "/vol-surface/", "/vol-surface"])
def test_base_url_makes_every_internal_link_absolute(proj: Path, tmp_path: Path, base: str) -> None:
    assert nightly(proj, EVENING, fetch=Feed(), checks=good_checks) == 0
    out = tmp_path / "out"
    build_site(proj, out, EVENING, base)
    prefix = base if base.endswith("/") else base + "/"
    seen = 0
    for p in out.rglob("*.html"):
        for e in walk(parse(p.read_text(encoding="utf-8"))):
            ref = e.attrs.get("href") or e.attrs.get("src") or ""
            if ref and not ref.startswith(("#", "http", "mailto:", "data:")):
                assert ref.startswith(prefix), (p.name, ref)
                seen += 1
        assert f'data-root="{prefix}"' in p.read_text(encoding="utf-8")
    assert seen > 40
    rel = tmp_path / "rel"  # default stays relative: opens from a folder or any sub-path
    build_site(proj, rel, EVENING)
    assert 'data-root=""' in (rel / "index.html").read_text(encoding="utf-8")
    assert 'data-root="../../"' in (rel / "e" / str(TODAY) / "index.html").read_text("utf-8")


def test_git_tracks_no_raw_nse_file_or_secret_outside_the_fixtures() -> None:
    import subprocess

    repo = Path(__file__).parents[1]
    r = subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True)
    if r.returncode:
        pytest.skip("not a git checkout")
    bad = [
        f
        for f in r.stdout.splitlines()
        if re.search(r"^(data/(raw|store)/|logs/|site/)|\.env|\.parquet$|BhavCopy|\.zip$", f)
        and not f.startswith("tests/fixtures/bhavcopy/")  # synthetic fixtures (G1)
    ]
    assert bad == []


# ---------- G3: --publish to a temp bare remote ----------


def _bare(tmp_path: Path) -> Path:
    import subprocess

    bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    return bare


def _pages_commits(bare: Path) -> list[str]:
    import subprocess

    r = subprocess.run(
        ["git", "-C", str(bare), "log", "--format=%H", "gh-pages"], capture_output=True, text=True
    )
    return r.stdout.split() if r.returncode == 0 else []


def test_publish_pushes_once_failure_pushes_nothing_rerun_pushes_nothing(
    proj: Path, tmp_path: Path
) -> None:
    import subprocess

    bare = _bare(tmp_path)
    r = str(bare)
    assert nightly(proj, EVENING, fetch=Feed(), checks=bad_checks, publish=True, remote=r) == 1
    assert _pages_commits(bare) == []  # failing check: nothing pushed
    assert nightly(proj, EVENING, fetch=Feed(), checks=good_checks, publish=True, remote=r) == 0
    first = _pages_commits(bare)
    assert len(first) == 1
    files = subprocess.run(
        ["git", "-C", r, "ls-tree", "-r", "--name-only", "gh-pages"], capture_output=True, text=True
    ).stdout.split()
    assert "index.html" in files and ".nojekyll" in files
    assert not any(f.startswith(("data/raw", "data/store")) or f.endswith(".zip") for f in files)
    idx = subprocess.run(
        ["git", "-C", r, "show", "gh-pages:index.html"], capture_output=True, text=True
    ).stdout
    assert 'data-root="/nifty-vol-surface/"' in idx
    assert nightly(proj, EVENING, fetch=Feed(), checks=bad_checks, publish=True, remote=r) == 0
    assert _pages_commits(bare) == first  # rerun: nothing new
    assert not (proj / "site_pages").exists() and not (proj / "site_pub_repo").exists()


def test_publish_fast_forwards_onto_an_existing_gh_pages(proj: Path, tmp_path: Path) -> None:
    import subprocess

    bare = _bare(tmp_path)
    other = tmp_path / "other"
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    (other / "x").write_text("x")
    for c in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(other), *c], check=True)
    subprocess.run(
        ["git", "-C", str(other), "push", "-q", str(bare), "HEAD:refs/heads/gh-pages"], check=True
    )
    # a remote whose gh-pages is fetched first is fast-forwardable; simulate a race instead
    before = _pages_commits(bare)
    assert (
        nightly(proj, EVENING, fetch=Feed(), checks=good_checks, publish=True, remote=str(bare))
        == 0
    )
    assert len(_pages_commits(bare)) == len(before) + 1  # fast-forward on top, history kept


# ---------- E5: `site --publish` (republish) ----------


def test_site_publish_goes_through_the_safe_path(proj: Path, tmp_path: Path) -> None:
    from volsurface.nightly import republish

    assert nightly(proj, EVENING, fetch=Feed(), checks=good_checks) == 0  # builds 9 Dec, no push
    bare, r = _bare(tmp_path), str(_bare(tmp_path / "b"))
    before = tree_hash(proj / "site")
    assert republish(proj, EVENING, checks=bad_checks, remote=r) == 1  # failing check
    assert tree_hash(proj / "site") == before and _pages_commits(Path(r)) == []
    assert not (proj / "site_next").exists()
    assert republish(proj, EVENING, checks=good_checks, remote=r) == 0
    first = _pages_commits(Path(r))
    assert len(first) == 1 and bare.exists()
    assert republish(proj, EVENING, checks=good_checks, remote=r) == 0  # same site: no new commit
    assert _pages_commits(Path(r)) == first
    assert (proj / "site" / "e" / str(TODAY) / "index.html").is_file()
