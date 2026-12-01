"""Exploratory (post-hoc, labelled as such). Robustness of three holdout results, added after a review on 2026-12-01.

Nothing here changes the frozen run: 03_build_panel.py and 04_estimation.py are reused unchanged, the holdout
window and threshold are the frozen ones, and T08/T09 raw outputs are not touched. Three checks:

1. Matched-VIX placebo. The frozen placebo compares each meeting with ONE random draw among its 5 nearest-VIX
   non-meeting days and draws once, and its sign-flip p-value treats meetings as independent. Here: the
   distribution of that single-draw statistic over many seeds, the difference against the AVERAGE of the
   5 nearest days, and year-clustered inference (CR1, wild cluster bootstrap, year-level t with G-1 df).
2. News days. Three holdout windows coincide with large non-Fed news: 2020-04-29 (remdesivir trial results),
   2020-11-05 (post-election rally; the meeting was moved to after the election), 2021-01-27 (GameStop
   short-squeeze selloff). Primary and secondary estimates are re-run without them.
3. Calm cell. The nine calm meetings fall in three calendar years, so a year-clustered SE has three clusters.
   Heteroskedasticity-robust and t(G-1) intervals are reported alongside.
"""
import importlib.util, json
import numpy as np, pandas as pd
from scipy import stats


def _load(n, f):
    s = importlib.util.spec_from_file_location(n, f); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


bp, est = _load("bp", "code/03_build_panel.py"), _load("est", "code/04_estimation.py")
THR, B, K = 15.07, 1e4, 5
NEWS = {"2020-04-29": "remdesivir trial results", "2020-11-05": "post-election rally",
        "2021-01-27": "GameStop short-squeeze selloff"}

# Panel exactly as in the frozen holdout script (08_holdout.py).
p = bp.build(".", allow_holdout=True).sort_values("date").reset_index(drop=True)
p["r"] = np.log(p["px_1345"] / p["px_1600"].shift(1)) - p["rf"]
p["vix_lag"] = p["vix"].ffill().shift(5)
p["ok"] = (p["valid"] == 1) & (p["valid"].shift(1, fill_value=0) == 1) & p["r"].notna() & p["vix_lag"].notna()
h = p[p.date >= "2020-01-01"]
f = h[(h.fomc == 1) & h.ok].copy(); nf = h[(h.fomc == 0) & h.ok].copy()
f["anx"] = (f.vix_lag > THR).astype(int); f["yr"] = f.date.dt.year; f["rb"] = f.r * B
saved = pd.read_csv("output/tables/T08_meetings.csv")
assert len(saved) == len(f) and np.allclose(saved.r.values, f.r.values), "panel does not reproduce T08_meetings.csv"

L, out = [], {}
def say(s=""): print(s); L.append(s)

say("T14 exploratory robustness (post-hoc). Holdout n=%d meetings, %d year clusters, %d non-meeting days" % (len(f), f.yr.nunique(), len(nf)))

# 1. Placebo ----------------------------------------------------------------------------------------------
nr, nv = nf.r.values * B, nf.vix_lag.values
near = [np.argsort(np.abs(nv - v))[:K] for v in f.vix_lag.values]
f["match_avg"] = [nr[i].mean() for i in near]
f["d"] = f.rb - f.match_avg

rng = np.random.default_rng(0)
draws = np.array([f.rb.mean() - np.mean([nr[rng.choice(i)] for i in near]) for _ in range(1000)])
q5, q50, q95 = np.percentile(draws, [5, 50, 95])
frozen = 55.5
say("\n== 1. Matched-VIX placebo")
say(f"frozen single draw (T08): {frozen:.1f} bps; same statistic over 1000 seeds: 5%={q5:.1f} median={q50:.1f} 95%={q95:.1f}; "
    f"share of draws >= frozen: {(draws >= frozen).mean():.3f}")
say(f"raw: FOMC mean {f.rb.mean():.1f} minus all non-meeting days {nr.mean():.1f} = {f.rb.mean() - nr.mean():.1f} bps")

def diff_inference(d, cl, label):
    X = np.ones((len(d), 1)); b, se, _ = est.ols_cluster(d, X, cl)
    wp = est.wild_cluster_bootstrap_p(d, X, cl, 0, B=999, seed=3)
    ym = pd.Series(d).groupby(np.asarray(cl)).mean(); G = len(ym)
    ty = ym.mean() / (ym.std(ddof=1) / np.sqrt(G)); py = 2 * stats.t.sf(abs(ty), G - 1)
    s = rng.choice([-1.0, 1.0], size=(2000, len(d))); pm = ((np.abs((s * d).mean(1)) >= abs(d.mean()) - 1e-12).sum() + 1) / 2001
    say(f"{label:28s} n={len(d):3d} diff={d.mean():6.1f} bps  cluster se={se[0]:5.1f}  wild p={wp:.3f}  "
        f"year-level t={ty:5.2f} (p={py:.3f}, {G} yrs)  meeting-level sign-flip p={pm:.4f}")
    return dict(n=int(len(d)), diff=float(d.mean()), cluster_se=float(se[0]), wild_p=float(wp), year_t=float(ty), year_p=float(py),
                meeting_signflip_p=float(pm))

