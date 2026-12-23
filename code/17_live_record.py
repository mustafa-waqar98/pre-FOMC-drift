"""Live record: scheduled FOMC meetings after the frozen holdout (October 2026 on).

This is NOT part of the frozen test. It applies the same window to each new meeting so the site can show
whether the drift keeps going. One change from the frozen measurement: every window is priced on ONE
futures contract. The frozen panel follows the most-traded contract, so a window that starts on the old
contract and ends on the new one counts the price gap between them as a return (see docs/ROLL_ISSUE.md).
Here, when that happens, both prices are re-pulled for the contract traded at the end of the window.

Definitions (same as the frozen run unless noted):
  window     prior 4pm close to 1:45pm (statement at 2:00pm), log return, in bp. No risk-free deduction:
             a futures return is already an excess return (the deduction averaged about 1bp in 2020-26).
  overnight  prior 4pm close to 9:45am; morning 9:45am to 1:45pm; after 1:45pm to 4pm.
  state      VIX close five trading days before; anxious if above 15.07 (the frozen 2010-19 median).
  matched    average window return of the 5 ordinary days since 2020 with the nearest VIX state,
             using only ordinary days whose window stays on one contract.

Run:
  export DATABENTO_API_KEY=...            never put the key in the repo
  python3 -I code/17_live_record.py        download what is missing, then rebuild the record
  python3 -I code/17_live_record.py --offline   rebuild from files already saved (no downloads)
Writes data/live/*.csv (downloaded inputs) and output/tables/live_record.{csv,json}.
It downloads nothing unless a meeting has passed that is not yet recorded.
"""
import argparse, datetime as dt, importlib.util, io, json, os, sys, urllib.request
from pathlib import Path

import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "data" / "live"
RAW = ROOT / "data" / "raw"
OUT = ROOT / "output" / "tables"
THR, K, B = 15.07, 5, 1e4
KEY = ["0945", "1200", "1330", "1345", "1400", "1415", "1430", "1545", "1600"]
POOL_START = "2020-01-01"
ET = "America/New_York"


def _load(n, f):
    s = importlib.util.spec_from_file_location(n, f); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


es = _load("es", ROOT / "code" / "databento" / "01_es_grid.py")
bp = _load("bp", ROOT / "code" / "03_build_panel.py")


# ------------------------------------------------------------------------------------------------ inputs
def read_csv(path, **kw):
    return pd.read_csv(path, **kw) if Path(path).exists() else None


def load_meetings():
    m = pd.read_csv(LIVE / "meetings.csv", dtype={"date": str, "statement_et": str, "note": str}).fillna("")
    m["date"] = pd.to_datetime(m["date"])
    return m


def load_grid():
    parts = [pd.read_csv(f, dtype={"date": str}) for f in sorted((RAW / "es_grid" / "holdout").glob("*.csv"))]
    live = read_csv(LIVE / "es_grid_live.csv", dtype={"date": str})
    if live is not None:
        parts.append(live)
    g = pd.concat(parts, ignore_index=True)
    g["date"] = pd.to_datetime(g["date"])
    g = g.drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)
    return g


def load_vix():
    v = pd.read_csv(RAW / "daily_series" / "holdout" / "cboe_vix.csv")[["date", "vix"]]
    live = read_csv(LIVE / "vix.csv")
    if live is not None:
        v = pd.concat([v, live[["date", "vix"]]], ignore_index=True)
    v["date"] = pd.to_datetime(v["date"])
    return v.drop_duplicates("date", keep="first").sort_values("date")


def all_fomc_dates(meetings):
    f = pd.read_csv(RAW / "fomc_meetings_raw.csv")
    return set(pd.to_datetime(f["decision_date"])) | set(meetings["date"])


# ------------------------------------------------------------------------------------------------ downloads
def db_client():
    key = os.environ.get("DATABENTO_API_KEY")
    if not key:
        sys.exit("DATABENTO_API_KEY is not set (locally: export it; on GitHub: add it as a repository secret)")
    import databento as db
    return db.Historical(key)


