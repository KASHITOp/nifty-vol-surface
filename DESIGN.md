# The Daily Smile: design system

A salmon-pink evening newspaper for the NIFTY volatility surface. The layout is bold and
opinionated, and the numbers are dead honest. Humour lives in section names, kickers and captions,
never in a number. No buy/sell language anywhere, no causes, no predictions.

Masthead **The Daily Smile**. Edition line: `Vol. I · No. <n> · Bhavcopy Edition · printed after
18:00 IST`, where n = the date's position among the built dates (1 = 2026-08-03). Tagline:
*Every number has a receipt.* The identity is our own: no real newspaper's masthead, typeface,
logo or slogan is imitated, and salmon is just a colour here.

## 1. Palette

Our own salmon: rosier and deeper than any pink-paper financial title. All text pairs checked
with the WCAG 2 contrast formula; the body minimum is 4.5:1.

| token | hex | use | contrast on paper / paper-2 |
|---|---|---|---|
| `--paper` | `#F2D3C2` | page ground | — |
| `--paper-2` | `#E8BFA8` | boxes (Noise Desk, receipts, REPAIRED panels) | — |
| `--ink` | `#1C1410` | text, rules, raw-fit lines and dots | 12.85 / 10.76 |
| `--ink-muted` | `#5A4135` | decks, captions, table heads | 6.63 / 5.55 |
| `--accent` | `#8E1F12` | oxblood: kickers, REPAIRED label and lines, focus ring | 6.32 / 5.29 |
| `--rule` | `#1C1410` | rules (full ink, thin) | — |

Paper on ink (inverted bands) is 12.85:1 and paper on accent 6.32:1. No gradients, no shadows,
no rounded cards. Violet is never used.

## 2. Type

Three open (SIL OFL) faces, self-hosted from `src/volsurface/web/static/fonts/` (Latin subsets,
about 140 KB together, licences alongside):

- **Fraunces** 700 / 900 and 600 italic: display (masthead, headlines, section names, kickers in italic).
- **Source Serif 4** 400 / 400 italic / 600: body, decks, tables.
- **Geist Mono** 400 / 500: **every number**, without exception, with tabular figures.

The taste-skill dealer offered only sans pairings for a fintech page (Mona Sans, Instrument Sans,
Urbanist). The brief requires serif display and body, so the brief wins on faces and the skill's
dealt mono, Geist Mono, is used (D-47).

Scale (rem, root 16px; desktop / 390px phone):

| role | desktop | phone | face |
|---|---|---|---|
| masthead | 5.5 | 2.6 | Fraunces 900, tracking −2% |
| headline (front page) | 3.6 | 2.1 | Fraunces 900, line-height 1.02 |
| section name | 1.9 | 1.5 | Fraunces 700 |
| kicker | 0.95 | 0.9 | Fraunces 600 italic, accent |
| deck | 1.35 | 1.15 | Source Serif 4 italic |
| body | 1.06 | 1.0 | Source Serif 4, line-height 1.5 |
| figure (big number) | 2.4 | 1.8 | Geist Mono 500 |
| small / table | 0.88 | 0.85 | Source Serif 4; numbers Geist Mono |

## 3. Grid and rules

- Desktop (designed at 1440): max width 1280 px, 12 columns, 24 px gutters, with equal left and
  right edges. The front page runs a 3-column newspaper layout: lead story over 8 columns, and the
  rail (Noise Desk, Blotter) over 4. Running text uses CSS columns (3 at ≥ 1100 px, 2 at ≥ 760 px).
- Phone (designed at 390): a single column with 16 px edges. Tables scroll sideways inside their
  own box, never the page. Tap targets are at least 44 px.
- Rules: the masthead sits between a 4 px rule and a 1 px rule (a double rule). Sections open
  with a 2 px rule and their name. Columns are separated by 1 px hairlines. Inverted ink bands are
  used only for the edition strip.

## 4. Charts (ink on paper)

One Plotly template (`web/charts.py`): transparent paper and plot ground, no gridlines, 1 px ink
axis lines, outside ticks, tick labels in Geist Mono 11 px, titles in Source Serif. Raw fit is
ink (solid line, dots for market quotes), and the **only accent** is oxblood, used for REPAIRED
(dashed) or one highlighted series. Every chart:
- hides the modebar and the Plotly logo, and shows no legend box (direct labels instead);
- carries `role="img"` and an `aria-label` describing what is plotted;
- is clipped to each expiry's quoted log-strike range (display only, D-42).

