"""Build the project website (site/) from the repo's data and saved outputs.

Static pages, Plotly charts drawn in the browser from data embedded in each page, light and dark mode.
Reads: the panel (built with the frozen builder, holdout included, for descriptive figures only), saved meeting
files and the T14/T15 exploratory outputs. Writes site/*.html. Nothing here re-estimates the frozen test.
Run: python3 -I code/16_site.py
"""
import importlib.util, json, os, ast, datetime as dt
import numpy as np, pandas as pd

REPO = "https://github.com/mustafa-waqar98/pre-FOMC-drift"
PAPER = REPO + "/blob/main/paper/main.pdf"
THR, B = 15.07, 1e4


def _load(n, f):
    s = importlib.util.spec_from_file_location(n, f); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


bp = _load("bp", "code/03_build_panel.py")

# ---------------------------------------------------------------------------------------------- data
p = bp.build(".", allow_holdout=True).sort_values("date").reset_index(drop=True)
end = np.where(p.date >= pd.Timestamp("2013-03-01"), p.px_1345, p.px_1400)
p["rb"] = (np.log(end / p.px_1600.shift(1)) - p.rf) * B
p["vix_lag"] = p.vix.ffill().shift(5)
p["ok"] = (p.valid == 1) & (p.valid.shift(1, fill_value=0) == 1) & p.rb.notna() & p.vix_lag.notna()
nf = p[p.ok & (p.fomc == 0) & (p.date >= "2010-06-01")].copy()
nf["per"] = np.where(nf.date >= "2020-01-01", "ho", "dev"); nf["anx"] = (nf.vix_lag > THR).astype(int)
ordm = nf.groupby(["per", "anx"]).rb.mean().round(1).to_dict()

dev = pd.read_csv("output/tables/dev_meeting_returns_corrected.csv"); dev["rb"] = dev.r * B
ho = pd.read_csv("output/tables/T14_meetings_matched.csv"); ho["rb"] = ho.r * B
rel = pd.read_csv("output/tables/T15_meetings_releases.csv")
ho = ho.merge(rel[["date", "rels", "macro1"]], on="date", how="left")
ho["rels"] = ho.rels.apply(lambda s: [x for x in ast.literal_eval(s) if x not in ("Claims", "Housing", "IndustrialProduction", "DurableGoodsFactoryOrders")])
rf = p.set_index(p.date.dt.strftime("%Y-%m-%d")).rf
ho["net"] = ho.rb + ho.date.map(rf) * B - 1.0
NEWS = {"2020-04-29": "Remdesivir trial results", "2020-11-05": "Post-election rally", "2021-01-27": "GameStop selloff"}
ho["news"] = ho.date.map(NEWS).fillna("")

R = json.load(open("output/tables/exploratory_robustness.json"))
LIVE = json.load(open("output/tables/live_record.json")) if os.path.exists("output/tables/live_record.json") else {"meetings": [], "n_recorded": 0}
M = json.load(open("output/tables/macro_calendar.json"))
T = R["trade"]

def m(x, d=1): return f"{x:+.{d}f}" if x < 0 or True else f"{x:.{d}f}"
def f1(x): return f"{x:.1f}"

st_dev = dev.groupby("anx").rb.agg(["mean", "size"]).round(1)
st_ho = ho.groupby("anx").rb.agg(["mean", "size"]).round(1)
two = ["2020-04-29", "2020-11-05"]
ladder = []
for t in [15.07, 18, 20, 25]:
    a, b = ho[ho.vix_lag > t], ho[(ho.vix_lag > t) & ~ho.date.isin(two)]
    ladder.append(dict(cut=t, all=round(a.rb.mean(), 1), ex=round(b.rb.mean(), 1), n=len(a), nx=len(b)))
yr = ho.groupby("yr").agg(d=("d", "mean"), n=("d", "size")).round(1).reset_index()

DATA = dict(
    state=dict(x=["2010–19<br>Calm", "2010–19<br>Anxious", "2020–26<br>Calm", "2020–26<br>Anxious"],
               fed=[st_dev.loc[0, "mean"], st_dev.loc[1, "mean"], st_ho.loc[0, "mean"], st_ho.loc[1, "mean"]],
               ordy=[ordm[("dev", 0)], ordm[("dev", 1)], ordm[("ho", 0)], ordm[("ho", 1)]],
               n=[int(st_dev.loc[0, "size"]), int(st_dev.loc[1, "size"]), int(st_ho.loc[0, "size"]), int(st_ho.loc[1, "size"])]),
    years=dict(x=[str(y) for y in yr.yr], d=yr.d.tolist(), n=yr.n.tolist(), mean=round(ho.d.mean(), 1)),
    scatter=dict(x=ho.vix_lag.round(2).tolist(), y=ho.rb.round(1).tolist(), date=ho.date.tolist(), news=ho.news.tolist()),
    ladder=ladder,
    forest=[dict(k=k, d=round(v["diff"], 1), se=round(v["cluster_se"], 1), p=round(v["year_p"], 3)) for k, v in [
        ("All meetings", R["placebo"]["all"]), ("Anxious meetings", R["placebo"]["anxious"]), ("Excluding 2020", R["placebo"]["excl_2020"]),
        ("Same weekday as well", R["weekday"]), ("Window ends 1:30pm", R["measure"]["end_1330"]), ("No risk-free subtraction", R["measure"]["no_rf"]),
        ("Matched on release status too", M["fed_vs_same_status"]["all"])]],
    split=[dict(k=k, d=round(v["diff"], 1), se=round(v["cluster_se"], 1)) for k, v in [
        ("Overnight<br>4pm to 9:45am", R["split"]["overnight"]), ("Morning<br>9:45am to 1:45pm", R["split"]["intraday"]),
        ("After the statement<br>1:45pm to 4pm", R["post"])]],
    release=dict(fed=[round(ho.rb[ho.macro1 == 1].mean(), 1), round(ho.rb[ho.macro1 == 0].mean(), 1)],
                 nf=[round(M["ordinary_macro_premium"]["with_release"], 1), round(M["ordinary_macro_premium"]["without"], 1)],
                 n=[int(ho.macro1.sum()), int((ho.macro1 == 0).sum())]),
    pnl=dict(x=ho.date.tolist(), cum=ho.net.cumsum().round(1).tolist(), dd=(ho.net.cumsum() - ho.net.cumsum().cummax()).round(1).tolist(),
             years=list(T["pnl_by_year"].keys()), yv=[round(v) for v in T["pnl_by_year"].values()]),
    live=LIVE,
    draws=dict(p5=round(R["placebo"]["draws_p5"], 1), p50=round(R["placebo"]["draws_median"], 1), p95=round(R["placebo"]["draws_p95"], 1)),
)

# ---------------------------------------------------------------------------------------------- pages
PAGES = [("index", "Overview"), ("evidence", "Evidence"), ("uncertainty", "Uncertainty"), ("robustness", "Robustness"),
         ("trading", "Trading"), ("meetings", "Meetings"), ("live", "Live record"), ("methods", "Methods")]
P = R["placebo"]
TAPE = [("HOLDOUT", "52 meetings, 2020–26"), ("MEAN WINDOW", f"{ho.rb.mean():.1f}bp"), ("VS SAME-VIX DAYS", f"+{P['all']['diff']:.1f}bp"),
        ("YEAR-LEVEL P", f"{P['all']['year_p']:.2f}"), ("OVERNIGHT", f"{R['split']['overnight']['diff']:.1f}bp"),
        ("ANXIOUS − CALM", "−2.6bp"), ("2010–19 MEAN", f"{dev.rb.mean():.1f}bp"), ("SPEC", "frozen, run once")]

LIGHT = {"surface": "#ffffff", "page": "#f3f4f6", "ink": "#0f141b", "ink2": "#4a5361", "muted": "#7b8391", "grid": "#e6e8ec",
         "axis": "#c5cad3", "border": "rgba(15,20,27,0.13)", "accent": "#2a78d6", "accent-band": "rgba(42,120,214,0.12)",
         "context": "#b8bec8", "second": "#1baf7a", "good": "#0ca30c", "good-text": "#006300", "bad": "#d03b3b"}
