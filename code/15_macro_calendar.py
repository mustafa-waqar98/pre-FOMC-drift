"""Exploratory (post-hoc). Control for other scheduled macro releases inside the pre-FOMC window, 2020-2026.

The window runs from the prior 4:00pm close to 1:45pm on the meeting day, so any release published that morning
(8:15-10:30 ET) falls inside it. Hu, Pan, Wang and Zhu (2022) find pre-announcement equity premia before major
macro releases too, so part of a Fed-window return could be a macro-release premium. Calendar sources are
documented in data/raw/econ_calendar/README.md. Frozen scripts and outputs are not touched.

Tier 1 (market-moving): CPI, PPI, retail sales, GDP estimates, PCE / personal income, ECI, ADP, JOLTS,
ISM manufacturing and services (by rule), Treasury quarterly refunding (meeting quarters only).
Tier 2: industrial production, durable goods / factory orders, housing, initial claims (Thursdays, by rule).
"""
import importlib.util, json
import numpy as np, pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar


def _load(n, f):
    s = importlib.util.spec_from_file_location(n, f); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


bp, est = _load("bp", "code/03_build_panel.py"), _load("est", "code/04_estimation.py")
THR, B, K = 15.07, 1e4, 5
TIER1 = {"CPI", "PPI", "RetailSales", "GDP", "PersonalIncome", "ECI", "ADP", "JOLTS", "ISM_Mfg", "ISM_Services", "TreasuryRefunding"}

# Calendar -------------------------------------------------------------------------------------------------
cal = pd.read_csv("data/raw/econ_calendar/release_dates.csv", parse_dates=["date"])
cal = cal[~((cal.release == "GDP") & (cal.date.dt.day < 20))]          # GDP: scheduled estimates only (see README)
bd = pd.bdate_range("2019-12-01", "2026-12-31", freq="C", holidays=USFederalHolidayCalendar().holidays("2019", "2027"))
bdf = pd.DataFrame({"date": bd}); bdf["ym"] = bdf.date.dt.to_period("M"); bdf["k"] = bdf.groupby("ym").cumcount() + 1
rule = pd.concat([bdf[bdf.k == 1].assign(release="ISM_Mfg"), bdf[bdf.k == 3].assign(release="ISM_Services"),
                  bdf[bdf.date.dt.dayofweek == 3].assign(release="Claims")])[["release", "date"]]
cal = pd.concat([cal[["release", "date"]], rule], ignore_index=True)
by_day = cal.groupby("date").release.apply(lambda s: sorted(set(s)))

# Panel, exactly as the frozen holdout script --------------------------------------------------------------
p = bp.build(".", allow_holdout=True).sort_values("date").reset_index(drop=True)
p["r"] = np.log(p["px_1345"] / p["px_1600"].shift(1)) - p["rf"]
p["vix_lag"] = p["vix"].ffill().shift(5)
p["ok"] = (p["valid"] == 1) & (p["valid"].shift(1, fill_value=0) == 1) & p["r"].notna() & p["vix_lag"].notna()
h = p[(p.date >= "2020-01-01") & p.ok].copy()
h["rels"] = h.date.map(by_day).apply(lambda x: x if isinstance(x, list) else [])
h["macro1"] = h.rels.apply(lambda x: int(bool(TIER1.intersection(x))))
h["yr"] = h.date.dt.year; h["rb"] = h.r * B; h["anx"] = (h.vix_lag > THR).astype(int)
f, nf = h[h.fomc == 1].copy(), h[h.fomc == 0].copy()
saved = pd.read_csv("output/tables/T08_meetings.csv")
assert len(saved) == len(f) and np.allclose(saved.r.values, f.r.values), "panel does not reproduce T08_meetings.csv"

L, out = [], {}
def say(s=""): print(s); L.append(s)

