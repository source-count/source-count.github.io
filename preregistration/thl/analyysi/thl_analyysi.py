"""THL:n tartuntatautiluvut jälkikäteen: ennakkokirjauksen T1–T6 arviointi.

Lukee THL-keräimen tilannekuvat (manifests/<päivä>/<ajo>.json ja raw/...)
ja laskee ennusteet T1–T6 sekä tarkistukset.  Ei kirjoita mitään paitsi
--json-tiedoston, joka on aina uusi.  Lukee vain päiväkansiot lähtötasosta
jakson loppuun.

Määritelmät (ENNUSTEET.md, kohdat "Data" ja "Määritelmät"):

* Tilannekuva on ajo, jonka outcome on ok ja jolla on kelvollinen
  thl_updated_date (muotoa YYYY-MM-DD).  Muut ajot lasketaan syittäin,
  mutta niitä ei käytetä.  Jos samalle päivälle on useampi tällainen ajo,
  käytetään aikaisimmin alkanutta (started_at_utc), ja muut raportoidaan.
  Ajosta luetaan vain pyynnöt, joiden status on complete.
* Lähtötaso on kirjattu ajo: run_id ja manifestin sha256 tarkistetaan.
* Solu on raportointiryhmä x kuukausi kansallisessa tiedostossa.
  Vuosisolu ja rivi "Kaikki raportointiryhmät" eivät ole soluja.  Ryhmä,
  kuukausi ja alue tunnistetaan saman ajon ulottuvuustiedoston koodeista
  (code), ei THL:n tunnisteista (sid).
* Arvo on ei-negatiivinen kokonaisluku.  null ja muut merkinnät
  (esim. "..") ovat puuttuvia arvoja, eivät nollia.  Niiden määrä
  raportoidaan.
* Päivitys on kahden peräkkäisen tilannekuvan pari, joiden päiväys eroaa.
* Viive on kuukausia solun kuukaudesta uudemman tilannekuvan
  päiväyksen kuukauteen.
* Muutos: solun arvo eroaa parin tilannekuvissa.  Jos solulla on arvo
  vain toisessa tilannekuvassa, se on ilmestynyt tai kadonnut solu.
  Sellainen on muutos (T2, T3), mutta sillä ei ole suuntaa eikä
  erotusta: T4 ja T6 laskevat vain solut, joilla on arvo molemmissa.
* Solua verrataan vain, jos sen vuoden tiedosto on molemmissa
  tilannekuvissa (vuodenvaihteessa vuoden 2025 tiedostot loppuvat).
* Kynnyksiä verrataan tarkoilla kokonaisluvuilla.  Raportin osuudet on
  pyöristetty vain näyttämistä varten.

Käyttö (kirjattu komento):

    python -B thl_analyysi.py --data-root E:\\HBase-thl-data --json tulos.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import sys
from collections import Counter
from typing import Any

TOOL = "thl_analyysi/2"
BASELINE = "2026-12-14"
BASELINE_RUN_ID = "run_d359b4765bd74aebb2f3bbfbcf550832"
BASELINE_MANIFEST_SHA256 = "cf56bc3417e0b6695acbdaa31ccd472bcddaa87faef7cd65b944b4ed41907e93"
FIRST_DAY = "2026-12-15"
LAST_DAY = "2027-01-31"
T1_EXCLUDED = ("12-24", "12-25", "12-31", "01-01", "01-06")
REGIONAL_GROUPS = ("1135", "1170", "2801", "1350", "1230")
NOVEMBER = "2026-11"
MIN_CHANGES = 10                                   # T4a, T4b ja T6

GROUP_DIM, TIME_DIM, AREA_DIM = "nidrreportgroup", "yearmonth", "wscmunicipality2022"
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

HIT, MISS, NOT_EVALUABLE = "osui", "ei osunut", "ei arvioitavissa"


class IntegrityError(Exception):
    pass


# -- lukeminen -------------------------------------------------------------------

def load_manifests(root: str, first: str, last: str) -> list[tuple[dict, str]]:
    """(manifesti, manifestitiedoston sha256) päiväkansioista first..last."""
    out = []
    base = os.path.join(root, "manifests")
    for day in sorted(os.listdir(base)):
        folder = os.path.join(base, day)
        if not os.path.isdir(folder) or not first <= day <= last:
            continue
        for name in sorted(os.listdir(folder)):
            if name.endswith(".json"):
                with open(os.path.join(folder, name), "rb") as fh:
                    raw = fh.read()
                out.append((json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()))
    return out


def read_body(root: str, stored: dict) -> bytes:
    with open(os.path.join(root, *stored["file"].split("/")), "rb") as fh:
        body = gzip.decompress(fh.read())
    if hashlib.sha256(body).hexdigest() != stored["sha256"]:
        raise IntegrityError("sha256:" + stored["file"])
    return body


def parse_dimensions(body: bytes) -> dict[str, dict[str, dict]]:
    """dim_id -> sid (tekstinä) -> solmu.  Ulottuvuustiedosto on JSONP."""
    text = body.decode("utf-8")
    start, end = text.find("("), text.rfind(")")
    if start < 0 or end <= start:
        raise IntegrityError("dimensions_not_jsonp")
    out: dict[str, dict[str, dict]] = {}

    def walk(node: dict, into: dict) -> None:
        into[str(node["sid"])] = node
        for child in node.get("children") or []:
            walk(child, into)

    for dim in json.loads(text[start + 1:end]):
        nodes: dict[str, dict] = {}
        for child in dim.get("children") or []:
            walk(child, nodes)
        out[dim["id"]] = nodes
    return out


def is_count(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    return (isinstance(value, int) and value >= 0) or (isinstance(value, str) and value.isascii() and value.isdigit())


class Cube:
    """JSON-stat-kuutio koodeina.  cells: {(rivin koodi, ajan koodi): arvo}.
    Ajan koodi on YYYY-MM tai YYYY (vuosi).  Juuririvi saa koodin "root"."""

    def __init__(self, body: bytes, dims: dict, row_dim: str):
        ds = json.loads(body)["dataset"]
        ids, size = ds["dimension"]["id"], ds["dimension"]["size"]
        if ids != [row_dim, TIME_DIM] or len(size) != 2:
            raise IntegrityError("dimension_ids:%s" % ids)
        axes = []
        for dim_id, n in zip(ids, size):
            index = ds["dimension"][dim_id]["category"]["index"]
            if len(index) != n:
                raise IntegrityError("category_index:%s" % dim_id)
            by_pos = [None] * n
            for sid, pos in index.items():
                node = dims[dim_id].get(sid)
                if node is None:
                    raise IntegrityError("unknown_sid:%s:%s" % (dim_id, sid))
                by_pos[pos] = "root" if node.get("stage") == "root" else node["code"]
            axes.append(by_pos)
        self.rows, self.periods = axes
        values = ds["value"]
        items = values.items() if isinstance(values, dict) else ((str(i), v) for i, v in enumerate(values))
        self.cells: dict[tuple[str, str], int] = {}
        self.nulls = self.non_counts = 0
        for flat, value in items:
            if not is_count(value):
                if value is None:
                    self.nulls += 1
                else:
                    self.non_counts += 1
                continue
            i, j = divmod(int(flat), size[1])
            self.cells[(axes[0][i], axes[1][j])] = int(value)


def valid_date(value: Any) -> str | None:
    if not isinstance(value, str) or DATE_RE.fullmatch(value) is None:
        return None
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return None
    return value


class Snapshot:
    def __init__(self, manifest: dict, root: str):
        self.day = manifest["day_utc"]
        self.run_id = manifest["run_id"]
        self.updated = valid_date(manifest.get("thl_updated_date"))
        if self.updated is None:
            raise IntegrityError("no_updated_date:%s" % self.day)
        stored = dict((r["name"], r["stored"]) for r in manifest["requests"]
                      if r.get("status") == "complete" and r.get("stored"))
        if "ulottuvuudet" not in stored:
            raise IntegrityError("no_dimensions:%s" % self.day)
        dims = parse_dimensions(read_body(root, stored["ulottuvuudet"]))
        self.national: dict[tuple[str, str], int] = {}      # (ryhmä, YYYY-MM tai YYYY)
        self.national_years: set[str] = set()
        self.regional: dict[str, dict[tuple[str, str], int]] = {}   # ryhmä -> (alue tai root, aika)
        self.regional_years: dict[str, set[str]] = {}
        self.codes: dict[str, set[str]] = {"groups": set(), "periods": set(), "areas": set(), "regional_groups": set()}
        self.nulls = self.non_counts = 0
        for name, st in sorted(stored.items()):
            parts = name.split("-")
            if parts[0] == "kansallinen" and len(parts) == 2:
                cube = Cube(read_body(root, st), dims, GROUP_DIM)
                self.national.update((k, v) for k, v in cube.cells.items() if k[0] != "root")
                self.national_years.add(parts[1])
                self.codes["groups"].update(r for r in cube.rows if r != "root")
                self.codes["periods"].update(cube.periods)
            elif parts[0] == "alueet" and len(parts) == 3:
                cube = Cube(read_body(root, st), dims, AREA_DIM)
                self.regional.setdefault(parts[1], {}).update(cube.cells)
                self.regional_years.setdefault(parts[1], set()).add(parts[2])
                self.codes["areas"].update(r for r in cube.rows if r != "root")
                self.codes["regional_groups"].add(parts[1])
            else:
                continue
            self.nulls += cube.nulls
            self.non_counts += cube.non_counts


def select_snapshots(manifests: list[tuple[dict, str]], first: str, last: str) -> tuple[list[tuple[dict, str]], dict]:
    """Tilannekuvat päivinä first..last, yksi päivää kohden: aikaisimmin alkanut."""
    excluded: Counter = Counter()
    duplicates = 0
    by_day: dict[str, tuple[dict, str]] = {}
    for m, sha in sorted(manifests, key=lambda ms: (ms[0]["day_utc"], ms[0].get("started_at_utc") or "")):
        if not first <= m["day_utc"] <= last:
            continue
        if m.get("outcome") != "ok":
            excluded[m.get("outcome") or "none"] += 1
            continue
        if valid_date(m.get("thl_updated_date")) is None:
            excluded["ok_without_updated_date"] += 1
            continue
        if m["day_utc"] in by_day:
            duplicates += 1
            continue
        by_day[m["day_utc"]] = (m, sha)
    return [by_day[d] for d in sorted(by_day)], {"excluded_runs": dict(sorted(excluded.items())),
                                                  "duplicate_runs": duplicates}


# -- vertailu --------------------------------------------------------------------

def month_index(code: str) -> int:
    y, m = code.split("-")
    return int(y) * 12 + int(m) - 1


def lag(cell_month: str, updated: str) -> int:
    return month_index(updated[:7]) - month_index(cell_month)


def is_month(code: str) -> bool:
    return len(code) == 7 and code[4] == "-"


def changes(old: Snapshot, new: Snapshot) -> list[dict]:
    """Kansallisten kuukausisolujen muutokset parissa."""
    years = old.national_years & new.national_years
    keys = set(k for k in old.national if is_month(k[1]) and k[1][:4] in years)
    keys |= set(k for k in new.national if is_month(k[1]) and k[1][:4] in years)
    out = []
    for key in sorted(keys):
        a, b = old.national.get(key), new.national.get(key)
        if a == b:
            continue
        kind = "appeared" if a is None else "disappeared" if b is None else ("increase" if b > a else "decrease")
        out.append({"group": key[0], "month": key[1], "lag": lag(key[1], new.updated),
                    "kind": kind, "delta": None if a is None or b is None else b - a})
    return out


def regional_delta(old: Snapshot, new: Snapshot, group: str, month: str) -> int | None:
    """"Kaikki Alueet" -solun erotus, tai None jos tiedosto tai arvo puuttuu."""
    year = month[:4]
    if year not in old.regional_years.get(group, set()) or year not in new.regional_years.get(group, set()):
        return None
    a, b = old.regional[group].get(("root", month)), new.regional[group].get(("root", month))
    return None if a is None or b is None else b - a


# -- tarkistukset ----------------------------------------------------------------

def checks(snaps: list[Snapshot]) -> dict:
    year_bad, area_bad = 0, 0
    year_n, area_n = 0, 0
    for s in snaps:
        for cube in [s.national] + list(s.regional.values()):
            rows = set(k[0] for k in cube)
            years = set(k[1] for k in cube if not is_month(k[1]))
            for r in rows:
                for y in years:
                    months = [v for (rr, t), v in cube.items() if rr == r and is_month(t) and t[:4] == y]
                    if (r, y) in cube:
                        year_n += 1
                        year_bad += cube[(r, y)] != sum(months)
        for cube in s.regional.values():
            for t in set(k[1] for k in cube):
                if ("root", t) in cube:
                    area_n += 1
                    area_bad += cube[("root", t)] != sum(v for (r, tt), v in cube.items() if tt == t and r != "root")
    code_changes = []
    for old, new in zip(snaps, snaps[1:]):
        common = old.national_years & new.national_years
        diff = {}
        for kind in ("groups", "periods", "areas", "regional_groups"):
            a, b = set(old.codes[kind]), set(new.codes[kind])
            if kind == "periods":
                a = set(p for p in a if p[:4] in common)
                b = set(p for p in b if p[:4] in common)
            if a != b:
                diff[kind] = {"added": sorted(b - a), "removed": sorted(a - b)}
        if diff:
            code_changes.append({"pair": [old.day, new.day], "changes": diff})
    return {"year_cell_checked": year_n, "year_cell_not_sum": year_bad,
            "area_total_checked": area_n, "area_total_not_sum": area_bad,
            "code_changes": code_changes,
            "null_values": sum(s.nulls for s in snaps),
            "non_count_values": sum(s.non_counts for s in snaps)}


# -- pisteytys: tarkat kokonaisluvut --------------------------------------------

def _all(*parts: str) -> str:
    if any(p == MISS for p in parts):
        return MISS
    if any(p == NOT_EVALUABLE for p in parts):
        return NOT_EVALUABLE
    return HIT


def score_t1a(same: int, eligible: int) -> str:                   # vähintään 90 %
    return NOT_EVALUABLE if eligible == 0 else HIT if 10 * same >= 9 * eligible else MISS


def score_t1b(weekend: int, snapshots: int) -> str:
    return NOT_EVALUABLE if snapshots == 0 else HIT if weekend == 0 else MISS


def score_t2(with_lag1: int, updates: int) -> str:                # vähintään 80 %
    return NOT_EVALUABLE if updates == 0 else HIT if 5 * with_lag1 >= 4 * updates else MISS


def score_t3a(with_lag6: int, updates: int) -> str:               # vähintään yksi
    return NOT_EVALUABLE if updates == 0 else HIT if with_lag6 >= 1 else MISS


def score_t3b(with_lag6: int, updates: int) -> str:               # alle 30 %
    return NOT_EVALUABLE if updates == 0 else HIT if 10 * with_lag6 < 3 * updates else MISS


def score_t4a(increases: int, n: int) -> str:                     # vähintään 90 %
    return NOT_EVALUABLE if n < MIN_CHANGES else HIT if 10 * increases >= 9 * n else MISS


def score_t4b(decreases: int, n: int) -> str:                     # vähintään 20 %
    return NOT_EVALUABLE if n < MIN_CHANGES else HIT if 5 * decreases >= n else MISS


def score_t5(nov0: int, nov1: int | None) -> str:                 # vähintään 0,5 % ja enintään 5 %
    if nov1 is None or nov0 <= 0:
        return NOT_EVALUABLE
    return HIT if 200 * nov1 >= 201 * nov0 and 20 * nov1 <= 21 * nov0 else MISS


def score_t6(same: int, n: int) -> str:                           # vähintään 95 %
    return NOT_EVALUABLE if n < MIN_CHANGES else HIT if 20 * same >= 19 * n else MISS


def _share(n: int, d: int) -> float | None:
    """Vain näyttämistä varten."""
    return None if d == 0 else round(n / d, 4)


# -- ennusteet -------------------------------------------------------------------

def _is_t1_weekday(day: str) -> bool:
    return dt.date.fromisoformat(day).weekday() < 5 and day[5:] not in T1_EXCLUDED


def t1(window: list[Snapshot], first: str, last: str) -> dict:
    eligible = [s for s in window if _is_t1_weekday(s.day)]
    same = sum(1 for s in eligible if s.updated == s.day)
    weekend = sum(1 for s in window if dt.date.fromisoformat(s.updated).weekday() >= 5)
    days_with = set(s.day for s in window)
    all_days, d = [], dt.date.fromisoformat(first)
    while d <= dt.date.fromisoformat(last):
        all_days.append(d.isoformat())
        d += dt.timedelta(days=1)
    a, b = score_t1a(same, len(eligible)), score_t1b(weekend, len(window))
    return {"weekday_snapshots": len(eligible), "updated_same_day": same, "share": _share(same, len(eligible)),
            "weekdays_without_snapshot": sum(1 for x in all_days if _is_t1_weekday(x) and x not in days_with),
            "snapshots": len(window), "weekend_updated_dates": weekend,
            "a": a, "b": b, "result": _all(a, b)}


def evaluate(snaps: list[Snapshot], first_day: str, last_day: str = LAST_DAY) -> dict[str, Any]:
    window = [s for s in snaps if first_day <= s.day <= last_day]
    pairs = list(zip(snaps, snaps[1:]))
    updates, quiet_but_changed = [], 0
    for old, new in pairs:
        ch = changes(old, new)
        if old.updated != new.updated:
            updates.append((old, new, ch))
        elif ch:
            quiet_but_changed += 1
    gaps = sum(1 for old, new, _ in updates
               if (dt.date.fromisoformat(new.day) - dt.date.fromisoformat(old.day)).days > 1)
    lag_counts: Counter = Counter()
    kinds: Counter = Counter()
    with_lag1 = with_lag6 = 0
    t4a: Counter = Counter()
    t4b: Counter = Counter()
    t6_n = t6_same = t6_missing = 0
    for old, new, ch in updates:
        for c in ch:
            kinds[c["kind"]] += 1
            # avain 12 = viive 12 tai enemmän; neg = tuleva kuukausi
            lag_counts["neg" if c["lag"] < 0 else min(c["lag"], 12)] += 1
        with_lag1 += any(c["lag"] == 1 for c in ch)
        with_lag6 += any(c["lag"] >= 6 for c in ch)
        for c in ch:
            if c["delta"] is None:
                continue
            if 1 <= c["lag"] <= 2:
                t4a[c["kind"]] += 1
            elif c["lag"] >= 3:
                t4b[c["kind"]] += 1
            if c["group"] in REGIONAL_GROUPS and c["lag"] >= 1:
                rd = regional_delta(old, new, c["group"], c["month"])
                t6_n += 1
                t6_missing += rd is None
                t6_same += rd == c["delta"]

    n_up = len(updates)
    t2 = {"updates": n_up, "with_lag1_change": with_lag1, "share": _share(with_lag1, n_up),
          "result": score_t2(with_lag1, n_up)}
    a3, b3 = score_t3a(with_lag6, n_up), score_t3b(with_lag6, n_up)
    t3 = {"updates": n_up, "with_lag6plus_change": with_lag6, "share": _share(with_lag6, n_up),
          "a": a3, "b": b3, "result": _all(a3, b3)}
    na = t4a["increase"] + t4a["decrease"]
    nb = t4b["increase"] + t4b["decrease"]
    a4, b4 = score_t4a(t4a["increase"], na), score_t4b(t4b["decrease"], nb)
    t4 = {"lag1_2": {"changes": na, "increases": t4a["increase"], "share_increase": _share(t4a["increase"], na)},
          "lag3plus": {"changes": nb, "decreases": t4b["decrease"], "share_decrease": _share(t4b["decrease"], nb)},
          "a": a4, "b": b4, "result": _all(a4, b4)}
    base = snaps[0]
    last = window[-1] if window else None
    groups = sorted(g for (g, t) in base.national if t == NOVEMBER)
    nov0 = sum(base.national[(g, NOVEMBER)] for g in groups)
    missing = [] if last is None else [g for g in groups if (g, NOVEMBER) not in last.national]
    nov1 = None if last is None or missing else sum(last.national[(g, NOVEMBER)] for g in groups)
    t5 = {"baseline_day": base.day, "last_day": None if last is None else last.day, "groups": len(groups),
          "groups_missing_in_last": len(missing), "november_sum_baseline": nov0, "november_sum_last": nov1,
          "growth": None if nov1 is None or nov0 <= 0 else round(nov1 / nov0 - 1, 6),
          "result": score_t5(nov0, nov1)}
    t6 = {"national_changes_lag1plus": t6_n, "regional_total_same_delta": t6_same,
          "regional_value_missing": t6_missing, "share": _share(t6_same, t6_n), "result": score_t6(t6_same, t6_n)}
    return {
        "snapshots": len(snaps), "snapshots_in_window": len(window),
        "pairs": len(pairs), "updates": n_up, "updates_with_missing_days": gaps,
        "pairs_without_date_change_but_changed": quiet_but_changed,
        "changes_by_kind": dict(sorted(kinds.items())),
        "changes_by_lag": dict((str(k), lag_counts[k]) for k in sorted(
            lag_counts, key=lambda k: (0, k, "") if isinstance(k, int) else (1, 0, k))),
        "T1": t1(window, first_day, last_day), "T2": t2, "T3": t3, "T4": t4, "T5": t5, "T6": t6,
    }


def analyse(root: str, baseline: str = BASELINE, first_day: str = FIRST_DAY, last_day: str = LAST_DAY,
            baseline_run: str | None = BASELINE_RUN_ID, baseline_sha: str | None = BASELINE_MANIFEST_SHA256) -> dict:
    chosen, selection = select_snapshots(load_manifests(root, baseline, last_day), baseline, last_day)
    if not chosen or chosen[0][0]["day_utc"] != baseline:
        raise IntegrityError("baseline_missing:%s" % baseline)
    if baseline_run is not None and chosen[0][0]["run_id"] != baseline_run:
        raise IntegrityError("baseline_run:%s" % chosen[0][0]["run_id"])
    if baseline_sha is not None and chosen[0][1] != baseline_sha:
        raise IntegrityError("baseline_manifest_sha256")
    snaps = [Snapshot(m, root) for m, _ in chosen]
    out: dict[str, Any] = {"tool": TOOL, "script_sha256": _self_sha(), "baseline": baseline,
                           "baseline_run": chosen[0][0]["run_id"], "window": [first_day, last_day],
                           "runs": selection, "snapshot_days": [s.day for s in snaps],
                           "manifest_sha256": dict((m["day_utc"], sha) for m, sha in chosen)}
    out.update(evaluate(snaps, first_day, last_day))
    out["checks"] = checks(snaps)
    return out


def _self_sha() -> str:
    with open(os.path.abspath(__file__), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="THL: ennakkokirjauksen T1–T6 arviointi")
    ap.add_argument("--data-root", required=True)
    ap.add_argument("--json", help="tulos tähän (uusi tiedosto)")
    args = ap.parse_args(argv)
    try:
        rep = analyse(args.data_root)
    except (IntegrityError, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"tool": TOOL, "error": type(exc).__name__, "detail": str(exc)}, ensure_ascii=False))
        return 2
    text = json.dumps(rep, ensure_ascii=False, indent=2)
    if args.json:
        with open(args.json, "x", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
