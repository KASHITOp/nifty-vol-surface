"""F0: the nightly runner (fetch stubbed), the raw-row leak check and --base-url."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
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


class Feed:
    """Stands in for NSE: publishes the 9 Dec fixture file, or nothing, or garbage."""

    def __init__(self, mode: str = "file") -> None:
        self.mode, self.calls = mode, 0

    def __call__(self, d: date, raw: Path) -> str:
        self.calls += 1
        dst = raw / file_name(d)
        if dst.exists():
            return "cached"
        if self.mode == "missing":
            return "missing"
        if self.mode == "garbage":
            dst.write_bytes(b"not a zip")
        else:
            shutil.copy(fixture_zip(D2), dst)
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
    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "OLD.txt").write_text("previous site")
    (tmp_path / "site" / "_shots").mkdir()
    (tmp_path / "site" / "_shots" / "a.png").write_bytes(b"png")
    return tmp_path


def test_before_18_ist_is_not_public_yet(proj: Path) -> None:
    feed = Feed()
    before = tree_hash(proj / "site")
    assert nightly(proj, datetime(2026, 12, 9, 17, 59, tzinfo=IST), fetch=feed) == 0
    assert feed.calls == 0 and tree_hash(proj / "site") == before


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
