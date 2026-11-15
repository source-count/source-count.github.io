"""Pilotti: liikkuvatko kahden aineiston jälkikäteiset korjaukset yhdessä?

Lukee Fingrid-keräyksen observations.jsonl-tiedoston (vain luku) ja laskee
korjausten yhteisliikkeen kolmella tasolla:

  A. samat mittarit, kaksi jakoa:   358 summa  vs 359 summa
  B. sama järjestelmä, eri mittarit: 358 AB01   vs 358 AB02
  C. sama järjestelmä, eri mittarit: 359 E13    vs 359 E14

Tapaus = (Suomen paikallinen vuorokausi, edellinen keräyspäivä, keräyspäivä).
Tapauksen korjaus = tuntien korjausten summa. Tunti ei ole tapaus.

Käyttö: python -I pilotti.py <observations.jsonl> <rivimäärä> <tulos.json> [alkaen]

Valinnainen [alkaen] (YYYY-MM-DD) ottaa mukaan vain tapaukset, joiden
myöhempi keräyspäivä on tämä päivä tai myöhempi.
"""
import hashlib
import json
import random
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
# Windowsista puuttuu tzdata. POIKKEAMA 2026-11-15 (lisäys 3): alkuperäinen
# local_day() kieltäytyi talviajan tunneista. Nyt se käyttää samaa EU-sääntöä
# kuin analyysi_e3_e6.py (lisäys 1): UTC+3 välillä 29.3. 01Z – 25.10. 01Z, muuten UTC+2.
EEST = timezone(timedelta(hours=3))
EET = timezone(timedelta(hours=2))
DST_START = datetime(2026, 3, 29, 1, tzinfo=timezone.utc)
DST_END = datetime(2026, 10, 25, 1, tzinfo=timezone.utc)
DIM = {358: "CustomerType", 359: "MeteringMethod"}
N_PERM = 10000
MIN_D1 = None  # asetetaan main()-funktiossa
SEED = 20261016


def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def load(path, n_lines):
    h = hashlib.sha256()
    latest = {}  # (ds, capture_date, mtu, cat) -> (recorded_at, Decimal)
    cats = defaultdict(set)
    with open(path, "rb") as f:
        for i, raw in enumerate(f):
            if i >= n_lines:
                break
            h.update(raw)
            row = json.loads(raw)
            ds = row["dataset_id"]
            if ds not in DIM or row.get("target_property") != "Value":
                continue
            cat = row["dimensions"].get(DIM[ds])
            if cat is None:
                raise SystemExit(f"rivi {i + 1}: ulottuvuus {DIM[ds]} puuttuu")
            cats[ds].add(cat)
            rec = row["recorded_at_utc"]
            key = (ds, rec[:10], row["mtu_start_utc"], cat)
            val = Decimal(row["value_normalized"])
            old = latest.get(key)
            if old is None or rec > old[0]:
                latest[key] = (rec, val)
    return h.hexdigest(), latest, {k: sorted(v) for k, v in cats.items()}


def series(latest, cats, ds, members):
    """(capture_date, mtu) -> summa jäsenistä, vain jos kaikki jäsenet ovat mukana."""
    parts = defaultdict(dict)
    for (d, cdate, mtu, cat), (_, val) in latest.items():
        if d == ds and cat in members:
            parts[(cdate, mtu)][cat] = val
    return {k: sum(v.values()) for k, v in parts.items() if len(v) == len(members)}


def revisions(s):
    """(mtu, edellinen pvm, pvm) -> korjaus peräkkäisten keräysten välillä."""
    by_hour = defaultdict(list)
    for (cdate, mtu), val in s.items():
        by_hour[mtu].append((cdate, val))
    out = {}
    for mtu, caps in by_hour.items():
        caps.sort()
        for (d0, v0), (d1, v1) in zip(caps, caps[1:]):
            out[(mtu, d0, d1)] = v1 - v0
    return out


def local_day(mtu):
    ts = parse_ts(mtu)
    if ts.year != 2026:
        raise SystemExit(f"{mtu} ei ole vuodelta 2026")
    tz = EEST if DST_START <= ts < DST_END else EET
    return ts.astimezone(tz).date().isoformat()


