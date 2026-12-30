"""Exploratory (post-hoc). Every holdout number on the site and README, recomputed on same-contract prices.

code/18_roll_fix.py re-priced the 25 holdout windows (11 meetings, 14 ordinary days) that span a futures
contract switch and re-ran the main numbers. This script applies the same saved prices
(data/roll_fix/same_contract_holdout.csv) to the rest: the news-day, weekday, overnight, reversal, window-end,
trade, macro-release and pooled checks of code/13, code/14 and code/15. The formulas, seeds, window, threshold
and matching rule are the ones used there. No download is needed.

It runs everything twice. First on the original prices, where it must reproduce the saved outputs of 13, 14 and
15 (it stops if it does not). Then on the corrected prices. The frozen outputs are not touched.

Only the 4pm starting price changes: in every affected window the switch happens at the start of the trading
day, so the prices from 9:45am to 4pm on the day itself already come from one contract.

Not corrected: two of the 77 development meetings (2012-03-13, 2018-06-13) also span a switch and no
same-contract price is saved for them. The effect of leaving them out is reported.

Run: python3 -I code/19_corrected_robustness.py
"""
import ast, importlib.util, json, os
from pathlib import Path

import numpy as np, pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)


def _load(n, f):
    s = importlib.util.spec_from_file_location(n, f); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


bp, est = _load("bp", "code/03_build_panel.py"), _load("est", "code/04_estimation.py")
THR, B, K, COST = 15.07, 1e4, 5, 1.0
TWO = pd.to_datetime(["2020-04-29", "2020-11-05"])
THREE = pd.to_datetime(["2020-04-29", "2020-11-05", "2021-01-27"])


def panel(corrected):
    p = bp.build(".", allow_holdout=True).sort_values("date").reset_index(drop=True)
    p["start"], prev_iid = p.px_1600.shift(1), p.iid_1600.shift(1)
    p["switch"] = ((p.iid_1345 != prev_iid) | (p.iid_0945 != prev_iid)).astype(int)
    if corrected:
        fx = pd.read_csv("data/roll_fix/same_contract_holdout.csv", parse_dates=["date"]).set_index("date")
        m = p.date.isin(fx.index)
        q = fx.loc[p.date[m]]
        # the saved prices must belong to the contract traded all through the day, and match the panel's own prints
        assert (p.iid_0945[m].values == q.iid.values).all() and (p.iid_1600[m].values == q.iid.values).all()
        assert (p.px_1345[m].values == q.px_1345.values).all() and (p.px_0945[m].values == q.px_0945.values).all()
        p.loc[m, "start"] = q.prev_px_1600.values
    p["r_norf"] = np.log(p.px_1345 / p.start)
    p["r"] = p.r_norf - p.rf
    p["ovn"], p["intra"] = np.log(p.px_0945 / p.start), np.log(p.px_1345 / p.px_0945)
    p["w1330"], p["post"] = np.log(p.px_1330 / p.start), np.log(p.px_1600 / p.px_1345)
    p["vix_lag"] = p.vix.ffill().shift(5)
    p["ok"] = (p.valid == 1) & (p.valid.shift(1, fill_value=0) == 1) & p.r.notna() & p.vix_lag.notna()
    p["anx"], p["yr"], p["rb"] = (p.vix_lag > THR).astype(int), p.date.dt.year, p.r * B
    h = p[(p.date >= "2020-01-01") & p.ok]
    # ordinary days 2010-19 by state, for the site's first chart (window ends at 2:00pm before March 2013, Amendment A1)
    e = p[(p.date >= "2010-06-01") & (p.date < "2020-01-01") & p.ok & (p.fomc == 0)]
    z = (np.log(np.where(e.date >= pd.Timestamp("2013-03-01"), e.px_1345, e.px_1400) / e.start) - e.rf) * B
    h.attrs["dev_ordinary"] = {int(k): float(v) for k, v in z.groupby(e.anx).mean().items()}
    if corrected:
        assert h.date[h.switch == 1].isin(fx.index).all(), "a window that spans a switch has no same-contract price"
    return h