DARK = {"surface": "#12171f", "page": "#0a0d12", "ink": "#e9ecf1", "ink2": "#aab2bf", "muted": "#7c8493", "grid": "#232a35",
        "axis": "#323a47", "border": "rgba(255,255,255,0.11)", "accent": "#3987e5", "accent-band": "rgba(57,135,229,0.16)",
        "context": "#4a525f", "second": "#199e70", "good": "#0ca30c", "good-text": "#0ca30c", "bad": "#e05252"}

CSS = """
:root{%LIGHT% --band:#0d1117; --band-ink:#b5bdc9; --band-muted:#7f8896; --mono:ui-monospace,"SF Mono",SFMono-Regular,Menlo,Consolas,monospace; color-scheme:light}
:root[data-theme="dark"]{%DARK% --band:#06080b; color-scheme:dark}
*{box-sizing:border-box} html{scroll-behavior:smooth}
body{margin:0;background:var(--page);color:var(--ink);font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;font-size:14px;line-height:1.55;-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums}
a{color:var(--accent);text-decoration:none} a:hover{text-decoration:underline}
.wrap{max-width:1180px;margin:0 auto;padding:0 24px}
.deskbar{position:sticky;top:0;z-index:20;background:var(--band);color:#fff;border-bottom:1px solid rgba(255,255,255,.08)}
.topbar .wrap{display:flex;align-items:center;height:44px;gap:16px}
.brand{font-weight:600;font-size:14px;color:#fff;white-space:nowrap}
.pages{display:flex;align-items:stretch;gap:2px;height:100%;margin-right:auto;margin-left:20px;overflow-x:auto;scrollbar-width:none}
.pages a{color:var(--band-ink);font-size:13px;padding:0 10px;display:flex;align-items:center;border-bottom:2px solid transparent;white-space:nowrap}
.pages a:hover{color:#fff;text-decoration:none} .pages a.on{color:#fff;border-bottom-color:var(--accent);font-weight:600}
.nav{display:flex;gap:10px;align-items:center}
.btn{border:1px solid rgba(255,255,255,.2);padding:3px 10px;border-radius:3px;color:var(--band-ink);background:none;font:inherit;font-size:12px;cursor:pointer}
.btn:hover{color:#fff;border-color:rgba(255,255,255,.4);text-decoration:none}
.tape{border-top:1px solid rgba(255,255,255,.07);background:rgba(255,255,255,.025)}
.tape .wrap{display:flex;gap:26px;height:30px;align-items:center;overflow-x:auto;scrollbar-width:none;font-family:var(--mono);font-size:12px;white-space:nowrap}
.tape i{font-style:normal;color:var(--band-muted);margin-right:7px;font-size:11px;letter-spacing:.04em} .tape b{font-weight:500;color:#fff}
.hero{padding-top:28px;display:grid;grid-template-columns:1.5fr 1fr;gap:20px;align-items:stretch}
.hero h1,.pagehead h1{font-size:24px;line-height:1.25;margin:6px 0 8px;font-weight:600;letter-spacing:-.015em}
.hero p,.pagehead p{color:var(--ink2);margin:0;max-width:680px}
.pagehead{padding-top:28px} .pagehead .ph{max-width:880px}
.eyebrow,.kicker{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:600}
.answer{border:1px solid var(--border);background:var(--surface);border-radius:4px;padding:14px 18px}
.answer .k{font-size:11px;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);font-weight:600}
.answer .hero-num{font-family:var(--mono);font-size:40px;font-weight:600;letter-spacing:-.03em;line-height:1.05;margin:6px 0}
.answer .cap{color:var(--ink2);font-size:13px} .answer .cap b{color:var(--ink)}
.stamp{margin-top:12px;font-size:12px;color:var(--muted)} .stamp b{color:var(--ink2)}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:18px}
.tile,.card{background:var(--surface);border:1px solid var(--border);border-radius:4px}
.tile{padding:10px 14px} .tile .label{font-size:11px;color:var(--muted);font-weight:600;letter-spacing:.05em;text-transform:uppercase}
.tile .value{font-family:var(--mono);font-size:24px;font-weight:600;letter-spacing:-.02em;margin:4px 0 2px}
.tile .delta{font-size:12px;color:var(--ink2)} .tile .delta b{color:var(--ink)}
.tile.read{grid-column:1/-1} .tile.read ul{margin:6px 0 0;padding:0;list-style:none;font-size:13px;display:grid;grid-template-columns:repeat(3,1fr);gap:4px 28px}
.tile.read li{padding:3px 0 3px 12px;position:relative} .tile.read li::before{content:"";position:absolute;left:0;top:10px;width:4px;height:4px;background:var(--muted)}
section{margin-top:44px}
h2{font-size:19px;line-height:1.3;margin:4px 0 0;font-weight:600;letter-spacing:-.01em;max-width:900px}
.sub{color:var(--ink2);margin:8px 0 16px;max-width:820px;font-size:13.5px}
.card{padding:14px 16px} .card+.card{margin-top:12px}
.card h3{font-size:14px;font-weight:600;margin:0 0 2px}
.note{font-size:13px;color:var(--muted);margin:2px 0 6px}
.takeaway{font-size:13.5px;margin:14px 0 0;padding-top:12px;border-top:1px solid var(--grid)} .takeaway b{font-weight:650}
.grid-2{display:grid;grid-template-columns:1.6fr 1fr;gap:14px} .grid-2e{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.grid-2>.card,.grid-2e>.card,.grid-4>.card{margin-top:0}
.grid-4{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.kpi{padding:10px 14px} .kpi .kl{font-size:11px;color:var(--muted);font-weight:600;letter-spacing:.05em;text-transform:uppercase}
.kpi .kv{font-family:var(--mono);font-size:22px;font-weight:600;letter-spacing:-.02em;margin:2px 0} .kpi .kc{font-size:12px;color:var(--muted);line-height:1.35}
.chart{width:100%;height:340px} .chart.tall{height:400px} .chart.short{height:280px}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th{text-align:right;font-weight:600;color:var(--muted);font-size:10.5px;text-transform:uppercase;letter-spacing:.06em;padding:6px 8px;border-bottom:1px solid var(--axis)}
td{text-align:right;padding:6px 8px;border-bottom:1px solid var(--grid)} th.l,td.l{text-align:left} tr:last-child td{border-bottom:0}
td .se{color:var(--muted);font-size:11px;margin-left:3px}
.ledger td{text-align:left;vertical-align:top;padding:9px 10px} .ledger td.q{color:var(--ink2);width:30%} .ledger td.pg{width:110px;font-weight:600}
.verdict{font-weight:650} .v-no{color:var(--bad)} .v-mid{color:var(--muted)} .v-yes{color:var(--good-text)}
.pill{display:inline-block;font-size:11px;font-weight:600;padding:1px 7px;border-radius:3px;background:var(--accent-band);color:var(--ink);margin:1px 2px 1px 0;white-space:nowrap}
.pill.news{background:rgba(208,59,59,.14)}
.tabs{display:inline-flex;border:1px solid var(--grid);border-radius:4px;padding:2px;background:var(--page);margin-bottom:12px;flex-wrap:wrap}
.tabs button{border:0;background:transparent;font:inherit;font-size:13px;font-weight:500;color:var(--ink2);padding:5px 12px;border-radius:3px;cursor:pointer}
.tabs button.on{background:var(--surface);color:var(--ink);box-shadow:0 0 0 1px var(--axis)}
ol.checks{margin:10px 0 0;padding-left:20px;columns:2;column-gap:36px;font-size:13px;color:var(--ink2)} ol.checks li{break-inside:avoid;margin-bottom:10px} ol.checks b{color:var(--ink)}
dl.gloss{display:grid;grid-template-columns:220px 1fr;margin:0} dl.gloss dt{font-weight:600;padding:10px 0;border-bottom:1px solid var(--grid)} dl.gloss dd{margin:0;padding:10px 0;border-bottom:1px solid var(--grid);color:var(--ink2)}
code{font-family:var(--mono);font-size:12px;background:var(--page);padding:1px 5px;border-radius:3px}
pre{font-family:var(--mono);font-size:12px;background:var(--page);padding:10px 12px;border-radius:4px;overflow-x:auto;margin:8px 0 0}
.pager{display:flex;justify-content:space-between;gap:14px;margin-top:48px}
.pager a{display:flex;flex-direction:column;gap:2px;min-width:220px;color:var(--ink);background:var(--surface);border:1px solid var(--border);border-radius:4px;padding:10px 14px}
.pager a:hover{text-decoration:none;border-color:var(--accent)} .pager a.nx{text-align:right;margin-left:auto} .pager span{font-size:12px;color:var(--muted)}
footer{margin-top:56px;background:var(--band);color:var(--band-ink)}
footer .wrap{padding-top:20px;padding-bottom:24px;font-size:12px;display:grid;grid-template-columns:1fr 1fr;gap:28px}
footer h4{font-size:11px;margin:0 0 6px;color:#fff;letter-spacing:.06em;text-transform:uppercase} footer a{color:#fff} footer p{margin:0 0 6px}
@media (max-width:980px){.hero,.tiles,.grid-2,.grid-2e,.grid-4,footer .wrap,.tile.read ul{grid-template-columns:1fr} ol.checks{columns:1} dl.gloss{grid-template-columns:1fr} .pager a{min-width:0;flex:1}}
"""
CSS = CSS.replace("%LIGHT%", "".join(f"--{k}:{v};" for k, v in LIGHT.items())).replace("%DARK%", "".join(f"--{k}:{v};" for k, v in DARK.items()))

