# Referee-style self review (T12, 2026-11-09)

The holdout numbers below are from the first run, before the contract correction of 2026-12-23. Corrected values are in `output/T19_corrected_robustness.txt`; see `docs/ROLL_ISSUE.md`.

Build: `cd paper && latexmk -pdf main.tex` compiles with no errors, no undefined citations or references, no overfull boxes.

## Main concerns
1. Calm cell has n=9 in the holdout, so the state contrast b is weakly identified; the paper must keep describing it as under-powered (it does).
2. Only seven episode clusters: wild-bootstrap p-values are the headline inference; the continuous VIX slope (t=2.48) should not be read as a rejection.
3. Matched-VIX placebo (Fed minus non-Fed +55.5 bps in the frozen single draw; 38.7 bps averaged, year-level p about 0.09, see F9) shows a meeting-window return, not a state-dependent one; keep the interpretation paragraph scoped to that.
4. Secondary tests (T09) are exploratory and run once; none rejects at 5%. No press=0 meetings exist, so the press-conference comparison cannot be made.
5. Holdout was run once (T08); no rerun is permitted.

## Fix list (updated 2026-11-10)
- F1 Lucca-Moench: VERIFIED (about 49 bps, 24h window, 131 meetings, Sep 1994 to Mar 2011).
- F2 Martello: VERIFIED at the primary text (2018 PUC-Rio master's dissertation, sole author Martello; advisor Ribeiro; intro p.11 states 109 / 9.7 bps; baseline sample Sep 2003-Mar 2011, 60 meetings). Attribution corrected in the bibliography.
- F3 Release times: VERIFIED for 2011-2012 press-conference meetings (statement at 12:20-12:35 ET); 2:00 pm rule from 2013-03-13 confirmed. Eight dev meetings were mis-windowed; dev sensitivity reported in appendix; frozen spec and holdout unchanged.
- F4 2020 press-conference flag: VERIFIED (Fed lists a press conference at all 2020 meetings). T09 subsample not rerun (run-once rule).
- B4 and B5 done (Makefile, requirements, data dictionary, code/11_sensitivity_dev.py).
- F6 Added verified literature: Cieslak et al. 2019, Bernile et al. 2016, Kurov et al. 2019, Boguth et al. 2019.
- F7 Abstract written; amendment A1 documented in docs/AMENDMENT_A1.md and paper Section 5.1; figures restyled.
- Remaining limits (inherent): 7 year clusters, nine calm holdout meetings, futures instead of cash index, no pre-2010 intraday data, press-conference subsample excludes 2020 (run-once rule).
- F8 Added exploratory CIs and pooled test (code/13, paper Section 5.2): holdout anxious premium 95% CI [-10.6, 86.2]; pooled contrast 13.2 bps (wild p=0.163), pooled slope 3.47 bps/pt (wild p=0.075). Post-hoc, labelled exploratory.
- Databento covers CME e-mini only from 2010, so it cannot supply pre-2010 intraday data; it could extend 2026 meetings as they occur.

## F9 Edge-case review (2026-12-01, exploratory, code/14)
- Placebo: the frozen statistic is one random draw among 5 nearest-VIX days, drawn once, with a sign-flip p that treats meetings as independent. Redraws: median 38.7 bps (5-95%: 20.6-57.5); 55.5 is an upper-tail draw. Averaged-match difference 38.7 bps, wild p 0.096, year-level p 0.087. Headline wording changed to "about 39 bps, suggestive".
- VIX slope: wild p 0.217 even in the frozen sample (t=2.48 was asymptotic); falls to 1.48 without 2020-04-29 and 2020-11-05. Not reported as evidence for state dependence.
- Calm cell: 9 meetings in 3 years; clustered SE (5.4-6.0) is unreliable; robust 95% CI [-16.3, 97.1].
- News days identified: 2020-04-29 remdesivir results, 2020-11-05 post-election rally (meeting moved to Thursday), 2021-01-27 GameStop selloff.
- Mechanics: excess return is overnight (36.6 of 38.7 bps); about a quarter is a Wednesday effect (27.7 bps vs same-weekday matches); no significant post-statement reversal; window end and rf treatment immaterial (futures returns should not have rf subtracted; effect 1.15 bps).
- Trade: 38.4 bps net per trade at 1 bp cost, hit rate 0.63, annualized Sharpe about 1.3, worst -166 bps, 5/7 years positive; 2010-19 earned about 3 bps gross.
- F10 Macro releases (code/15, data/raw/econ_calendar): calendar from ALFRED release-date files (10 releases), Treasury refunding press releases, ISM by rule. 23/52 meeting windows hold a tier-1 release; mean 38.4 vs 38.2 bps without; ordinary days with a release -1.2 bps (p 0.85); day-level regression FOMC 34.6 (se 26.4, wild p 0.26), Macro and interaction ~0. Not a macro pre-announcement premium. Caveats: ALFRED lists transcribed via web reader with spot checks; ISM by rule.