Plotly's script loads lazily: never on the front page, whose surface teaser is a static inline
SVG drawn by the site builder from the same raw fit. Other pages load it on demand.

## 5. Number formatting

| kind | format | example |
|---|---|---|
| vol, vol change, RR, slope | vol points, 2 dp, explicit sign on changes | `13.64`, `+0.42` |
| counts | integer | `5` |
| strikes | integer with thin grouping | `26 000` |
| dates | `Ddd D Mon YYYY` | `Tue 9 Dec 2026` |
| sha256 | first 10 hex characters, with a copy button for the full hash | `4caeaccc0e…` |
| CIs | `value [lo, hi]` in the same unit | `0.29 [0.24, 0.35]` |

**Precision rule (E3): no value is displayed with more precision than it carries.**

| quantity | shown as | why |
|---|---|---|
| IV, fit, RR, slope, their changes | 2 dp, vol points | closes are rounded to 0.05 rupees; 2 dp of a vol point is already below that noise (C2) |
| wing slope, Lee bound, excess | 2 dp, unitless | the fitted slope is a ratio of two fitted parameters; the bound is exactly 2.00 |
| ln(K/F) | 3 dp | a strike step is about 0.002 in log-moneyness |
| butterfly / calendar depth | 4 significant figures, no exponent | magnitudes span 1e-5 to 1e-1, so fixed decimals would either hide or over-state |
| strikes, counts | integer | exact |
| shares and CIs | whole percent | bootstrap width is several points |

Level and change read apart (E3): a stat box prints the LEVEL, then what the level means (the
words depend on the level's sign only: risk reversal below zero reads "puts richer than calls",
slope at or above zero "upward-sloping (not inverted)"), then the change on its own line. The
first edition prints "first edition, no prior close", never a bare dash.

## 6. Receipts (the brand)

Every number is rendered from a site-data object `{value, unit, src: [{file, sha256,
trade_date}], how}` as:

```html
<span class="num" data-src="r-0042" tabindex="0" role="button" aria-haspopup="dialog">13.64</span>
```

Clicking, tapping, Enter or Space opens a small receipt: the source file(s), sha256 (short, with a
copy button for the full hash), trade date, and one line on how the number was computed. Escape
closes it. Templates may only print numbers through the `num()` macro; a test parses every page
and fails on any digit in the main content that is not inside a resolvable `.num` (whitelist:
the edition line and page furniture). Receipt ids resolve to `site/data/receipts/<date>.json`.

## 7. Headline engine (deterministic, no LLM)

`web/headline.py`. It describes and never explains or predicts. Inputs come from that date's raw
surface and the previous built date (both public by 18:00 IST of the date):
- **ATM30**: 30-day constant-maturity ATM vol, with ATM total variance interpolated linearly in T
  between the fitted expiries around 30 days.
- **RR30**: 30-day 25-delta risk reversal (IV 25Δ call − IV 25Δ put), interpolated linearly in T.
  More negative means puts are richer.
- **SLOPE**: ATM90 − ATM30 (term-structure slope). Negative means inverted.
- **d·**: change from the previous built date. Counts are taken from the Blotter: arbitrage flags
  (butterfly + calendar + PINNED Lee), wing warnings, and mispricing flags.
- If 30 or 90 days is not bracketed by fitted expiries, that metric is unavailable and the rules
  that need it do not fire.

**Variants (E3).** Each rule has 3 to 5 headlines in one voice. `sha256(trade date | rule id)`
picks the variant; if that equals the previous edition's headline, the next variant is taken. Same
input, same headline, forever. The table below lists the first variant; all of them are in
`headline.py`.

Thresholds live in `volsurface.toml [headline]` (vol points): `big_move = 1.0`, `move = 0.4`,
`skew_move = 0.3`, `slope_move = 0.3`, `steady = 0.1`, `busy_blotter = 3`, `wing_crowd = 3`.
The rules are checked in this order, and the first that matches wins. Changes outrank states: an
inverted curve that stays inverted is news only on a day when nothing moved.

