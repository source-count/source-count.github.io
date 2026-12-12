"""Keräimen päivittäiset 16.00Z-slotit kuittilokista (vain luku).

Lukee E:/HBase-Admin/scheduler/logs/scheduler.jsonl, poimii Fingridin slottien lopulliset kuitit
(ok / partial / refused / failed) väliltä 2026-11-20 .. 2026-12-12 ja kirjoittaa slotit.csv.
Slotti ilman yhtään ajokuittia merkitään 'ei_ajoa'.
"""
import csv, datetime, json, os

LOG = "E:/HBase-Admin/scheduler/logs/scheduler.jsonl"
OUT = os.path.dirname(os.path.abspath(__file__))
start, end = datetime.date(2026, 11, 20), datetime.date(2026, 12, 12)

final = {}
for line in open(LOG, encoding="utf-8"):
    if not line.strip():
        continue
    r = json.loads(line)
    if r.get("domain") != "fingrid" or r.get("outcome") in ("skipped", "not_due"):
        continue
    slot = r.get("slot_utc", "")[:10]
    final[slot] = r

rows = []
d = start
while d <= end:
    k = d.isoformat()
    r = final.get(k)
    if r is None:
        rows.append({"slotti": k, "tulos": "ei_ajoa", "selitys": "", "suunniteltu": "", "onnistunut": "", "kesken": ""})
    else:
        rows.append({"slotti": k, "tulos": r.get("outcome"), "selitys": r.get("detail"),
                     "suunniteltu": r.get("measurements_planned", ""),
                     "onnistunut": r.get("measurements_successful", ""),
                     "kesken": r.get("measurements_incomplete", "")})
    d += datetime.timedelta(days=1)

with open(os.path.join(OUT, "slotit.csv"), "w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
for r in rows:
    print(r)