def data_end(c):
    return pd.Timestamp(str(c.metadata.get_dataset_range(dataset=es.DATASET)["end"])).tz_convert("UTC")


def fetch_grid(c, start_date, end_utc):
    """ES front contract (by volume) one-minute bars from start_date (ET) to end_utc, as a grid."""
    s = pd.Timestamp(start_date, tz=ET).tz_convert("UTC")
    if s >= end_utc:
        return None
    store = c.timeseries.get_range(dataset=es.DATASET, symbols=[es.SYMBOL], stype_in=es.STYPE, schema=es.SCHEMA,
                                   start=s, end=end_utc)
    df = store.to_df()
    if not len(df):
        return None
    g = es.build_grid(df)
    # keep whole days only, so a day cut off by the end of the available data is fetched again next time
    cut = end_utc.tz_convert(ET)
    last_full = cut.normalize() if cut.hour >= 17 else cut.normalize() - pd.Timedelta(days=1)
    return g[pd.to_datetime(g["date"]) <= last_full.tz_localize(None)]


def fetch_same_contract(c, iid, prev_date, date):
    """Both days' bars for one contract (by instrument id), as a grid."""
    s = pd.Timestamp(prev_date.strftime("%Y-%m-%d") + " 09:00", tz=ET).tz_convert("UTC")
    e = pd.Timestamp(date.strftime("%Y-%m-%d") + " 16:05", tz=ET).tz_convert("UTC")
    store = c.timeseries.get_range(dataset=es.DATASET, symbols=[int(iid)], stype_in="instrument_id", schema=es.SCHEMA,
                                   start=s, end=e)
    g = es.build_grid(store.to_df())
    g["date"] = pd.to_datetime(g["date"])
    return g.set_index("date")


def fetch_vix():
    """Daily VIX close: CBOE's own history file, FRED as a fallback."""
    try:
        raw = urllib.request.urlopen("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv", timeout=60).read()
        v = pd.read_csv(io.BytesIO(raw))
        v = pd.DataFrame({"date": pd.to_datetime(v["DATE"], format="%m/%d/%Y"), "vix": v["CLOSE"], "source": "cboe"})
    except Exception as err:
        print("CBOE VIX failed (%s), trying FRED" % err)
        raw = urllib.request.urlopen("https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS", timeout=60).read()
        v = pd.read_csv(io.BytesIO(raw), na_values=".")
        v = pd.DataFrame({"date": pd.to_datetime(v.iloc[:, 0]), "vix": v.iloc[:, 1], "source": "fred"}).dropna()
    return v


# ------------------------------------------------------------------------------------------------ the record
def build_panel(grid, vix, fomc):
    p = bp.flag_grid(grid).merge(vix[["date", "vix"]], on="date", how="left").sort_values("date").reset_index(drop=True)
    p["valid"] = ((p.half_day == 0) & (p.missing_trade == 0) & p.vix.notna()).astype(int)
    prev = p.px_1600.shift(1)
    p["prev_iid"] = p.iid_1600.shift(1)
    p["prev_date"] = p.date.shift(1)
    p["r"] = np.log(p.px_1345 / prev) * B
    p["ovn"] = np.log(p.px_0945 / prev) * B
    p["morn"] = np.log(p.px_1345 / p.px_0945) * B
    p["post"] = np.log(p.px_1600 / p.px_1345) * B
    p["vix_lag"] = p.vix.ffill().shift(5)
    p["switch"] = (p.iid_1345 != p.prev_iid) | (p.iid_0945 != p.prev_iid)
    p["ok"] = (p.valid == 1) & (p.valid.shift(1, fill_value=0) == 1) & p.r.notna() & p.vix_lag.notna()
    p["fomc"] = p.date.isin(fomc)
    return p


