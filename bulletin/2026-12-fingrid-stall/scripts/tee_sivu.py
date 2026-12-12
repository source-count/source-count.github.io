"""Rakentaa Source Count -sivun site/bulletin/2026-12-fingrid-stall/ laskentatiedostoista.

Ulkoasu (<style>) ja kuvien vuorovaikutus (<script>) kopioidaan tavu tavulta julkaistusta
raportista, jotta sivusto pysyy yhtenäisenä. Kaikki luvut tulevat tiedostoista
tilastot.json, aikajana.csv, slotit.csv ja vertailu.json. Tekstin väitteet tarkistetaan
lopussa (CLAIMS); jos jokin ei päde, sivua ei kirjoiteta.

Aja: python -B tee_sivu.py <polku julkaistuun report/index.html:ään>
"""
import csv, datetime as dt, html, json, math, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT = sys.argv[1]
OUTDIR = os.path.join(HERE, "site", "bulletin", "2026-12-fingrid-stall")

st = json.load(open(os.path.join(HERE, "tilastot.json"), encoding="utf-8"))
vt = json.load(open(os.path.join(HERE, "vertailu.json"), encoding="utf-8"))
tl = list(csv.DictReader(open(os.path.join(HERE, "aikajana.csv"), encoding="utf-8")))
slots = list(csv.DictReader(open(os.path.join(HERE, "slotit.csv"), encoding="utf-8")))
report = open(REPORT, encoding="utf-8").read()
STYLE = report[report.index("<style>"):report.index("</style>") + len("</style>")]
SCRIPT = report[report.rindex("<script>"):report.rindex("</script>") + len("</script>")]

NAMES = {  # data.fingrid.fi/en/datasets/<id>, sivujen otsikot luettu 2026-12-12
    358: "Electricity consumption by customer type at accounting points in Finnish distribution networks",
    359: "Electricity consumption by metering method in Finnish distribution networks",
    360: "Electricity consumption by user group in Finnish distribution networks",
    361: "Electricity consumption in Finnish distribution networks based on estimated yearly consumption",
    362: "Small-scale electricity surplus production by production type at accounting points in Finnish distribution networks",
}


def esc(s):
    return html.escape(str(s), quote=True)


def d(s):
    return dt.date.fromisoformat(s[:10])


def fmt(day):
    return f"{day.day} {day.strftime('%B')}"


def fmts(day):
    return f"{day.day} {day.strftime('%b')}"


A = st["aineistot"]
s358 = A["358"]["jumit_vahintaan_2_ajoa"][0]
s361 = A["361"]["jumit_vahintaan_2_ajoa"][0]
stuck_end = d(s358["endTime_jumissa"])
last_moved, back_run, back_end = d(s358["viimeinen_liikkunut_ajo"]), d(s358["palasi_ajossa"]), d(s358["palasi_endTime"])
first_stuck, last_stuck = d(s358["ensimmainen_jumiajo"]), d(s358["viimeinen_jumiajo"])
stall_days = (back_run - last_moved).days
missing_days = (back_end - stuck_end).days
last_check = d(st["viimeisin_ajo"])
series = {ds: sorted((r for r in tl if r["aineisto"] == str(ds)), key=lambda r: r["ajo_paiva_utc"]) for ds in (358, 359, 360, 361, 362, 124, 193)}
lag = {ds: [float(r["viive_h"]) / 24 for r in rows] for ds, rows in series.items()}
days = [r["ajo_paiva_utc"] for r in series[358]]
stuck_checks = sum(1 for x in days if first_stuck <= d(x) <= last_stuck)
checks_361 = sum(1 for x in days if d(x) >= d(s361["ensimmainen_jumiajo"]))
lag361_now = lag[361][-1]
partial = [s for s in slots if s["tulos"] == "partial"]
planned, incomplete = sum(int(s["suunniteltu"]) for s in partial), sum(int(s["kesken"]) for s in partial)
no_run = [s["slotti"] for s in slots if s["tulos"] == "ei_ajoa" and d(s["slotti"]) < last_check]
norm, stall = vt["tavallinen"], vt["jumi"]


def pct(x, nd):
    return f"{100 * x:.{nd}f} %"