out["placebo"] = dict(frozen_single_draw=frozen, draws_p5=float(q5), draws_median=float(q50), draws_p95=float(q95),
                      share_draws_ge_frozen=float((draws >= frozen).mean()), raw_diff=float(f.rb.mean() - nr.mean()))
say("difference vs AVERAGE of 5 nearest-VIX non-meeting days:")
out["placebo"]["all"] = diff_inference(f.d.values, f.yr.values, "all meetings")
out["placebo"]["anxious"] = diff_inference(f.d.values[f.anx == 1], f.yr.values[f.anx == 1], "anxious")
out["placebo"]["calm"] = diff_inference(f.d.values[f.anx == 0], f.yr.values[f.anx == 0], "calm")
g = f[f.yr > 2020]; out["placebo"]["excl_2020"] = diff_inference(g.d.values, g.yr.values, "excluding 2020")
loo = {int(y): float(f.d[f.yr != y].mean()) for y in sorted(f.yr.unique())}
say("leave-one-year-out diff: " + ", ".join(f"{y}: {v:.1f}" for y, v in loo.items()))
out["placebo"]["leave_one_year_out"] = loo

# 2. News days --------------------------------------------------------------------------------------------
say("\n== 2. News days")
for d0, why in NEWS.items():
    row = f[f.date == d0].iloc[0]; say(f"{d0} ({why}): window return {row.rb:.1f} bps, lagged VIX {row.vix_lag:.1f}, anxious={row.anx}")

def spec_block(g, label):
    y, cl = g.rb.values, g.yr.values
    X = est.design(g.anx.values); b, se, _ = est.ols_cluster(y, X, cl)
    pa, sa = est.premium_anxious(y, g.anx.values, cl)
    Xa = np.column_stack([np.ones(len(g)), 1 - g.anx.values])
    wpa = est.wild_cluster_bootstrap_p(y, Xa, cl, 0, B=999, seed=1); wpb = est.wild_cluster_bootstrap_p(y, X, cl, 1, B=999, seed=1)
    Xc = np.column_stack([np.ones(len(g)), g.vix_lag.values]); bc, sc, _ = est.ols_cluster(y, Xc, cl)
    wpc = est.wild_cluster_bootstrap_p(y, Xc, cl, 1, B=999, seed=2)
    say(f"{label:30s} n={len(g):2d} mean={y.mean():5.1f}  anxPrem={pa:5.1f} (se {sa:4.1f}, wild p={wpa:.3f})  b={b[1]:6.1f} (wild p={wpb:.3f})  "
        f"VIX slope={bc[1]:5.2f} (se {sc[1]:4.2f}, t={bc[1]/sc[1]:5.2f}, wild p={wpc:.3f})  placebo diff={g.d.mean():5.1f}")
    return dict(n=int(len(g)), mean=float(y.mean()), anx_premium=pa, anx_premium_se=sa, anx_premium_wild_p=float(wpa), b=float(b[1]),
                b_wild_p=float(wpb), vix_slope=float(bc[1]), vix_slope_se=float(sc[1]), vix_slope_wild_p=float(wpc), placebo_diff=float(g.d.mean()))

two = pd.to_datetime(["2020-04-29", "2020-11-05"]); three = pd.to_datetime(list(NEWS))
out["news"] = dict(all=spec_block(f, "all 52 (frozen sample)"),
                   excl_2020_news=spec_block(f[~f.date.isin(two)], "excl. 2020-04-29, 2020-11-05"),
                   excl_all_news=spec_block(f[~f.date.isin(three)], "excl. all three news days"))

# 3. Calm cell --------------------------------------------------------------------------------------------
say("\n== 3. Calm cell")
c = f[f.anx == 0]; G = c.yr.nunique(); n = len(c)
hc1 = c.rb.std(ddof=1) / np.sqrt(n)
_, cse, _ = est.ols_cluster(c.rb.values, np.ones((n, 1)), c.yr.values)
tci = stats.t.ppf(.975, n - 1) * hc1
say(f"calm meetings n={n} in {G} years {dict(c.yr.value_counts().sort_index())}; mean={c.rb.mean():.1f}; "
    f"year-cluster se={cse[0]:.1f} (only {G} clusters, unreliable); robust se={hc1:.1f}; 95% CI (t, {n-1} df) [{c.rb.mean()-tci:.1f}, {c.rb.mean()+tci:.1f}]")
