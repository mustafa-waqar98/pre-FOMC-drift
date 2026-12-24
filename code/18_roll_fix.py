"""Exploratory (post-hoc). Re-price holdout windows that span a futures contract switch on ONE contract.

Found 2026-12-23 while building the live record. The frozen panel follows the most-traded E-mini contract
(Databento ES.v.0, not price-adjusted). When a window starts on the expiring contract (prior 4pm close) and
ends on the next one (1:45pm), the price gap between the two contracts is counted as a return. The next
contract trades above the old one by roughly (interest rate - dividend yield) x 3 months, about 70-90bp in
2023-25. Quarterly-month FOMC meetings often fall in the switch week, so 11 of the 52 holdout meetings are
affected versus 14 of about 1,550 ordinary days. See docs/ROLL_ISSUE.md.

This script downloads, for each affected day, both prices from the contract traded at the end of the window,
then re-runs the main holdout numbers. The frozen outputs (T08/T09) are not touched.

Run:  export DATABENTO_API_KEY=...;  python3 -I code/18_roll_fix.py          (downloads ~25 small requests)
      python3 -I code/18_roll_fix.py --offline   (uses data/roll_fix/same_contract_holdout.csv if saved)
Without saved prices it reports the two estimates that need no new data: dropping the affected windows,
and subtracting an approximate carry gap.
"""
import argparse, importlib.util, json, os
from pathlib import Path

import numpy as np, pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)


def _load(n, f):
    s = importlib.util.spec_from_file_location(n, f); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


bp, est, lr = _load("bp", "code/03_build_panel.py"), _load("est", "code/04_estimation.py"), _load("lr", "code/17_live_record.py")
THR, B, K = 15.07, 1e4, 5
FIX = ROOT / "data" / "roll_fix" / "same_contract_holdout.csv"
L = []
def say(s=""): print(s); L.append(s)

# Frozen holdout panel, exactly as 08_holdout.py / 14_exploratory_robustness.py
p = bp.build(".", allow_holdout=True).sort_values("date").reset_index(drop=True)
p["prev_date"], p["prev_iid"], p["prev_px"] = p.date.shift(1), p.iid_1600.shift(1), p.px_1600.shift(1)
p["r"] = np.log(p.px_1345 / p.prev_px) - p.rf
p["ovn"] = np.log(p.px_0945 / p.prev_px)
p["vix_lag"] = p.vix.ffill().shift(5)
p["ok"] = (p.valid == 1) & (p.valid.shift(1, fill_value=0) == 1) & p.r.notna() & p.vix_lag.notna()
p["switch"] = (p.iid_1345 != p.prev_iid) | (p.iid_0945 != p.prev_iid)
h = p[(p.date >= "2020-01-01") & p.ok].copy()
assert (h.fomc == 1).sum() == 52
aff = h[h.switch]

ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); a = ap.parse_args()
if not a.offline and not FIX.exists():
    c = lr.db_client(); rows = []
    for r in aff.itertuples():
        g = lr.fetch_same_contract(c, r.iid_1345, r.prev_date, r.date)
        if r.prev_date in g.index and r.date in g.index:
            rows.append(dict(date=r.date, fomc=int(r.fomc), iid=int(r.iid_1345), old_iid=int(r.prev_iid), prev_date=r.prev_date,
                             prev_px_1600=g.loc[r.prev_date, "px_1600"], old_prev_px_1600=r.prev_px,
                             px_0945=g.loc[r.date, "px_0945"], px_1345=g.loc[r.date, "px_1345"]))
            print("priced", r.date.date(), "on instrument", int(r.iid_1345))
    FIX.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(FIX, index=False, date_format="%Y-%m-%d")

fixed = FIX.exists()
if fixed:
    fx = pd.read_csv(FIX, parse_dates=["date"]).set_index("date")
    m = h.date.isin(fx.index)
    d = h.loc[m, "date"]
    h.loc[m, "r"] = np.log(fx.loc[d, "px_1345"].values / fx.loc[d, "prev_px_1600"].values) - h.loc[m, "rf"].values
    h.loc[m, "ovn"] = np.log(fx.loc[d, "px_0945"].values / fx.loc[d, "prev_px_1600"].values)
    gap = (np.log(fx.prev_px_1600 / fx.old_prev_px_1600) * B)
    say("contract gap at the switch (new minus old contract, prior 4pm), bp: mean %.1f, range %.1f to %.1f, n=%d"
        % (gap.mean(), gap.min(), gap.max(), len(gap)))
    h["use"] = True
