# Pre-FOMC announcement drift after 2020

**Project site:** https://mustafa-waqar98.github.io/pre-FOMC-drift/ (results, robustness, trading, every meeting, methods).

Does the pre-FOMC equity return drift survive after 2020, and is it concentrated in high-uncertainty (high-VIX) meetings? The specification, state threshold (VIX 15.07, the 2010-2019 median) and inference were frozen in `docs/PRE_ANALYSIS_PLAN.md` (tag `spec-frozen`) before the 2020-2026 holdout was run, once.

> **Open issue (2026-12-23).** 11 of the 52 holdout windows start on one futures contract and end on the next, so the price gap between contracts is counted as a return. Without those windows the holdout mean is 21.7 bps rather than 38.3. The fix (pricing both ends on one contract) is in `code/18_roll_fix.py`. See `docs/ROLL_ISSUE.md`. The numbers below are the frozen run, kept as run.

## Main results
- Holdout (52 scheduled meetings, 2020-2026): mean excess window return 38.3 bps, about 39 bps above non-meeting days with similar VIX. The frozen single-draw placebo reports +55.5 bps (p = 0.002, meetings treated as independent); redrawn and averaged it is 38.7 bps, and with year clustering p is about 0.09 (`code/14`, below).
- Anxious-state premium 37.8 bps (year-clustered wild bootstrap p = 0.149); anxious-minus-calm contrast -2.6 bps (p = 0.946) against +19.2 bps in development. Power is limited: seven year clusters, nine calm meetings.
- Amendment A1 (post-freeze): eight 2011-2012 development meetings released at 12:20-12:35 ET, so the frozen window end followed the announcement. Corrected development mean is 2.8 bps (frozen run 6.2), with no post-2015 decline. The holdout is unaffected. See `docs/AMENDMENT_A1.md`.

- Exploratory (post-hoc, `code/13_pooled_exploratory.py`; `code/14_exploratory_robustness.py` for placebo stability, news days, overnight/intraday split, weekday, reversal, trade statistics): holdout anxious-premium 95% CI [-10.6, 86.2] bps; pooling development and holdout (129 meetings, 17 years) gives a contrast of 13.2 bps (wild p = 0.163) and a VIX slope of 3.47 bps/pt (wild p = 0.075).

## Robustness and edge cases (exploratory, `code/14_exploratory_robustness.py`)
| Question | Check | Result |
|---|---|---|
| Is the placebo figure stable? | 1,000 redraws; average of 5 nearest-VIX days | 55.5 bps is near the 93rd percentile of redraws; stable figure 38.7 bps |
| Is it significant once years, not meetings, are the unit? | CR1 by year, wild cluster bootstrap, year-level t | Wild p 0.096, year-level p 0.087: suggestive, not conclusive |
| Is it one year? | Leave one year out | 26.9 to 51.3 bps; without 2020 26.9 bps (p 0.16) |
| Is it the overnight premium? | Split window at 9:45am, each part vs matched days | Overnight 36.6 bps, intraday 2.2 bps: the excess is overnight, and matched days hold the same overnight hours |
| Is it a Wednesday effect? | Match on weekday and VIX | 27.7 bps (p 0.23); pre-Wednesday windows earn 8.5 bps without a meeting |
| Does it depend on the window end or the rf treatment? | End 1:30pm; no rf subtraction (futures are already excess returns) | 39.3 and 38.8 bps |
| Does it reverse after the statement? | 1:45pm to 4pm vs matched days | -12.8 bps, p 0.27: no significant reversal |
| Is it driven by news days? | Drop 2020-04-29 (remdesivir), 2020-11-05 (post-election), 2021-01-27 (GameStop) | Mean 30.0 to 34.0 bps; VIX slope falls from 5.02 to 1.48 (p 0.73) |
| Is the calm cell precise? | Robust SE (9 meetings in 3 years) | 40.4 bps, 95% CI [-16.3, 97.1]; the clustered CI is not reliable |
| Is it other scheduled data (CPI, retail sales, ADP, refunding...)? | Release calendar from ALFRED and Treasury (`code/15`, `data/raw/econ_calendar`) | 23 of 52 windows contain a tier-1 release; they average 38.4 bps vs 38.2 without. Ordinary days with releases earn no more (-1.2 bps, p 0.85) |
| Is it tradable? | Long E-mini prior 4pm to 1:45pm, 1 bp round trip | 38.4 bps net per trade, hit rate 63%, Sharpe ~1.3 annualized, worst -166 bps, 5 of 7 years positive; ~3 bps gross in 2010-2019 |

Bottom line: the drift returned after 2020 at roughly 30 to 40 bps a meeting, concentrated overnight and robust in level, but with seven independent years it is not conclusive, and it is not concentrated in high-VIX meetings. Other scheduled macro releases do not explain it.

## Live record (after the holdout, `code/17_live_record.py`)
Each scheduled meeting from October 2026 on is added to the site's Live record page with the same window and state, priced on one contract. The GitHub Actions workflow `live record` checks every weekday morning and downloads prices only when a meeting has passed that is not yet recorded (about eight times a year). It needs the repository secret `DATABENTO_API_KEY`. Locally: `export DATABENTO_API_KEY=...` then `make live`. Meeting dates are in `data/live/meetings.csv`: add new years there when the Fed publishes them. The 27 October 2027 meeting makes no policy decision and is recorded as a placebo.

## Layout
`data/raw` (inputs, never edited; includes `fomc_release_times_verified.csv`), `data/processed`, `code` (numbered pipeline), `output` (tables, figures, raw run outputs), `paper` (LaTeX), `docs` (plan, amendment, referee review, data dictionary, run log).

## Reproduce
`pip install -r requirements.txt`, then `make all` (tests, development estimates, corrected benchmark, figures, paper). The holdout scripts `08_holdout.py` and `09_secondary.py` are run-once and are not in `make all`; their raw outputs are `output/T08_holdout_raw.txt` and `output/T09_secondary_raw.txt`. `code/10_report.py` builds figures and tables from saved outputs only. Data columns are described in `docs/DATA_DICTIONARY.md`.

## Status
All roadmap tasks are complete. Open limits are listed in `docs/REFEREE_REVIEW.md`: few clusters, thin calm cell, futures rather than the cash index, no intraday data before 2010, and the press-conference subsample excluding 2020 (run-once rule). Citations were verified against bibliographic records and, for Lucca-Moench and Martello, against primary text.
