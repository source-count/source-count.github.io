"""Vertailu: muuttuvatko tavalliset päivät yhtä paljon ensimmäisten 3 päivän aikana? (vain luku)

Kohdepäivälle T: F = ensimmäinen ok-ajo, jossa T:llä on rivejä; verrataan F:n ja F+3:n ajon arvoja.
Ryhmät: 'tavallinen' = T 2026-11-01..2026-11-20, 'jumi' = T 2026-11-24..2026-12-06 (F = 2026-12-09).
Tunnusluvut per data: muuttuneiden rivien osuus ja suhteellisen muutoksen mediaani muuttuneista.
Kirjoittaa vertailu.json.
"""
import datetime, glob, gzip, json, os, statistics

DATA = "E:/HBase-sormenjalki-data"
OUT = os.path.dirname(os.path.abspath(__file__))
DIM = {358: "CustomerType", 359: "MeteringMethod", 360: "UserGroup"}
cache = {}


def load(day):
    if day in cache:
        return cache[day]
    paths = [p for p in glob.glob(os.path.join(DATA, "manifests", day, "*.json"))
             if json.load(open(p, encoding="utf-8")).get("outcome") == "ok"]
    if len(paths) != 1:
        cache[day] = None
        return None
    m = json.load(open(paths[0], encoding="utf-8"))
    out = {}
    for d in m["datasets"]:
        if d["dataset_id"] in DIM:
            vals = {}
            for p in d["pages"]:
                body = json.load(gzip.open(os.path.join(DATA, p["stored"]["file"]), "rt", encoding="utf-8"))
                for r in body["data"]:
                    vals[(r["startTime"], r["additionalJson"].get(DIM[d["dataset_id"]]))] = r["value"]
            out[d["dataset_id"]] = vals
    cache[day] = out
    return out


def iso(d):
    return d.isoformat()


run_days = sorted(os.listdir(os.path.join(DATA, "manifests")))


def first_run(T):
    for rd in run_days:
        if rd <= T:
            continue
        r = load(rd)
        if r and any(k[0][:10] == T for k in r[358]):
            return rd
    return None


groups = {"tavallinen": [iso(datetime.date(2026, 11, 1) + datetime.timedelta(days=i)) for i in range(20)],
          "jumi": [iso(datetime.date(2026, 11, 24) + datetime.timedelta(days=i)) for i in range(13)]}
res = {}
for g, days in groups.items():
    acc = {ds: {"rows": 0, "changed": 0, "rel": []} for ds in DIM}
    used = []
    for T in days:
        F = first_run(T)
        if F is None:
            continue
        F3 = iso(datetime.date.fromisoformat(F) + datetime.timedelta(days=3))
        a, b = load(F), load(F3)
        if not a or not b:
            continue
        used.append((T, F, F3))
        for ds in DIM:
            for k, v in a[ds].items():
                if k[0][:10] != T or k not in b[ds]:
                    continue
                acc[ds]["rows"] += 1
                if b[ds][k] != v:
                    acc[ds]["changed"] += 1
                    if v:
                        acc[ds]["rel"].append(abs(b[ds][k] - v) / abs(v))
    res[g] = {"kohdepaivia": len(used), "esim": used[:2] + used[-1:],
              "aineistot": {str(ds): {"rivit": x["rows"], "muuttunut_osuus": round(x["changed"] / x["rows"], 3) if x["rows"] else None,
                                      "suht_muutos_mediaani": round(statistics.median(x["rel"]), 5) if x["rel"] else 0.0}
                            for ds, x in acc.items()}}
json.dump(res, open(os.path.join(OUT, "vertailu.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
