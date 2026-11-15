# Lisäys 3 ennakkokirjaukseen: E1–E2:n menetelmä kaatui talviaikaan

Luonnos kirjoitettiin 2026-11-15 klo 12.37Z (mitattu `date -u`, luonnoksen sha256 `47d08d85…a6ca`). Joni hyväksyi lisäyksen ja korjatun ajon noin klo 12.40Z viestillä "Aikaleimaa ja aja". Ulkoisena aikaleimana toimii Gmail-viesti itselle, joka sisältää tämän tiedoston ja korjatun skriptin tiivisteet. Viesti lähetetään ennen korjattua ajoa, ja sen tunniste kirjataan tiedostoon `PISTEYTYS.md`. Luonnoksesta muuttuivat vain otsikko, tämä kappale ja ajokansion maininta viimeisessä luvussa.

Tämä lisäys ei muuta seuraavia tiedostoja. Kaikkien tiivisteet tarkistettiin 15.11. klo 12.34Z, ja ne täsmäsivät kirjattuihin:

| Tiedosto | sha256 |
|---|---|
| `ENNUSTEET.md` | `19e9bd7518a6979ae166862e3a1e2aabeda5215b0884e8f49b48ac8f04601ecb` |
| `ENNUSTEET-LISAYS-1.md` | `e30d8f8462a87955c1cae5ea4669bb3a881e9877c49975b04e7be90d6aefa9cd` |
| `ENNUSTEET-LISAYS-2.md` | `1a9b9e95d8552e3c7cc7e79747277935f708043116243edb24db03faacf9db56` |
| `pilotti.py` | `5635153c9093fac870c38ae4a8af488c049dabac17841ad31b5df005cb9b1564` |
| `analyysi_e3_e6.py` | `4380cb610e361bfe7a1d731668f7bff2f8404d8ac9d5413c8043a0361a3e6339` |

## Mitä tapahtui

**Data rajattiin `ENNUSTEET.md`:n mukaan.** Mukaan otettiin keräystiedoston rivit, joiden `recorded_at_utc` on ennen 2026-11-15T00:00:00Z.
- Rivejä on 142 696. Ne ovat koko tiedosto: rajan jälkeen ei ole yhtään riviä, eikä aikajärjestys rikkoudu missään.
- Viimeinen rivi on kirjattu 2026-11-14T16:06:19Z.
- Etuliitteen sha256 on `da26243051a1a17a71bca258f8e871582146b0a799743268653d2a274b3f1078`.
- 86 542 ensimmäistä riviä täsmäävät kirjattuun tiivisteeseen `2ec559af…3fcd30`. Tiedostoon on siis vain lisätty rivejä.

**Rekisteröity ajo kaatui.** Ajo alkoi 2026-11-15 klo 12.35.29Z:

```
python -I pilotti.py E:/HBase-fingrid-data/campaigns/fingrid-revision-shadow-v2/observations.jsonl 142696 tulos-e1-e2.json 2026-10-16
```

- Paluukoodi oli 1, eikä tulostiedostoa syntynyt.
- Ainoa tuloste oli `2026-11-03T09:00:00Z ei ole kesäajassa 2026`.

**Syy:** `pilotti.py` oletti, että kaikki kohdetunnit ovat kesäajassa. Koodin kommentti sanoo tämän suoraan, ja `local_day()` kieltäytyy muista tunneista. Kesäaika päättyi 25.10. klo 01.00Z, mutta arviointijakso jatkui 14.11. asti. Kirjausvaiheessa 16.10. tätä ei huomattu. E3–E6:n skripti käsittelee talviajan oikein lisäyksen 1 kohdan 2 mukaan.

## Rekisteröity tulos

**E1 ja E2 eivät ole arvioitavissa rekisteröidyllä menetelmällä.** Tämä raportoidaan sellaisenaan.

## Ehdotettu korjaus

Korjattu kopio on `pisteytys-20261115\pilotti_talviaika.py` (sha256 `8170a7c9ba97845f499e2c0b6eb6ddaacde47ac14a1d5d0bba3aaf7dfa35ef24`). Tiiviste laskettiin klo 12.36.50Z.

- **Ainoa muutos on `local_day()`.** Tunti saa UTC+3:n välillä 29.3.2026 klo 01Z – 25.10.2026 klo 01Z, muuten UTC+2. Muut kuin vuoden 2026 tunnit hylätään. Koodiin on lisätty myös kommentti. `diff` näyttää vain nämä rivit.
- **Sääntö on sama kuin lisäyksen 1 kohdassa 2.** Tarkistus ilman keräysdataa: vuoden 2026 kaikilla 8 760 tunnilla korjattu `local_day()` antaa saman päivän kuin `analyysi_e3_e6.local_day()`, eroja 0. Kesäajan 5 040 tunnilla tulos on sama kuin alkuperäisellä, ja 3 720 talviajan tunnista alkuperäinen kieltäytyi.
- **Ehdot eivät muutu.** E1a–c ja E2a–b, data (142 696 riviä), alkupäivä 2026-10-16, siemen ja permutaatiot ovat ennallaan.

## Mitä oli nähty ennen korjausta

Ennen korjausta oli nähty vain kaatumisviesti, jossa on yksi tunnin aikaleima (3.11. klo 09Z). Yhtään korjausta, suhdetta tai suuntaa ei ollut laskettu eikä nähty, ei myöskään E3–E6:sta. Korjauksessa ei ollut valinnanvaraa, koska sääntö oli jo kiinnitetty E3–E6:lle.

## Miten tulos raportoidaan

Korjatun ajon tulos raportoidaan **poikkeamana**, ei ennakkokirjauksen mukaisena tuloksena. Raportissa kerrotaan molemmat:
1. Rekisteröity menetelmä: ei arvioitavissa.
2. Talviaikakorjaus: tulos ja sen osuma.

Korjattu ajo kansiossa `pisteytys-20261115`:

```
python -I pilotti_talviaika.py E:/HBase-fingrid-data/campaigns/fingrid-revision-shadow-v2/observations.jsonl 142696 tulos-e1-e2-talviaika.json 2026-10-16
```
