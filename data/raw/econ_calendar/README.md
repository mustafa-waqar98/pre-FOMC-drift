# Economic release calendar (2019-12 to 2026-11)

`release_dates.csv`: one row per release date (release, date, source). Collected 2026-12-01.

- Ten releases from ALFRED (St. Louis Fed) "Download Release Dates" text files: CPI (rid 10), PPI (46), Advance Retail Sales (9), GDP (53), ADP employment (194), JOLTS (192), Personal Income and Outlays incl. PCE (54), Employment Cost Index (11), G.17 Industrial Production (13), M3 durable goods and factory orders (95), New Residential Construction (27). Dates were transcribed from the files through a web reader, not downloaded by script; spot checks against known dates (e.g. CPI 2024-06-12, GDP 2020-04-29, ADP 2023-11-01) agree.
- ALFRED dates are data vintages, which include some off-cycle revisions. For GDP, only dates on or after the 20th of a month are treated as scheduled estimates (this drops e.g. 2020-09-16, 2022-10-06).
- Treasury quarterly refunding statements: only the quarters near holdout FOMC meetings, each date read from the Treasury press release (id in `source`).
- Not in this file, built by rule in `code/15_macro_calendar.py`: ISM manufacturing (first business day, 10:00), ISM services (third business day, 10:00), initial jobless claims (Thursdays, 8:30). These are approximations.
- Employment Situation (jobs report) is always a Friday and never falls in a Wednesday window, so it is omitted.

All of these are released between 8:15 and 10:30 ET, inside a window that runs from 4:00pm the prior day to 1:45pm.
