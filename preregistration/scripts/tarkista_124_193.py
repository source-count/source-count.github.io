"""Erillinen tarkistus: muuttuivatko aineistojen 124 ja 193 raaka-arvot ajojen välillä?

EI ENNAKKOON KIRJATTU. Kirjoitettu pisteytyksen jälkeen 15.11.2026 sen
varmistamiseksi, että E5:n ja E6:n nollat eivät johdu jäsennysvirheestä.

Vertaa jokaista peräkkäistä ok-ajoparia jaksolla 16.10.–14.11.2026: sama
startTime (Datahub-aineistoissa lisäksi sama luokka) molemmissa ajoissa ->
onko value sama. Kontrollina aineisto 358, jonka tiedetään muuttuvan.
Käyttää analyysi_e3_e6.py:n lataajaa, joka tarkistaa raakarungot manifestin
sha256:ta vasten, mutta ei sen tunti- eikä korjausfunktioita.

Käyttö: python -B tarkista_124_193.py <data-root>
"""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("analyysi_e3_e6", Path(__file__).with_name("analyysi_e3_e6.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

sys.stdout.reconfigure(encoding="utf-8")
root = Path(sys.argv[1])
runs = [r for r in m.load_runs(root) if "2026-10-16" <= r[0] <= "2026-11-14"]
print("ajoja", len(runs), runs[0][0], "...", runs[-1][0])


def keyed(rows, ds):
    out = {}
    for row in rows:
        if ds in m.DATAHUB:
            extra = row["additionalJson"]
            (name,) = set(extra) - {"TimeSeriesType", "Res", "Uom", "ReadTS", "Value", "Count"}
            k = (row["startTime"], str(extra[name]))
        else:
            k = (row["startTime"],)
        out[k] = row["value"]
    return out


for ds in (124, 193, 358):
    common = changed = 0
    first = prev = None
    for day, man, _ in runs:
        cur = keyed(m.load_rows(root, man, ds), ds)
        if prev is None:
            first = cur
        else:
            ks = prev.keys() & cur.keys()
            common += len(ks)
            changed += sum(1 for k in ks if prev[k] != cur[k])
        prev = cur
    ks = first.keys() & prev.keys()
    print(ds, "peräkkäiset parit: vertailuja", common, "muuttuneita", changed,
          "| ensimmäinen vs viimeinen ajo: vertailuja", len(ks), "muuttuneita", sum(1 for k in ks if first[k] != prev[k]))
