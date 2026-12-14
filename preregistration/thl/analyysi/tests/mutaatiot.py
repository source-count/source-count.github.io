"""Mutaatiotestit: jokainen mutaatio thl_analyysi.py:hyn pitää kaataa vähintään yksi testi.

    python -B tests\\mutaatiot.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MUTATIONS = [
    # viive ja muutokset
    ("viive yhden pielessä", "return month_index(updated[:7]) - month_index(cell_month)",
     "return month_index(updated[:7]) - month_index(cell_month) + 1"),
    ("vuodet: unioni", "years = old.national_years & new.national_years",
     "years = old.national_years | new.national_years"),
    ("puuttuva on nolla", "a, b = old.national.get(key), new.national.get(key)",
     "a, b = old.national.get(key, 0), new.national.get(key, 0)"),
    ("päivitys ilman päiväyksen muutosta", "if old.updated != new.updated:", "if True:"),
    ("aukot kaikista pareista", "gaps = sum(1 for old, new, _ in updates", "gaps = sum(1 for old, new in pairs"),
    ("aukot nollaksi", ".days > 1)", ".days > 99)"),
    # T1
    ("T1a raja", "HIT if 10 * same >= 9 * eligible", "HIT if 10 * same > 9 * eligible"),
    ("T1a pyöristys", "HIT if 10 * same >= 9 * eligible", "HIT if round(same / eligible, 4) >= 0.9"),
    ("T1 pois jätetyt päivät", '("12-24", "12-25", "12-31", "01-01", "01-06")', '("12-25", "12-31", "01-01", "01-06")'),
    ("T1 vain ma–pe", "return dt.date.fromisoformat(day).weekday() < 5 and", "return dt.date.fromisoformat(day).weekday() < 6 and"),
    ("T1b lauantai", "dt.date.fromisoformat(s.updated).weekday() >= 5", "dt.date.fromisoformat(s.updated).weekday() > 5"),
    ("T1b vain arkipäivät (Athena 4)", "weekend = sum(1 for s in window if", "weekend = sum(1 for s in eligible if"),
    ("T1b tyhjä osuu (Athena 16)", "return NOT_EVALUABLE if snapshots == 0 else HIT if weekend == 0 else MISS",
     "return HIT if weekend == 0 else MISS"),
    ("T1 lähtötaso mukaan (Athena 3)", '"T1": t1(window, first_day, last_day)', '"T1": t1(snaps, first_day, last_day)'),
    ("T1 puuttuvat päivät", "if _is_t1_weekday(x) and x not in days_with", "if x not in days_with"),
    # T2, T3
    ("T2 raja", "HIT if 5 * with_lag1 >= 4 * updates", "HIT if 5 * with_lag1 > 4 * updates"),
    ("T2 pyöristys", "HIT if 5 * with_lag1 >= 4 * updates", "HIT if round(with_lag1 / updates, 4) >= 0.8"),
    ("T2 viive 1", 'with_lag1 += any(c["lag"] == 1 for c in ch)', 'with_lag1 += any(c["lag"] >= 1 for c in ch)'),
    ("T3 viive 6", 'with_lag6 += any(c["lag"] >= 6 for c in ch)', 'with_lag6 += any(c["lag"] > 6 for c in ch)'),
    ("T3a ilman päivityksiä", "return NOT_EVALUABLE if updates == 0 else HIT if with_lag6 >= 1 else MISS",
     "return HIT if with_lag6 >= 1 else MISS"),
    ("T3b raja", "HIT if 10 * with_lag6 < 3 * updates", "HIT if 10 * with_lag6 <= 3 * updates"),
    ("T3b pyöristys", "HIT if 10 * with_lag6 < 3 * updates", "HIT if round(with_lag6 / updates, 4) < 0.3"),
    # T4
    ("T4a raja", "HIT if 10 * increases >= 9 * n", "HIT if 10 * increases > 9 * n"),
    ("T4a pyöristys", "HIT if 10 * increases >= 9 * n", "HIT if round(increases / n, 4) >= 0.9"),
    ("T4a vähintään 10", "return NOT_EVALUABLE if n < MIN_CHANGES else HIT if 10 * increases",
     "return NOT_EVALUABLE if n == 0 else HIT if 10 * increases"),
    ("T4b vähintään 10", "return NOT_EVALUABLE if n < MIN_CHANGES else HIT if 5 * decreases",
     "return NOT_EVALUABLE if n <= MIN_CHANGES else HIT if 5 * decreases"),
    ("T4b raja", "HIT if 5 * decreases >= n", "HIT if 5 * decreases > n"),
    ("T4b pyöristys", "HIT if 5 * decreases >= n", "HIT if round(decreases / n, 4) >= 0.2"),
    ("T4 viiverajat", 'if 1 <= c["lag"] <= 2:', 'if 1 <= c["lag"] <= 3:'),
    ("T4/T6 ilmestyneet mukaan", 'if c["delta"] is None:\n                continue', 'if False:\n                continue'),
    ("vähimmäismäärä", "MIN_CHANGES = 10", "MIN_CHANGES = 9"),
    # T5
    ("T5 alaraja", "200 * nov1 >= 201 * nov0", "200 * nov1 > 201 * nov0"),
    ("T5 yläraja", "20 * nov1 <= 21 * nov0", "20 * nov1 < 21 * nov0"),
    ("T5 pyöristys", "return HIT if 200 * nov1 >= 201 * nov0 and 20 * nov1 <= 21 * nov0 else MISS",
     "return HIT if 0.005 <= round(nov1 / nov0 - 1, 6) <= 0.05 else MISS"),
    ("T5 viimeinen tilannekuva", "last = window[-1] if window else None", "last = snaps[-1]"),
    ("T5 ensimmäinen jaksolla", "last = window[-1] if window else None", "last = window[0] if window else None"),
    ("T5 puuttuva ryhmä nollaksi", "nov1 = None if last is None or missing else sum(last.national[(g, NOVEMBER)] for g in groups)",
     "nov1 = None if last is None else sum(last.national.get((g, NOVEMBER), 0) for g in groups)"),
    ("T5 uudet ryhmät mukaan", "else sum(last.national[(g, NOVEMBER)] for g in groups)",
     "else sum(v for (g, t), v in last.national.items() if t == NOVEMBER)"),
    # T6
    ("T6 raja >", "HIT if 20 * same >= 19 * n", "HIT if 20 * same > 19 * n"),
    ("T6 raja 0,90", "HIT if 20 * same >= 19 * n", "HIT if 10 * same >= 9 * n"),
    ("T6 pyöristys", "HIT if 20 * same >= 19 * n", "HIT if round(same / n, 4) >= 0.95"),
    ("T6 vähintään 10", "return NOT_EVALUABLE if n < MIN_CHANGES else HIT if 20 * same",
     "return NOT_EVALUABLE if n < MIN_CHANGES - 1 else HIT if 20 * same"),
    ("T6 viive 0 mukaan", 'if c["group"] in REGIONAL_GROUPS and c["lag"] >= 1:',
     'if c["group"] in REGIONAL_GROUPS and c["lag"] >= 0:'),
    ("T6 kaikki ryhmät", 'if c["group"] in REGIONAL_GROUPS and c["lag"] >= 1:', 'if c["lag"] >= 1:'),
    ("T6 puuttuva alue = osuma (Athena 11)", "return None if a is None or b is None else b - a",
     "return 0 if a is None or b is None else b - a"),
    ("T6 alueen vuositarkistus pois",
     "    if year not in old.regional_years.get(group, set()) or year not in new.regional_years.get(group, set()):\n        return None\n",
     ""),
    # ajot ja tiedostot
    ("ok-ajot", 'if m.get("outcome") != "ok":', 'if m.get("outcome") == "failed":'),
    ("päiväyksetön ok-ajo mukaan", 'if valid_date(m.get("thl_updated_date")) is None:\n            excluded',
     'if False:\n            excluded'),
    ("päiväyksen muoto", "if not isinstance(value, str) or DATE_RE.fullmatch(value) is None:",
     "if not isinstance(value, str):"),
    ("päällekkäinen ajo", "if m[\"day_utc\"] in by_day:\n            duplicates += 1\n            continue",
     "if m[\"day_utc\"] in by_day:\n            duplicates += 1"),
    ("saman päivän järjestys nimen mukaan (Athena 5)",
     'key=lambda ms: (ms[0]["day_utc"], ms[0].get("started_at_utc") or ""))',
     'key=lambda ms: ms[0]["day_utc"])'),
    ("saman päivän myöhäisin (Athena 6)",
     'key=lambda ms: (ms[0]["day_utc"], ms[0].get("started_at_utc") or ""))',
     'key=lambda ms: (ms[0]["day_utc"], ms[0].get("started_at_utc") or ""), reverse=True)'),
    ("jakson loppu", 'if not first <= m["day_utc"] <= last:', 'if not first <= m["day_utc"] < last:'),
    ("myöhemmät kansiot luetaan", "if not os.path.isdir(folder) or not first <= day <= last:",
     "if not os.path.isdir(folder):"),
    ("status complete ohitetaan (Athena 8)", 'if r.get("status") == "complete" and r.get("stored"))',
     'if r.get("stored"))'),
    ("tiiviste", 'if hashlib.sha256(body).hexdigest() != stored["sha256"]:', "if False:"),
    ("lähtötaso", 'if not chosen or chosen[0][0]["day_utc"] != baseline:', "if not chosen:"),
    ("lähtötason ajo", 'if baseline_run is not None and chosen[0][0]["run_id"] != baseline_run:', "if False:"),
    ("lähtötason manifesti", "if baseline_sha is not None and chosen[0][1] != baseline_sha:", "if False:"),
    ("juuririvi soluksi", 'self.national.update((k, v) for k, v in cube.cells.items() if k[0] != "root")',
     "self.national.update(cube.cells)"),
    ("tuntematon sid", "if node is None:\n                    raise IntegrityError",
     "if False:\n                    raise IntegrityError"),
    ("null nollaksi (Athena 7)", "        for flat, value in items:\n            if not is_count(value):",
     "        for flat, value in items:\n            value = 0 if value is None else value\n            if not is_count(value):"),
    ("merkintä nollaksi", "        for flat, value in items:\n            if not is_count(value):",
     "        for flat, value in items:\n            value = 0 if value == \"..\" else value\n            if not is_count(value):"),
    ("nullit laskematta", "                    self.nulls += 1", "                    self.nulls += 0"),
    # tarkistukset ja tuloste
    ("vuosisolu", "year_bad += cube[(r, y)] != sum(months)", "year_bad += 0"),
    ("alueiden summa", 'area_bad += cube[("root", t)] != sum(', 'area_bad += 0 * sum('),
    ("koodimuutokset pois (Athena 9)", "if a != b:\n                diff[kind]", "if False:\n                diff[kind]"),
    ("kausikoodit kaikilta vuosilta", "            if kind == \"periods\":\n", "            if False:\n"),
    ("uusi tiedosto", 'with open(args.json, "x"', 'with open(args.json, "w"'),
    # kierros 2: jokainen kynnys yhden yksikön päästä (Athena U1–U8) ja muut aukot (U10–U12)
    ("T1a raja -1", "HIT if 10 * same >= 9 * eligible", "HIT if 10 * same >= 9 * eligible - 1"),
    ("T2 raja -1", "HIT if 5 * with_lag1 >= 4 * updates", "HIT if 5 * with_lag1 + 1 >= 4 * updates"),
    ("T3b raja +1", "HIT if 10 * with_lag6 < 3 * updates", "HIT if 10 * with_lag6 < 3 * updates + 1"),
    ("T4a raja -1", "HIT if 10 * increases >= 9 * n", "HIT if 10 * increases >= 9 * n - 1"),
    ("T4b raja -1", "HIT if 5 * decreases >= n", "HIT if 5 * decreases >= n - 1"),
    ("T5 alaraja -1", "200 * nov1 >= 201 * nov0", "200 * nov1 >= 201 * nov0 - 1"),
    ("T5 yläraja +1", "20 * nov1 <= 21 * nov0", "20 * nov1 <= 21 * nov0 + 1"),
    ("T6 raja -1", "HIT if 20 * same >= 19 * n", "HIT if 20 * same >= 19 * n - 1"),
    ("T1 jakson viimeinen päivä pois", "while d <= dt.date.fromisoformat(last):",
     "while d < dt.date.fromisoformat(last):"),
    ("negatiivinen arvo kelpaa", "(isinstance(value, int) and value >= 0)", "isinstance(value, int)"),
    ("lähtötasoa edeltävät kansiot luetaan", "if not os.path.isdir(folder) or not first <= day <= last:",
     "if not os.path.isdir(folder) or not day <= last:"),
]


def main() -> int:
    src_path = os.path.join(HERE, "thl_analyysi.py")
    with open(src_path, encoding="utf-8") as fh:
        source = fh.read()
    failed = []
    for name, old, new in MUTATIONS:
        if source.count(old) != 1:
            print("EI LÖYDY: %s" % name)
            failed.append(name)
            continue
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "thl_analyysi.py"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(source.replace(old, new))
            shutil.copytree(os.path.join(HERE, "tests"), os.path.join(tmp, "tests"),
                            ignore=shutil.ignore_patterns("mutaatiot.py", "__pycache__"))
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            r = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                               cwd=tmp, env=env, capture_output=True, text=True)
        killed = r.returncode != 0
        print("%s  %s" % ("kaatui " if killed else "JÄI ELOON", name))
        if not killed:
            failed.append(name)
    print("%d/%d mutaatiota kaatoi testit" % (len(MUTATIONS) - len(failed), len(MUTATIONS)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
