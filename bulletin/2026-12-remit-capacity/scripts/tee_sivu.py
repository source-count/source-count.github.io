"""Rakentaa Source Count -sivun site/bulletin/2026-12-remit-capacity/ tiedostosta tilastot.json.

Ulkoasu (<style>) kopioidaan tavu tavulta julkaistusta Fingrid-tiedotteesta, jotta sivusto
pysyy yhtenäisenä. Kaikki luvut tulevat tilastot.json-tiedostosta (laske_tilastot.py), paitsi
viiden käsin luetun tapauksen luokat (HAND), jotka on luettu kannasta 16.12. eikä niitä
julkaista tapauksittain. Tekstin väitteet tarkistetaan lopussa (CLAIMS); jos jokin ei päde,
sivua ei kirjoiteta.

Aja: python -B tee_sivu.py <polku julkaistuun bulletin/2026-12-fingrid-stall/index.html:ään>
"""
import html, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = sys.argv[1]
SLUG = "2026-12-remit-capacity"
OUTDIR = os.path.join(HERE, "site", "bulletin", SLUG)
LICENCE = "https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/"

t = json.load(open(os.path.join(HERE, "tilastot.json"), encoding="utf-8"))
page = open(TEMPLATE, encoding="utf-8").read()
STYLE = page[page.index("<style>"):page.index("</style>") + len("</style>")]

# Viisi satunnaista RF/DF-ylitystä luettiin käsin 16.12. (siemen tilastot.json:ssa).
HAND = {"timing": 2, "full_output_no_later_revision": 2, "single_half_hour": 1}

WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def esc(s):
    return html.escape(str(s), quote=True)


def num(n):
    return f"{n:,}"


def pct(x, nd=1):
    return f"{100 * x:.{nd}f} %"


def month_runs(keys):
    """['2025-02', '2025-03', '2026-05'] -> 'February–March 2025 and May 2026'."""
    ym = sorted({(int(k[:4]), int(k[5:7])) for k in keys})
    runs = []
    for y, m in ym:
        if runs and runs[-1][0] == y and runs[-1][2] == m - 1:
            runs[-1][2] = m
        else:
            runs.append([y, m, m])
    by_year = {}
    for y, a, b in runs:
        by_year.setdefault(y, []).append(MONTHS[a - 1] if a == b else f"{MONTHS[a - 1]}–{MONTHS[b - 1]}")
    parts = [(", ".join(v[:-1]) + " and " + v[-1] if len(v) > 1 else v[0]) + f" {y}" for y, v in by_year.items()]
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]


S, R = t["by_stage"], t["by_run_type"]
fin, prov, none = S["final"], S["provisional"], S["none"]
fin_n, prov_n = fin["exceeded"] + fin["within"], prov["exceeded"] + prov["within"]
shape = t["exceedance_shape"]["final"]
lat_ex, lat_in = t["later_revision"]["final exceeded"], t["later_revision"]["final within"]
F = t["faithfulness"]
U = t["by_unavailability_type"]
pl_ex, pl_in = U["final Planned exceeded"], U["final Planned within"]
un_ex, un_in = U["final Unplanned exceeded"], U["final Unplanned within"]
final_months = [k.split()[0] for k, v in t["by_month"].items() if k.endswith(" final") and v["exceeded"] + v["within"]]
prov_months = [k.split()[0] for k, v in t["by_month"].items() if k.endswith(" provisional") and v["exceeded"] + v["within"]]
pub_months = list(t["remit_revisions_by_publication_month"])
N = t["distinct_notices"]
H = {k: WORDS[v] for k, v in HAND.items()}
RUN_ORDER = ["II", "SF", "R1", "R2", "R3", "RF", "DF"]

run_rows = "".join(
    f"<tr><td>{run}</td><td>{'final' if run in ('RF', 'DF') else 'provisional'}</td><td>{num(v['exceeded'])}</td>"
    f"<td>{num(v['within'])}</td><td>{pct(v['exceeded_share'])}</td></tr>"
    for run, v in sorted(R.items(), key=lambda kv: RUN_ORDER.index(kv[0]) if kv[0] in RUN_ORDER else 99) if run != "none")