def infer(d, cl):
    """Mean of d: CR1 by year, wild cluster bootstrap, t-test on yearly means (code/14 diff_inference)."""
    d, cl = np.asarray(d, float), np.asarray(cl)
    X = np.ones((len(d), 1)); _, se, _ = est.ols_cluster(d, X, cl)
    ym = pd.Series(d).groupby(cl).mean(); G = len(ym); ty = ym.mean() / (ym.std(ddof=1) / np.sqrt(G))
    return dict(n=len(d), diff=float(d.mean()), cluster_se=float(se[0]), wild_p=float(est.wild_cluster_bootstrap_p(d, X, cl, 0, B=999, seed=3)),
                year_t=float(ty), year_p=float(2 * stats.t.sf(abs(ty), G - 1)))


def spec(g):
    """Primary and secondary specification (code/08, code/14 spec_block)."""
    y, cl = g.rb.values, g.yr.values
    X = est.design(g.anx.values); b, se, _ = est.ols_cluster(y, X, cl)
    pa, sa = est.premium_anxious(y, g.anx.values, cl)
    Xa = np.column_stack([np.ones(len(g)), 1 - g.anx.values])
    Xc = np.column_stack([np.ones(len(g)), g.vix_lag.values]); bc, sc, _ = est.ols_cluster(y, Xc, cl)
    q = stats.t.ppf(.975, len(np.unique(cl)) - 1)
    return dict(n=len(g), mean=float(y.mean()), sd=float(y.std(ddof=1)), calm=float(b[0]), b=float(b[1]), b_se=float(se[1]),
                b_wild_p=float(est.wild_cluster_bootstrap_p(y, X, cl, 1, B=999, seed=1)), b_ci95=[float(b[1] - q * se[1]), float(b[1] + q * se[1])],
                anx_premium=pa, anx_premium_se=sa, anx_premium_wild_p=float(est.wild_cluster_bootstrap_p(y, Xa, cl, 0, B=999, seed=1)),
                anx_ci95=[pa - q * sa, pa + q * sa], vix_slope=float(bc[1]), vix_slope_se=float(sc[1]),
                vix_slope_wild_p=float(est.wild_cluster_bootstrap_p(y, Xc, cl, 1, B=999, seed=2)), placebo_diff=float(g.d.mean()))


