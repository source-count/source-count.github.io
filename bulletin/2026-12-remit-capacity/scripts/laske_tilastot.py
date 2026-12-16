"""Laskee REMIT-tiedotteen luvut episteemisen ledgerin kannasta (vain luku).

Aja:  python -B laske_tilastot.py <kanta.sqlite> <remit-source-check summary.json> <otostiedosto.json>

Kirjoittaa tilastot.json samaan kansioon (julkaistussa kansiossa se on data/tilastot.json). Kanta
ei ole julkinen, joten tätä skriptiä ei voi ajaa julkisesta aineistosta; tee_sivu.py ja
tarkista_sivu.py voi. Tiedostossa on vain lukumääriä, osuuksia ja
kuukausia: ei osallistujia, yksiköitä, kapasiteetteja, mittausarvoja eikä objektien
tunnisteita. Kannan aggregaattinäkymä remit_b1610_check_export on Elexonin datan
vientiraja; muut luvut lasketaan kannan omista ratkaisuobjekteista ja tarkistetaan
näkymää vasten.
"""
import collections, datetime, hashlib, json, math, os, re, sqlite3, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DB, FAITH, SAMPLE = sys.argv[1], sys.argv[2], sys.argv[3]
METHOD = "remit_b1610_capacity_check@1.0"
FINAL, PROVISIONAL = ("RF", "DF"), ("II", "SF", "R1", "R2", "R3")


def stage(run):
    return "final" if run in FINAL else "provisional" if run in PROVISIONAL else "none"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def binom_cdf(k, n, p):
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def clopper_pearson(x, n, alpha=0.05):
    """Tarkka 95 %:n väli puolitushaulla binomijakauman kertymästä."""
    def solve(f):
        lo, hi = 0.0, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) else (lo, mid)
        return (lo + hi) / 2
    lower = 0.0 if x == 0 else solve(lambda p: 1 - binom_cdf(x - 1, n, p) < alpha / 2)
    upper = 1.0 if x == n else solve(lambda p: binom_cdf(x, n, p) > alpha / 2)
    return lower, upper


db = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)

# --- näkymästä: tulokset ajovaiheittain, selvitysajoittain ja kuukausittain
view = collections.Counter()
for run, outcome, month, retro, n in db.execute(
        "SELECT settlement_run_type, outcome, in_force_month, retrospective, sum(resolution_count) "
        "FROM remit_b1610_check_export WHERE check_method = ? "
        "GROUP BY settlement_run_type, outcome, in_force_month, retrospective", (METHOD,)):
    view[(run, outcome, month, retro)] += n


def table(key_of):
    out = collections.defaultdict(lambda: {"exceeded": 0, "within": 0, "not_observable": 0})
    for (run, outcome, month, retro), n in view.items():
        out[key_of(run, month, retro)][outcome] += n
    for row in out.values():
        seen = row["exceeded"] + row["within"]
        row["exceeded_share"] = round(row["exceeded"] / seen, 4) if seen else None
    return dict(sorted(out.items()))


by_stage = table(lambda run, month, retro: stage(run))
by_run_type = table(lambda run, month, retro: run or "none")
by_month = table(lambda run, month, retro: f"{month} {stage(run)}")
retrospective = table(lambda run, month, retro: f"{stage(run)} retrospective={retro}")

# --- ratkaisuobjekteista: muoto, myöhemmät revisiot, katkon tyyppi
def utc(text):
    """Julkaisuaika muodossa VVVV-KK-PPTtt:mm:ssZ (kaikki 2 098 ovat tätä muotoa 16.12.) -> datetime UTC.
    Vertailu tehdään ajoina, ei merkkijonoina; muu muoto pysäyttää ajon."""
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", text), text
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)


revisions = {}
series = collections.defaultdict(list)
publication_months = collections.Counter()
for oid, body in db.execute("SELECT id, body FROM epistemic_object WHERE kind = 'remit_revision'"):
    rev = json.loads(body)
    revisions[oid] = rev
    series[rev["mrid"]].append(utc(rev["source_publish_time_utc"]))
    publication_months[rev["source_publish_time_utc"][:7]] += 1

resolutions = [json.loads(b) for (b,) in db.execute(
    "SELECT body FROM epistemic_object WHERE kind = 'resolution' AND json_extract(body, '$.resolver') = ?", (METHOD,))]
questions = {r["question"] for r in resolutions}
checked_revisions = {r["question"].split(":")[1] for r in resolutions}


