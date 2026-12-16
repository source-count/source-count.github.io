"""Rakentaa Source Count -sivun bulletin/2026-12-remit-capacity/ tiedostosta tilastot.json.

Ulkoasu (<style>) kopioidaan tavu tavulta julkaistusta Fingrid-tiedotteesta. Kaikki luvut ja
luokat tulevat tilastot.json-tiedostosta (laske_tilastot.py), myös viiden käsin luetun tapauksen
luokat ja tarkistuksen marginaali. Ennen kirjoittamista tarkistetaan tilastojen sisäinen
johdonmukaisuus (CLAIMS). Kirjoittamisen jälkeen erillinen tarkista_sivu.py lukee valmiin sivun ja
etusivun kortin ja vertaa jokaista lukua ja taulukon solua tilastoihin. Jos jokin ei täsmää, tulos
poistetaan eikä mitään jää kirjoitetuksi.

Aja työkansiossa:  python -B tee_sivu.py <julkaistu bulletin/2026-12-fingrid-stall/index.html>
Aja julkaistussa repossa, kansiosta bulletin/2026-12-remit-capacity/:
                   python -B scripts/tee_sivu.py
  Silloin tilastot luetaan tiedostosta data/tilastot.json ja tyyli viereisestä Fingrid-tiedotteesta.
  Tulos kirjoitetaan kansioon _rebuild/, ja lopuksi kerrotaan, onko se tavu tavulta sama kuin
  julkaistu index.html. Jos ei ole, paluukoodi on 1.
"""
import html, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SLUG = "2026-12-remit-capacity"
PUBLISHED = os.path.basename(HERE) == "scripts"
if PUBLISHED:
    BULLETIN = os.path.dirname(HERE)
    STATS = os.path.join(BULLETIN, "data", "tilastot.json")
    TEMPLATE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BULLETIN, "..", "2026-12-fingrid-stall", "index.html")
    OUTDIR = os.path.join(BULLETIN, "_rebuild")
    CARD = os.path.join(OUTDIR, "etusivun-kortti.html")
else:
    STATS = os.path.join(HERE, "tilastot.json")
    TEMPLATE = sys.argv[1]
    OUTDIR = os.path.join(HERE, "site", "bulletin", SLUG)
    CARD = os.path.join(HERE, "etusivun-kortti.html")
LICENCE = "https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/"

t = json.load(open(STATS, encoding="utf-8"))
page = open(TEMPLATE, encoding="utf-8").read()
STYLE = page[page.index("<style>"):page.index("</style>") + len("</style>")]

WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
RUN_ORDER = ["II", "SF", "R1", "R2", "R3", "RF", "DF"]
PART_NAMES = {"available": "available capacity", "unavailable": "unavailable capacity",
              "normal": "normal capacity", "type": "outage type", "profile": "outage profile"}


def esc(s):
    return html.escape(str(s), quote=True)


def num(n):
    return f"{n:,}"


def pct(x, nd=1):
    return f"{100 * x:.{nd}f} %"


def listing(items):
    return ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 else items[0]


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
    return listing([listing(v) + f" {y}" for y, v in by_year.items()])


def day_text(iso):
    return f"{int(iso[8:10])} {MONTHS[int(iso[5:7]) - 1]} {int(iso[:4])}"


S, R, M = t["by_stage"], t["by_run_type"], t["by_month"]
fin, prov, none = S["final"], S["provisional"], S["none"]
fin_n, prov_n = fin["exceeded"] + fin["within"], prov["exceeded"] + prov["within"]
shape = t["exceedance_shape"]["final"]
lat_ex, lat_in = t["later_revision"]["final exceeded"], t["later_revision"]["final within"]
F = t["faithfulness"]
U = t["by_unavailability_type"]
N = t["distinct_notices"]
HC = t["hand_check"]
CAT = HC["categories"]
CR = t["check_rules"]
PARTS = t["statement_parts_in_inventory"]
margin_mw = CR["absolute_tolerance_kw"] / 1000
margin_pct = float(CR["relative_tolerance"]) * 100
pl_ex, pl_in = U["final Planned exceeded"], U["final Planned within"]
un_ex, un_in = U["final Unplanned exceeded"], U["final Unplanned within"]
final_months = [k.split()[0] for k, v in M.items() if k.endswith(" final") and v["exceeded"] + v["within"]]
prov_months = [k.split()[0] for k, v in M.items() if k.endswith(" provisional") and v["exceeded"] + v["within"]]
pub_months = list(t["remit_revisions_by_publication_month"])
checked_day = day_text(F["checked_at"])