def rng(g, key, nd):
    v = [g["aineistot"][k][key] for k in ("358", "359", "360")]
    lo, hi = f"{100 * min(v):.{nd}f}", f"{100 * max(v):.{nd}f}"
    return f"{lo}–{hi} %" if lo != hi else f"{lo} %"


# ------------------------------------------------------------- figure: days behind per daily check
W, H = 720, 280
M = {"l": 56, "r": 96, "t": 16, "b": 40}
ymax = math.ceil(max(max(lag[358]), max(lag[361])) / 5) * 5
xs = [M["l"] + i / (len(days) - 1) * (W - M["l"] - M["r"]) for i in range(len(days))]
ph = H - M["t"] - M["b"]
ym = lambda v: M["t"] + ph - v / ymax * ph
parts = []
for t in range(0, ymax + 1, 5):
    parts.append(f'<line class="grid" x1="{M["l"]}" x2="{W - M["r"]}" y1="{ym(t):.1f}" y2="{ym(t):.1f}"/>')
    parts.append(f'<text class="tick" x="{M["l"] - 8}" y="{ym(t) + 4:.1f}" text-anchor="end">{t} d</text>')
parts.append(f'<line class="axis" x1="{M["l"]}" x2="{W - M["r"]}" y1="{H - M["b"]}" y2="{H - M["b"]}"/>')
for i, x in enumerate(days):
    if d(x).day in (1, 15):
        parts.append(f'<text class="tick" x="{xs[i]:.1f}" y="{H - M["b"] + 18}" text-anchor="middle">{esc(fmts(d(x)))}</text>')
for ds, cls in ((361, "s2"), (358, "s1")):
    pts = " ".join(f"{x:.1f},{ym(v):.1f}" for x, v in zip(xs, lag[ds]))
    parts.append(f'<polyline class="line {cls}" points="{pts}"/>')
lab358 = "358, 359, 360"
parts.append(f'<text class="label" x="{xs[-1] + 8:.1f}" y="{ym(lag[358][-1]) + 4:.1f}">{lab358}</text>')
parts.append(f'<text class="label" x="{xs[-1] + 8:.1f}" y="{ym(lag[361][-1]) + 4:.1f}">361</text>')
parts.append(f'<text class="tick" x="{(M["l"] + W - M["r"]) / 2}" y="{H - 4}" text-anchor="middle">Daily check, {days[0]} to {days[-1]}</text>')
pts_json = [{"x": round(x, 1), "rows": [[f"{lag[358][i]:.1f} days behind", lab358, "s1"],
                                        [f"{lag[361][i]:.1f} days behind", "361", "s2"],
                                        [days[i], "check (UTC day)"]]} for i, x in enumerate(xs)]
svg = (f'<div class="chart" id="fig1" data-points="{esc(json.dumps(pts_json))}">'
       f'<svg viewBox="0 0 {W} {H}" role="img" aria-labelledby="fig1-title" tabindex="0">' + "".join(parts)
       + f'<line class="crosshair" x1="0" x2="0" y1="{M["t"]}" y2="{H - M["b"]}" visibility="hidden"/>'
       + f'<rect class="hit" x="{M["l"]}" y="{M["t"]}" width="{W - M["l"] - M["r"]}" height="{ph}"/>'
       + '</svg><div class="tooltip" role="status" hidden></div></div>')

rows_tbl = "".join(
    f"<tr><td>{r358['ajo_paiva_utc']}</td><td>{r358['viimeisin_endTime_utc']}</td><td>{float(r358['viive_h'])/24:.1f}</td>"
    f"<td>{r361['viimeisin_endTime_utc']}</td><td>{float(r361['viive_h'])/24:.1f}</td></tr>"
    for r358, r361 in zip(series[358], series[361]) if d(r358["ajo_paiva_utc"]) >= last_moved - dt.timedelta(days=1))
cmp_rows = "".join(
    f"<tr><td>{k}</td><td>{norm['aineistot'][k]['rivit']:,}</td><td>{pct(norm['aineistot'][k]['muuttunut_osuus'], 1)}</td>"
    f"<td>{pct(norm['aineistot'][k]['suht_muutos_mediaani'], 2)}</td><td>{stall['aineistot'][k]['rivit']:,}</td>"
    f"<td>{pct(stall['aineistot'][k]['muuttunut_osuus'], 1)}</td><td>{pct(stall['aineistot'][k]['suht_muutos_mediaani'], 3)}</td></tr>"
    for k in ("358", "359", "360"))
