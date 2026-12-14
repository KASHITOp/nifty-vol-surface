"""Checks run on a built site: receipts, repaired labels, raw-row leaks (E2-2, F0).
Used by tests/test_site.py and by the nightly runner before it swaps a new site in."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from volsurface.ingest import SCHEMA
from volsurface.repair import LABEL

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


# Raw bhavcopy column names (the CSV header): a site file carrying several of them is a raw row.
RAW_COLUMNS = {
    "TradDt",
    "TckrSymb",
    "XpryDt",
    "StrkPric",
    "OptnTp",
    "OpnPric",
    "HghPric",
    "LwPric",
    "ClsPric",
    "SttlmPric",
    "UndrlygPric",
    "OpnIntrst",
    "TtlTradgVol",
}


def raw_row_leaks(site: Path) -> list[str]:
    """Files under site/data (and every embedded JSON block) whose keys include raw-row columns
    of the bhavcopy or of our parsed schema; plus any CSV-looking line."""
    bad: list[str] = []
    ours = set(SCHEMA)

    def keys(o: object) -> Iterator[set[str]]:
        if isinstance(o, dict):
            yield set(o)
            for v in o.values():
                yield from keys(v)
        elif isinstance(o, list):
            for v in o:
                yield from keys(v)

    def scan(name: str, text: str) -> None:
        try:
            obj = json.loads(text)
        except ValueError:
            return
        for ks in keys(obj):
            if len(ks & RAW_COLUMNS) >= 3 or len(ks & ours) >= 5:
                bad.append(f"{name}: raw-row keys {sorted(ks)[:6]}")
                return
        if re.search(r"(?:[^,\n]*,){10,}", text) and "\n" in text.strip():
            bad.append(f"{name}: looks like CSV rows")

    for p in sorted((site / "data").glob("*.json")):
        scan(p.name, p.read_text(encoding="utf-8"))
    for p in sorted(site.rglob("*.html")):
        for e in walk(parse(p.read_text(encoding="utf-8"))):
            if e.tag == "script" and e.attrs.get("type") == "application/json":
                scan(
                    f"{p.relative_to(site)}#{e.attrs.get('id')}",
                    "".join(c for c in e.children if isinstance(c, str)),
                )
    return bad


def check_site(site: Path, latest: date) -> list[str]:
    """Everything the nightly runner insists on before it swaps a site in."""
    bad: list[str] = []
    pages = sorted(site.rglob("*.html"))
    if not pages:
        return ["no pages built"]
    for p in pages:
        html = p.read_text(encoding="utf-8")
        bad += [f"{p.relative_to(site)}: {m}" for m in untraced(html) + unlabeled_repaired(html)]
    eds = sorted(d.name for d in (site / "e").iterdir()) if (site / "e").is_dir() else []
    if not eds or eds[-1] != latest.isoformat():
        bad.append(f"latest edition is {eds[-1:] or '-'}, expected {latest}")
    if date.fromisoformat(eds[-1]) > latest if eds else False:
        bad.append("an edition from the future")
    return bad + raw_row_leaks(site)