def run(corrected):
    h = panel(corrected)
    rel = pd.read_csv("output/tables/T15_meetings_releases.csv", parse_dates=["date"])
    f, nf = h[h.fomc == 1].copy(), h[h.fomc == 0].copy()
    f["frozen_rb"] = pd.read_csv("output/tables/T08_meetings.csv").r.values * B
    assert (f.date.values == rel.date.values).all()
    f["rels"], f["macro1"] = rel.rels.values, rel.macro1.values
    nr, nv = nf.rb.values, nf.vix_lag.values
    near = [np.argsort(np.abs(nv - v))[:K] for v in f.vix_lag]

    def matched(col):
        z = nf[col].values * B
        return np.array([z[i].mean() for i in near])
    f["match_avg"] = matched("r"); f["d"] = f.rb - f.match_avg
    o = {}

    # code/14, section 1: placebo
    rng = np.random.default_rng(0)
    draws = np.array([f.rb.mean() - np.mean([nr[rng.choice(i)] for i in near]) for _ in range(1000)])
    q5, q50, q95 = np.percentile(draws, [5, 50, 95])
    loo = {int(y): float(f.d[f.yr != y].mean()) for y in sorted(f.yr.unique())}
    A, C, X20 = f[f.anx == 1], f[f.anx == 0], f[f.yr > 2020]
    o["placebo"] = dict(draws_p5=float(q5), draws_median=float(q50), draws_p95=float(q95), all=infer(f.d, f.yr), anxious=infer(A.d, A.yr),
                        calm=infer(C.d, C.yr), excl_2020=infer(X20.d, X20.yr), leave_one_year_out=loo,
                        by_year={int(k): float(v) for k, v in f.groupby("yr").d.mean().items()})
    fp = est.permutation_placebo
    o["frozen_style_draw"] = {k: fp(g.rb.values, g.vix_lag.values, nr, nv, B=2000, seed=2) for k, g in [("all", f), ("anxious", A), ("calm", C)]}

    # sections 2 and 3: news days, calm cell
    o["news"] = dict(all=spec(f), excl_2020_news=spec(f[~f.date.isin(TWO)]), excl_all_news=spec(f[~f.date.isin(THREE)]))
    hc = C.rb.std(ddof=1) / np.sqrt(len(C)); q = stats.t.ppf(.975, len(C) - 1) * hc
    o["calm"] = dict(n=len(C), years=int(C.yr.nunique()), mean=float(C.rb.mean()), robust_se=float(hc), ci95=[float(C.rb.mean() - q), float(C.rb.mean() + q)])
    o["ladder"] = [dict(cut=t, all=float(g.rb.mean()), n=len(g), ex=float(g2.rb.mean()), nx=len(g2)) for t in (THR, 18, 20, 25)
                   for g in [f[f.vix_lag > t]] for g2 in [g[~g.date.isin(TWO)]]]
    o["state_ordinary"] = {int(k): float(v) for k, v in nf.groupby("anx").rb.mean().items()}
    o["ordinary_mean"] = float(nr.mean())

    # sections 4 to 7: parts of the window, weekday, reversal, measurement
    part = lambda c: infer(f[c].values * B - matched(c), f.yr)
    o["split"] = dict(overnight=part("ovn"), intraday=part("intra")); o["post"] = part("post")
    o["measure"] = dict(end_1330=part("w1330"), no_rf=part("r_norf"))
    wd = nf.date.dt.dayofweek.values; same = [wd == d.dayofweek for d in f.date]
    mw = np.array([nr[s][np.argsort(np.abs(nv[s] - v))[:K]].mean() for s, v in zip(same, f.vix_lag)])
    o["weekday"] = infer(f.rb.values - mw, f.yr); o["wednesday_ordinary"] = float(nr[wd == 2].mean())
    y = f.rb.values
    o["location"] = dict(median=float(np.median(y)), trimmed_mean_10=float(stats.trim_mean(y, .1)), positive=int((y > 0).sum()),
                         share_positive_ordinary=float((nr > 0).mean()))

    # section 8: as a trade
    pnl = pd.Series(f.r_norf.values * B - COST, index=f.date); cum = pnl.cumsum(); by = pnl.groupby(f.yr.values).sum(); sr = pnl.mean() / pnl.std(ddof=1)
    o["trade"] = dict(cost_bps=COST, net_mean=float(pnl.mean()), sd=float(pnl.std(ddof=1)), hit_rate=float((pnl > 0).mean()), wins=int((pnl > 0).sum()),
                      worst=float(pnl.min()), worst_date=str(pnl.idxmin().date()), best=float(pnl.max()), sharpe_trade=float(sr), sharpe_annual=float(sr * np.sqrt(8)),
                      max_drawdown=float((cum - cum.cummax()).min()), pnl_by_year={int(k): float(v) for k, v in by.items()}, total=float(pnl.sum()),
                      total_excl_2020_news=float(pnl[~pnl.index.isin(TWO)].sum()))
    f["net"] = pnl.values

    # code/15: other scheduled releases. Release status of ordinary days is rebuilt with the same calendar rules.
    nf["macro1"] = release_flag(nf.date); assert (release_flag(f.date) == f.macro1.values).all()
    Xm = np.column_stack([np.ones(len(nf)), nf.macro1.values]); bm, sm, _ = est.ols_cluster(nr, Xm, nf.yr.values)
    mm = nf.macro1.values
    d_rel = f.rb.values - np.array([nr[mm == m][np.argsort(np.abs(nv[mm == m] - v))[:K]].mean() for v, m in zip(f.vix_lag, f.macro1)])
    w = f.macro1.values == 1
    o["macro"] = dict(n_with=int(w.sum()), fed_with=float(y[w].mean()), fed_without=float(y[~w].mean()),
                      ordinary=dict(with_release=float(nr[mm == 1].mean()), without=float(nr[mm == 0].mean()), diff=float(bm[1]), se=float(sm[1]),
                                    wild_p=float(est.wild_cluster_bootstrap_p(nr, Xm, nf.yr.values, 1, B=999, seed=4))),
                      same_status=dict(all=infer(d_rel, f.yr), clean=infer(d_rel[~w], f.yr[~w]), with_release=infer(d_rel[w], f.yr[w])))

    # code/13: pooled with the development meetings (release times corrected, Amendment A1)
    dv = pd.read_csv("output/tables/dev_meeting_returns_corrected.csv", parse_dates=["date"])
    def pooled(dv, drop=()):
        P = pd.concat([dv.assign(hold=0), f.loc[~f.date.isin(drop), ["date", "r", "vix_lag", "anx", "yr"]].assign(hold=1)], ignore_index=True); yy = P.r.values * B
        X = est.design(P.anx.values, controls=P.hold.values); b, s, _ = est.ols_cluster(yy, X, P.yr.values)
        Xc = np.column_stack([np.ones(len(P)), P.vix_lag.values, P.hold.values]); bc, sc, _ = est.ols_cluster(yy, Xc, P.yr.values)
        return dict(n=len(P), contrast=float(b[1]), contrast_se=float(s[1]), contrast_wild_p=float(est.wild_cluster_bootstrap_p(yy, X, P.yr.values, 1, B=999, seed=1)),
                    slope=float(bc[1]), slope_se=float(sc[1]), slope_wild_p=float(est.wild_cluster_bootstrap_p(yy, Xc, P.yr.values, 1, B=999, seed=2)))
    DS = pd.to_datetime(["2012-03-13", "2018-06-13"]); d2 = dv[~dv.date.isin(DS)]; assert len(dv) - len(d2) == 2
    o["pooled"] = pooled(dv); o["pooled_without_dev_switch"] = pooled(d2); o["pooled_without_2020_news"] = pooled(dv, TWO)
    o["dev"] = dict(ordinary=h.attrs["dev_ordinary"], mean=float(dv.r.mean() * B), mean_without_switch=float(d2.r.mean() * B),
                    contrast=float((dv.r[dv.anx == 1].mean() - dv.r[dv.anx == 0].mean()) * B),
                    contrast_without_switch=float((d2.r[d2.anx == 1].mean() - d2.r[d2.anx == 0].mean()) * B))
    return f, o