def diff_inference(d, cl, label):
    X = np.ones((len(d), 1)); b, se, _ = est.ols_cluster(d, X, cl)
    wp = est.wild_cluster_bootstrap_p(d, X, cl, 0, B=999, seed=3)
    ym = pd.Series(d).groupby(np.asarray(cl)).mean(); G = len(ym)
    from scipy import stats
    ty = ym.mean() / (ym.std(ddof=1) / np.sqrt(G)) if G > 1 else np.nan
    py = 2 * stats.t.sf(abs(ty), G - 1) if G > 1 else np.nan
    say(f"{label:46s} n={len(d):3d} diff={d.mean():6.1f} bps  cluster se={se[0]:5.1f}  wild p={wp:.3f}  year-level p={py:.3f}")
    return dict(n=int(len(d)), diff=float(d.mean()), cluster_se=float(se[0]), wild_p=float(wp), year_p=float(py))

say("T15 macro-release control (exploratory). Holdout: %d meetings, %d non-meeting days" % (len(f), len(nf)))

# 1. Which meetings share the window with a tier-1 release -------------------------------------------------
say("\n== 1. Meetings with a tier-1 release inside the window")
for _, r in f.iterrows():
    t1 = [x for x in r.rels if x in TIER1]
    if t1: say(f"{r.date.date()}  {r.rb:7.1f} bps  {', '.join(t1)}")
nm = int(f.macro1.sum())
say(f"{nm} of {len(f)} meetings; mean with release {f.rb[f.macro1 == 1].mean():.1f}, without {f.rb[f.macro1 == 0].mean():.1f} bps; "
    f"non-meeting days: {nf.macro1.mean():.2f} share with a tier-1 release")
out["meetings_with_release"] = [dict(date=str(r.date.date()), bps=float(r.rb), releases=[x for x in r.rels if x in TIER1])
                                for _, r in f[f.macro1 == 1].iterrows()]

# 2. Macro-release premium on ordinary days ----------------------------------------------------------------
say("\n== 2. Ordinary days: windows with vs without a tier-1 release")
m1, m0 = nf.rb[nf.macro1 == 1], nf.rb[nf.macro1 == 0]
X = np.column_stack([np.ones(len(nf)), nf.macro1.values]); b, se, _ = est.ols_cluster(nf.rb.values, X, nf.yr.values)
wp = est.wild_cluster_bootstrap_p(nf.rb.values, X, nf.yr.values, 1, B=999, seed=4)
say(f"with release {m1.mean():.1f} bps (n={len(m1)}), without {m0.mean():.1f} (n={len(m0)}); difference {b[1]:.1f} (cluster se {se[1]:.1f}, wild p={wp:.3f})")
out["ordinary_macro_premium"] = dict(with_release=float(m1.mean()), without=float(m0.mean()), diff=float(b[1]), se=float(se[1]), wild_p=float(wp))

# 3. Fed premium matched on VIX AND release status ---------------------------------------------------------
say("\n== 3. Fed windows vs the 5 nearest-VIX non-meeting days with the SAME release status")
def match(rows, pool):
    v, mm = pool.vix_lag.values, pool.macro1.values; z = pool.rb.values
    return np.array([z[mm == m][np.argsort(np.abs(v[mm == m] - x))[:K]].mean() for x, m in zip(rows.vix_lag, rows.macro1)])
f["m_rel"] = match(f, nf); f["d_rel"] = f.rb - f.m_rel
out["fed_vs_same_status"] = dict(all=diff_inference(f.d_rel.values, f.yr.values, "all meetings"),
                                 clean=diff_inference(f.d_rel.values[f.macro1 == 0], f.yr.values[f.macro1 == 0], "meetings with no tier-1 release"),
                                 with_release=diff_inference(f.d_rel.values[f.macro1 == 1], f.yr.values[f.macro1 == 1], "meetings with a tier-1 release"))