def run_sum(runs, outcome):
    return sum(v[outcome] for k, v in R.items() if k in runs)


def month_sum(stage, outcome):
    return sum(v[outcome] for k, v in M.items() if k.endswith(" " + stage))


def share_ok(v):
    n = v["exceeded"] + v["within"]
    if v["exceeded_share"] is None or not n:
        return v["exceeded_share"] is None and not n
    return abs(v["exceeded_share"] - v["exceeded"] / n) < 5e-5


CLAIMS = {
    "one result per checked notice revision": t["resolutions"] == t["questions"] == t["checked_revisions"],
    "stages add up to all results": fin_n + prov_n + none["not_observable"] == t["resolutions"],
    "no result without metered data is counted as exceeded or within": none["exceeded"] == none["within"] == 0,
    "run table adds up to the stages": all(
        run_sum(runs, o) == S[st][o] for st, runs in (("final", ("RF", "DF")), ("provisional", ("II", "SF", "R1", "R2", "R3")))
        for o in ("exceeded", "within", "not_observable")) and R.get("none", {}).get("not_observable", 0) == none["not_observable"]
        and set(R) <= set(RUN_ORDER) | {"none"},
    "month table adds up to the stages": all(month_sum(st, o) == S[st][o] for st in ("final", "provisional", "none")
                                             for o in ("exceeded", "within", "not_observable")),
    "every share is its own count over its own total": all(share_ok(v) for table in (S, R, M) for v in table.values()),
    "planned and unplanned add up to the final stage": pl_ex + un_ex == fin["exceeded"] and pl_in + un_in == fin["within"],
    "outage types add up to all results": sum(U.values()) == t["resolutions"],
    "publication months add up to the revisions": sum(t["remit_revisions_by_publication_month"].values()) == t["remit_revisions_in_ledger"],
    "checked revisions are among the revisions": t["checked_revisions"] <= t["remit_revisions_in_ledger"],
    "final and provisional results cover different periods": max(final_months) < min(prov_months),
    "later-revision groups are the stage groups": all(
        t["later_revision"][f"{st} {o}"]["claims"] == S[st][o] for st in ("final", "provisional") for o in ("exceeded", "within")),
    "later-revision shares are their counts": all(
        0 <= v["later_revision_in_ledger"] <= v["claims"] and abs(v["share"] - v["later_revision_in_ledger"] / v["claims"]) < 5e-5
        for v in t["later_revision"].values()),
    "exceedance shapes fit inside the exceedances": shape["claims"] == fin["exceeded"]
        and shape["one_exceeding_half_hour"] + shape["every_half_hour_exceeding"] <= shape["claims"]
        and 0 < shape["median_share_of_half_hours_exceeding"] <= 1,
    "notices are no more than revisions": N["final exceeded"] <= fin["exceeded"] and N["final within"] <= fin["within"]
        and max(N["final exceeded"], N["final within"]) <= N["final observed"] <= N["final exceeded"] + N["final within"]
        and N["final observed"] <= fin_n,
    "hand check drew 5 from all final exceedances": HC["pool"] == fin["exceeded"] and HC["drawn"] == 5,
    "hand-check categories cover the draw, none left over": sum(CAT.values()) == HC["drawn"] and not CAT.get("other")
        and set(CAT) <= {"timing", "full_output_no_later_revision", "single_half_hour"},
    "hand-check counts fit the draw": 0 <= HC["planned"] <= HC["drawn"] and 0 <= HC["metered_unit_is_notice_unit"] <= HC["drawn"],
    "every sampled statement matched": F["faithful"] == F["audited"] == F["sampled"] and F["unauditable"] == 0,
    "the interval is Clopper–Pearson for the counts": F["faithful"] == F["audited"]
        and abs(F["interval_95"][0] - 0.025 ** (1 / F["audited"])) < 5e-5 and F["interval_95"][1] == 1,
    "statement parts add up to the inventory": sum(PARTS.values()) == F["inventory"] and set(PARTS) <= set(PART_NAMES),
    "the sample is smaller than the inventory": F["sampled"] < F["inventory"],
    "the attribution year is the year of the check": t["attribution"].endswith(F["checked_at"][:4]),
}
failed = [k for k, ok in CLAIMS.items() if not ok]
if failed:
    raise SystemExit("väitteet eivät päde: " + "; ".join(failed))


