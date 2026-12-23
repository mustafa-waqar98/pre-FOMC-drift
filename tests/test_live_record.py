"""Live record (code/17): run the download path end to end against a fake Databento client and check that a
window spanning a contract switch is priced on one contract. No API key or network needed."""
import importlib.util, shutil, tempfile
from pathlib import Path

import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
s = importlib.util.spec_from_file_location("lr", ROOT / "code" / "17_live_record.py")
lr = importlib.util.module_from_spec(s); s.loader.exec_module(lr)

GAP = 70.0                       # the next contract trades 70 points above the old one
SWITCH = pd.Timestamp("2026-12-09")


def minute_bars(start, end):
    days = pd.bdate_range("2026-10-24", "2026-12-11")
    rows = []
    for i, d in enumerate(days):
        base = 7000 + 5 * i
        ts = pd.date_range(d + pd.Timedelta(hours=9), d + pd.Timedelta(hours=16, minutes=59), freq="1min", tz=lr.ET)
        px = base + np.arange(len(ts)) * 0.01
        rows.append(pd.DataFrame({"close": px, "day": d}, index=ts.tz_convert("UTC")))
    df = pd.concat(rows)
    return df[(df.index >= start) & (df.index < end)]


class Store:
    def __init__(self, df): self.df = df
    def to_df(self): return self.df


class Fake:
    class metadata:
        @staticmethod
        def get_dataset_range(dataset): return {"start": "2010-06-06T00:00:00Z", "end": "2026-12-11T00:00:00Z"}

    class timeseries:
        @staticmethod
        def get_range(dataset, symbols, stype_in, schema, start, end):
            df = minute_bars(pd.Timestamp(start), pd.Timestamp(end))
            if stype_in == "instrument_id":            # one contract throughout: the new one
                out = df[["close"]].assign(close=df.close + GAP, instrument_id=symbols[0])
            else:                                      # most-traded contract: switches on SWITCH
                new = df.day >= SWITCH
                out = df[["close"]].assign(close=np.where(new, df.close + GAP, df.close), instrument_id=np.where(new, 2, 1))
            return Store(out)


def test_download_and_same_contract():
    tmp = Path(tempfile.mkdtemp())
    try:
        (tmp / "live").mkdir(); (tmp / "out").mkdir()
        shutil.copy(ROOT / "data" / "live" / "meetings.csv", tmp / "live" / "meetings.csv")
        lr.LIVE, lr.OUT = tmp / "live", tmp / "out"
        lr.db_client = lambda: Fake()
        lr.fetch_vix = lambda: pd.DataFrame({"date": pd.bdate_range("2026-09-01", "2026-12-11"), "vix": 18.0, "source": "test"})
        meetings = lr.load_meetings()
        meetings = meetings[meetings.date <= "2026-12-31"]      # keep the test fixed as time passes
        todo = lr.due(meetings, lr.OUT / "live_record.csv")
        assert [d.strftime("%Y-%m-%d") for d in todo] == ["2026-10-28", "2026-12-09"], todo
        lr.download(meetings, todo)
        fix = pd.read_csv(lr.LIVE / "same_contract.csv", parse_dates=["date"]).set_index("date")
        assert list(fix.index) == [SWITCH] and fix.iid.iloc[0] == 2
        rec, info = lr.record(meetings, lr.load_grid(), lr.load_vix(), fix)
        r = rec.set_index("date")
        assert r.loc["2026-10-28", "status"] == "recorded" and r.loc["2026-12-09", "status"] == "recorded"
        assert r.loc["2026-12-09", "same_contract_fix"] == 1
        # the true window return on one contract (prior 4pm to 1:45pm), and the jump it must not contain
        bars = minute_bars(pd.Timestamp("2026-12-08 09:00", tz=lr.ET).tz_convert("UTC"), pd.Timestamp("2026-12-09 17:00", tz=lr.ET).tz_convert("UTC"))
        et = bars.index.tz_convert(lr.ET)
        prev = bars.close[(et.strftime("%Y-%m-%d") == "2026-12-08") & (et.strftime("%H:%M") == "15:59")].iloc[0]
        end = bars.close[(et.strftime("%Y-%m-%d") == "2026-12-09") & (et.strftime("%H:%M") == "13:44")].iloc[0]
        want = np.log((end + GAP) / (prev + GAP)) * 1e4
        got = r.loc["2026-12-09", "window_bp"]
        assert abs(got - want) < 0.06, (got, want)
        naive = np.log((end + GAP) / prev) * 1e4
        assert naive - got > 50, "the contract switch should have been removed"
        # nothing due afterwards: a second run downloads nothing
        rec.to_csv(lr.OUT / "live_record.csv", index=False)
        assert lr.due(meetings, lr.OUT / "live_record.csv") == []
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    test_download_and_same_contract(); print("ok")
