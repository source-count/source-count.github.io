"""analyysi_e3_e6.py:n testit synteettisellä datalla. Oikeaa dataa ei lueta.

Ajo:
    cd E:\\HBase\\skr-haku-20261016\\pilotti
    python -B -m unittest discover -s tests_analyysi -v
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import random
import shutil
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("analyysi", HERE.parent / "analyysi_e3_e6.py")
an = importlib.util.module_from_spec(spec)
spec.loader.exec_module(an)
UTC = dt.timezone.utc

CATS = {
    358: ("CustomerType", ["AB01", "AB02"]),
    360: ("UserGroup", ["BE%02d" % i for i in range(1, 15)]),
    361: ("Eav", ["0", "2k", "20k", "100k"]),
    362: ("ProductionType", ["AV01", "AV02", "AV06"]),
}
CAPTURE_DAYS = ["2026-10-16", "2026-10-17", "2026-10-18", "2026-10-19"]
TARGET_HOURS = [dt.datetime(2026, 10, 4, tzinfo=UTC) + dt.timedelta(hours=h) for h in range(7 * 24)]


def z(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


class Builder:
    """Rakentaa manifestit ja raakarungot. Korjaukset määritellään funktioina."""

    def __init__(self, root: Path, scenario: str) -> None:
        self.root, self.scenario = root, scenario
        self.rng = random.Random(7)
        self.noise = {(ds, k, h): self.rng.uniform(-50, 50) for ds in (362, 124) for k in range(4) for h in range(len(TARGET_HOURS))}

    def rev_358(self, k: int, h: int) -> Decimal:
        # Korjaus kasvaa keräyksittäin ja vaihtelee tunneittain, myös etumerkiltään.
        return Decimal(k * ((h % 7) - 3) * 100 + k * 37)

    def total_358(self, k: int, h: int) -> Decimal:
        return Decimal(5_000_000 + 1000 * h) + self.rev_358(k, h)

    def mult_360(self, h: int) -> Decimal:
        """C: kaikki 1,5. Q: mediaani 1,0 mutta yli neljännes 0,5 ja 1,5 (paikallispäivittäin)."""
        if self.scenario == "C":
            return Decimal("1.5")
        if self.scenario == "Q":
            days = sorted({an.local_day(x) for x in TARGET_HOURS})
            i = days.index(an.local_day(TARGET_HOURS[h]))
            return Decimal(("0.5", "0.5", "0.5", "1.0", "1.0", "1.5", "1.5", "1.5")[i])
        return Decimal(1)

    def datahub_rows(self, ds: int, k: int) -> list[dict]:
        name, cats = CATS[ds]
        rows = []
        for h, t in enumerate(TARGET_HOURS):
            if ds in (358, 360, 361):
                if ds == 360:
                    total = Decimal(5_000_000 + 1000 * h) + self.mult_360(h) * self.rev_358(k, h) + 1234
                else:
                    total = self.total_358(k, h) + (Decimal(1234) if ds != 358 else 0)
                share = total / len(cats)
                values = [share] * (len(cats) - 1)
                values.append(total - sum(values))
            else:  # 362: oma, pieni ja riippumaton korjaus
                base = Decimal(20_000 + h)
                values = [base + Decimal(str(round(self.noise[(362, k, h)] * 0.01, 3)))] + [base] * (len(cats) - 1)
            for cat, v in zip(cats, values):
                rows.append({"datasetId": ds, "startTime": z(t), "endTime": z(t + dt.timedelta(hours=1)), "value": str(v),
                             "additionalJson": {"TimeSeriesType": "x", "Res": "PT1H", "Uom": "KWH", name: cat,
                                                "ReadTS": z(t), "Value": str(v), "Count": "5"}})
        return rows

    def sub_rows(self, ds: int, k: int) -> list[dict]:
        step = an.SUBHOURLY_MINUTES[ds]
        rows = []
        for h, t in enumerate(TARGET_HOURS):
            if self.scenario == "A":
                rev = 0
            else:  # B: 124 riippumaton 358:sta, 193 sama korjaus kuin 124
                rev = self.noise[(124, k, h)] - self.noise[(124, 0, h)]
            for m in range(0, 60, step):
                start = t + dt.timedelta(minutes=m)
                if ds == 193 and k == 0 and m == 57:
                    continue  # aukko ensimmäisessä keräyksessä: täyttyminen ei ole korjaus
                rows.append({"datasetId": ds, "startTime": z(start), "endTime": z(start + dt.timedelta(minutes=step)),
                             "value": round(10_000 + h + rev, 3)})
        return rows

    def build(self, outcomes=None) -> None:
        outcomes = outcomes or {}
        for k, day in enumerate(CAPTURE_DAYS):
            run_id = "run_%d" % k
            datasets = []
            for ds in (358, 360, 361, 362, 124, 193):
                rows = self.datahub_rows(ds, k) if ds in CATS else self.sub_rows(ds, k)
                body = json.dumps({"data": rows, "pagination": {}}).encode()
                rel = "raw/%s/%s/main-%d-p1.json.gz" % (day, run_id, ds)
                path = self.root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(gzip.compress(body, mtime=0))
                datasets.append({"dataset_id": ds, "status": "complete",
                                 "pages": [{"stored": {"file": rel, "sha256": hashlib.sha256(body).hexdigest()}}]})
            manifest = {"run_id": run_id, "day_utc": day, "outcome": outcomes.get(day, "ok"), "datasets": datasets}
            mpath = self.root / "manifests" / day / (run_id + ".json")
            mpath.parent.mkdir(parents=True, exist_ok=True)
            mpath.write_text(json.dumps(manifest), encoding="utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="analyysi-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)


class TestTime(unittest.TestCase):
    def at(self, *a):
        return dt.datetime(*a, tzinfo=UTC)

    def test_dst_boundaries_2026(self):
        self.assertEqual(an.helsinki_offset_hours(self.at(2026, 10, 25, 0, 59)), 3)
        self.assertEqual(an.helsinki_offset_hours(self.at(2026, 10, 25, 1, 0)), 2)
        self.assertEqual(an.helsinki_offset_hours(self.at(2026, 3, 29, 0, 59)), 2)
        self.assertEqual(an.helsinki_offset_hours(self.at(2026, 3, 29, 1, 0)), 3)

    def test_local_day(self):
        self.assertEqual(an.local_day(self.at(2026, 10, 10, 21, 0)), "2026-10-11")
        self.assertEqual(an.local_day(self.at(2026, 10, 10, 20, 0)), "2026-10-10")
        self.assertEqual(an.local_day(self.at(2026, 10, 26, 22, 0)), "2026-10-27")
        self.assertEqual(an.local_day(self.at(2026, 10, 26, 21, 0)), "2026-10-26")


class TestRevision(unittest.TestCase):
    def test_gap_fill_is_not_revision(self):
        t = [dt.datetime(2026, 10, 10, 0, m, tzinfo=UTC) for m in (0, 15, 30, 45)]
        prev = {t[0]: Decimal(10), t[1]: Decimal(10), t[2]: Decimal(10)}
        cur = {**prev, t[3]: Decimal(99)}
        try:
            rev = an.hour_revision(prev, cur, 124)
        except Exception as error:
            self.fail("kaatui: %s" % type(error).__name__)
        self.assertEqual(rev, 0)

    def test_subhourly_mw_to_kwh(self):
        t = dt.datetime(2026, 10, 10, tzinfo=UTC)
        self.assertEqual(an.hour_revision({t: Decimal("10.0")}, {t: Decimal("10.5")}, 124), Decimal("500"))

    def test_category_set_change_not_comparable(self):
        self.assertIsNone(an.hour_revision({"AB01": Decimal(1)}, {"AB01": Decimal(1), "AB02": Decimal(2)}, 358))


class TestScenarios(Base):
    def test_scenario_a_final(self):
        Builder(self.tmp, "A").build()
        r = an.analyse(self.tmp, dt.date(2026, 11, 20))
        c = r["comparisons"]
        self.assertEqual(r["status"], "lopullinen")
        self.assertEqual(len(r["runs"]), 4)
        self.assertEqual((c["E3a"]["verdict"], c["E3b"]["verdict"], r["E3"]), ("osui", "osui", "osui"))
        self.assertAlmostEqual(c["E3a"]["ratio_median"], 1.0)
        self.assertEqual(c["E4"]["verdict"], "osui")
        self.assertEqual(c["E5"]["verdict"], "ei arvioitavissa")
        self.assertEqual(c["E6"]["verdict"], "ei arvioitavissa")
        self.assertGreaterEqual(c["E3a"]["cases"], 20)

    def test_scenario_b_final(self):
        Builder(self.tmp, "B").build()
        c = an.analyse(self.tmp, dt.date(2026, 11, 20))["comparisons"]
        self.assertEqual(c["E5"]["verdict"], "osui")
        self.assertEqual(c["E6"]["verdict"], "osui")
        self.assertEqual(c["E6"]["same_sign"], c["E6"]["both_nonzero"])

    def test_wrong_ratio_fails_e3(self):
        Builder(self.tmp, "C").build()
        r = an.analyse(self.tmp, dt.date(2026, 11, 20))
        self.assertAlmostEqual(r["comparisons"]["E3a"]["ratio_median"], 1.5)
        self.assertEqual((r["comparisons"]["E3a"]["verdict"], r["comparisons"]["E3b"]["verdict"], r["E3"]),
                         ("ei osunut", "osui", "ei osunut"))

    def test_quartiles_matter(self):
        Builder(self.tmp, "Q").build()
        c = an.analyse(self.tmp, dt.date(2026, 11, 20))["comparisons"]["E3a"]
        self.assertAlmostEqual(c["ratio_median"], 1.0)
        self.assertAlmostEqual(c["ratio_q1"], 0.5)
        self.assertEqual(c["verdict"], "ei osunut")

    def test_interim_shows_counts_only(self):
        Builder(self.tmp, "A").build()
        r = an.analyse(self.tmp, dt.date(2026, 10, 20))
        self.assertEqual(r["status"], "kesken")
        self.assertNotIn("E3", r)
        for v in r["comparisons"].values():
            self.assertEqual(set(v), {"a", "b", "cases", "hours"})

    def test_non_ok_run_skipped(self):
        Builder(self.tmp, "A").build(outcomes={"2026-10-17": "straddled"})
        r = an.analyse(self.tmp, dt.date(2026, 11, 20))
        self.assertEqual([x["day_utc"] for x in r["runs"]], ["2026-10-16", "2026-10-18", "2026-10-19"])

    def test_raw_tamper_refused(self):
        Builder(self.tmp, "A").build()
        f = next(self.tmp.glob("raw/2026-10-17/*/main-360-p1.json.gz"))
        f.write_bytes(gzip.compress(b'{"data": []}', mtime=0))
        with self.assertRaises(an.AnalysisError):
            an.analyse(self.tmp, dt.date(2026, 11, 20))

    def test_period_excludes_later_runs(self):
        Builder(self.tmp, "A").build()
        m = next(self.tmp.glob("manifests/2026-10-19/*.json"))
        d = json.loads(m.read_text(encoding="utf-8"))
        d["day_utc"] = "2026-11-15"
        m.write_text(json.dumps(d), encoding="utf-8")
        r = an.analyse(self.tmp, dt.date(2026, 11, 20))
        self.assertNotIn("2026-11-15", [x["day_utc"] for x in r["runs"]])


if __name__ == "__main__":
    unittest.main()
