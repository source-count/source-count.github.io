"""Fingrid Datahub -datojen julkaisuviive päivittäisistä sormenjälkiajoista (vain luku).

Lukee E:/HBase-sormenjalki-data/manifests/<päivä>/*.json (outcome == ok) ja niiden raakasivut.
Jokaiselle ajolle ja datalle: viimeisin endTime (UTC), rivimäärä ja viive tunteina
(pyynnön aloitushetki - viimeisin endTime). Lisäksi viimeisimmän ajon täydet tunnit per
UTC-päivä jumijaksolta, jotta nähdään, täyttyikö väli.

Kirjoittaa samaan kansioon: aikajana.csv ja tilastot.json. Ei verkkoa, ei kirjoituksia muualle.
Aja: python -B laske_aikajana.py
"""
import csv, datetime, glob, gzip, json, os, collections

DATA = "E:/HBase-sormenjalki-data"
OUT = os.path.dirname(os.path.abspath(__file__))
DATASETS = [358, 359, 360, 361, 362, 124, 193]


def ts(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


runs = []
for path in sorted(glob.glob(os.path.join(DATA, "manifests", "*", "*.json"))):
    m = json.load(open(path, encoding="utf-8"))
    if m.get("outcome") != "ok":
        continue
    runs.append((m["day_utc"], path, m))
runs.sort()

rows_out = []
latest_run_rows = {}
for day, path, m in runs:
    for d in m["datasets"]:
        dsid = d["dataset_id"]
        max_end = None
        n = 0
        req = None
        for p in d["pages"]:
            req = req or p["request_started_at_utc"]
            f = os.path.join(DATA, p["stored"]["file"])
            body = json.load(gzip.open(f, "rt", encoding="utf-8"))
            for r in body["data"]:
                n += 1
                e = ts(r["endTime"])
                if max_end is None or e > max_end:
                    max_end = e
            if (day, path) == (runs[-1][0], runs[-1][1]):
                latest_run_rows.setdefault(dsid, []).extend(body["data"])
        lag_h = (ts(req) - max_end).total_seconds() / 3600 if max_end else None
        rows_out.append({
            "ajo_paiva_utc": day, "aineisto": dsid, "pyynto_utc": req,
            "viimeisin_endTime_utc": max_end.strftime("%Y-%m-%dT%H:%MZ") if max_end else "",
            "viive_h": round(lag_h, 1) if lag_h is not None else "", "rivit": n,
        })

with open(os.path.join(OUT, "aikajana.csv"), "w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows_out[0]))
    w.writeheader()
    w.writerows(rows_out)

# Jumijaksot: peräkkäiset ajot, joissa viimeisin endTime ei liikkunut eteenpäin.
stats = {"ajoja": len(runs), "ensimmainen_ajo": runs[0][0], "viimeisin_ajo": runs[-1][0], "aineistot": {}}
by_ds = collections.defaultdict(list)
for r in rows_out:
    by_ds[r["aineisto"]].append(r)
for dsid, lst in by_ds.items():
    lst.sort(key=lambda r: r["ajo_paiva_utc"])
    stalls = []
    cur = None
    for prev, r in zip(lst, lst[1:]):
        if r["viimeisin_endTime_utc"] == prev["viimeisin_endTime_utc"]:
            if cur is None:
                cur = {"endTime_jumissa": r["viimeisin_endTime_utc"], "ensimmainen_jumiajo": r["ajo_paiva_utc"],
                       "viimeinen_liikkunut_ajo": prev["ajo_paiva_utc"]}
            cur["viimeinen_jumiajo"] = r["ajo_paiva_utc"]
        else:
            if cur is not None:
                cur["palasi_ajossa"] = r["ajo_paiva_utc"]
                cur["palasi_endTime"] = r["viimeisin_endTime_utc"]
                stalls.append(cur)
                cur = None
    if cur is not None:
        cur["palasi_ajossa"] = None
        stalls.append(cur)
    lags = [r["viive_h"] for r in lst if r["viive_h"] != ""]
    lags_sorted = sorted(lags)
    stats["aineistot"][str(dsid)] = {
        "viive_h_mediaani": lags_sorted[len(lags_sorted) // 2],
        "viive_h_max": max(lags),
        "jumit_vahintaan_2_ajoa": [s for s in stalls if s["ensimmainen_jumiajo"] != s.get("viimeinen_jumiajo") or True],
    }

# Täyttyikö väli: viimeisimmän ajon täydet tunnit per UTC-päivä 22.11.-8.12.
fill = {}
for dsid, data in latest_run_rows.items():
    per_day = collections.Counter(ts(r["startTime"]).strftime("%Y-%m-%d") for r in data)
    fill[str(dsid)] = {d: per_day.get(d, 0) for d in
                       [(datetime.date(2026, 11, 22) + datetime.timedelta(days=i)).isoformat() for i in range(17)]}
stats["viimeisin_ajo_riveja_paivassa"] = fill

json.dump(stats, open(os.path.join(OUT, "tilastot.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in stats.items() if k != "viimeisin_ajo_riveja_paivassa"}, ensure_ascii=False, indent=1))
for dsid in ("358", "359", "360", "361"):
    print(dsid, list(fill[dsid].values()))
