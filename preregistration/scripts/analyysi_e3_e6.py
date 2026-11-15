"""Ennusteiden E3–E6 arviointi sormenjälkikeräyksen datasta.

Ennusteet: ENNUSTEET.md (sha256 19e9bd75…01ecb). Tulkinnat ja poikkeama:
ENNUSTEET-LISAYS-1.md. Tämä skripti kirjataan ja aikaleimataan ennen kuin yhtään
korjausta on nähty: ensimmäinen keräys oli 16.10.2026, ja korjaus näkyy vasta
kahden keräyksen välillä.

Data: E:\\HBase-sormenjalki-data (manifests\\<päivä>\\<run>.json ja raw\\...gz).
Vain ajot, joiden tulos on ``ok``. Raakarunko tarkistetaan manifestin sha256:ta vasten.

Tapaus = (Suomen paikallinen vuorokausi, edellinen keräyspäivä, keräyspäivä).
Tapauksen korjaus = tuntikorjausten summa niiltä tunneilta, jotka ovat mukana
molemmissa keräyksissä molemmissa aineistoissa.

Käyttö:
    python -I analyysi_e3_e6.py --data-root E:\\HBase-sormenjalki-data [--out tulos.json]
Ennen arviointijakson loppua (14.11.2026) tulostetaan vain tapausmäärät.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

UTC = dt.timezone.utc
PERIOD_START = dt.date(2026, 10, 16)
PERIOD_END = dt.date(2026, 11, 14)  # 30 keräyspäivää, 16.10. mukaan lukien
DATAHUB = {358, 359, 360, 361, 362}
SUBHOURLY_MINUTES = {124: 15, 193: 3}
KWH_PER_MWH = Decimal(1000)

# (nimi, aineisto A, aineisto B, sääntö). Suhde lasketaan B/A, kuten pilotissa.
COMPARISONS = [
    ("E3a", 358, 360, "same"),
    ("E3b", 358, 361, "same"),
    ("E4", 358, 362, "different"),
    ("E5", 358, 124, "different_if_b_changes"),
    ("E6", 124, 193, "same_sign_if_both_change"),
]


class AnalysisError(Exception):
    pass


# -- aika -----------------------------------------------------------------------------

def _last_sunday(year: int, month: int) -> dt.date:
    day = dt.date(year, month + 1, 1) - dt.timedelta(days=1) if month < 12 else dt.date(year, 12, 31)
    return day - dt.timedelta(days=(day.weekday() + 1) % 7)


def helsinki_offset_hours(ts: dt.datetime) -> int:
    """EU:n kesäaika: maaliskuun viimeisen sunnuntain 01:00Z – lokakuun viimeisen sunnuntain 01:00Z."""
    ts = ts.astimezone(UTC)
    start = dt.datetime.combine(_last_sunday(ts.year, 3), dt.time(1, 0), UTC)
    end = dt.datetime.combine(_last_sunday(ts.year, 10), dt.time(1, 0), UTC)
    return 3 if start <= ts < end else 2


def local_day(ts: dt.datetime) -> str:
    return (ts.astimezone(UTC) + dt.timedelta(hours=helsinki_offset_hours(ts))).date().isoformat()


def parse_ts(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


# -- data -----------------------------------------------------------------------------

def load_runs(data_root: Path) -> list[tuple[str, dict, str]]:
    """(päivä, manifesti, manifestin sha256) jokaisesta ok-ajosta, päivän mukaan."""
    runs = []
    for path in sorted((data_root / "manifests").glob("*/*.json")):
        raw = path.read_bytes()
        manifest = json.loads(raw)
        if manifest.get("outcome") == "ok":
            runs.append((manifest["day_utc"], manifest, hashlib.sha256(raw).hexdigest()))
    days = [r[0] for r in runs]
    if len(days) != len(set(days)):
        raise AnalysisError("more_than_one_ok_run_per_day")
    return sorted(runs, key=lambda r: r[0])


def load_rows(data_root: Path, manifest: dict, dataset_id: int) -> list[dict]:
    summary = next((s for s in manifest["datasets"] if s["dataset_id"] == dataset_id), None)
    if summary is None or summary["status"] != "complete":
        raise AnalysisError("dataset_not_complete:%s:%d" % (manifest["run_id"], dataset_id))
    rows = []
    for page in summary["pages"]:
        stored = page["stored"]
        body = gzip.decompress((data_root / stored["file"]).read_bytes())
        if hashlib.sha256(body).hexdigest() != stored["sha256"]:
            raise AnalysisError("raw_sha256_mismatch:%s" % stored["file"])
        rows.extend(json.loads(body, parse_float=Decimal, parse_int=Decimal)["data"])
    return rows


def hourly(rows: list[dict], dataset_id: int) -> dict[dt.datetime, dict]:
    """Tunti -> luokat (Datahub) tai alijaksot (124, 193)."""
    out: dict[dt.datetime, dict] = defaultdict(dict)
    for row in rows:
        start = parse_ts(row["startTime"])
        hour = start.replace(minute=0, second=0, microsecond=0)
        value = Decimal(row["value"])
        if dataset_id in DATAHUB:
            extra = row["additionalJson"]
            (name,) = set(extra) - {"TimeSeriesType", "Res", "Uom", "ReadTS", "Value", "Count"}
            out[hour][str(extra[name])] = value
        else:
            out[hour][start] = value
    return dict(out)


def hour_revision(prev: dict, cur: dict, dataset_id: int) -> Decimal | None:
    """Tunnin korjaus kWh:na, tai None jos tunti ei ole vertailukelpoinen.

    Datahub: luokkien summan muutos; luokkajoukon pitää olla sama.
    124 ja 193: MW-arvojen keskiarvon muutos niillä alijaksoilla, jotka ovat
    molemmissa keräyksissä, kerrottuna 1000:lla (MW tunnin ajan = MWh -> kWh).
    Myöhemmin ilmestyvä alijakso ei siis ole korjaus.
    """
    if dataset_id in DATAHUB:
        if set(prev) != set(cur):
            return None
        return sum(cur.values()) - sum(prev.values())
    common = sorted(set(prev) & set(cur))
    if not common:
        return None
    n = Decimal(len(common))
    return (sum(cur[k] for k in common) / n - sum(prev[k] for k in common) / n) * KWH_PER_MWH


def comparison_cases(data_root: Path, runs: list, a: int, b: int) -> dict:
    cases: dict = defaultdict(lambda: [Decimal(0), Decimal(0), 0])
    cache: dict = {}

    def series(run, ds):
        key = (run[1]["run_id"], ds)
        if key not in cache:
            cache[key] = hourly(load_rows(data_root, run[1], ds), ds)
        return cache[key]

    for prev, cur in zip(runs, runs[1:]):
        pa, ca, pb, cb = series(prev, a), series(cur, a), series(prev, b), series(cur, b)
        for hour in sorted(set(pa) & set(ca) & set(pb) & set(cb)):
            ra = hour_revision(pa[hour], ca[hour], a)
            rb = hour_revision(pb[hour], cb[hour], b)
            if ra is None or rb is None:
                continue
            c = cases[(local_day(hour), prev[0], cur[0])]
            c[0] += ra
            c[1] += rb
            c[2] += 1
    return {k: (v[0], v[1], v[2]) for k, v in cases.items()}


def statistics(cases: dict) -> dict:
    keys = sorted(cases)
    x = [cases[k][0] for k in keys]
    y = [cases[k][1] for k in keys]
    nz = [(p, q) for p, q in zip(x, y) if p != 0 and q != 0]
    same = sum(1 for p, q in nz if (p > 0) == (q > 0))
    ratio = sorted(float(q) / float(p) for p, q in zip(x, y) if p != 0)
    return {
        "cases": len(keys),
        "hours": sum(cases[k][2] for k in keys),
        "a_nonzero": sum(1 for p in x if p != 0),
        "b_nonzero": sum(1 for q in y if q != 0),
        "both_nonzero": len(nz),
        "same_sign": same,
        "same_sign_share": (same / len(nz)) if nz else None,
        "ratio_median": ratio[len(ratio) // 2] if ratio else None,
        "ratio_q1": ratio[len(ratio) // 4] if ratio else None,
        "ratio_q3": ratio[3 * len(ratio) // 4] if ratio else None,
    }


def verdict(rule: str, st: dict) -> str:
    share, med, q1, q3 = st["same_sign_share"], st["ratio_median"], st["ratio_q1"], st["ratio_q3"]
    if rule == "same":
        ok = (share is not None and share >= 0.95 and med is not None and 0.99 <= med <= 1.01
              and 0.95 <= q1 and q3 <= 1.05)
        return "osui" if ok else "ei osunut"
    if rule == "different_if_b_changes" and st["b_nonzero"] < 10:
        return "ei arvioitavissa"
    if rule in ("different", "different_if_b_changes"):
        ok = (med is not None and (med < 0.8 or med > 1.25)) and (share is not None and share < 0.90)
        return "osui" if ok else "ei osunut"
    if rule == "same_sign_if_both_change":
        if st["both_nonzero"] < 10:
            return "ei arvioitavissa"
        return "osui" if share >= 0.95 else "ei osunut"
    raise AnalysisError("unknown_rule:%s" % rule)


def analyse(data_root: Path, today: dt.date) -> dict:
    runs = [r for r in load_runs(data_root) if PERIOD_START.isoformat() <= r[0] <= PERIOD_END.isoformat()]
    final = today > PERIOD_END
    out = {
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "period": [PERIOD_START.isoformat(), PERIOD_END.isoformat()],
        "status": "lopullinen" if final else "kesken",
        "runs": [{"day_utc": d, "run_id": m["run_id"], "manifest_sha256": h} for d, m, h in runs],
        "comparisons": {},
    }
    for name, a, b, rule in COMPARISONS:
        st = statistics(comparison_cases(data_root, runs, a, b))
        if final:
            out["comparisons"][name] = {"a": a, "b": b, "rule": rule, **st, "verdict": verdict(rule, st)}
        else:
            # Kesken: vain määrät. Tunnuslukuja ei näytetä ennen jakson loppua.
            out["comparisons"][name] = {"a": a, "b": b, "cases": st["cases"], "hours": st["hours"]}
    if final:
        e3 = [out["comparisons"]["E3a"]["verdict"], out["comparisons"]["E3b"]["verdict"]]
        out["E3"] = "osui" if all(v == "osui" for v in e3) else "ei osunut"
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--today", help="testejä varten, YYYY-MM-DD")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    today = dt.date.fromisoformat(args.today) if args.today else dt.datetime.now(UTC).date()
    result = analyse(Path(args.data_root), today)
    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