def were(n):
    return "were" if n > 1 else "was"


lead_hand = []
if CAT.get("timing"):
    lead_hand.append(f"{WORDS[CAT['timing']]} {were(CAT['timing'])} timing: the unit was running before its notice was updated or withdrawn.")
rest = []
if CAT.get("full_output_no_later_revision"):
    rest.append(f"in {WORDS[CAT['full_output_no_later_revision']]}, the unit ran at or near full output while the notice in our records still declared a restriction")
if CAT.get("single_half_hour"):
    rest.append(f"{WORDS[CAT['single_half_hour']]} {were(CAT['single_half_hour'])} a single half hour")
if rest:
    lead_hand.append((rest[0][0].upper() + rest[0][1:] if lead_hand else rest[0]) + "".join(", and " + r for r in rest[1:]) + ".")
hand_items = []
if CAT.get("timing"):
    hand_items.append(f"<li>In {WORDS[CAT['timing']]}, the unit was producing before its notice was updated or withdrawn. The later revision is in our records.</li>")
if CAT.get("full_output_no_later_revision"):
    hand_items.append(f"<li>In {WORDS[CAT['full_output_no_later_revision']]}, the unit ran at or near full output during a declared outage or derating, and our records hold no later revision of the notice.</li>")
if CAT.get("single_half_hour"):
    hand_items.append(f"<li>In {WORDS[CAT['single_half_hour']]}, output was above the declared capacity in a single half hour.</li>")


def of_five(k):
    return "all five" if HC[k] == HC["drawn"] else f"{WORDS.get(HC[k], 'none')} of the five"


run_rows = "".join(
    f"<tr><td>{run}</td><td>{'final' if run in ('RF', 'DF') else 'provisional'}</td><td>{num(R[run]['exceeded'])}</td>"
    f"<td>{num(R[run]['within'])}</td><td>{pct(R[run]['exceeded_share'])}</td></tr>"
    for run in RUN_ORDER if run in R)
month_rows = "".join(
    f"<tr><td>{esc(k.split()[0])}</td><td>{esc(k.split()[1].replace('none', 'no metered data'))}</td><td>{num(v['exceeded'])}</td>"
    f"<td>{num(v['within'])}</td><td>{num(v['not_observable'])}</td></tr>"
    for k, v in M.items())
parts_text = listing([PART_NAMES[p] for p in PART_NAMES if p in PARTS])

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
<p class="sub">Great Britain REMIT outage notices checked against the units' metered output (Elexon B1610). Bulletin, ledger as of {checked_day}.</p>
<p class="byline">By Joni Harju. Text prepared with AI assistance.</p>

<p>When a power station in Great Britain is unavailable or derated, its operator publishes a REMIT notice that states how much capacity the unit has available. We checked {num(t['resolutions'])} such statements against the unit's metered output, and {num(fin_n + prov_n)} of them had metered data for their time. In final settlement data, metered output went above the declared capacity, plus a margin, in at least one half hour for {fin['exceeded']} of {fin_n} notice revisions ({pct(fin['exceeded_share'])}). This does not mean that those notices were wrong. Of five such cases that we read by hand, {" ".join(lead_hand)}</p>

<div class="tiles">
  <div class="tile"><div class="label">Final settlement data: output above the declared capacity</div><div class="value">{fin['exceeded']} of {fin_n}</div></div>
  <div class="tile"><div class="label">Provisional settlement data, a later period</div><div class="value">{prov['exceeded']} of {num(prov_n)}</div></div>
  <div class="tile"><div class="label">No metered data for the unit and time</div><div class="value">{none['not_observable']}</div></div>
  <div class="tile"><div class="label">Sampled notice statements that matched Elexon's own message</div><div class="value">{F['faithful']} of {F['audited']}</div></div>
