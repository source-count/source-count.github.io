"""Herkkyys: E1:n ja E2:n tuomio eri päiväsäännöillä.

EI ENNAKKOON KIRJATTU. Kirjoitettu pisteytyksen jälkeen 15.11.2026 tarkastajan
huomion perusteella: olisiko talviaikakorjauksen vaihtoehto muuttanut tulosta?

Lataa pilotti_talviaika.py:n samasta kansiosta ja vaihtaa vain local_day-funktion.
Ehdot E1a–c ja E2a–b kuten ENNUSTEET.md:ssä. Permutaatioita ei tarvita ehtoihin,
joten niiden määrä on pienennetty (vaikuttaa vain p-arvoon, jota ei tulosteta).

Käyttö: python -B herkkyys_paivasaanto.py <observations.jsonl> 142696
"""
import importlib.util
import random
import sys
from collections import Counter
from datetime import timedelta, timezone
from pathlib import Path

spec = importlib.util.spec_from_file_location("pt", Path(__file__).with_name("pilotti_talviaika.py"))
pt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pt)
pt.N_PERM = 10
pt.MIN_D1 = "2026-10-16"
sys.stdout.reconfigure(encoding="utf-8")

digest, latest, cats = pt.load(sys.argv[1], int(sys.argv[2]))
print("data sha256", digest)
r358 = pt.revisions(pt.series(latest, cats, 358, set(cats[358])))
r359 = pt.revisions(pt.series(latest, cats, 359, set(cats[359])))
ab01 = pt.revisions(pt.series(latest, cats, 358, {"AB01"}))
ab02 = pt.revisions(pt.series(latest, cats, 358, {"AB02"}))

used = pt.local_day
rules = [
    ("EU-kesäaikasääntö (käytetty)", used),
    ("UTC-vuorokausi", lambda mtu: pt.parse_ts(mtu).astimezone(timezone.utc).date().isoformat()),
    ("aina UTC+3", lambda mtu: pt.parse_ts(mtu).astimezone(timezone(timedelta(hours=3))).date().isoformat()),
    ("aina UTC+2", lambda mtu: pt.parse_ts(mtu).astimezone(timezone(timedelta(hours=2))).date().isoformat()),
]
for name, fn in rules:
    pt.local_day = fn
    c1, c2 = pt.cases(r358, r359), pt.cases(ab01, ab02)
    rng = random.Random(pt.SEED)
    a, b = pt.analyse("E1", c1, rng), pt.analyse("E2", c2, rng)
    s1 = a["sama_suunta"] / a["molemmat_nollasta_poikkeavia"]
    q1, q3 = a["suhde_b_per_a_kvartiilit"]
    e1 = s1 >= 0.95 and 0.99 <= a["suhde_b_per_a_mediaani"] <= 1.01 and 0.95 <= q1 and q3 <= 1.05
    s2 = b["sama_suunta"] / b["molemmat_nollasta_poikkeavia"]
    e2 = (b["suhde_b_per_a_mediaani"] < 0.8 or b["suhde_b_per_a_mediaani"] > 1.25) and s2 < 0.90
    print(f"{name}: E1 {'osui' if e1 else 'ei osunut'} ({a['sama_suunta']}/{a['molemmat_nollasta_poikkeavia']}, "
          f"mediaani {a['suhde_b_per_a_mediaani']}) | E2 {'osui' if e2 else 'ei osunut'} "
          f"({b['sama_suunta']}/{b['molemmat_nollasta_poikkeavia']} = {100 * s2:.1f} %, mediaani {b['suhde_b_per_a_mediaani']})")
    if fn is used:
        steps = Counter(pt.step_label(k[1], k[2]) for k in c2)
        print("  keräysvälit, päivää: tapauksia", dict(sorted(steps.items())))