def release_flag(dates):
    """1 if a tier-1 release falls on the date: same calendar and rules as code/15_macro_calendar.py."""
    from pandas.tseries.holiday import USFederalHolidayCalendar
    tier1 = {"CPI", "PPI", "RetailSales", "GDP", "PersonalIncome", "ECI", "ADP", "JOLTS", "TreasuryRefunding"}
    c = pd.read_csv("data/raw/econ_calendar/release_dates.csv", parse_dates=["date"])
    c = c[~((c.release == "GDP") & (c.date.dt.day < 20))]
    bd = pd.Series(pd.bdate_range("2019-12-01", "2026-12-31", freq="C", holidays=USFederalHolidayCalendar().holidays("2019", "2027")))
    k = bd.groupby(bd.dt.to_period("M")).cumcount() + 1
    days = set(c.date[c.release.isin(tier1)]) | set(bd[k.isin([1, 3])])       # ISM manufacturing and services by rule
    return dates.isin(days).astype(int).values


def check(o):
    """On the original prices this script must give the numbers already saved by code/13, 14 and 15."""
    s14, s15, s13 = (json.load(open(f"output/tables/{n}.json")) for n in ("exploratory_robustness", "macro_calendar", "pooled_exploratory"))
    n = 0
    def cmp(a, b, path):
        nonlocal n
        if isinstance(b, dict):
            for k in b:
                ka = k if k in a else (int(k) if k.isdigit() and int(k) in a else None)
                if ka is not None: cmp(a[ka], b[k], path + "/" + k)
        elif isinstance(b, (list, tuple)):
            for i, (x, y) in enumerate(zip(a, b)): cmp(x, y, f"{path}[{i}]")
        elif isinstance(b, (int, float)):
            assert np.isclose(a, b, atol=1e-6), f"{path}: {a} differs from saved {b}"; n += 1
    for k in ("placebo", "news", "calm", "split", "weekday", "post", "measure", "trade"): cmp(o[k], s14[k], k)
    cmp(o["macro"]["ordinary"], s15["ordinary_macro_premium"], "macro"); cmp(o["macro"]["same_status"], s15["fed_vs_same_status"], "same_status")
    for a, b in [("contrast", "pooled_contrast"), ("contrast_se", "pooled_contrast_se"), ("contrast_wild_p", "pooled_contrast_wild_p"), ("slope", "pooled_slope"),
                 ("slope_se", "pooled_slope_se"), ("slope_wild_p", "pooled_slope_wild_p")]: cmp(o["pooled"][a], s13[b], b)
    assert round(o["frozen_style_draw"]["all"][0], 1) == 55.5            # the frozen placebo, code/08
    return n


