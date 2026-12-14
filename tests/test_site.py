"""E2-2: every number on the site has a receipt, no future date leaks in, and no repaired value
renders without the REPAIRED label. Built from the fixture bhavcopies in a throwaway project."""

from __future__ import annotations

import itertools
import json
import re
import shutil
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.conftest import D1, D2, fixture_zip
from tests.test_cli import REPO_RATES
from volsurface.cli import build_cutoff, main
from volsurface.repair import LABEL, SSVI
from volsurface.svi import SVIParams
from volsurface.web.headline import RULES, headlines
from volsurface.web.site import _fitted, build_site, load_days, meaning, surface_fig

REPO = Path(__file__).parents[1]
CITED = [
    "reports/residual_noise_C2.md",
    "reports/backtest_C.md",
    "reports/repair_E1_cost.csv",
    "DECISIONS.md",
    "src/volsurface/config.py",
]
DAY1, DAY2 = date(2026, 12, 8), date(2026, 12, 9)
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
}


# ---------- a small DOM, enough for these checks ----------


@dataclass(eq=False)
class El:
    tag: str
    attrs: dict[str, str]
    parent: El | None
    children: list[El | str] = field(default_factory=list)

    @property
    def cls(self) -> list[str]:
        return self.attrs.get("class", "").split()

    def text(self) -> str:
        if self.tag in ("script", "style"):
            return ""
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)


class _P(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = self.cur = El("#root", {}, None)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        el = El(tag, {k: v or "" for k, v in attrs}, self.cur)
        self.cur.children.append(el)
        if tag not in VOID:
            self.cur = el

    def handle_endtag(self, tag: str) -> None:
        n: El | None = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data: str) -> None:
        self.cur.children.append(data)


def parse(html: str) -> El:
    p = _P()
    p.feed(html)
    return p.root


def walk(el: El) -> Iterator[El]:
    yield el
    for c in el.children:
        if isinstance(c, El):
            yield from walk(c)


def receipts(doc: El) -> dict[str, dict[str, object]]:
    s = next(e for e in walk(doc) if e.attrs.get("id") == "receipts")
    return json.loads("".join(c for c in s.children if isinstance(c, str)))  # type: ignore[no-any-return]


# ---------- the checks (also unit-tested on planted bad pages below) ----------


def untraced(html: str) -> list[str]:
    """Digits in <main> outside a resolvable .num, plus malformed or dangling receipts."""
    doc, bad = parse(html), []
    rc = receipts(doc)
    main_ = next(e for e in walk(doc) if e.tag == "main")

    def visit(el: El, ok: bool) -> None:
        if el.tag in ("script", "style"):
            return
        ok = ok or ("num" in el.cls and el.attrs.get("data-src") in rc) or "furniture" in el.cls
        for c in el.children:
            if isinstance(c, str):
                if re.search(r"\d", c) and not ok:
                    bad.append(f"untraced: {c.strip()[:60]!r}")
            else:
                visit(c, ok)

    visit(main_, False)
    for e in walk(doc):
        if "data-src" in e.attrs and e.attrs["data-src"] not in rc:
            bad.append(f"dangling receipt id {e.attrs['data-src']}")
    for rid, r in rc.items():
        for s in r["src"]:  # type: ignore[attr-defined]
            if not (s["file"] and re.fullmatch(r"[0-9a-f]{64}", s["sha256"]) and s["trade_date"]):
                bad.append(f"malformed receipt {rid}: {s}")
    return bad


def unlabeled_repaired(html: str) -> list[str]:
    """Repaired numbers, receipts and chart traces whose nearest container lacks the label."""
    doc, bad = parse(html), []
    rc = receipts(doc)
    box = ("p", "figure", "section", "aside", "li", "tr")

    def container(el: El) -> El:
        n = el.parent
        while n is not None and n.tag not in box:
            n = n.parent
        assert n is not None
        return n

    for e in walk(doc):
        rid = e.attrs.get("data-src")
        flagged = bool(rc.get(rid or "", {}).get("repaired"))
        if rid is not None and flagged != ("data-repaired" in e.attrs):
            bad.append(f"receipt {rid}: repaired flag and data-repaired disagree")
        rep = "data-repaired" in e.attrs
        is_fig = e.tag == "script" and e.attrs.get("type") == "application/json"
        if is_fig and e.attrs.get("id") != "receipts":
            fig = json.loads("".join(c for c in e.children if isinstance(c, str)))
            for t in fig.get("data", []):
                if t.get("meta") == "repaired":
                    rep = True
                    if t.get("name") != LABEL:
                        bad.append(f"repaired trace named {t.get('name')!r}")
        if rep and LABEL not in container(e).text():
            bad.append(f"repaired <{e.tag}> without the label: {container(e).text()[:60]!r}")
    return bad


# ---------- the build ----------