JS = r"""
const CFG={displayModeBar:false,responsive:true};
function C(){const s=getComputedStyle(document.documentElement);const g=k=>s.getPropertyValue('--'+k).trim();
 return {ink:g('ink'),ink2:g('ink2'),muted:g('muted'),grid:g('grid'),axis:g('axis'),accent:g('accent'),context:g('context'),
         band:g('accent-band'),surface:g('surface'),bad:g('bad'),good:g('good'),second:g('second')};}
function L(c,extra){return Object.assign({paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',
 font:{family:'system-ui,-apple-system,Segoe UI,Roboto,sans-serif',size:12,color:c.ink2},margin:{l:56,r:16,t:10,b:48},
 xaxis:{gridcolor:c.grid,linecolor:c.axis,zerolinecolor:c.axis,tickfont:{color:c.ink2}},
 yaxis:{gridcolor:c.grid,linecolor:c.axis,zerolinecolor:c.axis,zerolinewidth:1.2,tickfont:{color:c.ink2}},
 legend:{orientation:'h',x:0,y:1.12,font:{color:c.ink2}},hoverlabel:{font:{family:'ui-monospace,monospace'}}},extra||{});}
const DRAW={};
function drawAll(){for(const k in DRAW){if(document.getElementById(k))DRAW[k](k);}}
function theme(){return document.documentElement.dataset.theme;}
document.getElementById('theme-btn').addEventListener('click',()=>{const n=theme()==='dark'?'light':'dark';
 document.documentElement.dataset.theme=n;try{localStorage.setItem('theme',n);}catch(e){} setBtn();drawAll();});
function setBtn(){document.getElementById('theme-btn').textContent=theme()==='dark'?'Light':'Dark';}
"""