def revision_of(res):
    return revisions["remit:" + res["question"].split(":")[1]]


def published_later(res):
    """Onko kannassa saman ilmoituksen (mrid) revisio, joka julkaistiin myöhemmin? Julkaisuaika,
    ei revisionumero: voimassaolo päättyy seuraavan revision julkaisuun."""
    rev = revision_of(res)
    mine = utc(rev["source_publish_time_utc"])
    return any(t > mine for t in series[rev["mrid"]])   # sama julkaisuaika ei ole myöhempi, kuten resolverissa


def obj(oid):
    row = db.execute("SELECT body FROM epistemic_object WHERE id = ?", (oid,)).fetchone()
    return json.loads(row[0]) if row else None


def kw(prop):
    return prop["args"]["value"]["point"] if prop and isinstance(prop["args"].get("value"), dict) else None


shape, later, kind = {}, {}, collections.Counter()
for st in ("final", "provisional"):
    for outcome in ("exceeded", "within"):
        sel = [r for r in resolutions if r["resolved_option"] == outcome and stage(r.get("settlement_run_type")) == st]
        has_later = sum(1 for r in sel if published_later(r))
        later[f"{st} {outcome}"] = {"claims": len(sel), "later_revision_in_ledger": has_later,
                                    "share": round(has_later / len(sel), 4) if sel else None}
        if outcome == "exceeded":
            shares = [r["exceeding_periods"] / r["compared_periods"] for r in sel]
            shape[st] = {"claims": len(sel),
                         "one_exceeding_half_hour": sum(1 for r in sel if r["exceeding_periods"] == 1),
                         "every_half_hour_exceeding": sum(1 for r in sel if r["exceeding_periods"] == r["compared_periods"]),
                         "median_share_of_half_hours_exceeding": round(statistics.median(shares), 4)}
for r in resolutions:
    kind[f"{stage(r.get('settlement_run_type'))} {revision_of(r).get('unavailability_type')} {r['resolved_option']}"] += 1
# ilmoitus (mrid) voi saada useita revisioita: kuinka monesta ilmoituksesta tarkistetut revisiot ovat
notices = collections.defaultdict(set)
for r in resolutions:
    st, mrid = stage(r.get("settlement_run_type")), revision_of(r)["mrid"]
    notices[f"{st} {r['resolved_option']}"].add(mrid)
    if r["resolved_option"] != "not_observable":
        notices[f"{st} observed"].add(mrid)
distinct_notices = {k: len(v) for k, v in sorted(notices.items())}

# --- viisi satunnaista lopullisen datan ylitystä: luettiin käsin 16.12., ja luokat annetaan tässä
# säännöillä, jotka toistavat käsin luennan. Arvonta: siemen ja järjestys alla (hand_check).
SEED = "remit-bulletin|hand-check|rf-df-exceeded|2026-12-16"
pool = sorted((r for r in resolutions if r["resolved_option"] == "exceeded" and stage(r.get("settlement_run_type")) == "final"),
              key=lambda r: hashlib.sha256((SEED + "|" + r["id"]).encode()).hexdigest())
drawn = pool[:5]
categories, planned, same_unit = collections.Counter(), 0, 0
for r in drawn:
    rev_id, part = r["question"].split(":")[1], r["question"].split(":")[2]
    claim = obj(f"remit-prop:{rev_id}:{part}")
    normal = kw(obj(f"remit-prop:{rev_id}:normal"))
    # basis[0] on ajon gbb1610:max_metered_output: suurin puolen tunnin keskiteho verratuilla jaksoilla
    metered = obj(r["basis"][0]) if r.get("basis") else None
    assert claim and metered and metered["predicate"] == "gbb1610:max_metered_output" and kw(metered) is not None, r["id"]
    planned += revision_of(r).get("unavailability_type") == "Planned"
    same_unit += claim["args"]["unit"] == metered["args"]["unit"]
    if published_later(r):
        categories["timing"] += 1                       # ylitys ennen kuin myöhempi revisio julkaistiin
    elif r["exceeding_periods"] == 1:
        categories["single_half_hour"] += 1
    elif normal and kw(metered) >= 0.9 * normal:
        categories["full_output_no_later_revision"] += 1  # >= 90 % normaalista kapasiteetista
    else:
        categories["other"] += 1