def apply_same_contract(row, fix):
    """Replace a window's prices with the same-contract prices for that date, if saved."""
    if fix is None or row.date not in fix.index:
        return None
    x = fix.loc[row.date]
    return dict(r=np.log(x.px_1345 / x.prev_px_1600) * B, ovn=np.log(x.px_0945 / x.prev_px_1600) * B,
                morn=np.log(x.px_1345 / x.px_0945) * B, post=np.log(x.px_1600 / x.px_1345) * B)


def record(meetings, grid, vix, fix):
    fomc = all_fomc_dates(meetings)
    p = build_panel(grid, vix, fomc)
    pool = p[p.ok & ~p.fomc & ~p.switch & (p.date >= POOL_START)]
    pr, pv = pool.r.values, pool.vix_lag.values
    last = p.loc[p.px_1345.notna(), "date"].max()
    today = pd.Timestamp.now(tz=ET).tz_localize(None).normalize()
    rows = []
    for m in meetings.itertuples():
        base = dict(date=m.date.strftime("%Y-%m-%d"), decision=int(m.decision), note=m.note)
        if m.date > today:
            rows.append(dict(base, status="upcoming")); continue
        hit = p[p.date == m.date]
        if hit.empty or m.date > last or pd.isna(hit.iloc[0].vix_lag) or pd.isna(hit.iloc[0].vix):
            rows.append(dict(base, status="awaiting data")); continue
        r = hit.iloc[0]
        vals = dict(r=r.r, ovn=r.ovn, morn=r.morn, post=r.post)
        same = False
        if r.switch:
            fixed = apply_same_contract(r, fix)
            if fixed is None:
                rows.append(dict(base, status="awaiting same-contract prices")); continue
            vals, same = fixed, True
        elif not r.ok:
            rows.append(dict(base, status="no valid window (half day or missing prints)")); continue
        near = np.argsort(np.abs(pv - r.vix_lag))[:K]
        matched = float(pr[near].mean())
        rows.append(dict(base, status="recorded" if m.decision else "no decision (placebo)",
                         window_bp=round(vals["r"], 1), overnight_bp=round(vals["ovn"], 1), morning_bp=round(vals["morn"], 1),
                         after_bp=round(vals["post"], 1), vix_lag=round(float(r.vix_lag), 2), anxious=int(r.vix_lag > THR),
                         matched_bp=round(matched, 1), diff_bp=round(vals["r"] - matched, 1), same_contract_fix=int(same)))
    rec = pd.DataFrame(rows)
    return rec, dict(last_price_date=last.strftime("%Y-%m-%d"), pool_days=int(len(pool)),
                     pool_start=POOL_START, pool_mean_bp=round(float(pr.mean()), 1))


def summarise(rec, info):
    done = rec[rec.status == "recorded"] if "status" in rec else rec.iloc[:0]
    nxt = rec[(rec.status == "upcoming") & (rec.decision == 1)]
    s = dict(info, updated=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
             n_recorded=int(len(done)), next_meeting=nxt.date.iloc[0] if len(nxt) else None,
             pending=rec[rec.status.str.startswith("awaiting")].date.tolist())
    if len(done):
        s.update(mean_window_bp=round(float(done.window_bp.mean()), 1), mean_diff_bp=round(float(done.diff_bp.mean()), 1),
                 positive=int((done.window_bp > 0).sum()), mean_overnight_bp=round(float(done.overnight_bp.mean()), 1),
                 mean_after_bp=round(float(done.after_bp.mean()), 1))
    s["meetings"] = json.loads(rec.to_json(orient="records"))
    return s


# ------------------------------------------------------------------------------------------------ main
def due(meetings, rec_path):
    """Decision or placebo meetings that have passed and are not yet recorded."""
    today = pd.Timestamp.now(tz=ET).tz_localize(None).normalize()
    done = set()
    old = read_csv(rec_path)
    if old is not None and "status" in old:
        done = set(old.loc[old.status.isin(["recorded", "no decision (placebo)"]), "date"])
    return [d for d in meetings.date if d <= today and d.strftime("%Y-%m-%d") not in done]