slot_rows = "".join(
    f"<tr><td>{s['slotti']}</td><td>{esc(s['tulos'].replace('ei_ajoa', 'no run').replace('partial', 'incomplete'))}</td>"
    f"<td>{s['suunniteltu']}</td><td>{s['onnistunut']}</td><td>{s['kesken']}</td></tr>"
    for s in slots if d("2026-11-27") <= d(s["slotti"]) <= d("2026-12-10"))
ds_list = "".join(f'<li><a href="https://data.fingrid.fi/en/datasets/{k}">{k}</a>: {esc(v)}</li>' for k, v in NAMES.items())

CLAIMS = {
    "358, 359 and 360 have identical lag at every check": lag[358] == lag[359] == lag[360],
    "359 and 360 stalled exactly like 358": A["359"]["jumit_vahintaan_2_ajoa"][0] == s358 == A["360"]["jumit_vahintaan_2_ajoa"][0],
    "361 stalled at the same hour": s361["endTime_jumissa"] == s358["endTime_jumissa"] and s361["palasi_ajossa"] is None,
    "361 is still stalled at the last check": series[361][-1]["viimeisin_endTime_utc"] == s361["endTime_jumissa"],
    "124 and 193 never stalled": not A["124"]["jumit_vahintaan_2_ajoa"] and not A["193"]["jumit_vahintaan_2_ajoa"],
    "362 stalls were short (at most 2 extra checks each)": all(
        (d(s["palasi_ajossa"]) - d(s["ensimmainen_jumiajo"])).days <= 2 for s in A["362"]["jumit_vahintaan_2_ajoa"]),
    "every missing day appeared complete on the return check": all(
        st["viimeisin_ajo_riveja_paivassa"][k][day] == st["viimeisin_ajo_riveja_paivassa"][k]["2026-11-22"]
        for k in ("358", "359", "360") for day in st["viimeisin_ajo_riveja_paivassa"][k]),
    "late values changed less than normal ones in every dataset": all(
        stall["aineistot"][k]["suht_muutos_mediaani"] < norm["aineistot"][k]["suht_muutos_mediaani"] / 10 for k in ("358", "359", "360")),
}
failed = [k for k, ok in CLAIMS.items() if not ok]
if failed:
    raise SystemExit("väitteet eivät päde: " + "; ".join(failed))

body = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Four Fingrid Datahub datasets stopped updating for {stall_days} days</title>

{STYLE}
</head>
<body>
<main>
<nav><a href="../../">Source Count</a></nav>
<h1>Four Fingrid Datahub datasets stopped updating for {stall_days} days</h1>
<p class="sub">Daily captures of Fingrid open data, {fmt(d(days[0]))} to {fmt(last_check)} {last_check.year}. Bulletin, data through the {fmt(last_check)} check.</p>
<p class="byline">By Joni Harju. Text prepared with AI assistance.</p>

<p>Four Datahub datasets on data.fingrid.fi stopped receiving new days after {fmt(stuck_end - dt.timedelta(days=1))}. Three of them caught up all at once on {fmt(back_run)}: all {missing_days} missing days appeared in a single check. The fourth, dataset 361, is still stalled. The values that appeared late also behaved differently from normal first publications: in the three days after they appeared, they changed by a median of {rng(stall, 'suht_muutos_mediaani', 2)}, against {rng(norm, 'suht_muutos_mediaani', 1)} after a normal first publication. The early, provisional versions of these days were never published.</p>

<div class="tiles">
  <div class="tile"><div class="label">Days without new data (358, 359, 360)</div><div class="value">{stall_days}</div></div>
  <div class="tile"><div class="label">Dataset 361 behind on {fmts(last_check)}</div><div class="value">{lag361_now:.1f} days</div></div>
  <div class="tile"><div class="label">Median change in the first 3 days, normal first publication</div><div class="value">{rng(norm, 'suht_muutos_mediaani', 1)}</div></div>
  <div class="tile"><div class="label">Median change in the first 3 days, values published late</div><div class="value">{rng(stall, 'suht_muutos_mediaani', 2)}</div></div>
