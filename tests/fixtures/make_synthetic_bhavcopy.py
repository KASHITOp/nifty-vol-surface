"""Generate the two SYNTHETIC test fixtures in tests/fixtures/bhavcopy/ (G1, closes B-04).

Same file names and the exact UDiFF F&O bhavcopy column layout as the official NSE files, but every
value is made up here from a known Black-76 / SVI surface: no row comes from an NSE file. Run
`uv run python tests/fixtures/make_synthetic_bhavcopy.py`; the output is deterministic (fixed seed,
fixed zip timestamps), so rerunning leaves the committed files byte-identical.

The surface: per expiry an SVI total-variance smile
w(k) = a + b(rho (k - m) + sqrt((k - m)^2 + s^2))
with k = ln(K / F); F = spot * exp((r - q) T); r = 6.53% (the RBI rate in data/rates/rates.csv on
2026-12-09, so the parity forward the engine reads back equals F); q = 1.2%. Closing prices are the
Black-76 price at an IV perturbed by a small noise that shrinks with volume, rounded to the
0.05 tick.
Thin strikes get close = 0 when untraded, and a settle that differs from the close (NSE publishes a
theoretical settle for them), so the settle-versus-close rule is exercised.
"""

from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, time
from pathlib import Path

import numpy as np

from volsurface.black76 import price

OUT = Path(__file__).parent / "bhavcopy"
NAME = "BhavCopy_NSE_FO_0_0_0_{ymd}_F_0000.csv"
HEADER = (
    "TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,FininstrmActlXpryDt,"
    "StrkPric,OptnTp,FinInstrmNm,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,UndrlygPric,"
    "SttlmPric,OpnIntrst,ChngInOpnIntrst,TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd,SsnId,NewBrdLotQty,"
    "Rmks,Rsvd1,Rsvd2,Rsvd3,Rsvd4"
)
R, Q, LOT, TICK = 0.0653, 0.012, 65, 0.05
# trade date -> (spot, ATM-vol level shift, skew rho)
DAYS = {
    date(2026, 12, 8): (25900.0, 0.000, -0.55),
    date(2026, 12, 9): (25950.0, 0.004, -0.57),
}
MONTHLIES = {date(2026, 12, 29): "DEC", date(2027, 1, 25): "JAN", date(2027, 2, 23): "FEB"}


def strikes(expiry: date, d: date) -> list[float]:
    rng = np.arange
    if expiry == d:
        return [float(x) for x in rng(22050, 28701, 50)]
    if expiry in (date(2026, 12, 15), date(2026, 12, 22)):
        return [float(x) for x in rng(22850, 28701, 50)]
    if expiry == date(2026, 12, 29):
        return [
            float(x)
            for x in (*rng(12000, 23000, 500), *rng(23000, 29001, 50), *rng(29250, 34501, 250))
        ]
    if expiry in (date(2027, 1, 5), date(2027, 1, 12)):
        return [float(x) for x in rng(23900, 27701, 50)]
    if expiry == date(2027, 1, 25):
        return [float(x) for x in rng(20950, 28701, 50)]
    if expiry == date(2027, 2, 23):
        return [float(x) for x in rng(23600, 28701, 50)]
    return [float(x) for x in rng(15000, 33001, 1000)]


def expiries(d: date) -> list[date]:
    base = [
        date(2026, 12, 15),
        date(2026, 12, 22),
        date(2026, 12, 29),
        date(2027, 1, 5),
        date(2027, 1, 12),
        date(2027, 1, 25),
        date(2027, 2, 23),
        date(2027, 3, 30),
        date(2027, 6, 29),
        date(2027, 9, 28),
        date(2027, 12, 28),
        date(2028, 6, 27),
        date(2028, 12, 26),
    ]
    return ([d] if d == date(2026, 12, 8) else []) + base


def years(d: date, e: date) -> float:
    """ACT/365 from 15:30 on the trade date to 15:30 on the expiry (D-08)."""
    return (datetime.combine(e, time(15, 30)) - datetime.combine(d, time(15, 30))).days / 365.0


def smile_iv(k: np.ndarray, T: float, shift: float, rho: float) -> np.ndarray:
    v0 = 0.112 + shift + 0.05 * np.exp(-T / 0.12)
    w0 = v0 * v0 * max(T, 1 / 365)
    a, s, m = 0.35 * w0, 0.05 + 0.10 * np.sqrt(max(T, 1 / 365)), 0.004
    b = (w0 - a) / s
    x = k - m
    w = a + b * (rho * x + np.sqrt(x * x + s * s))
    return np.sqrt(np.maximum(w, 1e-8) / max(T, 1 / 365))


def tick(x: np.ndarray) -> np.ndarray:
    return np.round(np.round(x / TICK) * TICK, 2)


def name(sym: str, e: date, strike: float | None, ot: str, weekly: bool) -> str:
    code = "ABCDEFGHIJKL"[e.month - 1] if weekly else e.strftime("%b").upper()
    stem = f"{sym}{e:%y}{code}{e.day:02d}" if weekly else f"{sym}{e:%y}{code}"
    return stem if strike is None else f"{stem}{int(strike)}{ot}"


