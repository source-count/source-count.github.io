"""Vertaa korjatun E1–E2-skriptin päiväfunktiota E3–E6-skriptin funktioon.

EI ENNAKKOON KIRJATTU. Sama tarkistus tehtiin 15.11.2026 klo 12.36Z ennen
korjatun skriptin ajoa. Tämä tiedosto on sen uudelleenkirjoitus julkaisua varten
(klo 13.42Z), ja se lataa skriptit samasta kansiosta. Ei lue dataa.

Käy läpi vuoden 2026 jokaisen tunnin ja laskee erot. Laskee myös, monestako
tunnista kirjattu pilotti.py kieltäytyy.

Käyttö: python -B vertaa_paivasaanto.py
"""
import datetime as dt
import importlib.util
import sys
from pathlib import Path


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sys.stdout.reconfigure(encoding="utf-8")
fixed = load("pilotti_talviaika", "pilotti_talviaika.py")
registered = load("pilotti", "pilotti.py")
e36 = load("analyysi_e3_e6", "analyysi_e3_e6.py")

t = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
end = dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc)
hours = diff = same = refused = 0
while t < end:
    s = t.strftime("%Y-%m-%dT%H:%M:%SZ")
    day = fixed.local_day(s)
    hours += 1
    diff += day != e36.local_day(t)
    try:
        same += registered.local_day(s) == day
    except SystemExit:
        refused += 1
    t += dt.timedelta(hours=1)
print("tunteja", hours, "eroja E3–E6-sääntöön", diff)
print("pilotti.py hyväksyi", same, "tuntia samalla tuloksella ja kieltäytyi", refused, "tunnista")