# 4. Day-level regression with controls ---------------------------------------------------------------------
say("\n== 4. All holdout days: r = a + b*FOMC + c*Macro + d*FOMC*Macro + e*VIX_lag, clustered by year")
Xd = np.column_stack([np.ones(len(h)), h.fomc.values, h.macro1.values, h.fomc.values * h.macro1.values, h.vix_lag.values])
bd_, sd_, _ = est.ols_cluster(h.rb.values, Xd, h.yr.values)
names = ["const", "FOMC", "Macro", "FOMC x Macro", "VIX_lag"]
reg = {}
for j, nme in enumerate(names):
    wpj = est.wild_cluster_bootstrap_p(h.rb.values, Xd, h.yr.values, j, B=999, seed=5) if nme != "const" else np.nan
    say(f"{nme:14s} {bd_[j]:7.2f} (se {sd_[j]:5.2f}) wild p={wpj:.3f}"); reg[nme] = dict(coef=float(bd_[j]), se=float(sd_[j]), wild_p=float(wpj))
out["day_regression"] = reg

# 5. Primary specification on meetings without a tier-1 release ---------------------------------------------
say("\n== 5. Primary specification on meetings without a tier-1 release")
g = f[f.macro1 == 0]
Xa = np.column_stack([np.ones(len(g)), 1 - g.anx.values]); pa, sa = est.premium_anxious(g.rb.values, g.anx.values, g.yr.values)
wpa = est.wild_cluster_bootstrap_p(g.rb.values, Xa, g.yr.values, 0, B=999, seed=1)
say(f"n={len(g)} (calm {int((g.anx == 0).sum())}), mean {g.rb.mean():.1f} bps, anxious premium {pa:.1f} (se {sa:.1f}, wild p={wpa:.3f})")
out["clean_primary"] = dict(n=int(len(g)), n_calm=int((g.anx == 0).sum()), mean=float(g.rb.mean()), anx_premium=pa, anx_premium_se=sa, wild_p=float(wpa))

open("output/T15_macro_calendar.txt", "w").write("\n".join(L) + "\n")
json.dump(out, open("output/tables/macro_calendar.json", "w"), indent=1, default=float)
f[["date", "rb", "vix_lag", "anx", "macro1", "rels", "m_rel", "d_rel"]].to_csv("output/tables/T15_meetings_releases.csv", index=False)

S = out["fed_vs_same_status"]; R = out["day_regression"]
tex = ["\\begin{tabular}{lrrrr}\\toprule", " & $n$ & Estimate (bps) & s.e. & Wild $p$ \\\\ \\midrule",
       f"Ordinary days: tier-1 release minus none & {len(nf)} & {out['ordinary_macro_premium']['diff']:.1f} & {out['ordinary_macro_premium']['se']:.1f} & {out['ordinary_macro_premium']['wild_p']:.3f} \\\\",
       f"Fed $-$ same-status, nearest-VIX days, all & {S['all']['n']} & {S['all']['diff']:.1f} & {S['all']['cluster_se']:.1f} & {S['all']['wild_p']:.3f} \\\\",
       f"\\quad meetings with no tier-1 release & {S['clean']['n']} & {S['clean']['diff']:.1f} & {S['clean']['cluster_se']:.1f} & {S['clean']['wild_p']:.3f} \\\\",
       f"\\quad meetings with a tier-1 release & {S['with_release']['n']} & {S['with_release']['diff']:.1f} & {S['with_release']['cluster_se']:.1f} & {S['with_release']['wild_p']:.3f} \\\\",
       f"Day-level regression: FOMC & {len(h)} & {R['FOMC']['coef']:.1f} & {R['FOMC']['se']:.1f} & {R['FOMC']['wild_p']:.3f} \\\\",
       f"\\quad Macro release & & {R['Macro']['coef']:.1f} & {R['Macro']['se']:.1f} & {R['Macro']['wild_p']:.3f} \\\\",
       f"\\quad FOMC $\\times$ Macro & & {R['FOMC x Macro']['coef']:.1f} & {R['FOMC x Macro']['se']:.1f} & {R['FOMC x Macro']['wild_p']:.3f} \\\\",
       "\\bottomrule\\end{tabular}"]
open("paper/figures/tab_t15.tex", "w").write("\n".join(tex) + "\n")