month_rows = "".join(
    f"<tr><td>{esc(k.split()[0])}</td><td>{esc(k.split()[1].replace('none', 'no metered data'))}</td><td>{num(v['exceeded'])}</td><td>{num(v['within'])}</td>"
    f"<td>{num(v['not_observable'])}</td></tr>"
    for k, v in t["by_month"].items())

CLAIMS = {
    "one result per checked notice revision": t["resolutions"] == t["questions"] == t["checked_revisions"],
    "stages add up to all results": fin_n + prov_n + none["not_observable"] == t["resolutions"],
    "no result without metered data is counted as exceeded or within": none["exceeded"] == none["within"] == 0,
    "final and provisional results cover different periods": max(final_months) < min(prov_months),
    "hand check drew 5 from all final exceedances": t["hand_check"]["pool"] == fin["exceeded"]
                                                     and sum(HAND.values()) == t["hand_check"]["drawn"] == 5,
    "exceedances come from fewer notices than revisions": N["final exceeded"] <= fin["exceeded"] and N["final observed"] <= fin_n,
    "every sampled assertion matched": F["faithful"] == F["audited"] == F["sampled"] and F["unauditable"] == 0,
    "share figures match the counts": abs(fin["exceeded_share"] - fin["exceeded"] / fin_n) < 1e-4
                                      and abs(prov["exceeded_share"] - prov["exceeded"] / prov_n) < 1e-4,
}
failed = [k for k, ok in CLAIMS.items() if not ok]
if failed:
    raise SystemExit("väitteet eivät päde: " + "; ".join(failed))

TITLE = f"Metered output went above the declared capacity in {fin['exceeded']} of {fin_n} checked outage notice revisions"
body = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(TITLE)}</title>

{STYLE}
</head>
<body>
<main>
<nav><a href="../../">Source Count</a></nav>
<h1>{esc(TITLE)}</h1>
<p class="sub">Great Britain REMIT outage notices checked against the units' metered output (Elexon B1610). Bulletin, ledger as of 16 December 2026.</p>
<p class="byline">By Joni Harju. Text prepared with AI assistance.</p>

<p>When a power station in Great Britain is unavailable or derated, its operator publishes a REMIT notice that states how much capacity the unit has available. We checked {num(t['resolutions'])} such statements against the unit's metered output. In final settlement data, metered output went above the declared capacity, plus a margin, in at least one half hour for {fin['exceeded']} of {fin_n} notice revisions ({pct(fin['exceeded_share'])}). This does not mean that those notices were wrong. Of five such cases that we read by hand, {H['timing']} were timing: the unit was running before its notice was updated or withdrawn. In {H['full_output_no_later_revision']}, the unit ran at or near full output while the notice in our records still declared a restriction, and {H['single_half_hour']} was a single half hour.</p>

<div class="tiles">
  <div class="tile"><div class="label">Final settlement data: output above the declared capacity</div><div class="value">{fin['exceeded']} of {fin_n}</div></div>
  <div class="tile"><div class="label">Provisional settlement data, a later period</div><div class="value">{prov['exceeded']} of {num(prov_n)}</div></div>
  <div class="tile"><div class="label">No metered data for the unit and time</div><div class="value">{none['not_observable']}</div></div>
  <div class="tile"><div class="label">Sampled notice fields that matched Elexon's own message</div><div class="value">{F['faithful']} of {F['audited']}</div></div>
</div>