hand_check = {"pool": len(pool), "drawn": len(drawn), "seed": SEED,
              "order": "sha256(seed + '|' + resolution id), ascending",
              "planned": planned, "metered_unit_is_notice_unit": same_unit,
              "categories": dict(sorted(categories.items())),
              "rules": {"timing": "a revision of the same notice was published later; the check ends at that publication, "
                                  "so the exceedance came before it",
                        "single_half_hour": "otherwise, exactly one half hour above",
                        "full_output_no_later_revision": "otherwise, the run's highest half-hour average output over the compared "
                                                         "half hours (gbb1610:max_metered_output) is at least 90 % of normal capacity",
                        "other": "anything else"}}

method = obj(METHOD)["check_rules"]
check_rules = {"absolute_tolerance_kw": method["absolute_tolerance_kw"],
               "relative_tolerance": method["relative_tolerance"],
               "periods": method["periods"], "profile_period_capacity": method["profile_period_capacity"]}

b1610 = db.execute("SELECT count(*), min(json_extract(body, '$.settlement_date')), max(json_extract(body, '$.settlement_date')) "
                   "FROM epistemic_object WHERE kind = 'b1610_day'").fetchone()

# --- poimijan uskollisuus: konetarkistuksen yhteenveto ja otostiedoston otsake
faith = json.load(open(FAITH, encoding="utf-8"))
sample = json.load(open(SAMPLE, encoding="utf-8"))
lo, hi = clopper_pearson(faith["faithful"], faith["audited"])
# otoskehys: kaikki remit-as:-väitteet otoksen commitiin asti, osittain (available, normal, ...)
parts = collections.Counter(oid.rsplit(":", 1)[-1] for (oid,) in db.execute(
    "SELECT id FROM epistemic_object WHERE kind = 'assertion' AND commit_seq <= ? AND substr(id, 1, 9) = 'remit-as:'",
    (sample["as_of_commit"],)))
assert sum(parts.values()) == sample["inventory"]

out = {
    "tool": "bulletin-remit-20261216/laske_tilastot.py",
    "database_sha256": sha256_file(DB),
    "check_method": METHOD,
    "attribution": "Contains BMRS data © Elexon Limited copyright and database right 2026",
    "remit_revisions_in_ledger": len(revisions),
    "remit_revisions_by_publication_month": dict(sorted(publication_months.items())),
    "b1610_unit_days": b1610[0], "b1610_first_day": b1610[1], "b1610_last_day": b1610[2],
    "resolutions": len(resolutions), "questions": len(questions), "checked_revisions": len(checked_revisions),
    "by_stage": by_stage, "by_run_type": by_run_type, "by_month": by_month, "retrospective": retrospective,
    "exceedance_shape": shape, "later_revision": later, "by_unavailability_type": dict(sorted(kind.items())),
    "distinct_notices": distinct_notices,
    "faithfulness": {"method": faith["method_version"], "frame": faith["frame"], "inventory": sample["inventory"],
                     "sampled": faith["sampled"], "audited": faith["audited"], "faithful": faith["faithful"],
                     "unauditable": sum(faith["unauditable"].values()) if faith["unauditable"] else 0,
                     "interval_95": [round(lo, 4), round(hi, 4)], "checked_at": faith["checked_at"],
                     "summary_sha256": sha256_file(FAITH), "sample_sha256": sha256_file(SAMPLE)},
    "hand_check": hand_check, "check_rules": check_rules,
    "statement_parts_in_inventory": dict(sorted(parts.items())),
}
# näkymä ja objektit kertovat saman, myös vaiheittain ja tuloksittain
assert sum(view.values()) == len(resolutions) == len(questions) == len(checked_revisions)
assert all(r.get("settlement_run_type") in FINAL + PROVISIONAL + (None,) for r in resolutions)
from_view = collections.Counter()
for (run, outcome, month, retro), n in view.items():
    from_view[(stage(run), outcome)] += n
assert from_view == collections.Counter((stage(r.get("settlement_run_type")), r["resolved_option"]) for r in resolutions)
assert hand_check["pool"] == by_stage["final"]["exceeded"]
for st in ("final", "provisional"):
    for outcome in ("exceeded", "within"):
        assert later[f"{st} {outcome}"]["claims"] == by_stage[st][outcome]
open(os.path.join(HERE, "tilastot.json"), "w", encoding="utf-8", newline="\n").write(
    json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
print(json.dumps({k: out[k] for k in ("resolutions", "by_stage", "exceedance_shape", "later_revision")}, indent=1))