out["calm"] = dict(n=int(n), years=int(G), mean=float(c.rb.mean()), cluster_se=float(cse[0]), robust_se=float(hc1),
                   ci95=[float(c.rb.mean() - tci), float(c.rb.mean() + tci)])

# Helpers for sections 4-8: a meeting-level series y compared with the average of the 5 nearest-VIX
# non-meeting days for a matching non-meeting series z, with the same inference as section 1.
def matched_diff(y_f, z_nf, label, mask_nf=None):
    zz, vv = z_nf.values * B, nf.vix_lag.values
    if mask_nf is not None: zz, vv = zz[mask_nf], vv[mask_nf]
    m = np.array([zz[np.argsort(np.abs(vv - v))[:K]].mean() for v in f.vix_lag.values])
    return diff_inference(y_f.values * B - m, f.yr.values, label)

def lr(a, b): return np.log(a / b)
prev1600 = p.px_1600.shift(1)
for col, num, den in [("ovn", "px_0945", None), ("intra", "px_1345", "px_0945"), ("post", "px_1600", "px_1345"),
                      ("w1330", "px_1330", None)]:
    p[col] = lr(p[num], prev1600 if den is None else p[den])
p["r_norf"] = p.r + p.rf
for d in (f, nf):
    for col in ("ovn", "intra", "post", "w1330", "r_norf"): d[col] = p.loc[d.index, col]

# 4. Overnight vs intraday ------------------------------------------------------------------------------
say("\n== 4. Where in the window: overnight (prior 4pm to 9:45am) vs intraday (9:45am to 1:45pm), vs matched days")
out["split"] = dict(overnight=matched_diff(f.ovn, nf.ovn, "overnight part"), intraday=matched_diff(f.intra, nf.intra, "intraday part"))

# 5. Weekday ---------------------------------------------------------------------------------------------
say("\n== 5. Weekday: compare with non-meeting windows ending on the same weekday (and nearest VIX)")
wd = nf.date.dt.dayofweek.values
same = np.array([wd == d.dayofweek for d in f.date])
f["match_wd"] = [ (nf.r.values * B)[same[i]][np.argsort(np.abs(nf.vix_lag.values[same[i]] - v))[:K]].mean()
                  for i, v in enumerate(f.vix_lag.values)]
out["weekday"] = diff_inference(f.rb.values - f.match_wd.values, f.yr.values, "vs same-weekday, same-VIX days")
say(f"non-meeting Wednesday windows: mean {(nf.r[nf.date.dt.dayofweek == 2] * B).mean():.1f} bps (n={int((nf.date.dt.dayofweek == 2).sum())})")

# 6. After the statement ---------------------------------------------------------------------------------
say("\n== 6. After the statement: 1:45pm to 4:00pm on meeting days (includes the 2pm statement and press conference)")
out["post"] = matched_diff(f.post, nf.post, "post-statement vs matched")
say(f"correlation of pre-window and post-statement returns across meetings: {np.corrcoef(f.rb, f.post)[0,1]:.2f}; "
    f"mean post-statement {f.post.mean()*B:.1f} bps")

# 7. Measurement choices ---------------------------------------------------------------------------------
say("\n== 7. Measurement: window end 1:30pm; futures return without subtracting rf (a futures position is already an excess return)")
out["measure"] = dict(end_1330=matched_diff(f.w1330, nf.w1330, "window ends 1:30pm"),
                      no_rf=matched_diff(f.r_norf, nf.r_norf, "no rf subtraction"))
say(f"mean rf deducted per window: {f.rf.mean()*B:.2f} bps")

# Outlier-resistant location --------------------------------------------------------------------------------
y = f.rb.values; tm = stats.trim_mean(y, 0.1)
k = int((y > 0).sum()); share_nf = float((nf.r > 0).mean())
pb = stats.binomtest(k, len(y), share_nf, alternative="greater").pvalue
say(f"\noutlier-resistant: median {np.median(y):.1f} bps, 10% trimmed mean {tm:.1f}; positive {k}/{len(y)} = {k/len(y):.2f} "
    f"vs {share_nf:.2f} on non-meeting days (binomial p={pb:.3f})")
out["robust_location"] = dict(median=float(np.median(y)), trimmed_mean_10=float(tm), share_positive=k / len(y),
                              share_positive_nonmeeting=share_nf, binomial_p=float(pb))