def make(d: date) -> str:
    spot, shift, rho = DAYS[d]
    rng = np.random.default_rng(20261209 + d.toordinal())
    day = f"{d:%Y-%m-%d}"
    lines = [HEADER]
    fid = 40000

    def row(
        tp: str,
        sym: str,
        e: date,
        k: float | None,
        ot: str,
        nm: str,
        px: tuple[float, ...],
        oi: int,
        doi: int,
        vol: int,
        trades: int,
        series: str = "",
    ) -> None:
        nonlocal fid
        fid += 1
        o, h, lo, c, last, prev, und, st = px
        ks, os_ = ("" if k is None else f"{k:.2f}"), ot
        turn = vol * LOT * und
        lines.append(
            f"{day},{day},FO,NSE,{tp},{fid},,{sym},{series},{e},{e},{ks},{os_},{nm},"
            f"{o:.2f},{h:.2f},{lo:.2f},{c:.2f},{last:.2f},{prev:.2f},{und:.2f},{st:.2f},"
            f"{oi},{doi},{vol},{turn:.2f},{trades},F1,{LOT},,,,,"
        )

    for i in range(20):  # 19 stock options + 1 stock future on made-up symbols (symbol filter)
        sym = f"SYNTH{chr(65 + i)}"
        e = date(2026, 12, 29)
        if i < 19:
            row(
                "STO",
                sym,
                e,
                100.0 + 10 * i,
                "PE",
                f"{sym}26DEC{100 + 10 * i}PE",
                (1.0, 1.2, 0.9, 1.1, 1.1, 1.0, 120.0, 1.1),
                1000 * (i + 1),
                0,
                50 + i,
                5,
            )
        else:
            row("STF", sym, e, None, "", f"{sym}26DECFUT", (120.0,) * 8, 5000, 0, 10, 2)

    fut_rows = []
    for e in expiries(d):
        T = years(d, e)
        Fw = spot * np.exp((R - Q) * T)
        weekly = e in (
            d,
            date(2026, 12, 15),
            date(2026, 12, 22),
            date(2027, 1, 5),
            date(2027, 1, 12),
        )
        ks_all = np.array(strikes(e, d))
        kk = np.log(ks_all / Fw)
        sig = smile_iv(kk, T, shift, rho)
        s_vol = 0.015 + 0.06 * np.sqrt(max(T, 1 / 365))
        base_v = 90000 * np.exp(-3.0 * T) * (1.0 if e not in MONTHLIES else 0.6)
        for K, k, sg in zip(ks_all, kk, sig, strict=True):
            for ot in ("CE", "PE"):
                otm = (ot == "PE") == (k < 0)
                lam = np.exp(-0.5 * (k / s_vol) ** 2) * (1.0 if otm else 0.55)
                vol = int(rng.poisson(base_v * lam / 400.0)) if base_v * lam > 40 else 0
                oi = LOT * int(rng.poisson(base_v * lam * 0.9 / LOT * 40 + 0.2))
                if e == d:
                    th_px = max((Fw - K) if ot == "CE" else (K - Fw), 0.0)  # expiry day: intrinsic
                else:
                    th_px = float(price(Fw, K, T, R, sg, ot == "CE"))
                noise = rng.normal(0.0, 0.004 / np.sqrt(1.0 + vol / 40.0))
                px_c = (
                    th_px
                    if e == d
                    else float(price(Fw, K, T, R, max(sg + noise, 0.02), ot == "CE"))
                )
                settle = max(float(tick(np.array(th_px))), TICK)
                if vol > 0:
                    close = max(float(tick(np.array(px_c))), TICK)
                    if vol < 40:  # thin trade: NSE settles on its own model price
                        settle = max(float(tick(np.array(th_px * (1 + rng.normal(0, 0.02))))), TICK)
                    else:
                        settle = close
                    hi = close + TICK * int(rng.integers(0, 4))
                    lo = max(close - TICK * int(rng.integers(0, 4)), TICK)
                    ohlcl = (close, hi, lo, close, close)
                else:
                    close = 0.0
                    ohlcl = (0.0, 0.0, 0.0, 0.0, 0.0)
                prev = max(float(tick(np.array(th_px * (1 + rng.normal(0, 0.03))))), TICK)
                row(
                    "IDO",
                    "NIFTY",
                    e,
                    float(K),
                    ot,
                    name("NIFTY", e, K, ot, weekly),
                    (ohlcl[0], ohlcl[1], ohlcl[2], close, ohlcl[4], prev, spot, settle),
                    oi,
                    LOT * int(rng.integers(-3, 4)) * (oi > 0),
                    vol,
                    max(vol // 20, 0),
                )
        if e in MONTHLIES:
            f_px = float(tick(np.array(Fw)))
            fut_rows.append((e, f_px, name("NIFTY", e, None, "", False) + "FUT"))
    for e, f_px, nm in fut_rows:
        row(
            "IDF",
            "NIFTY",
            e,
            None,
            "",
            nm,
            (f_px - 40, f_px + 60, f_px - 90, f_px, f_px - 10, f_px - 25, spot, f_px),
            LOT * 150000,
            LOT * 300,
            25000,
            9000,
        )
    return "\n".join(lines) + "\n"


def build_zip(d: date) -> tuple[str, bytes]:
    """(zip file name, deterministic zip bytes) for one synthetic trade date."""
    inner = NAME.format(ymd=f"{d:%Y%m%d}")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        zi = zipfile.ZipInfo(inner, date_time=(2026, 12, d.day, 17, 54, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi, make(d))
    return f"{inner}.zip", buf.getvalue()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for d in DAYS:
        fname, blob = build_zip(d)
        (OUT / fname).write_bytes(blob)
        print("wrote", OUT / fname)


if __name__ == "__main__":
    main()