f0, old = run(False); n = check(old)
f, new = run(True)
t18 = json.load(open("output/tables/roll_fix.json"))
for a, b in [(new["news"]["all"]["mean"], "mean"), (new["placebo"]["all"]["diff"], "matched_diff"), (new["placebo"]["all"]["year_p"], "year_p"),
             (new["placebo"]["all"]["wild_p"], "matched_wild_p"), (new["news"]["all"]["b_wild_p"], "b_wild_p"), (new["news"]["all"]["vix_slope"], "vix_slope")]:
    assert np.isclose(a, t18[b]), b

L = []
def say(s=""): print(s); L.append(s)
say("T19 every holdout check on same-contract prices (post-hoc). 52 meetings, 11 re-priced; 1552 ordinary days, 14 re-priced")
say(f"original prices: {n} saved numbers of code/13, 14, 15 reproduced. corrected prices: agrees with T18")
say(f"\n{'':44s}{'original':>10s}{'corrected':>11s}")
def row(lab, get, fmt="%.1f"): say(f"{lab:44s}{fmt % get(old):>10s}{fmt % get(new):>11s}")
A = lambda k: (lambda o: o["news"]["all"][k])
row("mean window, bp", A("mean")); row("sd per meeting", A("sd")); row("median", lambda o: o["location"]["median"]); row("windows above zero, of 52", lambda o: o["location"]["positive"], "%d")
row("ordinary days, mean", lambda o: o["ordinary_mean"])
row("calm a", A("calm")); row("  robust 95% low", lambda o: o["calm"]["ci95"][0]); row("  robust 95% high", lambda o: o["calm"]["ci95"][1]); row("  robust s.e.", lambda o: o["calm"]["robust_se"])
row("anxious a+b", A("anx_premium")); row("  s.e.", A("anx_premium_se")); row("  wild p", A("anx_premium_wild_p"), "%.3f")
row("anxious minus calm b", A("b")); row("  s.e.", A("b_se")); row("  wild p", A("b_wild_p"), "%.3f"); row("  95% low, t(6)", lambda o: o["news"]["all"]["b_ci95"][0]); row("  95% high, t(6)", lambda o: o["news"]["all"]["b_ci95"][1])
row("VIX slope, bp per point", A("vix_slope"), "%.2f"); row("  s.e.", A("vix_slope_se"), "%.2f"); row("  wild p", A("vix_slope_wild_p"), "%.3f")
for k, lab in [("excl_2020_news", "without the two 2020 news days"), ("excl_all_news", "without all three news days")]:
    say(lab)
    for q, l2, fm in [("mean", "  mean", "%.1f"), ("anx_premium", "  anxious a+b", "%.1f"), ("b", "  anxious minus calm", "%.1f"), ("b_wild_p", "    wild p", "%.3f"), ("vix_slope", "  VIX slope", "%.2f"), ("vix_slope_wild_p", "    wild p", "%.3f"), ("placebo_diff", "  vs same-VIX days", "%.1f")]:
        row(l2, lambda o: o["news"][k][q], fm)
def block(lab, get):
    row(lab, lambda o: get(o)["diff"]); row("  cluster s.e.", lambda o: get(o)["cluster_se"]); row("  wild p", lambda o: get(o)["wild_p"], "%.3f"); row("  year-level p", lambda o: get(o)["year_p"], "%.3f")