def cases(rev_a, rev_b):
    """Yhdistä vain tunnit, joilla molemmilla on sama keräyspari."""
    acc = defaultdict(lambda: [Decimal(0), Decimal(0), 0])
    for key in rev_a.keys() & rev_b.keys():
        mtu, d0, d1 = key
        if MIN_D1 is not None and d1 < MIN_D1:
            continue
        c = acc[(local_day(mtu), d0, d1)]
        c[0] += rev_a[key]
        c[1] += rev_b[key]
        c[2] += 1
    return {k: (float(a), float(b), n) for k, (a, b, n) in acc.items()}


def pearson(x, y):
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx == 0 or syy == 0:
        return float("nan")
    return sxy / (sxx * syy) ** 0.5


def ranks(v):
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def step_label(d0, d1):
    return (datetime.fromisoformat(d1) - datetime.fromisoformat(d0)).days


def analyse(name, cs, rng):
    keys = sorted(cs)
    x = [cs[k][0] for k in keys]
    y = [cs[k][1] for k in keys]
    nz = [(a, b) for a, b in zip(x, y) if a != 0 and b != 0]
    same_sign = sum(1 for a, b in nz if (a > 0) == (b > 0))
    r = pearson(x, y)
    rho = pearson(ranks(x), ranks(y))
    # Nolla: sekoita parit saman keräysvälin pituuden sisällä.
    groups = defaultdict(list)
    for i, k in enumerate(keys):
        groups[step_label(k[1], k[2])].append(i)
    perm_r = []
    for _ in range(N_PERM):
        yp = list(y)
        for idx in groups.values():
            vals = [y[i] for i in idx]
            rng.shuffle(vals)
            for i, v in zip(idx, vals):
                yp[i] = v
        perm_r.append(pearson(ranks(x), ranks(yp)))
    # Nolla ei ole nollan ympärillä, koska keräysvälin pituus jo yksin
    # järjestää korjauksia. Siksi p lasketaan etäisyytenä nollan keskiarvosta.
    null_mean = sum(perm_r) / N_PERM
    hits = sum(1 for pr in perm_r if abs(pr - null_mean) >= abs(rho - null_mean))
    perm_r.sort()
    ratio = sorted(b / a for a, b in zip(x, y) if a != 0)
    return {
        "vertailu": name,
        "tapauksia": len(keys),
        "tunteja": sum(cs[k][2] for k in keys),
        "pearson_r": round(r, 4),
        "spearman_rho": round(rho, 4),
        "permutaatio_p": (hits + 1) / (N_PERM + 1),
        "permutaatio_rho_keskiarvo": round(null_mean, 4),
        "permutaatio_rho_95": [round(perm_r[int(0.025 * N_PERM)], 4), round(perm_r[int(0.975 * N_PERM)], 4)],
        "molemmat_nollasta_poikkeavia": len(nz),
        "sama_suunta": same_sign,
        "suhde_b_per_a_mediaani": round(ratio[len(ratio) // 2], 4) if ratio else None,
        "suhde_b_per_a_kvartiilit": [round(ratio[len(ratio) // 4], 4), round(ratio[3 * len(ratio) // 4], 4)] if ratio else None,
    }


def main():
    global MIN_D1
    path, n_lines, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    if len(sys.argv) > 4:
        MIN_D1 = datetime.fromisoformat(sys.argv[4]).date().isoformat()
    digest, latest, cats = load(path, n_lines)
    rng = random.Random(SEED)
    res = {"tiedosto": path, "rivit": n_lines, "sha256": digest, "kategoriat": cats, "tulokset": []}
    if MIN_D1 is not None:
        res["alkaen"] = MIN_D1
    s358 = series(latest, cats, 358, set(cats[358]))
    s359 = series(latest, cats, 359, set(cats[359]))
    res["tulokset"].append(analyse("A: 358 summa vs 359 summa (samat mittarit)", cases(revisions(s358), revisions(s359)), rng))
    pairs = [(358, "AB01", "AB02"), (359, "E13", "E14"), (359, "E13", "E16"), (359, "E14", "E16")]
    for ds, a, b in pairs:
        if a in cats[ds] and b in cats[ds]:
            ra = revisions(series(latest, cats, ds, {a}))
            rb = revisions(series(latest, cats, ds, {b}))
            res["tulokset"].append(analyse(f"{ds} {a} vs {ds} {b} (eri mittarit)", cases(ra, rb), rng))
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