<h2>1. What we checked</h2>
<ul>
  <li>Our ledger holds {num(t['remit_revisions_in_ledger'])} revisions of REMIT outage notices, published in {month_runs(pub_months)}. They come from our own capture of Elexon's REMIT data. They are not every notice for Great Britain in those months.</li>
  <li>For each revision that states a unit's available capacity or an outage profile, we asked one question: did the unit's metered output go above that capacity while the revision was in force? {num(t['checked_revisions'])} revisions had such a statement.</li>
  <li>A notice can be revised several times, and each revision states the capacity anew. We check each revision on its own. In final settlement data, the {fin_n} checked revisions belong to {N['final observed']} notices, and the {fin['exceeded']} exceedances to {N['final exceeded']} notices.</li>
  <li>A revision is in force from its event start or its own publication, whichever is later, until its event ends, the next revision of the same notice is published, or our records end. A revision published at or after the end of its event is checked over its own event window.</li>
  <li>"Above" means that the average output in a whole half hour was more than the declared capacity plus 1 MW or 2 %, whichever is larger. Average output is twice the metered volume of the half hour.</li>
  <li>Settlement runs II, SF, R1, R2 and R3 are provisional and can still change. RF and DF are final. Each checked revision has a result from exactly one run, the one in our metered data for its days, so no revision is counted twice.</li>
</ul>

<h2>2. Results</h2>
<div class="card"><div class="tablewrap"><table>
  <thead><tr><th>Settlement data</th><th>Above</th><th>Within</th><th>Share above</th><th>No metered data</th></tr></thead>
  <tbody>
  <tr><td>Final (RF, DF)</td><td>{fin['exceeded']}</td><td>{fin['within']}</td><td>{pct(fin['exceeded_share'])}</td><td>{fin['not_observable']}</td></tr>
  <tr><td>Provisional (II to R3)</td><td>{prov['exceeded']}</td><td>{prov['within']}</td><td>{pct(prov['exceeded_share'])}</td><td>{prov['not_observable']}</td></tr>
  <tr><td>No run</td><td>–</td><td>–</td><td>–</td><td>{none['not_observable']}</td></tr>
  </tbody></table></div>
  <p class="caption">Share above = above / (above + within). The final results are for notices in force in {month_runs(final_months)}. The provisional results are for notices in force in {month_runs(prov_months)}. The two shares cover different periods and should not be compared with each other.</p>
  <details><summary>Table: by settlement run</summary><div class="tablewrap"><table>
  <thead><tr><th>Run</th><th>Data</th><th>Above</th><th>Within</th><th>Share above</th></tr></thead>
  <tbody>{run_rows}</tbody></table></div></details>
  <details><summary>Table: by month in force</summary><div class="tablewrap"><table>
  <thead><tr><th>Month (UTC)</th><th>Data</th><th>Above</th><th>Within</th><th>No metered data</th></tr></thead>
  <tbody>{month_rows}</tbody></table></div></details>
</div>
<p>In final data, planned outages were above their declared capacity in {pl_ex} of {pl_ex + pl_in} cases ({pct(pl_ex / (pl_ex + pl_in))}) and unplanned outages in {un_ex} of {un_ex + un_in} ({pct(un_ex / (un_ex + un_in))}).</p>

<h2>3. What an exceedance looked like</h2>
<ul>
  <li>Of the {fin['exceeded']} final-data exceedances, {shape['one_exceeding_half_hour']} were above the declared capacity in only one half hour, and {shape['every_half_hour_exceeding']} in every half hour the revision was in force. The median exceedance covered {pct(shape['median_share_of_half_hours_exceeding'], 0)} of the half hours.</li>
  <li>We drew five of the {fin['exceeded']} at random and read them by hand. All five were planned outages, and in all five the metered unit was the unit named in the notice. We saw no sign of a unit mix-up or a metering error.
    <ul>
      <li>In {H['timing']}, the unit was producing before its notice was updated or withdrawn. The later revision is in our records.</li>
      <li>In {H['full_output_no_later_revision']}, the unit ran at or near full output during a declared outage or derating, and our records hold no later revision of the notice.</li>
      <li>In {H['single_half_hour']}, output was above the declared capacity in a single half hour of an outage that lasted several days.</li>
    </ul>
  </li>
  <li>Our records may lack a later revision that our capture did not receive. If they did, the check would treat the earlier revision as still in force. In final data, {lat_ex['later_revision_in_ledger']} of {lat_ex['claims']} exceedances ({pct(lat_ex['share'], 0)}) have a later revision in our records, against {lat_in['later_revision_in_ledger']} of {lat_in['claims']} ({pct(lat_in['share'], 0)}) of the revisions that stayed within. The difference is small, and it does not settle whether missing revisions explain some exceedances.</li>
