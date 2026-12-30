# Pre-FOMC announcement drift after 2020

**Project site:** https://mustafa-waqar98.github.io/pre-FOMC-drift/ (results, robustness, trading, every meeting, methods).

Does the pre-FOMC equity return drift survive after 2020, and is it concentrated in high-uncertainty (high-VIX) meetings? The specification, state threshold (VIX 15.07, the 2010-2019 median) and inference were frozen in `docs/PRE_ANALYSIS_PLAN.md` (tag `spec-frozen`) before the 2020-2026 holdout was run, once.

**Answer: not reliably.** On corrected prices the 52 meetings from 2020 to 2026 average 19.7 bps, 20.1 bps above ordinary days with the same VIX (year-level p = 0.39). Without 2020 the gap is 5.4 bps.

> **Correction (2026-12-23).** The first run reported 38.3 bps, and that was wrong. In 11 of the 52 meetings the window started on one futures contract and ended on the next, so the price gap between the two contracts was counted as a return. Pricing both ends on the same contract takes the mean from 38.3 to 19.7 bps. The numbers below are corrected unless they say "first run". The frozen outputs (`output/T08_holdout_raw.txt`, `output/T09_secondary_raw.txt`) are kept as they were run. The paper (`paper/main.pdf`) has not been updated and still uses the first-run numbers. Details: `docs/ROLL_ISSUE.md`.

## Main results
| 2020-2026 holdout, 52 meetings | First run | Corrected |
|---|---|---|
| Mean excess window return | 38.3 bps | **19.7 bps** |
| Against the 5 ordinary days with the nearest VIX | 38.7 bps (year-level p 0.09, wild p 0.10) | **20.1 bps** (year-level p 0.39, wild p 0.47) |
| Anxious meetings (43) | 37.8 bps (wild p 0.149) | **23.1 bps** (wild p 0.376) |
| Calm meetings (9) | 40.4 bps | **3.2 bps** |
| Anxious minus calm | -2.6 bps (wild p 0.946) | **+19.9 bps** (wild p 0.314) |
| VIX slope, per point | 5.02 (wild p 0.217) | **6.23** (wild p 0.132) |

- The first run also reported a pre-registered placebo of +55.5 bps (p = 0.002). That is one random draw of matched days with meetings treated as independent. The same draw on corrected prices gives 36.9 bps (p = 0.057), and the average over matches is 20.1 bps.
- The first run said calm meetings earned as much as anxious ones. That no longer holds: anxious meetings earned more, as the uncertainty explanation predicts, but with nine calm meetings and seven years the holdout cannot separate the difference from chance (95% CI -25 to 65 bps).
- In 2010-2019 the mean is 2.8 bps, with no decline after 2015, once eight 2011-2012 release times are corrected (`docs/AMENDMENT_A1.md`; the frozen run had 6.2). Two of those 77 meetings also span a contract switch and have not been re-priced. Without them the mean is 2.1 bps.

## Robustness and edge cases (exploratory, `code/19_corrected_robustness.py`)
Same checks as `code/13`, `code/14` and `code/15`, on corrected prices. The script first reproduces the saved first-run numbers, then applies the fix. Full side-by-side output: `output/T19_corrected_robustness.txt`.

| Question | Check | First run | Corrected |
|---|---|---|---|
| Is it one year? | Leave one year out | 26.9 to 51.3 bps | 5.4 to 29.3 bps; the low is without 2020 (p 0.84) |
| Is it driven by news days? | Drop 2020-04-29 (remdesivir) and 2020-11-05 (post-election) | Mean 30.0 bps, VIX slope 1.48 | Mean 10.7 bps, VIX slope 2.85 (wild p 0.47) |
| Is it a Wednesday effect? | Match on weekday and VIX | 27.7 bps | 9.5 bps (p 0.78) |
| Where in the window is it? | Split at 9:45am, each part vs matched days | Overnight 36.6, morning 2.2 bps | Overnight 18.0 (p 0.32), morning 2.2 bps |
| Does the window end or the rf treatment matter? | End 1:30pm; no rf subtraction | 39.3 and 38.8 bps | 20.7 and 20.2 bps |
| Does it reverse after the statement? | 1:45pm to 4pm vs matched days | -12.8 bps, wild p 0.27 | Same (not affected) |
| Is the calm cell precise? | Robust 95% CI, 9 meetings in 3 years | -16 to 97 bps | -33 to 39 bps |
| Is it other scheduled data? | 23 of 52 windows contain a tier-1 release | 38.4 vs 38.2 bps without | 21.4 vs 18.3 bps without |
| Is it tradable? | Long E-mini prior 4pm to 1:45pm, 1 bp round trip | 38.4 bps net, Sharpe 1.34, 5 of 7 years positive | 19.8 bps net, Sharpe 0.75, 4 of 7 years positive |
| What if 2010-2019 is pooled in? | 129 meetings, anxious minus calm | 13.2 bps (wild p 0.163) | 19.4 bps (wild p 0.034); 16.4 (wild p 0.056) without the two 2020 news days |

Bottom line: the gap is positive but noisy, about half of it comes from two news days in 2020, and none of the holdout tests against ordinary days reject zero at 5%. Fifty-two meetings in seven years cannot rule out a real drift either. The pooled state difference is the most interesting lead, but it was not pre-registered.

## Live record (after the holdout, `code/17_live_record.py`)
Each scheduled meeting from October 2026 on is added to the site's Live record page with the same window and state, priced on one contract. The GitHub Actions workflow `live record` checks every weekday morning and downloads prices only when a meeting has passed that is not yet recorded (about eight times a year). It needs the repository secret `DATABENTO_API_KEY`. Locally: `export DATABENTO_API_KEY=...` then `make live`. Meeting dates are in `data/live/meetings.csv`: add new years there when the Fed publishes them. The 27 October 2027 meeting makes no policy decision and is recorded as a placebo.

## Layout
`data/raw` (inputs, never edited; includes `fomc_release_times_verified.csv`), `data/processed`, `code` (numbered pipeline), `output` (tables, figures, raw run outputs), `paper` (LaTeX), `docs` (plan, amendment, referee review, data dictionary, run log).

## Reproduce
`pip install -r requirements.txt`, then `make all` (tests, development estimates, corrected benchmark, figures, paper). The holdout scripts `08_holdout.py` and `09_secondary.py` are run-once and are not in `make all`; their raw outputs are `output/T08_holdout_raw.txt` and `output/T09_secondary_raw.txt`. `make corrected` applies the contract correction from the saved prices and reruns every check (`code/18`, `code/19`), and `make site` rebuilds the site from the results. `code/10_report.py` builds figures and tables from saved outputs only. Data columns are described in `docs/DATA_DICTIONARY.md`.

## Status
The paper still needs the contract correction. Open limits are listed in `docs/REFEREE_REVIEW.md`: few clusters, thin calm cell, futures rather than the cash index, no intraday data before 2010, and the press-conference subsample excluding 2020 (run-once rule). Citations were verified against bibliographic records and, for Lucca-Moench and Martello, against primary text.