| id | rule | headline |
|---|---|---|
| FIRST_EDITION | no previous date | First Edition: The Smile Sits for Its Portrait |
| THIN_PAPER | ATM30 unavailable | Thin Paper: Too Few Expiries to Read the Month |
| VOL_JUMPS | dATM30 ≥ big_move | Vol Jumps {d_atm_abs} Points in a Session |
| VOL_SHEDS | dATM30 ≤ −big_move | Vol Sheds {d_atm_abs} Points in a Session |
| CURVE_FLIPS | SLOPE < 0 and previous SLOPE ≥ 0 | Term Structure Turns Upside Down |
| PUTS_PAY_UP | dRR30 ≤ −skew_move | Puts Pay Up Again |
| CALLS_CATCH_UP | dRR30 ≥ skew_move | Calls Catch Up; Skew Relaxes a Notch |
| FLATTENS | dSLOPE ≤ −slope_move | Term Structure Flattens; Nobody Panics |
| STEEPENS | dSLOPE ≥ slope_move | Term Structure Steepens; The Long End Leans Back |
| VOL_EDGES_UP | dATM30 ≥ move | Vol Edges Up {d_atm_abs} Points |
| VOL_EASES | dATM30 ≤ −move | Vol Eases {d_atm_abs} Points |
| CURVE_STAYS_FLIPPED | SLOPE < 0 | Curve Still Upside Down; Near Month Keeps the Premium |
| BUSY_BLOTTER | arbitrage flags ≥ busy_blotter | Busy Night at the Blotter |
| OFF_THE_CURVE | mispricing flags ≥ 1 | Strikes Wander Off the Curve |
| WINGS_WARNED | wing warnings ≥ wing_crowd | Wings Extrapolated, Warnings Issued |
| NOTHING_MOVES | \|dATM30\|, \|dRR30\| < steady | Smile Unchanged to Two Decimals |
| QUIET_BLOTTER | arbitrage flags = 0 | Quiet Day at the Blotter |
| SMILE_HOLDS | otherwise | Smile Holds Its Shape |

The deck is always the same factual sentence: ATM30 and its change, RR30 and its change, the
slope, and the Blotter counts, each number a receipt. Unit tests check that each rule fires
exactly on its own condition, given the rules ahead of it.

## 8. Sections and voice

Front page; **The Smile Section** (the surface and smiles); **Arbitrage Police Blotter** (arbitrage
flags); **Wing Warnings** (Lee extrapolations, D-41); **The Noise Desk** (C2); **Corrections &
Receipts** (methodology and the D-17 settle-vs-close story); **Back Issues** (archive). The flag
desk prints the track record plainly: *Mispricing flags: 5 in 88 days. Backtest verdict: not
shown.* REPAIRED values are always shown next to raw ones, labelled **REPAIRED — not market
data**, in the accent colour, and never alone.

**Ears (E3).** Either side of the masthead, in italic display type in a thin box: left *Price:
free / Advice: none*, right *Forecast: we don't*. They carry no numbers. On a phone they sit
side by side under the masthead. Other new copy: the front-page meaning lines above, the smile
legend *Open ring: a strike flagged off the curve. Shaded band: a butterfly-arbitrage interval.*,
and the link *Turn it on a bigger screen* under the phone wireframe. Humour stays out of numbers.

**3D surface (E3).** One ribbon per fitted expiry over its own quoted ln(K/F) range; a mesh strip
joins two neighbouring expiries only over the interval both quoted. Nothing is drawn across a gap.
At 600 px and under, the static wireframe (same rule: a cell needs all four corners quoted)
replaces the 3D plot. Tables at 640 px and under become one record card per row.

## 9. Accessibility and motion

Semantic landmarks (`header`, `nav`, `main`, `footer`), one h1 per page, and headings in order.
A skip link comes first. The focus ring is a 3 px accent outline, offset 2 px. Receipts are
reachable by keyboard. Charts have `aria-label` plus a data table or a sentence next to them.
`prefers-reduced-motion`: no transitions, and Plotly opens without animation. The only motion is
the receipt popover's 120 ms fade, which is off under reduced motion.
