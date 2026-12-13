"""E2-2: every number on the site has a receipt, no future date leaks in, and no repaired value
renders without the REPAIRED label. Built from the fixture bhavcopies in a throwaway project."""

from __future__ import annotations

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
from volsurface.repair import LABEL
from volsurface.web.site import build_site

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