</ul>

<h2>4. Why it matters</h2>
<p>REMIT notices are how the market learns which plants are available. When metered output is above the declared capacity, the published picture of available capacity was, for that half hour, lower than what the unit delivered. The notices are the operators' own statements, and the metered data is settlement data. This bulletin compares the two. It does not judge either.</p>

<h2>5. Is our copy of the notices right?</h2>
<p>We drew {F['sampled']} statements at random from all {num(F['inventory'])} in our ledger and compared each one, field by field, with Elexon's own message, fetched again on 16 December 2026. All {F['faithful']} matched. The 95 % interval for the share that match is {F['interval_95'][0]:.3f} to {F['interval_95'][1]:g} (Clopper–Pearson). This measures how accurately we copied the notices, not how many notices we have.</p>

<h2>6. Limits</h2>
<ul>
  <li>An exceedance is not a finding that a notice was wrong. The check does not look at causes.</li>
  <li>The final and provisional figures cover different periods. The gap between {pct(fin['exceeded_share'])} and {pct(prov['exceeded_share'])} does not show that provisional data overstates anything.</li>
  <li>We hold only the notices our capture collected, in the months listed above. We have not measured what share of all notices for Great Britain that is.</li>
  <li>Five cases read by hand is a small sample.</li>
  <li>For {none['not_observable']} statements there was no metered data for the unit and time. They are not in the shares.</li>
</ul>

<h2>7. How this was measured</h2>
<ul>
  <li>REMIT notices and B1610 metered volumes come from Elexon's Insights Solution API. Our ledger keeps each notice revision and each unit's metered day ({num(t['b1610_unit_days'])} unit-days, {t['b1610_first_day']} to {t['b1610_last_day']}) and writes one result per checked revision.</li>
  <li>This page publishes counts and shares from the ledger, and a summary of the five cases read by hand. It publishes no notice text, capacity, metered value, unit or market participant.</li>
  <li><a href="scripts/laske_tilastot.py">laske_tilastot.py</a> reads the ledger database and writes <a href="data/tilastot.json">tilastot.json</a>. <a href="scripts/tee_sivu.py">tee_sivu.py</a> builds this page from it (comments in Finnish). The database is not public. Its SHA-256 is in tilastot.json.</li>
</ul>

<p class="byline">Contains BMRS data © Elexon Limited copyright and database right 2026. Licence: <a href="{LICENCE}">BMRS Data Licence</a>. Elexon has not reviewed or endorsed this bulletin. Changes: notices and metered volumes were compared by the author, and only counts and shares are published.</p>
</main>
</body>
</html>
"""
if os.path.isdir(OUTDIR):
    shutil.rmtree(OUTDIR)
os.makedirs(os.path.join(OUTDIR, "scripts"))
os.makedirs(os.path.join(OUTDIR, "data"))
open(os.path.join(OUTDIR, "index.html"), "w", encoding="utf-8", newline="\n").write(body)
for f in ("laske_tilastot.py", "tee_sivu.py"):
    shutil.copyfile(os.path.join(HERE, f), os.path.join(OUTDIR, "scripts", f))
shutil.copyfile(os.path.join(HERE, "tilastot.json"), os.path.join(OUTDIR, "data", "tilastot.json"))
card = f"""<a class="item" href="bulletin/{SLUG}/">
  <span class="kind">Bulletin</span>
  <h2>{esc(TITLE)}</h2>
  <p>Great Britain REMIT outage notices checked against the units' metered output. In final settlement data, output went above the declared capacity in at least one half hour for {pct(fin['exceeded_share'])} of checked notice revisions. What that does and does not mean.</p>
</a>
"""
open(os.path.join(HERE, "etusivun-kortti.html"), "w", encoding="utf-8", newline="\n").write(card)
print("ok", OUTDIR, len(body), "chars; claims", len(CLAIMS), "all true")