def _project(tmp: Path) -> Path:
    r = tmp / "proj"
    (r / "data" / "raw").mkdir(parents=True)
    for ymd in (D1, D2):
        shutil.copy(fixture_zip(ymd), r / "data" / "raw")
    (r / "data" / "rates").mkdir()
    shutil.copy(REPO_RATES, r / "data" / "rates" / "rates.csv")
    shutil.copy(REPO / "volsurface.toml", r / "volsurface.toml")
    for f in CITED:
        (r / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / f, r / f)
    assert main(["--root", str(r), "ingest"]) == 0
    assert main(["--root", str(r), "run-all", "--workers", "1"]) == 0
    return r


@pytest.fixture(scope="module")
def proj(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _project(tmp_path_factory.mktemp("site"))


@pytest.fixture(scope="module")
def site(proj: Path) -> Path:
    out = proj / "site"
    build_site(proj, out, build_cutoff(DAY2))
    return out


def pages(site: Path) -> list[Path]:
    return sorted(site.rglob("*.html"))


def test_site_has_every_page(site: Path) -> None:
    names = {p.relative_to(site).as_posix() for p in pages(site)}
    assert {
        "index.html",
        "blotter.html",
        "archive.html",
        "corrections.html",
        f"e/{DAY1}/index.html",
        f"e/{DAY1}/smile.html",
        f"e/{DAY2}/index.html",
        f"e/{DAY2}/smile.html",
    } == names
    for d in (DAY1, DAY2):
        data = json.loads((site / "data" / f"{d}.json").read_text(encoding="utf-8"))
        assert data and all({"value", "unit", "src", "how"} <= set(v) for v in data.values())


def test_every_number_has_a_receipt(site: Path) -> None:
    for p in pages(site):
        assert untraced(p.read_text(encoding="utf-8")) == [], p.name


def test_no_repaired_value_without_label(site: Path) -> None:
    n_rep = 0
    for p in pages(site):
        html = p.read_text(encoding="utf-8")
        n_rep += html.count("data-repaired")
        assert unlabeled_repaired(html) == [], p.name
    assert n_rep > 0  # the check ran on real repaired values


def test_back_issues_cite_nothing_later(site: Path) -> None:
    """A dated edition's numbers come from its own or earlier bhavcopies, never the studies."""
    for d in (DAY1, DAY2):
        for p in (site / "e" / str(d)).glob("*.html"):
            rc = receipts(parse(p.read_text(encoding="utf-8")))
            for r in rc.values():
                for s in r["src"]:  # type: ignore[attr-defined]
                    if s["trade_date"] == "constant":
                        continue
                    if d != DAY2:  # only the latest edition carries study results
                        assert not s["file"].startswith("reports/"), (p, s)
                    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s["trade_date"]):
                        assert date.fromisoformat(s["trade_date"]) <= d, (p, s)


def test_future_dated_surface_never_appears(proj: Path, tmp_path: Path) -> None:
    store = proj / "data" / "store" / "surface"
    fut = date(2026, 12, 10)
    plant = store / str(fut)
    shutil.copytree(store / str(DAY2), plant)
    try:
        sj = plant / "surface.json"
        s = json.loads(sj.read_text(encoding="utf-8"))
        s["trade_date"], s["available_at"] = str(fut), build_cutoff(fut).isoformat()
        sj.write_text(json.dumps(s), encoding="utf-8")
        out = tmp_path / "site"
        build_site(proj, out, build_cutoff(DAY2))  # the evening of 9 Dec
        assert not (out / "e" / str(fut)).exists() and not (out / "data" / f"{fut}.json").exists()
        for p in out.rglob("*"):
            if p.is_file() and p.suffix in (".html", ".json"):
                t = p.read_text(encoding="utf-8")
                assert str(fut) not in t and "Thu 10 Dec 2026" not in t, p
        out2 = tmp_path / "site2"  # one minute before 9 Dec is public: 9 Dec is left out too
        build_site(proj, out2, build_cutoff(DAY2) - timedelta(minutes=1))
        assert not (out2 / "e" / str(DAY2)).exists() and (out2 / "e" / str(DAY1)).exists()
    finally:
        shutil.rmtree(plant)


# ---------- the checkers catch what they must ----------

GOOD = (
    '<main><p>Vol <span class="num" data-src="a0">13.52</span></p></main>'
    '<script type="application/json" id="receipts">{"a0": {"src": [{"file": "f.zip", '
    f'"sha256": "{"a" * 64}", "trade_date": "2026-12-09"}}], "repaired": false}}}}</script>'
)