</div>

<h2>1. What happened</h2>
<div class="card">
  <h3 id="fig1-title">How far behind the published data was at each daily check</h3>
  <div class="legend"><span><span class="key" style="background: var(--series-1)"></span>358, 359, 360 (identical at every check)</span><span><span class="key" style="background: var(--series-2)"></span>361</span></div>
  {svg}
  <p class="caption">Days from the end of the latest published hour to our daily check. Normally the data runs about {A['358']['viive_h_mediaani']/24:.1f} days behind (median over {st['ajoja']} checks). From {fmt(first_stuck)} to {fmt(last_stuck)} the latest hour stayed at {s358['endTime_jumissa']} in {stuck_checks} consecutive checks.</p>
  <details><summary>Table: the checks from {fmts(last_moved - dt.timedelta(days=1))} on</summary><div class="tablewrap"><table>
  <thead><tr><th>Check (UTC day)</th><th>358: latest hour ends</th><th>358: days behind</th><th>361: latest hour ends</th><th>361: days behind</th></tr></thead>
  <tbody>{rows_tbl}</tbody></table></div></details>
</div>
<ul>
  <li>Datasets 358, 359, 360 and 361 stopped receiving new days after {fmt(stuck_end - dt.timedelta(days=1))} (UTC).</li>
  <li>On {fmt(back_run)}, datasets 358, 359 and 360 caught up. All {missing_days} missing days ({fmts(stuck_end)} to {fmts(back_end - dt.timedelta(days=1))}) were complete in that check. Since then they have run at their normal lag.</li>
  <li><strong>Dataset 361 is still stalled.</strong> On {fmt(last_check)} it was {lag361_now:.1f} days behind, its {checks_361}th consecutive check without new data.</li>
  <li>Dataset 362, from the same platform, had two short delays of one to two days. Datasets 124 and 193, which do not come from Datahub, were not affected (median {A['124']['viive_h_mediaani']:.0f} hours behind).</li>
</ul>

<h2>2. Why it matters</h2>
<p>Datahub values are normally revised for weeks after they first appear. In the three days after a normal first publication, the median change per changed row was {rng(norm, 'suht_muutos_mediaani', 1)}. The values that appeared late on {fmt(back_run)} changed by a median of only {rng(stall, 'suht_muutos_mediaani', 2)} in the following three days.</p>
<p>So the stall did not only delay the data. The first published version of {fmts(stuck_end)} to {fmts(back_end - dt.timedelta(days=1))} changed far less afterwards than a normal first version does, and it reached users {(back_run - (back_end - dt.timedelta(days=1))).days} to {(back_run - stuck_end).days} days after the day it describes. Anyone who stores values as first published now has these days without their early versions. Anyone who measures revisions cannot measure the first part of them for these days. That gap cannot be filled afterwards.</p>
<div class="card"><div class="tablewrap"><table>
  <thead><tr><th>Dataset</th><th>Normal: rows</th><th>Normal: changed</th><th>Normal: median change</th><th>Late: rows</th><th>Late: changed</th><th>Late: median change</th></tr></thead>
  <tbody>{cmp_rows}</tbody></table></div>
  <p class="caption">Each value at its first appearance compared with the same value three days later. Normal: {norm['kohdepaivia']} target days, 1–20 November. Late: {stall['kohdepaivia']} target days, {fmts(stuck_end)} to {fmts(back_end - dt.timedelta(days=1))}, first seen on {fmts(back_run)}. Median change is over the rows that changed.</p>
</div>

<h2>3. What our own capture lost</h2>
<p>Our revision capture runs daily at 16:00 UTC and reads 16 fixed observations: datasets 358 and 359 at ages 5, 6, 7, 10, 14, 21 and 35 days, and dataset 400 at ages 1 and 7 days. On the {len(partial)} affected days it planned {planned} measurements, and {incomplete} came back empty. The empty ones were observations of 358 and 359 at ages 5 to 14 days for target days from {fmts(stuck_end)} on. They cannot be collected again.{' Separately, the capture did not run on ' + ', '.join(fmt(d(x)) for x in no_run) + ' because our own machine was off.' if no_run else ''}</p>
<details><summary>Table: daily capture results, 27 November to 10 December</summary><div class="tablewrap"><table>
<thead><tr><th>Day</th><th>Result</th><th>Planned</th><th>Successful</th><th>Empty</th></tr></thead>
<tbody>{slot_rows}</tbody></table></div></details>