def chart_js():
    return r"""
DRAW['c-state']=id=>{const c=C(),d=D.state;
 Plotly.react(id,[{type:'bar',name:'Fed window',x:d.x,y:d.fed,marker:{color:[c.context,c.context,c.accent,c.accent]},text:d.fed.map(v=>v.toFixed(1)),textposition:'outside',cliponaxis:false,
  textfont:{color:c.ink,size:13},customdata:d.n,hovertemplate:'Fed window: %{y:.1f}bp<br>%{customdata} meetings<extra></extra>',showlegend:false},
  {type:'bar',name:'Ordinary days, same state',x:d.x,y:d.ordy,marker:{color:c.grid,line:{color:c.axis,width:1}},text:d.ordy.map(v=>v.toFixed(1)),textposition:'outside',cliponaxis:false,
  textfont:{color:c.muted,size:11},hovertemplate:'Ordinary days: %{y:.1f}bp<extra></extra>',showlegend:false}],
 L(c,{barmode:'group',bargap:.35,yaxis:{title:{text:'Mean excess return, bp',font:{size:12}},gridcolor:c.grid,zerolinecolor:c.axis,range:[-15,52]},
  annotations:[{x:0.5,y:50,text:'Grey: ordinary days in the same VIX state',showarrow:false,font:{size:11,color:c.muted},xref:'x',yref:'y'}]}),CFG);};
DRAW['c-years']=id=>{const c=C(),d=D.years;
 Plotly.react(id,[{type:'bar',x:d.x,y:d.d,marker:{color:d.d.map(v=>v>=0?c.accent:c.bad)},text:d.d.map(v=>(v>0?'+':'')+v.toFixed(0)),textposition:'outside',cliponaxis:false,
  textfont:{color:c.ink},customdata:d.n,hovertemplate:'%{x}: %{y:.1f}bp across %{customdata} meetings<extra></extra>'}],
 L(c,{yaxis:{title:{text:'Fed window minus same-VIX days, bp',font:{size:12}},gridcolor:c.grid,zerolinecolor:c.axis},
  shapes:[{type:'line',xref:'paper',x0:0,x1:1,y0:d.mean,y1:d.mean,line:{color:c.ink2,dash:'dot',width:1.2}}],
  annotations:[{xref:'paper',x:1,y:d.mean,yanchor:'bottom',xanchor:'right',text:'mean '+d.mean.toFixed(1)+'bp',showarrow:false,font:{size:11,color:c.ink2}}]}),CFG);};
DRAW['c-scatter']=id=>{const c=C(),d=D.scatter;const isn=d.news.map(s=>s!=='');
 const pts=(flag,col,name)=>({type:'scatter',mode:'markers',name:name,x:d.x.filter((_,i)=>isn[i]===flag),y:d.y.filter((_,i)=>isn[i]===flag),
  customdata:d.date.filter((_,i)=>isn[i]===flag),marker:{size:flag?10:8,color:col,line:{color:c.surface,width:1}},hovertemplate:'%{customdata}<br>VIX %{x:.1f} · %{y:.0f}bp<extra></extra>'});
 const ann=d.news.map((s,i)=>s?{x:d.x[i],y:d.y[i],text:s,showarrow:true,arrowhead:0,ax:-70,ay:s.startsWith('Game')?30:-6,font:{size:11,color:c.ink},arrowcolor:c.muted}:null).filter(Boolean);
 ann.push({x:15.07,y:1,yref:'paper',text:'cutoff 15.07',showarrow:false,xanchor:'left',yanchor:'top',font:{size:11,color:c.muted}});
 Plotly.react(id,[pts(false,c.accent,'Meetings'),pts(true,c.bad,'Non-Fed news that morning')],
 L(c,{xaxis:{title:{text:'VIX a week before the meeting',font:{size:12}},gridcolor:c.grid,linecolor:c.axis},yaxis:{title:{text:'Window return, bp',font:{size:12}},gridcolor:c.grid,zerolinecolor:c.axis},
  shapes:[{type:'line',x0:15.07,x1:15.07,yref:'paper',y0:0,y1:1,line:{color:c.muted,dash:'dash',width:1}}],annotations:ann}),CFG);};
DRAW['c-ladder']=id=>{const c=C(),d=D.ladder;const x=d.map(r=>'VIX > '+r.cut);
 Plotly.react(id,[{type:'bar',name:'All meetings',x:x,y:d.map(r=>r.all),marker:{color:c.accent},text:d.map(r=>r.all.toFixed(1)),textposition:'outside',cliponaxis:false,textfont:{color:c.ink},
  customdata:d.map(r=>r.n),hovertemplate:'%{x}: %{y:.1f}bp (%{customdata} meetings)<extra>All meetings</extra>'},
  {type:'bar',name:'Without 29 Apr and 5 Nov 2020',x:x,y:d.map(r=>r.ex),marker:{color:c.context},text:d.map(r=>r.ex.toFixed(1)),textposition:'outside',cliponaxis:false,textfont:{color:c.ink2},
  customdata:d.map(r=>r.nx),hovertemplate:'%{x}: %{y:.1f}bp (%{customdata} meetings)<extra>Without the two news days</extra>'}],
 L(c,{barmode:'group',bargap:.3,yaxis:{title:{text:'Premium in meetings above the cutoff, bp',font:{size:12}},gridcolor:c.grid,range:[0,80]}}),CFG);};
DRAW['c-forest']=id=>{const c=C(),d=D.forest.slice().reverse();
 Plotly.react(id,[{type:'scatter',mode:'markers',x:d.map(r=>r.d),y:d.map(r=>r.k),error_x:{type:'data',array:d.map(r=>1.96*r.se),color:c.muted,thickness:1.5,width:4},
  marker:{size:10,color:c.accent},customdata:d.map(r=>r.p),hovertemplate:'%{y}<br>%{x:.1f}bp · year-level p %{customdata:.2f}<extra></extra>'}],
 L(c,{margin:{l:190,r:16,t:10,b:44},xaxis:{title:{text:'Fed window minus matched ordinary days, bp (±1.96 year-clustered s.e.)',font:{size:12}},gridcolor:c.grid,zeroline:true,zerolinecolor:c.ink2},
  yaxis:{gridcolor:'rgba(0,0,0,0)',tickfont:{color:c.ink}},showlegend:false}),CFG);};
DRAW['c-split']=id=>{const c=C(),d=D.split;
 Plotly.react(id,[{type:'bar',x:d.map(r=>r.k),y:d.map(r=>r.d),marker:{color:d.map((r,i)=>i===0?c.accent:c.context)},error_y:{type:'data',array:d.map(r=>1.96*r.se),color:c.muted,thickness:1.2,width:4},
  text:d.map(r=>(r.d>0?'+':'')+r.d.toFixed(1)),textposition:'outside',cliponaxis:false,textfont:{color:c.ink},hovertemplate:'%{y:.1f}bp<extra></extra>'}],
 L(c,{yaxis:{title:{text:'Fed minus matched days, bp',font:{size:12}},gridcolor:c.grid,zerolinecolor:c.ink2},showlegend:false}),CFG);};
DRAW['c-release']=id=>{const c=C(),d=D.release;const x=['Window had a major release','No major release'];
 Plotly.react(id,[{type:'bar',name:'Fed windows',x:x,y:d.fed,marker:{color:c.accent},text:d.fed.map(v=>v.toFixed(1)),textposition:'outside',cliponaxis:false,textfont:{color:c.ink},
  customdata:d.n,hovertemplate:'Fed windows: %{y:.1f}bp (%{customdata} meetings)<extra></extra>'},
  {type:'bar',name:'Ordinary days',x:x,y:d.nf,marker:{color:c.context},text:d.nf.map(v=>v.toFixed(1)),textposition:'outside',cliponaxis:false,textfont:{color:c.ink2},hovertemplate:'Ordinary days: %{y:.1f}bp<extra></extra>'}],
 L(c,{barmode:'group',bargap:.35,yaxis:{title:{text:'Mean window return, bp',font:{size:12}},gridcolor:c.grid,range:[0,50]}}),CFG);};
DRAW['c-pnl']=id=>{const c=C(),d=D.pnl;
 Plotly.react(id,[{type:'scatter',mode:'lines',x:d.x,y:d.cum,line:{color:c.accent,width:2.2,shape:'hv'},name:'Cumulative net P&L',hovertemplate:'%{x}<br>%{y:.0f}bp<extra></extra>'},
  {type:'scatter',mode:'lines',x:d.x,y:d.dd,line:{color:c.bad,width:1,shape:'hv'},fill:'tozeroy',fillcolor:'rgba(208,59,59,0.12)',name:'Drawdown',yaxis:'y2',hovertemplate:'%{x}<br>drawdown %{y:.0f}bp<extra></extra>'}],
 L(c,{yaxis:{title:{text:'Cumulative, bp of notional',font:{size:12}},gridcolor:c.grid,domain:[0.32,1]},yaxis2:{title:{text:'Drawdown',font:{size:12}},gridcolor:c.grid,domain:[0,0.24],zerolinecolor:c.axis},
  xaxis:{gridcolor:c.grid,linecolor:c.axis}}),CFG);};
DRAW['c-pnlyr']=id=>{const c=C(),d=D.pnl;
 Plotly.react(id,[{type:'bar',x:d.years,y:d.yv,marker:{color:d.yv.map(v=>v>=0?c.accent:c.bad)},text:d.yv.map(v=>(v>0?'+':'')+v),textposition:'outside',cliponaxis:false,textfont:{color:c.ink},hovertemplate:'%{x}: %{y}bp<extra></extra>'}],
 L(c,{yaxis:{title:{text:'Net P&L, bp of notional',font:{size:12}},gridcolor:c.grid,zerolinecolor:c.ink2},showlegend:false}),CFG);};
DRAW['c-live']=id=>{const c=C(),d=D.live.meetings.filter(r=>r.status==='recorded'||r.status==='no decision (placebo)');
 const x=d.map(r=>r.date),win=d.map(r=>r.window_bp),mat=d.map(r=>r.matched_bp),pl=d.map(r=>r.status!=='recorded');
 const all=win.concat(mat),lo=Math.min(0,...all),hi=Math.max(0,...all);
 Plotly.react(id,[{type:'bar',name:'Fed window',x:x,y:win,marker:{color:d.map((r,i)=>pl[i]?c.context:(win[i]>=0?c.accent:c.bad))},
  text:win.map(v=>(v>0?'+':'')+v.toFixed(1)),textposition:'outside',cliponaxis:false,textfont:{color:c.ink},
  customdata:d.map(r=>[r.vix_lag,r.overnight_bp,r.morning_bp,r.after_bp]),
  hovertemplate:'%{x}<br>window %{y:.1f}bp<br>overnight %{customdata[1]:.1f} · morning %{customdata[2]:.1f}<br>after 1:45pm %{customdata[3]:.1f}<br>VIX a week before %{customdata[0]:.1f}<extra></extra>'},
  {type:'scatter',mode:'markers',name:'5 ordinary days with the nearest VIX',x:x,y:mat,marker:{symbol:'line-ew',size:26,line:{color:c.ink2,width:2.5}},
  hovertemplate:'%{x}<br>matched ordinary days %{y:.1f}bp<extra></extra>'}],
 L(c,{bargap:d.length<4?.75:.55,yaxis:{title:{text:'Prior 4pm close to 1:45pm, bp',font:{size:12}},gridcolor:c.grid,zerolinecolor:c.ink2,range:[lo-0.18*(hi-lo)-5,hi+0.15*(hi-lo)+5]},xaxis:{type:'category',gridcolor:'rgba(0,0,0,0)',linecolor:c.axis}}),CFG);};
DRAW['c-draws']=id=>{const c=C(),d=D.draws;
 Plotly.react(id,[{type:'scatter',mode:'lines',x:[d.p5,d.p95],y:[0,0],line:{color:c.context,width:10},hoverinfo:'skip'},
  {type:'scatter',mode:'markers+text',x:[d.p50],y:[0],marker:{size:14,color:c.accent},text:['median '+d.p50],textposition:'top center',textfont:{color:c.ink},hoverinfo:'skip'},
  {type:'scatter',mode:'markers+text',x:[55.5],y:[0],marker:{size:12,color:c.bad,symbol:'diamond'},text:['frozen draw 55.5'],textposition:'bottom center',textfont:{color:c.bad},hoverinfo:'skip'}],
 L(c,{margin:{l:16,r:16,t:10,b:40},xaxis:{title:{text:'Fed minus one random matched draw, bp: 5th to 95th percentile of 1,000 redraws',font:{size:12}},gridcolor:c.grid,range:[10,65]},
  yaxis:{visible:false,range:[-1,1]},showlegend:false}),CFG);};
"""

