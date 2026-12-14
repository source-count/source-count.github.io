"""Synteettiset testit thl_analyysi.py:lle.  Eivät lue oikeaa dataa."""

from __future__ import annotations

import contextlib
import gzip
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import thl_analyysi as ta  # noqa: E402

GROUPS = ["1135", "1170", "700", "800"]
REGIONS = ["R1", "R2"]
YEARS = ["2025", "2026", "2027"]


# -- kevyet tilannekuvat logiikkatesteihin ---------------------------------------------

class Snap:
    def __init__(self, day, updated, national=None, years=("2026",), regional=None, regional_years=None, codes=None):
        self.day, self.updated = day, updated
        self.national = dict(national or {})
        self.national_years = set(years)
        self.regional = regional or {}
        self.regional_years = regional_years or {g: set(years) for g in self.regional}
        self.codes = codes or {"groups": set(), "periods": set(), "areas": set(), "regional_groups": set()}
        self.nulls = self.non_counts = 0


def grid(value=10, months=range(1, 13), year="2026", groups=GROUPS):
    return dict(((g, "%s-%02d" % (year, m)), value) for g in groups for m in months)


def changed(base, **cells):
    out = dict(base)
    for key, v in cells.items():
        g, ym = key.split("_")
        out[(g, ym[:4] + "-" + ym[4:])] = v
    return out


# -- tiedostopohjainen data -----------------------------------------------------------

def _dims() -> bytes:
    sid = iter(range(10, 10_000))
    months = {}
    years = []
    for y in YEARS:
        children = []
        for m in range(1, 13):
            s = next(sid)
            months["%s-%02d" % (y, m)] = s
            children.append({"sid": s, "code": "%s-%02d" % (y, m), "label": "kk", "stage": "month"})
        years.append({"sid": int(y), "code": y, "label": "Vuosi " + y, "stage": "year", "children": children})
    dims = [
        {"id": ta.GROUP_DIM, "children": [{"sid": 1, "code": "allreportgroups", "label": "Kaikki", "stage": "root",
                                           "children": [{"sid": 100 + i, "code": g, "label": g, "stage": "reportgroup"}
                                                        for i, g in enumerate(GROUPS)]}]},
        {"id": ta.TIME_DIM, "children": [{"sid": 2, "code": "alltime", "label": "Kaikki", "stage": "root",
                                          "children": years}]},
        {"id": ta.AREA_DIM, "children": [{"sid": 3, "code": "Area", "label": "Kaikki Alueet", "stage": "root",
                                          "children": [{"sid": 300 + i, "code": r, "label": r, "stage": "wsc"}
                                                       for i, r in enumerate(REGIONS)]}]},
    ]
    return ("thl.pivot.loadDimensions(%s);" % json.dumps(dims)).encode("utf-8"), months


DIMS, MONTH_SID = _dims()
GROUP_SID = dict((g, 100 + i) for i, g in enumerate(GROUPS))
REGION_SID = dict((r, 300 + i) for i, r in enumerate(REGIONS))
MARKERS = {"null": None, "..": ".."}            # solun arvoina: kirjoitetaan sellaisenaan


def _cube(row_dim, row_sids: list[int], year: str, cells: dict, year_override=None, as_list=False) -> bytes:
    month_sids = [MONTH_SID["%s-%02d" % (year, m)] for m in range(1, 13)] + [int(year)]
    values = {}
    for i, rs in enumerate(row_sids):
        total, any_count = 0, False
        for j, ms in enumerate(month_sids[:12]):
            v = cells.get((rs, j))
            if v in MARKERS:
                values[str(i * 13 + j)] = MARKERS[v]
            elif v is not None:
                values[str(i * 13 + j)] = str(v)
                total += v
                any_count = True
        yv = (year_override or {}).get(rs, total if any_count else None)
        if yv is not None:
            values[str(i * 13 + 12)] = str(yv)
    if as_list:
        values = [values.get(str(k)) for k in range(len(row_sids) * 13)]
    ds = {"dataset": {"version": "2.0", "class": "dataset", "dimension": {
        "id": [row_dim, ta.TIME_DIM], "size": [len(row_sids), 13],
        row_dim: {"category": {"index": dict((str(s), i) for i, s in enumerate(row_sids))}},
        ta.TIME_DIM: {"category": {"index": dict((str(s), i) for i, s in enumerate(month_sids))}}},
        "value": values}}
    return json.dumps(ds).encode("utf-8")