def download(meetings, todo):
    c = db_client()
    end = data_end(c)
    grid = load_grid()
    start = (grid.date.max() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    print("prices: downloading %s to %s" % (start, end))
    new = fetch_grid(c, start, end)
    if new is not None:
        new = new[new["date"] >= start]
        old = read_csv(LIVE / "es_grid_live.csv", dtype={"date": str})
        out = pd.concat([old, new], ignore_index=True) if old is not None else new
        out.drop_duplicates("date", keep="last").to_csv(LIVE / "es_grid_live.csv", index=False)
        print("prices: %d new days" % len(new))
    v = fetch_vix()
    first = load_vix_holdout_end()
    v[v.date > first].assign(date=lambda d: d.date.dt.strftime("%Y-%m-%d")).to_csv(LIVE / "vix.csv", index=False)
    print("vix: saved through %s" % v.date.max().date())
    # same-contract prices for meeting windows that span a contract switch
    p = build_panel(load_grid(), load_vix(), all_fomc_dates(meetings))
    fix = read_csv(LIVE / "same_contract.csv", parse_dates=["date"])
    have = set(fix.date) if fix is not None else set()
    add = []
    for d in todo:
        r = p[p.date == d]
        if r.empty or not bool(r.iloc[0].switch) or d in have:
            continue
        r = r.iloc[0]
        g = fetch_same_contract(c, r.iid_1345, r.prev_date, d)
        if r.prev_date in g.index and d in g.index:
            add.append(dict(date=d, iid=int(r.iid_1345), prev_date=r.prev_date, prev_px_1600=g.loc[r.prev_date, "px_1600"],
                            px_0945=g.loc[d, "px_0945"], px_1345=g.loc[d, "px_1345"], px_1600=g.loc[d, "px_1600"]))
            print("same contract: %s priced on instrument %d" % (d.date(), r.iid_1345))
    if add:
        out = pd.concat([fix, pd.DataFrame(add)], ignore_index=True) if fix is not None else pd.DataFrame(add)
        out.to_csv(LIVE / "same_contract.csv", index=False, date_format="%Y-%m-%d")


def load_vix_holdout_end():
    return pd.to_datetime(pd.read_csv(RAW / "daily_series" / "holdout" / "cboe_vix.csv")["date"]).max()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="rebuild from saved files, download nothing")
    a = ap.parse_args()
    meetings = load_meetings()
    rec_path = OUT / "live_record.csv"
    old = rec_path.read_text() if rec_path.exists() else ""
    todo = due(meetings, rec_path)
    if todo and not a.offline and not os.environ.get("DATABENTO_API_KEY"):
        print("::warning::DATABENTO_API_KEY is not set, so new meetings were not downloaded. "
              "Add it under Settings > Secrets and variables > Actions.")
    elif todo and not a.offline:
        print("meetings to record:", [d.strftime("%Y-%m-%d") for d in todo])
        download(meetings, todo)
    elif not todo:
        print("nothing new to record")
    fix = read_csv(LIVE / "same_contract.csv", parse_dates=["date"])
    fix = fix.set_index("date") if fix is not None else None
    rec, info = record(meetings, load_grid(), load_vix(), fix)
    OUT.mkdir(parents=True, exist_ok=True)
    rec.to_csv(rec_path, index=False)
    changed = rec_path.read_text() != old
    json.dump(summarise(rec, info), open(OUT / "live_record.json", "w"), indent=1)
    print(rec.to_string(index=False))
    print("record changed:", changed)
    if os.environ.get("GITHUB_OUTPUT"):
        open(os.environ["GITHUB_OUTPUT"], "a").write("changed=%s\n" % str(changed).lower())


if __name__ == "__main__":
    main()