def page(key, title, lede, body, eyebrow=None, hero=None):
    i = [k for k, _ in PAGES].index(key)
    nav = "".join(f'<a href="{k}.html"{" class=on aria-current=page" if k == key else ""}>{n}</a>' for k, n in PAGES)
    tape = "".join(f"<span><i>{a}</i><b>{b}</b></span>" for a, b in TAPE)
    head = hero if hero else f'<div class="wrap pagehead"><div class="ph"><div class="eyebrow">{i+1} / {len(PAGES)} &nbsp;·&nbsp; {PAGES[i][1]}</div><h1>{title}</h1><p>{lede}</p></div></div>'
    prev_ = f'<a href="{PAGES[i-1][0]}.html"><span>← Previous</span><b>{PAGES[i-1][1]}</b></a>' if i > 0 else ""
    next_ = f'<a class="nx" href="{PAGES[i+1][0]}.html"><span>Next →</span><b>{PAGES[i+1][1]}</b></a>' if i < len(PAGES) - 1 else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{'' if key == 'index' else PAGES[i][1] + ' · '}The pre-FOMC drift after 2020</title>
<meta name="description" content="Does the stock market still rise before Fed announcements? A pre-registered out-of-sample test on 52 FOMC meetings, 2020 to 2026.">
<script>(function(){{let t=null;try{{t=localStorage.getItem('theme');}}catch(e){{}} if(!t)t=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';document.documentElement.dataset.theme=t;}})();</script>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>{CSS}</style></head><body>
<header class="deskbar"><div class="topbar"><div class="wrap"><div class="brand">The pre-FOMC drift after 2020</div>
<nav class="pages" aria-label="Pages">{nav}</nav>
<div class="nav"><button class="btn" id="theme-btn" type="button" aria-label="Switch light or dark mode">Dark</button><a class="btn" href="{REPO}">GitHub</a></div></div></div>
<div class="tape"><div class="wrap">{tape}</div></div></header>
{head}
<main class="wrap">{body}
<div class="pager">{prev_}{next_}</div></main>
<footer><div class="wrap"><div><h4>Data</h4>
<p>S&amp;P 500 E-mini futures, one-minute bars (Databento, CME). VIX, daily risk-free rate and SPY trades (WRDS: CBOE, Fama–French, TAQ).
FOMC dates and statement times (Federal Reserve). Release calendar (St. Louis Fed ALFRED; US Treasury).</p>
<p>Built {dt.date.today():%d %b %Y} from the saved outputs in the repository. Not investment advice.</p></div>
<div><h4>Method</h4><p>Lucca and Moench (2015), Hu, Pan, Wang and Zhu (2022), McLean and Pontiff (2016), Cieslak, Morse and Vissing-Jorgensen (2019), Boguth, Grégoire and Martineau (2019), Martello (2018).</p>
<p><a href="{PAPER}">Paper (PDF)</a> &nbsp;·&nbsp; <a href="{REPO}/blob/main/docs/PRE_ANALYSIS_PLAN.md">Pre-analysis plan</a> &nbsp;·&nbsp; <a href="{REPO}">Code and data</a></p></div></div></footer>
<script>const D={json.dumps(DATA)};{JS}{chart_js()}
setBtn();drawAll();
document.querySelectorAll('[data-filter]').forEach(b=>b.addEventListener('click',()=>{{document.querySelectorAll('[data-filter]').forEach(x=>x.classList.toggle('on',x===b));
 const f=b.dataset.filter;document.querySelectorAll('#mtab tbody tr').forEach(r=>{{r.style.display=(f==='all'||r.dataset[f]==='1')?'':'none';}});}}));
</script></body></html>"""


def card(title, note, chart_id, takeaway="", cls="chart"):
    return f'<div class="card"><h3>{title}</h3><p class="note">{note}</p><div id="{chart_id}" class="{cls}"></div>{f"<p class=takeaway>{takeaway}</p>" if takeaway else ""}</div>'


def kpis(items):
    return '<div class="grid-4" style="margin-top:18px">' + "".join(
        f'<div class="card kpi"><div class="kl">{a}</div><div class="kv">{b}</div><div class="kc">{c}</div></div>' for a, b, c in items) + "</div>"


os.makedirs("site", exist_ok=True)
PA, OV = R["placebo"]["all"], R["split"]["overnight"]

# ---- Overview
hero = f"""<div class="wrap hero"><div>
<div class="eyebrow">Equity markets &nbsp;·&nbsp; FOMC &nbsp;·&nbsp; pre-registered out-of-sample test</div>
<h1>The pre-FOMC drift came back after 2020, but not where the uncertainty story says it should</h1>
<p>From 1994 to 2011 the S&amp;P 500 earned about 49bp in the day before scheduled Fed statements, then the effect seemed to vanish.
We fixed a test on 2010–19 data, sealed 2020–26, and ran it once: the S&amp;P futures return from the prior 4pm close to 15 minutes before
each statement, compared with ordinary days that had the same VIX.</p>
<div class="stamp">Holdout <b>Jan 2020 – Sep 2026</b> &nbsp;·&nbsp; 52 scheduled meetings &nbsp;·&nbsp; 77 development meetings 2010–19 &nbsp;·&nbsp; Spec frozen at git tag <b>spec-frozen</b></div></div>
<div class="answer"><div class="k">Fed window minus ordinary days with the same VIX, 2020–26</div>
<div class="hero-num">+{PA['diff']:.0f}bp</div>
<div class="cap">per meeting. Year-level p = <b>{PA['year_p']:.2f}</b> (seven years as the independent units), so suggestive rather than proven.
In 2010–19 the same comparison was about zero.</div></div></div>"""
read = [f"Fed windows average {ho.rb.mean():.0f}bp since 2020; ordinary days 2–4bp",
        f"{OV['diff']:.0f} of the {PA['diff']:.0f}bp comes overnight, before the cash open",
        "Calm meetings earned as much as anxious ones (40 vs 38bp)",
        "The VIX link rests on two non-Fed news days in 2020",
        f"{len(M['meetings_with_release'])} of 52 windows held CPI, retail sales or similar: same 38bp",
        f"At 1bp a round trip: {T['net_mean']:.0f}bp a trade, Sharpe ≈ {T['sharpe_annual']:.1f}"]
tiles = f"""<div class="tiles">
<div class="tile"><div class="label">Mean window return</div><div class="value">{ho.rb.mean():.1f}bp</div><div class="delta">2020–26 &nbsp;·&nbsp; <b>{dev.rb.mean():.1f}bp</b> in 2010–19</div></div>
<div class="tile"><div class="label">Vs same-VIX ordinary days</div><div class="value">+{PA['diff']:.1f}bp</div><div class="delta">wild bootstrap p <b>{PA['wild_p']:.2f}</b> &nbsp;·&nbsp; year-level p <b>{PA['year_p']:.2f}</b></div></div>
<div class="tile"><div class="label">Overnight part</div><div class="value">+{OV['diff']:.1f}bp</div><div class="delta">prior 4pm to 9:45am &nbsp;·&nbsp; morning <b>+{R['split']['intraday']['diff']:.1f}bp</b></div></div>
<div class="tile"><div class="label">Anxious minus calm</div><div class="value">−2.6bp</div><div class="delta">wild p <b>0.95</b> &nbsp;·&nbsp; 2010–19: <b>+19.2bp</b></div></div>
<div class="tile read"><div class="label">The read</div><ul>{''.join(f'<li>{s}</li>' for s in read)}</ul></div></div>"""
ledger = "".join(f'<tr><td class="pg"><a href="{k}.html">{n}</a></td><td class="q">{q}</td><td>{a}</td></tr>' for k, n, q, a in [
    ("evidence", "Evidence", "Did the drift come back, and how sure are we?", f"Yes, about {PA['diff']:.0f}bp over comparable days. Strong at the meeting level, suggestive at the year level."),
    ("uncertainty", "Uncertainty", "Is it pay for uncertainty, as Hu et al. predict?", "Not in this sample. Calm meetings earn as much, and the VIX pattern disappears without two news days."),
    ("robustness", "Robustness", "Is it something else in disguise?", "No: not one year, not other data releases, not the window choice. About a quarter is a Wednesday effect."),
    ("trading", "Trading", "Could you have traded it?", f"Since 2020, {T['net_mean']:.0f}bp a trade net, Sharpe ≈ {T['sharpe_annual']:.1f}. In 2010–19 it earned about 3bp."),
    ("meetings", "Meetings", "What happened at each meeting?", "All 52 holdout meetings with returns, state, releases and news flags."),
    ("methods", "Methods", "How was it built and what could be wrong?", "Design, data, the release-time correction, inference and limits.")])
body = tiles + f"""<section id="finding"><div class="kicker">The finding</div>
<h2>Fed windows went from looking like any other day to earning about 40bp, in calm and anxious markets alike</h2>
<p class="sub">Mean excess return in the window from the prior 4pm close to 15 minutes before the statement, by period and by state.
Anxious means the VIX a week before the meeting was above 15.07, its 2010–19 median. Grey bars are ordinary days in the same state and period.</p>
{card('Mean window return by period and VIX state', 'Blue: Fed windows since 2020. Dark grey: Fed windows 2010–19. Light grey: ordinary days.', 'c-state', f'The <b>2010s</b> show no Fed effect once the release times are corrected. <b>Since 2020</b> the Fed windows stand out, but the calm cell (9 meetings) earns as much as the anxious one (43): the gap the uncertainty story predicts is not there.')}
</section>
<section><div class="kicker">Findings by page</div><h2>What each page answers</h2>
<div class="card" style="margin-top:14px"><table class="ledger"><tbody>{ledger}</tbody></table></div></section>"""
open("site/index.html", "w").write(page("index", "", "", body, hero=hero))

# ---- Evidence
npos = {6: "Six", 5: "Five", 7: "All", 4: "Four"}.get(int((yr.d > 0).sum()), str(int((yr.d > 0).sum())))
body = kpis([("Holdout meetings", "52", "Jan 2020 – Sep 2026, scheduled only"), ("Mean window return", f"{ho.rb.mean():.1f}bp", f"sd {ho.rb.std():.0f}bp per meeting"),
             ("Vs same-VIX days", f"+{PA['diff']:.1f}bp", f"cluster s.e. {PA['cluster_se']:.1f}"), ("Year-level p", f"{PA['year_p']:.2f}", "7 years, t with 6 df")]) + f"""
<section><div class="kicker">Year by year</div><h2>{npos} of seven years show a positive gap, so the result is not one year</h2>
<p class="sub">Each bar is the average, across that year's meetings, of the Fed-window return minus the average of the five ordinary days with the nearest VIX.
Meetings in the same year share a market, so the seven years, not the 52 meetings, are the honest unit of evidence.</p>
{card('Fed window minus same-VIX ordinary days, by year', 'Dotted line: mean across all 52 meetings.', 'c-years', 'Leaving out any single year keeps the gap between 27 and 51bp. Without 2020 it is 27bp (year-level p 0.18).')}</section>
<section><div class="kicker">How sure</div><h2>The pre-registered placebo said +55.5bp, p = 0.002. A fair reading is about +39bp, p ≈ 0.09</h2>
<p class="sub">The frozen placebo compared each meeting with one random draw among its five nearest-VIX ordinary days, drew once, and treated meetings as independent.
Redrawing it 1,000 times shows 55.5bp sat in the upper tail. Averaging the five matches and clustering by year gives the figures reported throughout.</p>
{card('Where the frozen draw sits among 1,000 redraws', 'Grey bar: 5th to 95th percentile of redraws.', 'c-draws', '', 'chart short')}</section>
<section><div class="kicker">Primary specification</div><h2>Frozen test, run once</h2>
<p class="sub">r = a + b · Anxious, with the anxious premium a + b. Year-clustered standard errors; wild cluster bootstrap p-values are primary.</p>
<div class="card"><table><thead><tr><th class="l"></th><th>2010–19 (corrected)</th><th>2020–26 holdout</th></tr></thead><tbody>
<tr><td class="l">Calm premium a</td><td>−6.6<span class="se">(3.3)</span></td><td>40.4<span class="se">(robust s.e. 24.6)</span></td></tr>
<tr><td class="l">Anxious minus calm b</td><td>19.2<span class="se">(8.3)</span></td><td>−2.6<span class="se">(21.9)</span></td></tr>
<tr><td class="l">Anxious premium a + b</td><td>12.6<span class="se">(7.5)</span></td><td>37.8<span class="se">(19.8)</span></td></tr>
<tr><td class="l">Wild p, b = 0</td><td>0.057</td><td>0.946</td></tr><tr><td class="l">Wild p, a + b = 0</td><td></td><td>0.149</td></tr>
<tr><td class="l">VIX slope (bp per point)</td><td>1.87<span class="se">(1.05)</span></td><td>5.02<span class="se">(2.02, wild p 0.217)</span></td></tr>
<tr><td class="l">Meetings (calm / anxious)</td><td>77 (39 / 38)</td><td>52 (9 / 43)</td></tr></tbody></table></div></section>"""
open("site/evidence.html", "w").write(page("evidence", "The drift came back after 2020", "Fed windows since 2020 beat ordinary days with the same VIX by about 39bp per meeting. Counting years rather than meetings as the independent units, the evidence is suggestive.", body))

# ---- Uncertainty
body = f"""<section style="margin-top:28px"><div class="kicker">The test that matters</div><h2>If the drift is pay for uncertainty, it should be large in anxious meetings and small in calm ones. It is not.</h2>
<p class="sub">Hu, Pan, Wang and Zhu (2022) model pre-announcement returns as compensation for uncertainty that resolves at the announcement. Martello (2018) found about 109bp in
high-volatility meetings and 9.7bp in low ones, 2003–11. Since 2020: calm 40.4bp, anxious 37.8bp, difference −2.6bp (wild p 0.95).</p>
<div class="grid-2e">{card('Meetings plotted against the VIX a week earlier', 'Red: windows with large non-Fed news that morning.', 'c-scatter', 'Two of the highest-VIX meetings coincided with the <b>remdesivir trial results</b> and the <b>post-election rally</b>. They carry the apparent VIX slope (5.0bp per point; 1.5 without them).', 'chart tall')}
{card('Raise the VIX cutoff: the premium seems to grow, until two days are removed', 'Mean window return of meetings above each cutoff.', 'c-ladder', 'With the two 2020 news days the premium climbs from 38 to 70bp. Without them it is 28, 38, 42 and 19bp: no pattern.', 'chart tall')}</div></section>
<section><div class="kicker">Why the test is weak</div><h2>The threshold came from a calm decade, so 43 of 52 holdout meetings landed in “anxious”</h2>
<p class="sub">The nine calm meetings fall in only three years (2020, 2023, 2024). Their mean of 40.4bp has a robust 95% interval of −16 to 97bp, and the interval for anxious minus calm
runs from −56 to +51bp. The data rule out a large state gap, not a modest one.</p>
<div class="card"><h3>One caveat before writing the story off</h3><p class="note" style="color:var(--ink2)">The VIX measures 30-day equity volatility. What resolves at 2pm is uncertainty about the policy rate.
Rate-volatility measures (MOVE, SOFR options) are the natural next state variable.</p></div></section>"""
open("site/uncertainty.html", "w").write(page("uncertainty", "Not concentrated in anxious meetings", "Calm meetings earned as much as anxious ones, and the apparent link to the VIX rests on two news-driven days in 2020.", body))

# ---- Robustness
rows = [("Is it one year?", "Leave each year out", "27 to 51bp; without 2020, 27bp", "Holds"),
        ("Is it other data released that morning?", "Release calendar: CPI, PPI, retail sales, GDP, PCE, ECI, ADP, JOLTS, ISM, refunding", f"{len(M['meetings_with_release'])} of 52 windows had one: 38.4 vs 38.2bp", "Holds"),
        ("Is it the general overnight premium?", "Split at 9:45am; matched days hold the same overnight hours", "Overnight +36.6bp, morning +2.2bp", "Holds"),
        ("Is it a Wednesday effect?", "Match on weekday as well as VIX", "+27.7bp (p 0.27)", "Partly"),
        ("Does the window end matter?", "End at 1:30pm instead of 1:45pm", "+39.3bp", "Holds"),
        ("Should rf be subtracted from futures?", "No: futures are already excess returns", "+38.8bp", "Holds"),
        ("Does it reverse after the statement?", "1:45pm to 4pm vs matched days", "−12.8bp (p 0.27)", "No reversal"),
        ("Is it driven by news days?", "Drop remdesivir, election, GameStop days", "Mean 30 to 34bp", "Holds"),
        ("Is the calm cell precise?", "Robust s.e., 9 meetings in 3 years", "95% CI −16 to 97bp", "Not precise")]
tab = "".join(f'<tr><td class="l"><b>{a}</b></td><td class="l">{b}</td><td class="l">{c}</td><td class="l"><span class="verdict {"v-yes" if d in ("Holds","No reversal") else "v-mid"}">{d}</span></td></tr>' for a, b, c, d in rows)
body = f"""<section style="margin-top:28px"><div class="kicker">The checks a desk would ask for</div><h2>The level survives every check; its precision depends on counting years, not meetings</h2>
<p class="sub">All checks are post-hoc and exploratory. They reuse the frozen panel, window and threshold and do not change the frozen run (<code>code/14</code>, <code>code/15</code>).</p>
{card('Fed window minus matched ordinary days, under each check', 'Dots: estimate. Lines: ±1.96 year-clustered standard errors.', 'c-forest', '', 'chart')}</section>
<section><div class="grid-2e">{card('When in the window the excess accrues', 'Each part compared with the same part on matched ordinary days.', 'c-split', 'Almost all of it comes <b>overnight</b>, before the cash open, and nothing reverses after 2pm.', 'chart short')}
{card('Other scheduled data that morning', 'Tier-1 releases: CPI, PPI, retail sales, GDP, PCE, ECI, ADP, JOLTS, ISM, Treasury refunding.', 'c-release', 'Fed windows earn the same with or without a release, and ordinary days with a release earn no more (−1.2bp, p 0.85). Not a macro pre-announcement premium.', 'chart short')}</div></section>
<section><div class="kicker">Summary</div><h2>Edge cases</h2><div class="card" style="margin-top:14px"><table><thead><tr><th class="l">Question</th><th class="l">Check</th><th class="l">Result</th><th class="l">Verdict</th></tr></thead><tbody>{tab}</tbody></table></div></section>"""
open("site/robustness.html", "w").write(page("robustness", "Is it something else in disguise?", "Nine checks a trading desk would ask for: single years, other data releases, the overnight effect, weekdays, the window, the risk-free rate, reversal, news days and the calm cell.", body))

# ---- Trading
body = kpis([("Net per trade", f"{T['net_mean']:.1f}bp", "after 1bp round-trip cost"), ("Hit rate", f"{T['hit_rate']*100:.0f}%", "33 of 52 trades positive"),
             ("Sharpe, annualized", f"{T['sharpe_annual']:.2f}", f"{T['sharpe_trade']:.2f} per trade × √8"), ("Worst trade", f"{T['worst']:.0f}bp", "27 Jan 2021, GameStop selloff")]) + f"""
<section><div class="kicker">The rule</div><h2>Long one E-mini from the prior 4pm close to 1:45pm on every scheduled meeting day</h2>
<p class="sub">Eight trades a year. One tick is 0.25 index points, about 0.5bp at recent levels, and fees add well under 0.5bp, so 1bp per round trip is conservative.
Fills are assumed at the last trade at each clock time.</p>
{card('Cumulative net P&L since 2020', 'Basis points of notional. Lower panel: drawdown from the running peak.', 'c-pnl', f'Total {T["total"]:.0f}bp, about 3% a year on notional. Largest drawdown {T["max_drawdown"]:.0f}bp. About a quarter of the total ({T["total"]-T["total_excl_2020_news"]:.0f}bp) came from the two 2020 news days.', 'chart tall')}</section>
<section><div class="grid-2">{card('Net P&L by year', 'Five of seven years positive.', 'c-pnlyr', '', 'chart short')}
<div class="card"><h3>The catch</h3><p class="note" style="color:var(--ink2)">The same rule earned about 3bp a trade gross in 2010–19, close to nothing after costs. A trader in 2019 had no reason to expect the next six years, and the profits since are lumpy: 2020 and 2022 carry most of them.</p>
<p class="note" style="color:var(--ink2)">Cost is not the binding constraint; risk is. The per-trade standard deviation is about 81bp against a 38bp mean.</p></div></div></section>"""
open("site/trading.html", "w").write(page("trading", "Could you have traded it?", "Yes since 2020: the effect is large relative to the cost of one futures round trip. No in the decade before.", body))

# ---- Meetings
tr = []
for r in ho.itertuples():
    NICE = {"RetailSales": "Retail sales", "ISM_Mfg": "ISM mfg", "ISM_Services": "ISM services", "TreasuryRefunding": "Refunding", "PersonalIncome": "PCE"}
    pills = "".join(f'<span class="pill">{NICE.get(x, x)}</span>' for x in r.rels) + (f'<span class="pill news">{r.news}</span>' if r.news else "")
    tr.append(f'<tr data-anx="{r.anx}" data-calm="{1-r.anx}" data-rel="{int(r.macro1)}" data-news="{int(bool(r.news))}"><td class="l">{r.date}</td><td>{r.rb:+.1f}</td><td>{r.vix_lag:.1f}</td>'
              f'<td class="l">{"Anxious" if r.anx else "Calm"}</td><td>{r.d:+.1f}</td><td class="l">{pills}</td></tr>')
body = f"""<section style="margin-top:28px"><div class="tabs" role="group" aria-label="Filter meetings">
<button class="on" data-filter="all">All 52</button><button data-filter="anx">Anxious (43)</button><button data-filter="calm">Calm (9)</button>
<button data-filter="rel">With a major release ({int(ho.macro1.sum())})</button><button data-filter="news">Non-Fed news (3)</button></div>
<div class="card" style="overflow-x:auto"><table id="mtab"><thead><tr><th class="l">Meeting</th><th>Window return, bp</th><th>VIX a week before</th><th class="l">State</th>
<th>Vs 5 nearest-VIX days, bp</th><th class="l">Releases and news that morning</th></tr></thead><tbody>{''.join(tr)}</tbody></table></div>
<p class="note">Window: prior 4pm close to 1:45pm, statement at 2:00pm. Excess of the daily risk-free rate. September 2026 is excluded (futures roll window).</p></section>"""
open("site/meetings.html", "w").write(page("meetings", "Every holdout meeting", "All 52 scheduled meetings from January 2020 to July 2026, with the window return, the state, the comparison with matched ordinary days, and what else came out that morning.", body))

# ---- Live record
LV = LIVE
done = [r for r in LV["meetings"] if r["status"] == "recorded"]
def lrow(r):
    st = r["status"]
    if st in ("recorded", "no decision (placebo)"):
        tag = ('<span class="pill">one contract</span>' if r.get("same_contract_fix") else "") + (f'<span class="pill">{r["note"]}</span>' if r.get("note") else "")
        return (f'<tr><td class="l" style="white-space:nowrap">{r["date"]}</td><td class="l">{"Recorded" if st == "recorded" else "No decision (placebo)"}</td><td>{r["window_bp"]:+.1f}</td>'
                f'<td>{r["overnight_bp"]:+.1f}</td><td>{r["morning_bp"]:+.1f}</td><td>{r["after_bp"]:+.1f}</td><td>{r["vix_lag"]:.1f}</td>'
                f'<td class="l">{"Anxious" if r["anxious"] else "Calm"}</td><td>{r["diff_bp"]:+.1f}</td><td class="l">{tag}</td></tr>')
    label = {"upcoming": "Upcoming", "awaiting data": "Awaiting prices", "awaiting same-contract prices": "Awaiting prices"}.get(st, st.capitalize())
    note = f'<span class="pill">{r["note"]}</span>' if r.get("note") else ""
    return f'<tr style="color:var(--muted)"><td class="l" style="white-space:nowrap">{r["date"]}</td><td class="l">{label}</td><td></td><td></td><td></td><td></td><td></td><td class="l"></td><td></td><td class="l">{note}</td></tr>'
if done:
    lk = kpis([("Meetings recorded", f'{len(done)}', f'since October 2026'), ("Mean window", f'{LV["mean_window_bp"]:+.1f}bp', "prior 4pm close to 1:45pm"),
               ("Vs same-VIX days", f'{LV["mean_diff_bp"]:+.1f}bp', "average of 5 nearest-VIX ordinary days"),
               ("Positive", f'{LV["positive"]} of {len(done)}', f'overnight part {LV["mean_overnight_bp"]:+.1f}bp')])
    lchart = card("Each meeting since the holdout", "Bars: the Fed window. Dashes: the same window on the 5 ordinary days since 2020 with the closest VIX a week before.", "c-live", "", "chart short")
else:
    lk = kpis([("Meetings recorded", "0", "first update pending"), ("Prices through", LV.get("last_price_date", "–"), "E-mini one-minute bars"),
               ("Awaiting prices", str(len(LV.get("pending", []))), (", ".join(LV.get("pending", [])) + ": filled at the next update") if LV.get("pending") else "none"), ("Next meeting", LV.get("next_meeting") or "–", "statement at 2:00pm")])
    lchart = '<div class="card"><h3>No meetings recorded yet</h3><p class="note">The first update fills in the meetings that have passed. The chart appears once at least one is recorded.</p></div>'
upd = f'Updated {LV.get("updated", "–")} · prices through {LV.get("last_price_date", "–")} · next meeting {LV.get("next_meeting") or "–"}'
body = lk + f"""<section><div class="kicker">Out of sample, after the holdout</div><h2>Does it keep going?</h2>
<p class="sub">The frozen test ended with September 2026. Each scheduled meeting since then is added here with the same window and state, checked automatically the morning after each meeting. With a handful of meetings this is a record, not a test: one meeting's standard deviation is about 80bp.</p>
{lchart}<p class="note">{upd}</p></section>
<section><div class="card" style="overflow-x:auto"><table><thead><tr><th class="l">Meeting</th><th class="l">Status</th><th>Window, bp</th><th>Overnight</th><th>Morning</th><th>After 1:45pm</th>
<th>VIX a week before</th><th class="l">State</th><th>Vs same-VIX days, bp</th><th class="l">Note</th></tr></thead><tbody>{''.join(lrow(r) for r in LV["meetings"])}</tbody></table></div>
<p class="note">Overnight: prior 4pm to 9:45am. Morning: 9:45am to 1:45pm. After: 1:45pm to 4pm, which includes the statement. Returns are futures returns with no risk-free deduction (about 1bp).
Every window is priced on one futures contract: when the most-traded contract changes inside a window, both prices are taken from the contract traded at the end of it.
The 27 October 2027 meeting makes no policy decision, so its window is a placebo and is not counted. Source: <code>code/17_live_record.py</code>, <code>data/live/</code>.</p></section>"""
open("site/live.html", "w").write(page("live", "Live record", "Every scheduled FOMC meeting after the frozen holdout, added automatically after each meeting.", body))

# ---- Methods
body = f"""<section style="margin-top:28px"><div class="kicker">Design</div><h2>One test, fixed before the data were seen</h2>
<ol class="checks"><li><b>Outcome.</b> Log return of S&amp;P 500 E-mini futures from the 4pm close of the previous session to 15 minutes before the statement, minus the daily risk-free rate.</li>
<li><b>State.</b> VIX close five trading days before the meeting, so the meeting cannot create its own label. Anxious if above 15.07, the 2010–19 median. Never re-estimated.</li>
<li><b>Benchmark.</b> The test asset is the market, so a market model has β = 1 and α is the mean. The benchmark is the same index on ordinary days with the nearest VIX.</li>
<li><b>Freeze.</b> Specification, threshold, window and inference written in the pre-analysis plan, code hashed (SHA-256) and tagged <code>spec-frozen</code> before any 2020+ estimate. Holdout run once.</li>
<li><b>Inference.</b> Year-clustered standard errors, wild cluster bootstrap (999 draws), matched-VIX placebo. With seven clusters, bootstrap and year-level p-values lead.</li>
<li><b>Exploratory.</b> Everything chosen after the run (robustness, release calendar, trade statistics) is labelled post-hoc and cannot change the frozen conclusion.</li></ol></section>
<section><div class="kicker">The measurement finding</div><h2>Eight 2011–12 statements came out around 12:30, not 2:15</h2>
<p class="sub">The standard rule puts statements at 2:15pm before March 2013. Checked against Federal Reserve pages, eight press-conference meetings released at 12:20–12:35, so their
“pre-announcement” windows contained the announcement. Corrected, the 2010–19 mean falls from 6.2 to 2.8bp and the apparent 2010–14 vs 2015–19 decline (9.8 vs 2.8bp) becomes 2.9 vs 2.8bp.
In this sample the drift did not disappear after 2015; it was near zero throughout the decade. The holdout, all at 2:00pm, is unaffected.</p></section>
<section><div class="kicker">Data</div><h2>Sources</h2><div class="card" style="margin-top:14px"><table><thead><tr><th class="l">What</th><th class="l">Source</th><th class="l">Check</th></tr></thead><tbody>
<tr><td class="l">Prices at fixed clock times</td><td class="l">CME E-mini one-minute bars, Databento, 2010 on</td><td class="l">Correlation 0.997 with WRDS TAQ SPY, 2010–17</td></tr>
<tr><td class="l">Meeting dates and statement times</td><td class="l">Federal Reserve calendars and statement pages</td><td class="l">Per-meeting check where the rule could fail</td></tr>
<tr><td class="l">VIX, risk-free rate</td><td class="l">CBOE VIX and Fama–French daily file via WRDS</td><td class="l">Merge counts logged</td></tr>
<tr><td class="l">Other releases</td><td class="l">ALFRED release-date files; Treasury refunding statements; ISM by rule</td><td class="l">Spot checks against known dates</td></tr></tbody></table></div></section>
<section><div class="kicker">Limits</div><h2>What could be wrong</h2><ol class="checks">
<li><b>Seven independent years.</b> Meeting-level tests overstate precision; the year-level p ≈ 0.09 is the honest headline.</li>
<li><b>Thin calm cell.</b> Nine meetings in three years; the state contrast is weakly identified.</li>
<li><b>Communication cannot vary.</b> Every meeting since 2019 had a press conference.</li>
<li><b>VIX as the state.</b> Equity volatility, not policy-rate uncertainty.</li>
<li><b>Calendar transcription.</b> ALFRED dates were transcribed through a web reader, not downloaded by script; ISM dates are rule-based.</li>
<li><b>No pre-2010 intraday data.</b> The 1994–2009 evidence enters only as published results.</li></ol></section>
<section><div class="kicker">Reproduce</div><h2>From the repository</h2>
<pre>pip install -r requirements.txt
make all            # tests, development estimates, figures, paper
make exploratory    # post-hoc robustness and release calendar (code/14, code/15)
python3 -I code/16_site.py   # this site</pre>
<p class="note">The holdout scripts (<code>code/08</code>, <code>code/09</code>) are run-once and not part of <code>make all</code>.</p></section>
<section><div class="kicker">Glossary</div><h2>Terms</h2><div class="card" style="margin-top:14px"><dl class="gloss">
<dt>Pre-FOMC drift</dt><dd>The average excess return in the hours before a scheduled Fed statement, before the decision is known.</dd>
<dt>Window</dt><dd>Prior 4pm close to 1:45pm on the meeting day, ending 15 minutes before a 2:00pm statement.</dd>
<dt>Anxious / calm</dt><dd>VIX five trading days before the meeting above / below 15.07.</dd>
<dt>Matched ordinary days</dt><dd>The five non-meeting days with the nearest lagged VIX in the same period.</dd>
<dt>Year-level p</dt><dd>t-test on the seven yearly mean differences, treating years as the independent units.</dd>
<dt>Wild cluster bootstrap</dt><dd>Resampling that flips the sign of whole years' residuals; reliable with few clusters.</dd></dl></div></section>"""
open("site/methods.html", "w").write(page("methods", "How it was built", "Design, data, the release-time correction, inference, limits and how to reproduce every number.", body))
open("site/.nojekyll", "w").write("")
print("site built:", sorted(os.listdir("site")))