say("differences against ordinary days, bp")
for lab, g in [("5 nearest-VIX days, all", lambda o: o["placebo"]["all"]), ("  anxious", lambda o: o["placebo"]["anxious"]), ("  calm", lambda o: o["placebo"]["calm"]), ("  excluding 2020", lambda o: o["placebo"]["excl_2020"]),
               ("overnight part", lambda o: o["split"]["overnight"]), ("morning part", lambda o: o["split"]["intraday"]), ("same weekday and VIX", lambda o: o["weekday"]),
               ("window ends 1:30pm", lambda o: o["measure"]["end_1330"]), ("no rf subtraction", lambda o: o["measure"]["no_rf"]), ("after the statement", lambda o: o["post"]),
               ("same release status and VIX", lambda o: o["macro"]["same_status"]["all"]), ("  meetings with no release", lambda o: o["macro"]["same_status"]["clean"]), ("  meetings with a release", lambda o: o["macro"]["same_status"]["with_release"])]: block(lab, g)
for y in range(2020, 2027): row(f"{y}: gap to same-VIX days", lambda o: o["placebo"]["by_year"][y])
for y in range(2020, 2027): row(f"leave out {y}", lambda o: o["placebo"]["leave_one_year_out"][y])
row("single random match, median of 1,000", lambda o: o["placebo"]["draws_median"]); row("  5th percentile", lambda o: o["placebo"]["draws_p5"]); row("  95th percentile", lambda o: o["placebo"]["draws_p95"])
row("frozen placebo draw (same seed), all", lambda o: o["frozen_style_draw"]["all"][0]); row("  p, meetings as independent", lambda o: o["frozen_style_draw"]["all"][1], "%.3f")
row("ordinary Wednesday windows", lambda o: o["wednesday_ordinary"])
for i, t in enumerate((15.07, 18, 20, 25)):
    row(f"VIX above {t}: mean", lambda o: o["ladder"][i]["all"]); row("  without the two 2020 news days", lambda o: o["ladder"][i]["ex"])
row("Fed windows with a release, mean", lambda o: o["macro"]["fed_with"]); row("Fed windows without, mean", lambda o: o["macro"]["fed_without"])
row("ordinary days: release minus none", lambda o: o["macro"]["ordinary"]["diff"]); row("  wild p", lambda o: o["macro"]["ordinary"]["wild_p"], "%.3f")
say("as a trade, after 1bp")
for k, fm in [("net_mean", "%.1f"), ("sd", "%.1f"), ("hit_rate", "%.2f"), ("sharpe_trade", "%.2f"), ("sharpe_annual", "%.2f"), ("worst", "%.0f"), ("best", "%.0f"), ("max_drawdown", "%.0f"), ("total", "%.0f"), ("total_excl_2020_news", "%.0f")]:
    row("  " + k, lambda o: o["trade"][k], fm)
for y in range(2020, 2027): row(f"  {y}", lambda o: o["trade"]["pnl_by_year"][y], "%.0f")
say("pooled with 2010-19 (129 meetings)")
for k, fm in [("contrast", "%.1f"), ("contrast_wild_p", "%.3f"), ("slope", "%.2f"), ("slope_wild_p", "%.3f")]: row("  " + k, lambda o: o["pooled"][k], fm)
q = new["pooled_without_2020_news"]
say(f"  leaving out the two 2020 news days: contrast {q['contrast']:.1f} (wild p {q['contrast_wild_p']:.3f}), slope {q['slope']:.2f} (wild p {q['slope_wild_p']:.3f})")
q = new["pooled_without_dev_switch"]; d = new["dev"]
say(f"  leaving out the two development meetings that span a switch: contrast {q['contrast']:.1f} (wild p {q['contrast_wild_p']:.3f}), slope {q['slope']:.2f} (wild p {q['slope_wild_p']:.3f})")
say(f"development mean {d['mean']:.1f}, without those two {d['mean_without_switch']:.1f}; anxious minus calm {d['contrast']:.1f}, without them {d['contrast_without_switch']:.1f}")

open("output/T19_corrected_robustness.txt", "w").write("\n".join(L) + "\n")
json.dump(dict(original=old, corrected=new), open("output/tables/corrected_robustness.json", "w"), indent=1, default=float)
f["switch"] = f.switch.astype(int)
f[["date", "rb", "frozen_rb", "switch", "vix_lag", "anx", "yr", "match_avg", "d", "net", "macro1", "rels"]].to_csv("output/tables/T19_meetings_corrected.csv", index=False, date_format="%Y-%m-%d")