class DataRoot:
    def __init__(self, path):
        self.root = path
        self.n = 0

    def _store(self, day, run, name, body):
        rel = "raw/%s/%s/%s.gz" % (day, run, name)
        full = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as fh:
            fh.write(gzip.compress(body, mtime=0))
        return {"file": rel, "sha256": hashlib.sha256(body).hexdigest()}

    def add(self, day, updated, national: dict, regional: dict | None = None, years=("2025", "2026"),
            outcome="ok", started=None, area_total_override=None, year_override=None, national_root=None,
            run=None, statuses=None):
        """national: {(ryhmä, YYYY-MM): arvo}; regional: {ryhmä: {(alue, YYYY-MM): arvo}}"""
        self.n += 1
        run = run or "run_%03d" % self.n
        reqs = [{"name": "ulottuvuudet", "status": "complete", "stored": self._store(day, run, "ulottuvuudet.js", DIMS)}]
        for y in years:
            cells = dict(((GROUP_SID[g], int(ym[5:]) - 1), v) for (g, ym), v in national.items() if ym[:4] == y)
            cells.update(((1, int(ym[5:]) - 1), v) for ym, v in (national_root or {}).items() if ym[:4] == y)
            body = _cube(ta.GROUP_DIM, [1] + [GROUP_SID[g] for g in GROUPS], y, cells, year_override)
            reqs.append({"name": "kansallinen-" + y, "status": "complete",
                         "stored": self._store(day, run, "kansallinen-%s.json" % y, body)})
            for g, rc in (regional or {}).items():
                cells = dict(((REGION_SID[r], int(ym[5:]) - 1), v) for (r, ym), v in rc.items() if ym[:4] == y)
                for j in range(12):
                    vals = [cells.get((REGION_SID[r], j)) for r in REGIONS]
                    if any(v is not None for v in vals):
                        cells[(3, j)] = sum(v or 0 for v in vals) + (area_total_override or 0)
                body = _cube(ta.AREA_DIM, [3] + [REGION_SID[r] for r in REGIONS], y, cells)
                reqs.append({"name": "alueet-%s-%s" % (g, y), "status": "complete",
                             "stored": self._store(day, run, "alueet-%s-%s.json" % (g, y), body)})
        for r in reqs:
            r["status"] = (statuses or {}).get(r["name"], r["status"])
        m = {"day_utc": day, "run_id": run, "started_at_utc": started or day + "T10:45:00Z", "outcome": outcome,
             "thl_updated_date": updated, "requests": reqs}
        folder = os.path.join(self.root, "manifests", day)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, run + ".json")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(m, fh)
        return run

    def manifest_sha(self, day, run):
        with open(os.path.join(self.root, "manifests", day, run + ".json"), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()


class FileCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = DataRoot(self.tmp.name)

    def analyse(self, last="2026-12-31", **kw):
        kw.setdefault("baseline_run", None)
        kw.setdefault("baseline_sha", None)
        return ta.analyse(self.tmp.name, "2026-12-14", "2026-12-15", last, **kw)

    def nat(self, nov=10, oct_=10):
        cells = dict(((g, "2026-%02d" % m), 10) for g in GROUPS for m in range(1, 13))
        cells.update(((g, "2025-%02d" % m), 7) for g in GROUPS for m in range(1, 13))
        cells[("700", "2026-11")] = nov
        cells[("700", "2026-10")] = oct_
        return cells

    def reg(self, nov=4):
        return {"1135": dict(((r, "2026-%02d" % m), 5 if r == "R1" or m != 11 else nov)
                             for r in REGIONS for m in range(1, 13))}


def series(days_updates, cells_per_step):
    """Snap-lista: ensimmäinen lähtötaso, sitten muutokset askel kerrallaan."""
    base = grid()
    snaps = [Snap(days_updates[0][0], days_updates[0][1], base)]
    cur = base
    for (day, upd), cells in zip(days_updates[1:], cells_per_step):
        cur = changed(cur, **cells)
        snaps.append(Snap(day, upd, cur))
    return snaps


DAYS = [("2026-12-14", "2026-12-14"), ("2026-12-15", "2026-12-15"), ("2026-12-16", "2026-12-16"),
        ("2026-12-17", "2026-12-17"), ("2026-12-18", "2026-12-18"), ("2026-12-21", "2026-12-21")]


# -- testit ---------------------------------------------------------------------------

class LagAndChangeTests(unittest.TestCase):
    def test_lag_is_counted_from_the_updated_month(self):
        self.assertEqual(ta.lag("2026-11", "2026-12-15"), 1)
        self.assertEqual(ta.lag("2026-12", "2026-12-15"), 0)
        self.assertEqual(ta.lag("2025-12", "2027-01-04"), 13)
        self.assertEqual(ta.lag("2026-06", "2026-12-01"), 6)

    def test_missing_is_not_zero_and_has_no_direction(self):
        base = grid()
        del base[("700", "2026-11")]
        new = changed(base, **{"700_202611": 0, "800_202611": 12, "1135_202610": 9})
        del new[("1170", "2026-09")]
        ch = ta.changes(Snap("2026-12-14", "2026-12-11", base), Snap("2026-12-15", "2026-12-15", new))
        kinds = dict(((c["group"], c["month"]), c["kind"]) for c in ch)
        self.assertEqual(kinds, {("700", "2026-11"): "appeared", ("800", "2026-11"): "increase",
                                 ("1135", "2026-10"): "decrease", ("1170", "2026-09"): "disappeared"})
        self.assertEqual([c["delta"] for c in ch if c["kind"] in ("appeared", "disappeared")], [None, None])

    def test_year_cells_are_not_cells(self):
        base = grid()
        base[("700", "2026")] = 120
        new = dict(base)
        new[("700", "2026")] = 121
        self.assertEqual(ta.changes(Snap("a", "2026-12-11", base), Snap("b", "2026-12-15", new)), [])

    def test_only_years_in_both_snapshots_are_compared(self):
        old = Snap("2026-12-31", "2026-12-31", {**grid(year="2025"), **grid()}, years=("2025", "2026"))
        new_cells = changed({**grid(), **grid(year="2027", months=[1])}, **{"700_202612": 11})
        new = Snap("2027-01-04", "2027-01-04", new_cells, years=("2026", "2027"))
        ch = ta.changes(old, new)
        self.assertEqual([(c["group"], c["month"], c["lag"]) for c in ch], [("700", "2026-12", 1)])

    def test_updated_date_must_be_a_plain_date(self):
        self.assertEqual(ta.valid_date("2026-12-15"), "2026-12-15")
        for bad in ("2026-12-15T10:00:00", "20261215", "2026-02-30", "", None, 20261215):
            self.assertIsNone(ta.valid_date(bad), bad)


class ScoreTests(unittest.TestCase):
    """Kynnykset tarkoilla kokonaisluvuilla.  Parit on valittu niin, että
    neljän desimaalin pyöristys osuisi kynnykseen."""

    def test_t1a_at_least_90_percent(self):
        self.assertEqual(ta.score_t1a(1800, 2000), ta.HIT)
        self.assertEqual(ta.score_t1a(1808, 2009), ta.MISS)          # 0,89995
        self.assertEqual(ta.score_t1a(0, 0), ta.NOT_EVALUABLE)

    def test_t1b_needs_snapshots(self):
        self.assertEqual(ta.score_t1b(0, 5), ta.HIT)
        self.assertEqual(ta.score_t1b(1, 5), ta.MISS)
        self.assertEqual(ta.score_t1b(0, 0), ta.NOT_EVALUABLE)

    def test_t2_at_least_80_percent(self):
        self.assertEqual(ta.score_t2(1600, 2000), ta.HIT)
        self.assertEqual(ta.score_t2(3203, 4004), ta.MISS)           # 0,79995
        self.assertEqual(ta.score_t2(0, 0), ta.NOT_EVALUABLE)

    def test_t3_at_least_one_and_under_30_percent(self):
        self.assertEqual(ta.score_t3a(1, 40), ta.HIT)
        self.assertEqual(ta.score_t3a(0, 40), ta.MISS)
        self.assertEqual(ta.score_t3a(0, 0), ta.NOT_EVALUABLE)
        self.assertEqual(ta.score_t3b(602, 2007), ta.HIT)            # 0,29995
        self.assertEqual(ta.score_t3b(600, 2000), ta.MISS)
        self.assertEqual(ta.score_t3b(0, 0), ta.NOT_EVALUABLE)

    def test_t4_thresholds_and_minimum(self):
        self.assertEqual(ta.score_t4a(1800, 2000), ta.HIT)
        self.assertEqual(ta.score_t4a(1808, 2009), ta.MISS)          # 0,89995
        self.assertEqual(ta.score_t4a(9, 9), ta.NOT_EVALUABLE)
        self.assertEqual(ta.score_t4a(9, 10), ta.HIT)
        self.assertEqual(ta.score_t4b(800, 4000), ta.HIT)
        self.assertEqual(ta.score_t4b(800, 4001), ta.MISS)           # 0,19995
        self.assertEqual(ta.score_t4b(9, 9), ta.NOT_EVALUABLE)
        self.assertEqual(ta.score_t4b(2, 10), ta.HIT)

    def test_t5_inclusive_exact_bounds(self):
        self.assertEqual(ta.score_t5(1000, 1005), ta.HIT)
        self.assertEqual(ta.score_t5(1000, 1050), ta.HIT)
        self.assertEqual(ta.score_t5(2000000, 2009999), ta.MISS)     # 0,49995 %
        self.assertEqual(ta.score_t5(2000000, 2100001), ta.MISS)     # 5,00005 %
        self.assertEqual(ta.score_t5(200, 201), ta.HIT)              # tasan 0,5 %
        self.assertEqual(ta.score_t5(201, 202), ta.MISS)             # 200·202 = 201·201 − 1
        self.assertEqual(ta.score_t5(20, 21), ta.HIT)                # tasan 5 %
        self.assertEqual(ta.score_t5(19, 20), ta.MISS)               # 20·20 = 21·19 + 1
        self.assertEqual(ta.score_t5(1000, None), ta.NOT_EVALUABLE)
        self.assertEqual(ta.score_t5(0, 10), ta.NOT_EVALUABLE)

    def test_t6_at_least_95_percent(self):
        self.assertEqual(ta.score_t6(19, 20), ta.HIT)
        self.assertEqual(ta.score_t6(18, 20), ta.MISS)
        self.assertEqual(ta.score_t6(1917, 2018), ta.MISS)           # 0,94995
        self.assertEqual(ta.score_t6(18, 19), ta.MISS)               # 20·18 = 19·19 − 1
        self.assertEqual(ta.score_t6(9, 9), ta.NOT_EVALUABLE)
        self.assertEqual(ta.score_t6(10, 10), ta.HIT)


class PredictionTests(unittest.TestCase):
    def test_t2_threshold_is_80_percent(self):
        steps = [{"700_202611": 11}, {"700_202611": 12}, {"700_202611": 13}, {"700_202611": 14}, {"700_202612": 5}]
        rep = ta.evaluate(series(DAYS, steps), "2026-12-15")
        self.assertEqual((rep["T2"]["updates"], rep["T2"]["with_lag1_change"], rep["T2"]["result"]), (5, 4, ta.HIT))
        steps[3] = {"700_202612": 6}
        rep = ta.evaluate(series(DAYS, steps), "2026-12-15")
        self.assertEqual((rep["T2"]["with_lag1_change"], rep["T2"]["result"]), (3, ta.MISS))

    def test_t2_counts_lag_one_only(self):
        steps = [{"700_202611": 11}, {"700_202611": 12}, {"700_202611": 13}, {"700_202610": 9}, {"700_202612": 5}]
        rep = ta.evaluate(series(DAYS, steps), "2026-12-15")
        self.assertEqual((rep["T2"]["with_lag1_change"], rep["T2"]["result"]), (3, ta.MISS))

    def test_t3b_is_strictly_under_30_percent(self):
        days = [("2026-12-%02d" % d, "2026-12-%02d" % d) for d in range(14, 25)]       # 10 päivitystä
        steps = [{"700_202606": 9}, {"700_202605": 9}, {"700_202604": 9}] + [{}] * 7
        rep = ta.evaluate(series(days, steps), "2026-12-15")
        self.assertEqual((rep["T3"]["share"], rep["T3"]["b"]), (0.3, ta.MISS))
        steps[2] = {}
        self.assertEqual(ta.evaluate(series(days, steps), "2026-12-15")["T3"]["b"], ta.HIT)

    def test_t3_needs_an_old_change_but_in_under_30_percent(self):
        steps = [{"700_202606": 9}, {}, {}, {}, {}]
        rep = ta.evaluate(series(DAYS, steps), "2026-12-15")
        self.assertEqual((rep["T3"]["a"], rep["T3"]["b"], rep["T3"]["result"]), (ta.HIT, ta.HIT, ta.HIT))
        steps = [{"700_202606": 9}, {"700_202605": 9}, {}, {}, {}]      # 2/5 = 40 %
        self.assertEqual(ta.evaluate(series(DAYS, steps), "2026-12-15")["T3"]["result"], ta.MISS)
        steps = [{"700_202607": 9}, {}, {}, {}, {}]                      # viive 5 ei riitä
        rep = ta.evaluate(series(DAYS, steps), "2026-12-15")
        self.assertEqual((rep["T3"]["a"], rep["T3"]["result"]), (ta.MISS, ta.MISS))

    def test_without_updates_t2_t3_are_not_evaluable(self):
        days = [("2026-12-14", "2026-12-14"), ("2026-12-15", "2026-12-14")]
        rep = ta.evaluate(series(days, [{}]), "2026-12-15")
        self.assertEqual((rep["updates"], rep["T2"]["result"], rep["T3"]["a"], rep["T3"]["b"]),
                         (0, ta.NOT_EVALUABLE, ta.NOT_EVALUABLE, ta.NOT_EVALUABLE))

    def test_t4a_is_90_percent_or_more(self):
        first = dict(("%s_2026%02d" % (g, m), 11) for g in GROUPS for m in (10, 11))   # 8 kasvua
        first["700_202610"] = 9                                                          # 7 kasvua, 1 lasku
        first["800_202609"] = 9                                      # viive 3: ei kuulu T4a:han
        second = {"800_202611": 12, "1135_202611": 12}                                   # 2 kasvua
        rep = ta.evaluate(series(DAYS[:3], [first, second]), "2026-12-15")
        self.assertEqual((rep["T4"]["lag1_2"]["changes"], rep["T4"]["lag1_2"]["share_increase"], rep["T4"]["a"]),
                         (10, 0.9, ta.HIT))
        second["1135_202611"] = 10                                                       # 8/10
        rep = ta.evaluate(series(DAYS[:3], [first, second]), "2026-12-15")
        self.assertEqual((rep["T4"]["lag1_2"]["share_increase"], rep["T4"]["a"]), (0.8, ta.MISS))

    def test_a_pair_without_a_date_change_is_not_an_update(self):
        days = [("2026-12-14", "2026-12-14"), ("2026-12-15", "2026-12-14"), ("2026-12-16", "2026-12-16")]
        rep = ta.evaluate(series(days, [{"700_202611": 11}, {"700_202611": 12}]), "2026-12-15")
        self.assertEqual((rep["pairs"], rep["updates"], rep["pairs_without_date_change_but_changed"]), (2, 1, 1))

    def test_missing_days_are_counted_for_updates_only(self):
        days = [("2026-12-14", "2026-12-14"), ("2026-12-16", "2026-12-14"), ("2026-12-17", "2026-12-17")]
        self.assertEqual(ta.evaluate(series(days, [{}, {}]), "2026-12-15")["updates_with_missing_days"], 0)
        days = [("2026-12-14", "2026-12-14"), ("2026-12-15", "2026-12-15"), ("2026-12-17", "2026-12-17")]
        self.assertEqual(ta.evaluate(series(days, [{}, {}]), "2026-12-15")["updates_with_missing_days"], 1)

    def test_t4_counts_only_cells_with_values_on_both_sides(self):
        snaps = series(DAYS[:3], [{"700_202611": 11, "800_202610": 11}, {"700_202611": 10}])
        rep = ta.evaluate(snaps, "2026-12-15")
        self.assertEqual(rep["T4"]["lag1_2"], {"changes": 3, "increases": 2, "share_increase": 0.6667})
        self.assertEqual(rep["T4"]["a"], ta.NOT_EVALUABLE)                      # alle 10 muutosta
        cur = dict(snaps[-1].national)
        del cur[("700", "2026-11")]
        snaps.append(Snap("2026-12-17", "2026-12-17", cur))           # kadonnut solu: ei suuntaa
        self.assertEqual(ta.evaluate(snaps, "2026-12-15")["T4"]["lag1_2"]["changes"], 3)

    def test_t4b_needs_ten_changes_and_20_percent_decreases(self):
        steps = [dict(("%s_2026%02d" % (g, m), 9) for g in ("700", "800") for m in (1, 2))] + [{}] * 4
        rep = ta.evaluate(series(DAYS, steps), "2026-12-15")
        self.assertEqual((rep["T4"]["lag3plus"]["changes"], rep["T4"]["b"]), (4, ta.NOT_EVALUABLE))
        many = dict(("%s_2026%02d" % (g, m), 11) for g in GROUPS for m in (1, 2))   # 8 kasvua
        many.update({"700_202603": 9, "800_202603": 9})                              # 2 laskua = 20 %
        rep = ta.evaluate(series(DAYS, [many] + [{}] * 4), "2026-12-15")
        self.assertEqual((rep["T4"]["lag3plus"]["changes"], rep["T4"]["lag3plus"]["decreases"], rep["T4"]["b"]),
                         (10, 2, ta.HIT))
        many["800_202603"] = 11
        self.assertEqual(ta.evaluate(series(DAYS, [many] + [{}] * 4), "2026-12-15")["T4"]["b"], ta.MISS)

    def test_t5_bounds_are_inclusive(self):
        base = {**grid(value=0), ("700", "2026-11"): 1000}
        for last, want in ((1005, ta.HIT), (1004, ta.MISS), (1050, ta.HIT), (1051, ta.MISS), (999, ta.MISS)):
            new = {**base, ("700", "2026-11"): last}
            rep = ta.evaluate([Snap("2026-12-14", "2026-12-14", base), Snap("2026-12-31", "2026-12-31", new)],
                              "2026-12-15")
            self.assertEqual(rep["T5"]["result"], want, last)

    def test_t5_uses_the_baseline_and_the_last_snapshot_of_the_window(self):
        base = {**grid(value=0), ("700", "2026-11"): 1000}
        mid = {**base, ("700", "2026-11"): 2000}
        last = {**base, ("700", "2026-11"): 1010}
        snaps = [Snap("2026-12-14", "2026-12-14", base), Snap("2026-12-15", "2026-12-15", mid),
                 Snap("2026-12-16", "2026-12-16", last)]
        rep = ta.evaluate(snaps, "2026-12-15")
        self.assertEqual((rep["T5"]["last_day"], rep["T5"]["growth"], rep["T5"]["result"]),
                         ("2026-12-16", 0.01, ta.HIT))
        rep = ta.evaluate(snaps[:1], "2026-12-15")                       # ei tilannekuvia jaksolla
        self.assertEqual((rep["T5"]["last_day"], rep["T5"]["result"]), (None, ta.NOT_EVALUABLE))

    def test_t5_group_set_is_fixed_at_the_baseline(self):
        base = grid(value=100)
        del base[("800", "2026-11")]                                    # lähtötasolla ei arvoa
        new = {**base, ("700", "2026-11"): 102, ("800", "2026-11"): 5000}
        rep = ta.evaluate([Snap("2026-12-14", "2026-12-14", base), Snap("2026-12-31", "2026-12-31", new)],
                          "2026-12-15")
        self.assertEqual((rep["T5"]["groups"], rep["T5"]["november_sum_baseline"], rep["T5"]["november_sum_last"],
                          rep["T5"]["result"]), (3, 300, 302, ta.HIT))
        del new[("1135", "2026-11")]                                    # lähtötason ryhmä puuttuu lopusta
        rep = ta.evaluate([Snap("2026-12-14", "2026-12-14", base), Snap("2026-12-31", "2026-12-31", new)],
                          "2026-12-15")
        self.assertEqual((rep["T5"]["groups_missing_in_last"], rep["T5"]["november_sum_last"], rep["T5"]["result"]),
                         (1, None, ta.NOT_EVALUABLE))

    def test_t6_compares_the_regional_total_for_lag_one_and_more(self):
        def reg(v):
            return {"1135": {("root", "2026-11"): v, ("root", "2026-12"): v}}
        old = Snap("2026-12-14", "2026-12-14", grid(), regional=reg(10))
        snaps = [old]
        for i in range(10):
            nat = changed(snaps[-1].national, **{"1135_202611": 11 + i, "1135_202612": 11 + i, "700_202611": 11 + i})
            snaps.append(Snap("2026-12-%02d" % (15 + i), "2026-12-%02d" % (15 + i), nat, regional=reg(11 + i)))
        rep = ta.evaluate(snaps, "2026-12-15")
        self.assertEqual((rep["T6"]["national_changes_lag1plus"], rep["T6"]["regional_total_same_delta"],
                          rep["T6"]["result"]), (10, 10, ta.HIT))
        snaps[5].regional = {"1135": {("root", "2026-11"): 99, ("root", "2026-12"): 15}}
        rep = ta.evaluate(snaps, "2026-12-15")
        self.assertEqual((rep["T6"]["regional_total_same_delta"], rep["T6"]["result"]), (8, ta.MISS))
        rep = ta.evaluate(snaps[:10], "2026-12-15")
        self.assertEqual(rep["T6"]["result"], ta.NOT_EVALUABLE)

    def test_t6_missing_regional_value_is_a_case_but_not_a_hit(self):
        base = grid()
        new = changed(base, **{"1135_202611": 12})
        snaps = [Snap("2026-12-14", "2026-12-14", base, regional={"1135": {("root", "2026-11"): 10}}),
                 Snap("2026-12-15", "2026-12-15", new, regional={"1135": {}})]
        rep = ta.evaluate(snaps, "2026-12-15")
        self.assertEqual((rep["T6"]["national_changes_lag1plus"], rep["T6"]["regional_total_same_delta"],
                          rep["T6"]["regional_value_missing"]), (1, 0, 1))
        snaps[1].regional, snaps[1].regional_years = {}, {}               # koko tiedosto puuttuu
        rep = ta.evaluate(snaps, "2026-12-15")
        self.assertEqual((rep["T6"]["national_changes_lag1plus"], rep["T6"]["regional_value_missing"]), (1, 1))

    def test_t6_compares_deltas_only_where_both_sides_have_a_value(self):
        base = grid()
        del base[("1135", "2026-11")]
        new = dict(base)
        new[("1135", "2026-11")] = 12                                   # ilmestynyt: ei erotusta
        snaps = [Snap("2026-12-14", "2026-12-14", base, regional={"1135": {}}),
                 Snap("2026-12-15", "2026-12-15", new, regional={"1135": {("root", "2026-11"): 12}})]
        rep = ta.evaluate(snaps, "2026-12-15")
        self.assertEqual((rep["changes_by_kind"], rep["T6"]["national_changes_lag1plus"]), ({"appeared": 1}, 0))


class T1Tests(unittest.TestCase):
    DAYS = ("2026-12-21", "2026-12-22", "2026-12-23", "2026-12-28", "2026-12-29",
            "2026-12-30", "2027-01-04", "2027-01-05", "2027-01-07", "2027-01-08")

    def test_t1_weekdays_excluded_days_and_weekends(self):
        snaps = [Snap(d, d, {}) for d in self.DAYS]
        snaps.append(Snap("2026-12-24", "2026-12-23", {}))     # jätetty pois
        snaps.append(Snap("2026-12-26", "2026-12-23", {}))     # lauantai: ei arkipäivä
        rep = ta.t1(snaps, "2026-12-21", "2027-01-08")
        self.assertEqual((rep["weekday_snapshots"], rep["updated_same_day"], rep["result"]), (10, 10, ta.HIT))
        snaps[0].updated = "2026-12-18"
        rep = ta.t1(snaps, "2026-12-21", "2027-01-08")
        self.assertEqual((rep["share"], rep["a"]), (0.9, ta.HIT))
        snaps[1].updated = "2026-12-19"                         # lauantai
        rep = ta.t1(snaps, "2026-12-21", "2027-01-08")
        self.assertEqual((rep["a"], rep["b"], rep["weekend_updated_dates"]), (ta.MISS, ta.MISS, 1))

    def test_t1b_counts_weekend_snapshots_too(self):
        snaps = [Snap(d, d, {}) for d in self.DAYS] + [Snap("2026-12-26", "2026-12-26", {})]
        rep = ta.t1(snaps, "2026-12-21", "2027-01-08")
        self.assertEqual((rep["a"], rep["b"], rep["weekend_updated_dates"]), (ta.HIT, ta.MISS, 1))

    def test_t1_reports_weekdays_without_a_snapshot(self):
        rep = ta.t1([Snap(d, d, {}) for d in self.DAYS[1:]], "2026-12-19", "2027-01-08")
        # 19.12.–8.1.: arkipäiviä 15, pois 24.12., 25.12., 31.12., 1.1., 6.1. -> 10; puuttuu 21.12.
        self.assertEqual((rep["weekday_snapshots"], rep["weekdays_without_snapshot"]), (9, 1))

    def test_t1_counts_a_missing_last_weekday(self):
        rep = ta.t1([Snap(d, d, {}) for d in self.DAYS[:-1]], "2026-12-21", "2027-01-08")
        # 8.1.2027 on perjantai ja jakson viimeinen päivä, eikä siltä ole tilannekuvaa
        self.assertEqual((rep["weekday_snapshots"], rep["weekdays_without_snapshot"]), (9, 1))

    def test_t1_without_snapshots_is_not_evaluable(self):
        rep = ta.t1([], "2026-12-15", "2027-01-31")
        self.assertEqual((rep["a"], rep["b"], rep["result"]), (ta.NOT_EVALUABLE, ta.NOT_EVALUABLE, ta.NOT_EVALUABLE))

    def test_t1_uses_the_window_not_the_baseline(self):
        snaps = [Snap("2026-12-14", "2026-12-12", grid())] + [Snap(d, d, grid()) for d in
                                                              ("2026-12-15", "2026-12-16", "2026-12-17")]
        rep = ta.evaluate(snaps, "2026-12-15")["T1"]
        self.assertEqual((rep["snapshots"], rep["weekend_updated_dates"], rep["b"]), (3, 0, ta.HIT))


class ChecksTests(unittest.TestCase):
    def test_code_changes_are_reported_by_kind(self):
        codes = {"groups": {"1135", "700"}, "periods": {"2026-01", "2026"}, "areas": {"R1"}, "regional_groups": {"1135"}}
        new_codes = {**codes, "groups": {"1135", "701"}}
        a = Snap("2026-12-14", "2026-12-14", {}, codes=codes)
        b = Snap("2026-12-15", "2026-12-15", {}, codes=new_codes)
        rep = ta.checks([a, b])
        self.assertEqual(rep["code_changes"], [{"pair": ["2026-12-14", "2026-12-15"],
                                                "changes": {"groups": {"added": ["701"], "removed": ["700"]}}}])

    def test_periods_are_compared_for_common_years_only(self):
        a = Snap("2026-12-31", "2026-12-31", {}, years=("2025", "2026"),
                 codes={"groups": set(), "periods": {"2025-01", "2026-01"}, "areas": set(), "regional_groups": set()})
        b = Snap("2027-01-04", "2027-01-04", {}, years=("2026", "2027"),
                 codes={"groups": set(), "periods": {"2026-01", "2027-01"}, "areas": set(), "regional_groups": set()})
        self.assertEqual(ta.checks([a, b])["code_changes"], [])


class CubeTests(unittest.TestCase):
    def test_a_count_is_a_non_negative_integer(self):
        for good in (0, 7, "0", "12"):
            self.assertTrue(ta.is_count(good), good)
        for bad in (-1, "-1", 1.0, "1.5", True, None, "..", "", "١٢"):
            self.assertFalse(ta.is_count(bad), bad)

    def test_null_and_markers_are_missing_not_zero(self):
        cells = {(GROUP_SID["700"], 0): 5, (GROUP_SID["700"], 1): "null", (GROUP_SID["700"], 2): ".."}
        for as_list in (False, True):
            cube = ta.Cube(_cube(ta.GROUP_DIM, [1, GROUP_SID["700"]], "2026", cells, as_list=as_list),
                           ta.parse_dimensions(DIMS), ta.GROUP_DIM)
            months = dict((t, v) for (g, t), v in cube.cells.items() if g == "700")
            self.assertEqual(months, {"2026-01": 5, "2026": 5}, as_list)
            self.assertEqual(cube.non_counts, 1)
        self.assertGreater(cube.nulls, 1)                               # listamuodossa tyhjät ovat null

    def test_unknown_sid_is_refused(self):
        with self.assertRaises(ta.IntegrityError):
            ta.Cube(_cube(ta.GROUP_DIM, [1, 999], "2026", {(999, 0): 1}), ta.parse_dimensions(DIMS), ta.GROUP_DIM)


class FileTests(FileCase):
    def test_end_to_end_reads_codes_not_sids(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        self.data.add("2026-12-15", "2026-12-15", self.nat(nov=12), self.reg())
        rep = self.analyse()
        self.assertEqual((rep["snapshot_days"], rep["updates"], rep["changes_by_lag"]),
                         (["2026-12-14", "2026-12-15"], 1, {"1": 1}))
        self.assertEqual(rep["T5"]["november_sum_baseline"], 40)
        self.assertEqual(rep["T5"]["november_sum_last"], 42)
        self.assertEqual(rep["checks"], {"year_cell_checked": 2 * (8 + 3), "year_cell_not_sum": 0,
                                         "area_total_checked": 2 * 13, "area_total_not_sum": 0,
                                         "code_changes": [], "null_values": 0, "non_count_values": 0})

    def test_a_null_cell_disappears_and_is_counted(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        nat = self.nat()
        nat[("800", "2026-11")] = "null"
        self.data.add("2026-12-15", "2026-12-15", nat, self.reg())
        rep = self.analyse()
        self.assertEqual((rep["changes_by_kind"], rep["checks"]["null_values"]), ({"disappeared": 1}, 1))

    def test_the_all_groups_row_is_not_a_cell(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg(), national_root={"2026-11": 1000})
        self.data.add("2026-12-15", "2026-12-15", self.nat(), self.reg(), national_root={"2026-11": 2000})
        rep = self.analyse()
        self.assertEqual((rep["updates"], rep["changes_by_lag"], rep["T5"]["november_sum_baseline"]), (1, {}, 40))

    def test_regional_root_row_is_compared_in_t6(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        nat = self.nat()
        nat[("1135", "2026-11")] = 12
        self.data.add("2026-12-15", "2026-12-15", nat, self.reg(nov=6))
        rep = self.analyse()
        self.assertEqual((rep["T6"]["national_changes_lag1plus"], rep["T6"]["regional_total_same_delta"]), (1, 1))

    def test_not_ok_and_duplicate_runs_are_reported_not_used(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        self.data.add("2026-12-15", "2026-12-15", self.nat(nov=99), self.reg(), outcome="partial")
        self.data.add("2026-12-15", "2026-12-15", self.nat(nov=11), self.reg(), started="2026-12-15T11:45:00Z")
        self.data.add("2026-12-15", "2026-12-15", self.nat(nov=55), self.reg(), started="2026-12-15T12:45:00Z")
        rep = self.analyse()
        self.assertEqual(rep["runs"], {"excluded_runs": {"partial": 1}, "duplicate_runs": 1})
        self.assertEqual(rep["T5"]["november_sum_last"], 41)

    def test_earliest_started_run_wins_whatever_its_name(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        self.data.add("2026-12-15", "2026-12-15", self.nat(nov=55), self.reg(), started="2026-12-15T12:45:00Z",
                      run="run_aaa")
        self.data.add("2026-12-15", "2026-12-15", self.nat(nov=11), self.reg(), started="2026-12-15T11:45:00Z",
                      run="run_zzz")
        self.assertEqual(self.analyse()["T5"]["november_sum_last"], 41)

    def test_an_ok_run_without_a_date_is_not_a_snapshot(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        self.data.add("2026-12-15", None, self.nat(nov=99), self.reg(), started="2026-12-15T10:45:00Z")
        self.data.add("2026-12-15", "2026-12-15", self.nat(nov=11), self.reg(), started="2026-12-15T11:45:00Z")
        rep = self.analyse()
        self.assertEqual(rep["runs"], {"excluded_runs": {"ok_without_updated_date": 1}, "duplicate_runs": 0})
        self.assertEqual(rep["T5"]["november_sum_last"], 41)

    def test_only_complete_requests_are_read(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        self.data.add("2026-12-15", "2026-12-15", self.nat(nov=500), self.reg(), statuses={"kansallinen-2026": "failed"})
        rep = self.analyse()
        self.assertEqual((rep["T5"]["november_sum_last"], rep["T5"]["result"]), (None, ta.NOT_EVALUABLE))

    def test_baseline_must_exist(self):
        self.data.add("2026-12-15", "2026-12-15", self.nat(), self.reg())
        with self.assertRaises(ta.IntegrityError):
            self.analyse()

    def test_baseline_must_be_the_registered_run(self):
        run = self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        sha = self.data.manifest_sha("2026-12-14", run)
        self.assertEqual(self.analyse(baseline_run=run, baseline_sha=sha)["baseline_run"], run)
        with self.assertRaises(ta.IntegrityError):
            self.analyse(baseline_run="run_other", baseline_sha=sha)
        with self.assertRaises(ta.IntegrityError):
            self.analyse(baseline_run=run, baseline_sha="0" * 64)

    def test_a_changed_file_is_refused(self):
        run = self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        path = os.path.join(self.tmp.name, "raw", "2026-12-14", run, "kansallinen-2026.json.gz")
        with open(path, "wb") as fh:
            fh.write(gzip.compress(_cube(ta.GROUP_DIM, [1, 100], "2026", {(100, 0): 1}), mtime=0))
        with self.assertRaises(ta.IntegrityError):
            self.analyse()

    def test_checks_find_a_year_cell_and_an_area_total_that_do_not_add_up(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg(), area_total_override=1,
                      year_override={GROUP_SID["700"]: 1})
        rep = self.analyse()
        self.assertEqual((rep["checks"]["year_cell_not_sum"], rep["checks"]["area_total_not_sum"]), (2, 13))

    def test_window_end_is_inclusive_and_later_days_are_not_read(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        self.data.add("2026-12-31", "2026-12-31", self.nat(nov=11), self.reg())
        self.data.add("2027-01-01", "2026-12-31", self.nat(nov=500), self.reg())
        broken = os.path.join(self.tmp.name, "manifests", "2027-01-02")
        os.makedirs(broken)
        with open(os.path.join(broken, "run_broken.json"), "w", encoding="utf-8") as fh:
            fh.write("{ei json")
        rep = self.analyse(last="2026-12-31")
        self.assertEqual((rep["snapshot_days"][-1], rep["T5"]["november_sum_last"]), ("2026-12-31", 41))

    def test_days_before_the_baseline_are_not_read(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        broken = os.path.join(self.tmp.name, "manifests", "2026-12-13")
        os.makedirs(broken)
        with open(os.path.join(broken, "run_broken.json"), "w", encoding="utf-8") as fh:
            fh.write("{ei json")
        self.assertEqual(self.analyse()["snapshot_days"], ["2026-12-14"])

    def test_cli_writes_a_new_file_only(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        out = os.path.join(self.tmp.name, "tulos.json")
        original = ta.analyse
        with mock.patch.object(ta, "analyse", lambda root: original(root, "2026-12-14", "2026-12-15", "2026-12-31",
                                                                    None, None)):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ta.main(["--data-root", self.tmp.name, "--json", out]), 0)
            with open(out, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["baseline"], "2026-12-14")
            with self.assertRaises(FileExistsError), contextlib.redirect_stdout(io.StringIO()):
                ta.main(["--data-root", self.tmp.name, "--json", out])

    def test_cli_refuses_a_baseline_that_is_not_the_registered_run(self):
        self.data.add("2026-12-14", "2026-12-14", self.nat(), self.reg())
        out = os.path.join(self.tmp.name, "tulos.json")
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(ta.main(["--data-root", self.tmp.name, "--json", out]), 2)
        self.assertIn("baseline_run", printed.getvalue())
        self.assertFalse(os.path.exists(out))


class ConstantsTests(unittest.TestCase):
    def test_registered_values(self):
        self.assertEqual((ta.BASELINE, ta.FIRST_DAY, ta.LAST_DAY), ("2026-12-14", "2026-12-15", "2027-01-31"))
        self.assertEqual(ta.BASELINE_RUN_ID, "run_d359b4765bd74aebb2f3bbfbcf550832")
        self.assertEqual(ta.BASELINE_MANIFEST_SHA256,
                         "cf56bc3417e0b6695acbdaa31ccd472bcddaa87faef7cd65b944b4ed41907e93")
        self.assertEqual(ta.T1_EXCLUDED, ("12-24", "12-25", "12-31", "01-01", "01-06"))
        self.assertEqual(ta.REGIONAL_GROUPS, ("1135", "1170", "2801", "1350", "1230"))
        self.assertEqual((ta.NOVEMBER, ta.MIN_CHANGES), ("2026-11", 10))


if __name__ == "__main__":
    unittest.main()
