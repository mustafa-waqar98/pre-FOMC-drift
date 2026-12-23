# Contract switches inside the window (found 2026-12-23)

**What happens.** The price series is Databento's `ES.v.0`: whichever E-mini contract traded the most volume,
with no price adjustment. Once a quarter it switches from the expiring contract to the next one. The next
contract trades at a different price, roughly the index times (interest rate minus dividend yield) times three
months. That is about +70 to +90bp in 2023-25 and slightly negative in 2020-21, when rates were near zero.

A window that starts on the old contract (prior 4pm close) and ends on the new one (1:45pm) counts that gap as
a return. March, June, September and December meetings often fall in the switch week.

**How many windows.** In the holdout, 11 of 52 meetings and 14 of about 1,550 ordinary days. In 2010-19, 2 of
77 meetings. In every affected meeting the switch happens at the start of the trading day, so the whole gap
lands in the overnight part of the window.

| | All 52 (frozen) | 41 unaffected meetings |
|---|---|---|
| Mean window | 38.3bp | 21.7bp |
| vs 5 nearest-VIX ordinary days | 38.7bp (year-level p 0.09) | 24.9bp (year-level p 0.31) |
| Overnight part | 36.6bp | 17.9bp |
| Calm / anxious | 40.4 / 37.8 | 2.4 (n=6) / 25.0 |

Dropping the affected windows is only a first pass. It removes 3 of the 9 calm meetings, so the state
comparison moves a lot. The proper fix prices both ends of each affected window on the same contract.

**The fix.** `code/18_roll_fix.py` downloads both prices from the contract traded at the end of the window and
re-runs the main numbers. Run it with the GitHub Actions workflow "roll fix (run by hand)", which needs the
`DATABENTO_API_KEY` repository secret. Without saved prices, `--offline` gives the dropped-window numbers above.

**What is not affected.** The 2010-19 development results, apart from two meetings. The release-time correction
for 2011-12. The frozen outputs, which are kept as they were run.

The live record (`code/17_live_record.py`) prices every window on one contract from the start.
