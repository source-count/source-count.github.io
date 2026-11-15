"""Tasojen suhteet 14.11.2026 keräyksestä: AB02/AB01 (aineisto 358) ja 362/358.

EI ENNAKKOON KIRJATTU. Kirjoitettu pisteytyksen jälkeen 15.11.2026 sivun
lauseen "met largely by size" tueksi. Mediaani tunneittaisista suhteista.

Käyttö: python -B tasot.py <data-root>
"""
import importlib.util
import sys
from pathlib import Path
from statistics import median

spec = importlib.util.spec_from_file_location("analyysi_e3_e6", Path(__file__).with_name("analyysi_e3_e6.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
sys.stdout.reconfigure(encoding="utf-8")

root = Path(sys.argv[1])
run = [r for r in m.load_runs(root) if r[0] == "2026-11-14"][0]
h358 = m.hourly(m.load_rows(root, run[1], 358), 358)
h362 = m.hourly(m.load_rows(root, run[1], 362), 362)
ab = [float(v["AB02"]) / float(v["AB01"]) for v in h358.values() if "AB01" in v and "AB02" in v and v["AB01"]]
common = sorted(set(h358) & set(h362))
r = [float(sum(h362[h].values())) / float(sum(h358[h].values())) for h in common if sum(h358[h].values())]
print("ajo", run[1]["run_id"], "päivä", run[0])
print("358: tunteja %d, AB02/AB01 mediaani %.3f (pienin %.3f, suurin %.3f)" % (len(ab), median(ab), min(ab), max(ab)))
print("362/358: yhteisiä tunteja %d, mediaani %.5f" % (len(r), median(r)))
