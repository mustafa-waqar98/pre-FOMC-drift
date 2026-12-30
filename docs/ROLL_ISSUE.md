# Contract switches inside the window (found 2026-12-23, fixed)

**Status.** Fixed. The same-contract prices are saved in `data/roll_fix/same_contract_holdout.csv`, and `code/18` and `code/19`
rerun the holdout numbers on them. The README and the site use the corrected numbers. The paper does not yet.

**What happens.** The price series is Databento's `ES.v.0`: whichever E-mini contract traded the most volume,
with no price adjustment. Once a quarter it switches from the expiring contract to the next one. The next
contract trades at a different price, roughly the index times (interest rate minus dividend yield) times three
months. Measured on the 25 affected windows, that is +76 to +123bp in 2023-26 and -15 to -69bp in 2020-21, when rates
were near zero.

A window that starts on the old contract (prior 4pm close) and ends on the new one (1:45pm) counts that gap as
a return. March, June, September and December meetings often fall in the switch week.

**How many windows.** In the holdout, 11 of 52 meetings and 14 of about 1,550 ordinary days. In 2010-19, 2 of
77 meetings. In every affected meeting the switch happens at the start of the trading day, so the whole gap
lands in the overnight part of the window.

| | All 52 (frozen) | 41 unaffected meetings | All 52, same-contract prices |
|---|---|---|---|
| Mean window | 38.3bp | 21.7bp | 19.7bp |
| vs 5 nearest-VIX ordinary days | 38.7bp (year-level p 0.09) | 24.9bp (year-level p 0.31) | 20.1bp (year-level p 0.39) |
| Overnight part, vs matched days | 36.6bp | 22.4bp | 18.0bp |
| Calm / anxious | 40.4 / 37.8 | 2.4 (n=6) / 25.0 | 3.2 (n=9) / 23.1 |

The overnight row first showed 17.9bp for the 41 meetings, which was the raw mean rather than the gap to matched days.
Dropping the affected windows was only a first pass. It removes 3 of the 9 calm meetings, so the state
comparison moves a lot. The proper fix prices both ends of each affected window on the same contract.

**The fix.** `code/18_roll_fix.py` downloads both prices from the contract traded at the end of the window and
re-runs the main numbers. Run it with the GitHub Actions workflow "roll fix (run by hand)", which needs the
`DATABENTO_API_KEY` repository secret. Without saved prices, `--offline` gives the dropped-window numbers above.

**What is not affected.** The 2010-19 development results, apart from two meetings. The release-time correction
for 2011-12. The frozen outputs, which are kept as they were run.

**Everything else that used the old prices.** `code/19_corrected_robustness.py` reruns the checks of `code/13`, `code/14` and
`code/15` (news days, weekday, overnight split, reversal, releases, trade statistics, pooled test). It first reproduces their saved
numbers on the old prices, then applies the fix. Old and new side by side: `output/T19_corrected_robustness.txt`.

**What cannot be recomputed from saved data.** The two affected 2010-19 meetings (2012-03-13 and 2018-06-13) and 37 affected
ordinary days in 2010-19 have no same-contract price saved. Leaving the two meetings out moves the 2010-19 mean from 2.8 to 2.1bp.

The live record (`code/17_live_record.py`) prices every window on one contract from the start.