else:
    say("no same-contract prices saved: dropping windows that span a switch")
    h["use"] = ~h.switch

f = h[(h.fomc == 1) & h.use].copy(); nf = h[(h.fomc == 0) & h.use].copy()
f["anx"] = (f.vix_lag > THR).astype(int); f["yr"] = f.date.dt.year; f["rb"] = f.r * B
say("T18 roll fix (post-hoc). %s. Meetings n=%d (affected %d), ordinary days n=%d (affected %d)"
    % ("Same-contract prices" if fixed else "Affected windows dropped", len(f), int((h.switch & (h.fomc == 1)).sum()), len(nf),
       int((h.switch & (h.fomc == 0)).sum())))

y, cl = f.rb.values, f.yr.values
X = est.design(f.anx.values); b, se, _ = est.ols_cluster(y, X, cl)
pa, sa = est.premium_anxious(y, f.anx.values, cl)
wpb = est.wild_cluster_bootstrap_p(y, X, cl, 1, B=999, seed=1)
Xa = np.column_stack([np.ones(len(f)), 1 - f.anx.values]); wpa = est.wild_cluster_bootstrap_p(y, Xa, cl, 0, B=999, seed=1)
say("mean window %.1f bp | calm a=%.1f (n=%d) | anxious a+b=%.1f (se %.1f, wild p %.3f) | b=%.1f (wild p %.3f)"
    % (y.mean(), b[0], int((f.anx == 0).sum()), pa, sa, wpa, b[1], wpb))
nr, nv = nf.r.values * B, nf.vix_lag.values
f["d"] = [rb - nr[np.argsort(np.abs(nv - v))[:K]].mean() for rb, v in zip(f.rb, f.vix_lag)]
ym = f.groupby("yr").d.mean(); G = len(ym); ty = ym.mean() / (ym.std(ddof=1) / np.sqrt(G))
Xd = np.ones((len(f), 1)); _, dse, _ = est.ols_cluster(f.d.values, Xd, cl); wpd = est.wild_cluster_bootstrap_p(f.d.values, Xd, cl, 0, B=999, seed=3)
say("vs 5 nearest-VIX ordinary days: %.1f bp (cluster se %.1f, wild p %.3f, year-level t %.2f, p %.3f, %d yrs)"
    % (f.d.mean(), dse[0], wpd, ty, 2 * stats.t.sf(abs(ty), G - 1), G))
say("by year (vs matched): " + ", ".join("%d: %+.1f" % (k, v) for k, v in ym.round(1).items()))
say("overnight part (prior 4pm to 9:45am), meetings: %.1f bp; ordinary days: %.1f bp" % (f.ovn.mean() * B, nf.ovn.mean() * B))
NEWS = pd.to_datetime(["2020-04-29", "2020-11-05"])
g2 = f[~f.date.isin(NEWS)]
_bn, _sn, _ = est.ols_cluster(g2.rb.values, np.column_stack([np.ones(len(g2)), g2.vix_lag.values]), g2.yr.values)
say("VIX slope without 2020-04-29 and 2020-11-05: %.2f (se %.2f); mean %.1f bp" % (_bn[1], _sn[1], g2.rb.mean()))
Xc = np.column_stack([np.ones(len(f)), f.vix_lag.values]); bc, sc, _ = est.ols_cluster(y, Xc, cl)
say("VIX slope %.2f bp per point (se %.2f)" % (bc[1], sc[1]))

out = dict(fixed=bool(fixed), n=int(len(f)), mean=float(y.mean()), calm=float(b[0]), anxious=float(pa), anxious_wild_p=float(wpa),
           b=float(b[1]), b_wild_p=float(wpb), matched_diff=float(f.d.mean()), matched_wild_p=float(wpd),
           year_t=float(ty), year_p=float(2 * stats.t.sf(abs(ty), G - 1)), overnight=float(f.ovn.mean() * B), vix_slope=float(bc[1]))
Path("output/tables").mkdir(parents=True, exist_ok=True)
json.dump(out, open("output/tables/roll_fix.json", "w"), indent=1)
open("output/T18_roll_fix.txt", "w").write("\n".join(L) + "\n")