<h2>4. Contact with Fingrid</h2>
<p>We told Fingrid Datahub about the delay on 3 December, and wrote again on 8 December and on 9 December, when three of the datasets had returned. By {fmt(last_check)} we had not received a reply. When we checked the pages of datasets 358 and 359 on 3 December, they showed no notice of a delay.</p>

<h2>5. How this was measured</h2>
<ul>
  <li>A daily check, normally at 09:15 UTC, reads datasets 358–362, 124 and 193 from the public data.fingrid.fi API over a 45-day window. Every response is stored with its SHA-256 hash.</li>
  <li>"Days behind" is the time from the end of the latest published hour to the request.</li>
  <li>The counts come from short scripts that read only the stored responses. The scripts and their outputs are linked below.</li>
</ul>

<h2>6. Limits</h2>
<ul>
  <li>The check runs once a day, so the start and end of the stall are known only to within a day.</li>
  <li>This is one event. The comparison pools {stall['kohdepaivia']} late days and {norm['kohdepaivia']} normal days in three datasets. The difference is large, but the data does not show why it happened.</li>
  <li>We do not know the cause. We describe only what the public data showed.</li>
</ul>

<h2>Datasets</h2>
<ul>{ds_list}</ul>

<h2>Scripts and outputs</h2>
<ul>
  <li>Scripts: <a href="scripts/laske_aikajana.py">laske_aikajana.py</a>, <a href="scripts/laske_slotit.py">laske_slotit.py</a>, <a href="scripts/laske_vertailu.py">laske_vertailu.py</a>, <a href="scripts/tee_sivu.py">tee_sivu.py</a> (comments in Finnish).</li>
  <li>Outputs: <a href="data/aikajana.csv">aikajana.csv</a>, <a href="data/tilastot.json">tilastot.json</a>, <a href="data/slotit.csv">slotit.csv</a>, <a href="data/vertailu.json">vertailu.json</a>.</li>
</ul>

<p class="byline">Datasets 358–362: Source Fingrid Datahub Oy / data.fingrid.fi CC BY 4.0. Datasets 124 and 193: Source Fingrid / data.fingrid.fi, license CC 4.0 BY. Licence: <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Changes: values were captured daily and compared across captures; lags, counts and shares were computed by the author. The original material is unmodified at the links above.</p>
</main>
{SCRIPT}
</body>
</html>
"""
if os.path.isdir(OUTDIR):
    shutil.rmtree(OUTDIR)
os.makedirs(os.path.join(OUTDIR, "scripts"))
os.makedirs(os.path.join(OUTDIR, "data"))
open(os.path.join(OUTDIR, "index.html"), "w", encoding="utf-8", newline="\n").write(body)
for f in ("laske_aikajana.py", "laske_slotit.py", "laske_vertailu.py", "tee_sivu.py"):
    shutil.copyfile(os.path.join(HERE, f), os.path.join(OUTDIR, "scripts", f))
for f in ("aikajana.csv", "tilastot.json", "slotit.csv", "vertailu.json"):
    shutil.copyfile(os.path.join(HERE, f), os.path.join(OUTDIR, "data", f))
card = f"""<a class="item" href="bulletin/2026-12-fingrid-stall/">
  <span class="kind">Bulletin</span>
  <h2>Four Fingrid Datahub datasets stopped updating for {stall_days} days</h2>
  <p>Four electricity consumption datasets on data.fingrid.fi received no new days after {fmt(stuck_end - dt.timedelta(days=1))} {stuck_end.year}. Three caught up all at once on {fmt(back_run)}; dataset 361 is still stalled. The early, provisional versions of the missing days were never published.</p>
</a>
"""
assert all(NAMES[k].startswith("Electricity consumption") for k in (358, 359, 360, 361))
open(os.path.join(HERE, "etusivun-kortti.html"), "w", encoding="utf-8", newline="\n").write(card)
print("ok", OUTDIR, len(body), "chars; claims", len(CLAIMS), "all true")