</div>
<p class="caption">The first two figures cover different periods. Do not compare them with each other.</p>

<h2>1. What we checked</h2>
<ul>
  <li>Our ledger holds {num(t['remit_revisions_in_ledger'])} revisions of REMIT outage notices, published in {month_runs(pub_months)}. They come from our own capture of Elexon's REMIT data. They are not every notice for Great Britain in those months.</li>
  <li>For each revision that states a unit's available capacity or an outage profile, we asked one question: did the unit's metered output go above that capacity while the revision was in force? {num(t['checked_revisions'])} revisions had such a statement.</li>
  <li>A notice can be revised several times, and each revision states the capacity anew. We check each revision on its own. In final settlement data, the {fin_n} checked revisions belong to {N['final observed']} notices, and the {fin['exceeded']} exceedances to {N['final exceeded']} notices.</li>
  <li>A revision is in force from its event start or its own publication, whichever is later, until its event ends, a revision of the same notice is published after it, or our records end. A revision published at or after the end of its event is checked over its own event window. Only whole half hours inside that time are compared.</li>
  <li>"Above" means that the average output in a whole half hour was more than the declared capacity plus {margin_mw:g} MW or {margin_pct:g} %, whichever is larger. Average output is twice the metered volume of the half hour. For an outage profile, each half hour is compared with the highest step of the profile that overlaps it, and only if the profile covers the whole half hour.</li>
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
<p>In final data, metered output was above the declared capacity in {pl_ex} of {pl_ex + pl_in} revisions of planned outages ({pct(pl_ex / (pl_ex + pl_in))}) and in {un_ex} of {un_ex + un_in} revisions of unplanned outages ({pct(un_ex / (un_ex + un_in))}).</p>

<h2>3. What an exceedance looked like</h2>
<ul>
  <li>Of the {fin['exceeded']} final-data exceedances, {shape['one_exceeding_half_hour']} were above the declared capacity in only one half hour, and {shape['every_half_hour_exceeding']} in every half hour the revision was in force. The median exceedance covered {pct(shape['median_share_of_half_hours_exceeding'], 0)} of the half hours.</li>
  <li>We drew five of the {fin['exceeded']} at random and read them by hand. In {of_five('planned')} the outage was planned, and in {of_five('metered_unit_is_notice_unit')} the metered unit was the unit named in the notice. We saw no sign of a unit mix-up or a metering error. The categories below follow written rules, listed in <a href="scripts/laske_tilastot.py">laske_tilastot.py</a>.
    <ul>
      {"".join(hand_items)}
    </ul>
  </li>
  <li>Our records may lack a later revision that our capture did not receive. If they did, the check would treat the earlier revision as still in force. In final data, {lat_ex['later_revision_in_ledger']} of {lat_ex['claims']} exceedances ({pct(lat_ex['share'], 0)}) have a revision of the same notice published after them in our records, against {lat_in['later_revision_in_ledger']} of {lat_in['claims']} ({pct(lat_in['share'], 0)}) of the revisions that stayed within. The difference does not settle whether missing revisions explain some exceedances.</li>
</ul>

<h2>4. Why compare the two</h2>
<p>REMIT notices are how the market learns which plants are available. When metered output is above the declared capacity, the notice's stated available capacity was, for that half hour, lower than the unit's average metered output. The notices are the operators' own statements, and the metered data is settlement data. We do not assess here whether the two figures are meant to be comparable in every respect. This bulletin compares them and does not judge either.</p>

<h2>5. Is our copy of the notices right?</h2>
<p>Our ledger splits each notice revision into separate statements: its {parts_text}. We drew {F['sampled']} of all {num(F['inventory'])} such statements at random and compared each one, field by field, with Elexon's own message, fetched again on {checked_day}. All {F['faithful']} matched. The 95 % interval for the share that match is {F['interval_95'][0]:.3f} to {F['interval_95'][1]:g} (Clopper–Pearson). This measures how accurately we copied the notices, not how many notices we have.</p>