def test_checkers_pass_good_and_catch_bad() -> None:
    assert untraced(GOOD) == []
    assert untraced(GOOD.replace("</p></main>", " up 42</p></main>"))  # bare number
    assert untraced(GOOD.replace('data-src="a0"', 'data-src="zz"'))  # dangling receipt
    assert untraced(GOOD.replace("a" * 64, "abc"))  # malformed sha256
    rep = GOOD.replace('class="num" data-src="a0"', 'class="num" data-src="a0" data-repaired="1"')
    rep = rep.replace('"repaired": false', '"repaired": true')
    assert unlabeled_repaired(rep)  # repaired number, no label
    assert unlabeled_repaired(rep.replace("<p>Vol", f"<p>{LABEL}: Vol")) == []
    fig = (
        '<figure><script type="application/json" id="x">{"data": [{"meta": "repaired", '
        f'"name": "{LABEL}"}}]}}</script></figure>'
    )
    assert unlabeled_repaired(GOOD + fig)  # repaired chart in a figure without the label
    assert unlabeled_repaired(GOOD + fig.replace("<figure>", f"<figure><p>{LABEL}</p>")) == []


def test_build_cutoff_is_the_18_ist_rule() -> None:
    t = build_cutoff(DAY2)
    assert (t.hour, t.minute) == (18, 0) and t.utcoffset() == timedelta(hours=5, minutes=30)
    assert isinstance(t, datetime)


# ---------- E3: the 3D surface never joins what was not quoted ----------

STORE = REPO / "data" / "store"


def surface_violations(fig: dict[str, object], slices: list[dict[str, object]]) -> list[str]:
    """Every vertex inside the quoted range of the expiry at its y; every mesh strip between
    exactly two adjacent expiries and inside BOTH ranges; no NaN."""
    rng = {
        round(s["T"] * 365, 1): (  # standardized: ln(K/F)/sqrt(T), the 3D plot's x
            s["k_range"][0] / s["T"] ** 0.5,  # type: ignore[operator, index]
            s["k_range"][1] / s["T"] ** 0.5,  # type: ignore[operator, index]
        )
        for s in slices
        if s.get("status", "fitted") == "fitted"
    }
    days = sorted(rng)
    bad = []
    for t in fig["data"]:  # type: ignore[attr-defined]
        xs, ys = t["x"], t["y"]
        if t["type"] == "scatter3d":
            if len(set(ys)) != 1:
                bad.append("ribbon spans several expiries")
            lo, hi = rng[ys[0]]
            zs = t["z"]
            if any(z is None for z in zs) or not all(lo - 1e-9 <= x <= hi + 1e-9 for x in xs):
                bad.append(f"ribbon vertex outside the quoted range of {ys[0]}")
        else:
            i, j = days.index(ys[0]), days.index(ys[1])
            if j != i + 1 or len(ys) != 2:
                bad.append("mesh joins non-neighbours")
            for d in ys:
                lo, hi = rng[d]
                if not all(lo - 1e-9 <= x <= hi + 1e-9 for x in xs):
                    bad.append(f"mesh vertex outside the common interval at {d}")
            if any(z is None for row in t["z"] for z in row):
                bad.append("mesh has a hole it would fill")
    return bad


@pytest.mark.skipif(not (STORE / "surface").is_dir(), reason="needs the cached surface store")
def test_3d_surface_has_no_vertex_outside_quoted_ranges() -> None:
    days = load_days(STORE, build_cutoff(date(2026, 12, 9)))
    assert len(days) >= 88
    for d in days:
        fitted = _fitted(d)
        assert surface_violations(surface_fig(fitted, False), d.surf["slices"]) == [], d.d
        rp = d.path / "repaired" / "ssvi.json"
        if rp.is_file():
            m = json.loads(rp.read_text(encoding="utf-8"))["ssvi"]
            sv = SSVI(m["rho"], m["eta"], m["gamma"], tuple(m["thetas"]), tuple(m["Ts"]))
            rep = [
                (s, sv.slice(min(range(len(sv.Ts)), key=lambda i: abs(sv.Ts[i] - s["T"]))))
                for s, _ in fitted
            ]
            assert surface_violations(surface_fig(rep, True), d.surf["slices"]) == [], d.d


def test_surface_checker_catches_a_vertex_outside_range() -> None:
    s = {
        "T": 0.1,
        "k_range": (-0.1, 0.1),
        "svi": {"a": 0.01, "b": 0.1, "rho": 0.0, "m": 0.0, "sigma": 0.1},
    }
    s2 = {**s, "T": 0.2, "k_range": (-0.05, 0.3)}
    fit = [(x, SVIParams(**x["svi"])) for x in (s, s2)]
    fig = surface_fig(fit, False)
    assert surface_violations(fig, [s, s2]) == []
    mesh = next(t for t in fig["data"] if t["type"] == "surface")
    assert mesh["x"][0] == -0.1118 and mesh["x"][-1] == 0.3162  # the common interval, in z
    mesh["x"][-1] = 0.5  # stretch past the short expiry's quote
    assert surface_violations(fig, [s, s2])