# 8. As a trade ------------------------------------------------------------------------------------------
say("\n== 8. As a trade: long one E-mini from prior 4pm to 1:45pm, eight times a year, net of 1 bp per round trip")
COST = 1.0
pnl = f.r_norf.values * B - COST
cum = np.cumsum(pnl); dd = (cum - np.maximum.accumulate(cum)).min()
byyr = pd.Series(pnl).groupby(f.yr.values).sum()
sr_trade = pnl.mean() / pnl.std(ddof=1)
say(f"net mean {pnl.mean():.1f} bps/trade, sd {pnl.std(ddof=1):.1f}, hit rate {(pnl > 0).mean():.2f}, best {pnl.max():.0f}, worst {pnl.min():.0f}; "
    f"Sharpe per trade {sr_trade:.2f}, x sqrt(8) = {sr_trade*np.sqrt(8):.2f}; max drawdown {dd:.0f} bps (cumulative, in trade units)")
say("net P&L by year (bps on notional): " + ", ".join(f"{int(k)}: {v:.0f}" for k, v in byyr.items()))
say(f"years with positive P&L: {(byyr > 0).sum()}/{len(byyr)}; P&L excluding the two 2020 news days: {pnl[~f.date.isin(two)].sum():.0f} of {pnl.sum():.0f} bps")
out["trade"] = dict(cost_bps=COST, net_mean=float(pnl.mean()), sd=float(pnl.std(ddof=1)), hit_rate=float((pnl > 0).mean()),
                    worst=float(pnl.min()), best=float(pnl.max()), sharpe_trade=float(sr_trade), sharpe_annual=float(sr_trade * np.sqrt(8)),
                    max_drawdown=float(dd), pnl_by_year={int(k): float(v) for k, v in byyr.items()}, total=float(pnl.sum()),
                    total_excl_2020_news=float(pnl[~f.date.isin(two)].sum()))
say("caveats: fills assumed at the last trade at each clock time; no slippage beyond one tick; 2020-26 only, the same rule "
    "earned about 3 bps a trade gross in 2010-19.")

# LaTeX table for the paper (exploratory section) -----------------------------------------------------------
P = out["placebo"]; N = out["news"]
def r3(x): return f"{x:.3f}"
rows = [
    ("Fed $-$ average of 5 nearest-VIX days, all", P["all"]),
    ("\\quad anxious meetings", P["anxious"]),
    ("\\quad excluding 2020", P["excl_2020"]),
    ("Overnight part (4pm to 9:45am)", out["split"]["overnight"]),
    ("Intraday part (9:45am to 1:45pm)", out["split"]["intraday"]),
    ("Fed $-$ same-weekday, nearest-VIX days", out["weekday"]),
    ("Window ending 1:30pm", out["measure"]["end_1330"]),
    ("No risk-free subtraction", out["measure"]["no_rf"]),
    ("After the statement (1:45pm to 4pm)", out["post"]),
]
tex = ["\\begin{tabular}{lrrrr}\\toprule", " & Diff.\\ (bps) & Cluster s.e. & Wild $p$ & Year-level $p$ \\\\ \\midrule"]
for lab, d in rows:
    tex.append(f"{lab} & {d['diff']:.1f} & {d['cluster_se']:.1f} & {r3(d['wild_p'])} & {r3(d['year_p'])} \\\\")
tex.append("\\bottomrule\\end{tabular}")
open("paper/figures/tab_t14a.tex", "w").write("\n".join(tex) + "\n")
tb = ["\\begin{tabular}{lrrrr}\\toprule",
      "Sample & $n$ & Mean (bps) & Anxious premium (wild $p$) & VIX slope (wild $p$) \\\\ \\midrule"]
for lab, d in [("All meetings (frozen sample)", N["all"]), ("Excl.\\ 2020-04-29, 2020-11-05", N["excl_2020_news"]),
               ("Excl.\\ also 2021-01-27", N["excl_all_news"])]:
    tb.append(f"{lab} & {d['n']} & {d['mean']:.1f} & {d['anx_premium']:.1f} ({r3(d['anx_premium_wild_p'])}) & "
              f"{d['vix_slope']:.2f} ({r3(d['vix_slope_wild_p'])}) \\\\")
tb.append("\\bottomrule\\end{tabular}")
open("paper/figures/tab_t14b.tex", "w").write("\n".join(tb) + "\n")

open("output/T14_exploratory_robustness.txt", "w").write("\n".join(L) + "\n")
json.dump(out, open("output/tables/exploratory_robustness.json", "w"), indent=1, default=float)
f[["date", "r", "vix_lag", "anx", "yr", "match_avg", "d"]].to_csv("output/tables/T14_meetings_matched.csv", index=False)