<h2>6. Limits</h2>
<ul>
  <li>An exceedance is not a finding that a notice was wrong. The check does not look at causes.</li>
  <li>Declared available capacity and metered output are different quantities. The check treats the declared value as a ceiling on the average output in a whole half hour. Half hours only partly inside the time a revision was in force are not compared.</li>
  <li>The final and provisional figures cover different periods. The gap between {pct(fin['exceeded_share'])} and {pct(prov['exceeded_share'])} does not show that provisional data overstates anything.</li>
  <li>Metered values can change between settlement runs. Each result uses the one run in our data.</li>
  <li>We hold only the notices our capture collected, in the months listed above. We have not measured what share of all notices for Great Britain that is.</li>
  <li>Five cases read by hand is a small sample.</li>
  <li>For {none['not_observable']} statements there was no metered data for the unit and time. They are not in the shares.</li>
</ul>

<h2>7. How this was measured</h2>
<ul>
  <li>REMIT notices and B1610 metered volumes come from Elexon's Insights Solution API. Our ledger keeps each notice revision and each unit's metered day ({num(t['b1610_unit_days'])} unit-days, {t['b1610_first_day']} to {t['b1610_last_day']}) and writes one result per checked revision.</li>
  <li>This page publishes counts and shares from the ledger, and the categories of the five cases read by hand. It publishes no notice text, capacity, metered value, unit or market participant.</li>
  <li><a href="scripts/laske_tilastot.py">laske_tilastot.py</a> reads the ledger database and writes <a href="data/tilastot.json">tilastot.json</a>. The database is not public, so this step cannot be rerun from public data. Its SHA-256 is in tilastot.json.</li>
  <li><a href="scripts/tee_sivu.py">tee_sivu.py</a> builds this page from tilastot.json. <a href="scripts/tarkista_sivu.py">tarkista_sivu.py</a> then reads the finished page and checks every figure and table cell on it against tilastot.json. Both can be rerun from this folder. The comments are in Finnish.</li>
</ul>

<p class="byline">{esc(t['attribution'])}. Licence: <a href="{LICENCE}">BMRS Data Licence</a>. Elexon has not reviewed or endorsed this bulletin. Changes: notices and metered volumes were compared by the author, and only counts and shares are published.</p>
</main>
</body>
</html>
"""
card = f"""<a class="item" href="bulletin/{SLUG}/">
  <span class="kind">Bulletin</span>
  <h2>{esc(TITLE)}</h2>
  <p>Great Britain REMIT outage notices checked against the units' metered output. In final settlement data, output went above the declared capacity in at least one half hour for {pct(fin['exceeded_share'])} of checked notice revisions. What that does and does not mean.</p>
</a>
"""
if os.path.isdir(OUTDIR):
    shutil.rmtree(OUTDIR)
os.makedirs(OUTDIR)
open(os.path.join(OUTDIR, "index.html"), "w", encoding="utf-8", newline="\n").write(body)
open(CARD, "w", encoding="utf-8", newline="\n").write(card)

sys.path.insert(0, HERE)
import tarkista_sivu  # noqa: E402  erillinen tarkistaja: ei käytä tämän tiedoston muuttujia eikä funktioita

problems = tarkista_sivu.tarkista(os.path.join(OUTDIR, "index.html"), CARD, STATS)
if problems:
    shutil.rmtree(OUTDIR)
    if os.path.exists(CARD):
        os.remove(CARD)
    raise SystemExit("valmis sivu ei täsmää tilastoihin:\n  " + "\n  ".join(problems))

if PUBLISHED:
    same = open(os.path.join(OUTDIR, "index.html"), "rb").read() == open(os.path.join(BULLETIN, "index.html"), "rb").read()
    print("ok", os.path.normpath(OUTDIR), "; claims", len(CLAIMS), "all true; page check passed; same as published:", same)
    if not same:
        raise SystemExit("uudelleen rakennettu sivu eroaa julkaistusta index.html:stä")
else:
    os.makedirs(os.path.join(OUTDIR, "scripts"))
    os.makedirs(os.path.join(OUTDIR, "data"))
    for f in ("laske_tilastot.py", "tee_sivu.py", "tarkista_sivu.py"):
        shutil.copyfile(os.path.join(HERE, f), os.path.join(OUTDIR, "scripts", f))
    shutil.copyfile(STATS, os.path.join(OUTDIR, "data", "tilastot.json"))
    print("ok", os.path.normpath(OUTDIR), len(body), "chars; claims", len(CLAIMS), "all true; page check passed")