# ---------- E3: stat-box meanings follow the LEVEL's sign ----------


def test_meaning_depends_on_the_level_not_the_change() -> None:
    assert meaning("rr", -1.51) == "puts richer than calls"
    assert meaning("rr", 0.80) == "calls richer than puts"
    assert meaning("rr", 0.001) == "puts and calls priced level"
    assert meaning("slope", 0.07) == "upward-sloping (not inverted)"
    assert meaning("slope", -0.07).startswith("inverted")
    assert meaning("slope", None).startswith("not bracketed")
    assert meaning("atm", 13.5) == meaning("atm", 31.0)  # no sign to follow
    assert all(
        not any(ch.isdigit() for ch in meaning(k, v)) for k in ("rr", "slope") for v in (-1, 1)
    )


def test_front_page_reads_level_then_change(site: Path) -> None:
    first = (site / "e" / str(DAY1) / "index.html").read_text(encoding="utf-8")
    latest = (site / "index.html").read_text(encoding="utf-8")
    assert first.count("first edition, no prior close") == 3  # not a bare dash
    assert "first edition, no prior close" not in latest and "on the session" in latest
    for txt in (first, latest):
        assert any(m in txt for m in ("puts richer than calls", "calls richer than puts"))


# ---------- E3: headline variety, deterministic ----------


def test_every_rule_has_three_to_five_unique_variants() -> None:
    allv = [v for _, _, vs in RULES for v in vs]
    assert all(3 <= len(vs) <= 5 for _, _, vs in RULES)
    assert len(set(allv)) == len(allv)


@pytest.mark.skipif(not (STORE / "surface").is_dir(), reason="needs the cached surface store")
def test_no_headline_repeats_on_consecutive_editions() -> None:
    from volsurface.config import load_settings

    days = load_days(STORE, build_cutoff(date(2026, 12, 9)))
    st = load_settings(REPO / "volsurface.toml")
    series = [(d.d, d.m) for d in days]
    h = headlines(series, st)
    assert len(h) == len(days) >= 88
    assert all(a[1] != b[1] for a, b in itertools.pairwise(h))
    assert headlines(series, st) == h  # reruns are identical
    assert len({t for _, t in h}) >= 25  # real variety across the run


# ---------- E3: layout at 390 and 1440 (Playwright, installed Chrome) ----------

OVERFLOW_JS = """() => {
  const W = window.innerWidth, bad = [];
  const scroller = (e) => { for (let n = e.parentElement; n; n = n.parentElement) {
    const o = getComputedStyle(n).overflowX;
    if ((o === 'auto' || o === 'scroll') && (n.getAttribute('role') || n.getAttribute('aria-label'))) return true;
  } return false; };
  for (const e of document.querySelectorAll('body *')) {
    const r = e.getBoundingClientRect();
    if (r.width === 0 || r.height === 0 || e.closest('[hidden], .skip, svg, .js-plotly-plot')) continue;
    if (r.right > W + 0.5 && !scroller(e)) bad.push(e.tagName + '.' + e.className + ' ' + Math.round(r.right));
  }
  if (document.documentElement.scrollWidth > W) bad.push('page scrolls sideways');
  if (W <= 640) for (const t of document.querySelectorAll('.table-wrap'))
    if (t.scrollWidth > t.clientWidth + 1) bad.push('table scrolls instead of stacking');
  const nav = [...document.querySelectorAll('nav a')].map(a => {
    const r = a.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const top = document.elementFromPoint(x, y);
    return { t: a.textContent, ok: r.width > 0 && r.height >= 30 && r.left >= 0 && r.right <= W && (top === a || a.contains(top)) };
  });
  return { bad, nav };
}"""  # noqa: E501


@pytest.mark.parametrize("width", [390, 1440])
def test_no_clipped_element_and_nav_reachable(site: Path, width: int) -> None:
    import functools
    import http.server
    import threading

    from playwright.sync_api import Error, sync_playwright

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(site))
    )
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            try:
                br = p.chromium.launch(channel="chrome")
            except Error:
                pytest.skip("Chrome is not installed")
            pg = br.new_page(viewport={"width": width, "height": 900})
            for path in (
                "index.html",
                f"e/{DAY2}/smile.html",
                f"e/{DAY1}/index.html",
                "blotter.html",
                "archive.html",
                "corrections.html",
            ):
                pg.goto(f"http://127.0.0.1:{httpd.server_address[1]}/{path}", wait_until="load")
                r = pg.evaluate(OVERFLOW_JS)
                assert r["bad"] == [], (path, width, r["bad"][:5])
                assert len(r["nav"]) == 5 and all(n["ok"] for n in r["nav"]), (path, r["nav"])
            br.close()
    finally:
        httpd.shutdown()
