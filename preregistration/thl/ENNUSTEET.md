# Ennakkoon kirjatut ennusteet: THL:n tartuntatautiluvut jälkikäteen

Kirjattu 2026-12-14 klo 12.57Z (tekijän mittaama, juuri ennen pushia). Tämä aika on tiedoksi. Ratkaiseva aika on push-aika, katso seuraava kohta.

**Milloin kirjaus on voimassa.** Kirjaus on tämän tiedoston se versio, joka on viimeisenä pushattu repon `source-count/source-count.github.io` haaraan `main` polkuun `preregistration/thl/` ennen 2026-12-15T10:45:00Z. Silloin keräimen on määrä ottaa jakson ensimmäinen tilannekuva.

- Ratkaiseva aika on GitHubin palvelimen kirjaama push-aika. Commitin author- tai committer-aika ei käy, koska tekijä kirjoittaa ne itse.
- Tämä tiedosto ja analyysiskripti tallennetaan Internet Archiveen heti pushin jälkeen. Jos push-aikaa ei voi myöhemmin näyttää, kirjaus on voimassa vain, jos Internet Archiven tallenne on tehty ennen samaa rajaa.
- Rajan jälkeen tehdyt muutokset eivät muuta kirjausta. Ne kirjataan erillisinä lisäyksinä.
- Jos ehto ei täyty, tätä kirjausta ei arvioida. Tilalle voidaan tehdä uusi kirjaus näillä säännöillä:
  - Lähtötaso on viimeisin tilannekuva ennen uuden kirjauksen pushia.
  - Jakso alkaa lähtötason jälkeisestä päivästä (`day_utc`) ja päättyy 2027-01-31.
  - Ennusteet ja kynnykset pysyvät samoina.
  - Uusi kirjaus kertoo, katsottiinko 14.12. jälkeistä dataa.
  - Skriptin vakiot ja tiivisteet muuttuvat, ja uusi kirjaus tarkastetaan uudelleen.

Kysymys on sama kuin Fingridin aineistoissa (E1–E6): kuinka paljon julkaistut luvut muuttuvat jälkikäteen ja kuinka kauan. Lähde on THL:n tartuntatautirekisterin avoin tilastokuutio (© Terveyden ja hyvinvoinnin laitos, CC BY 4.0).

## Versiot

Ennusteet, kynnykset ja analyysiskripti kirjoitettiin 2026-12-14 klo 11.30–11.50Z (mitattu). Ulkopuolinen tarkastaja (Grok) kävi ne läpi ennen kirjausta. Tarkastuskierrokset ovat alla.

**Tarkastuskierros 1.** Tarkastaja löysi skriptistä pyöristysvirheen ja tekstistä epäselviä kohtia. Ne korjattiin samana päivänä klo 12.09–12.22Z (alku on raportin tiedostoaika, loppu mitattu). Prosenttirajat eivät muuttuneet. Säännöt muuttuivat näin:

- T4a vaatii vähintään 10 muutosta, kuten T4b ja T6. Ensimmäisessä versiossa riitti yksi.
- Tilannekuvalta vaaditaan kelvollinen päiväys. Ensimmäisessä versiossa myös päiväyksetön `ok`-ajo kelpasi tilannekuvaksi.
- T5:n summa lasketaan lähtötason ryhmien yli, ja yksikin puuttuva arvo tekee T5:stä arvioimattoman. Ensimmäisessä versiossa kummankin tilannekuvan summa laskettiin kaikista sen marraskuun arvoista.
- Ilman jakson tilannekuvia T1b ja T5 eivät ole arvioitavissa, eikä T3a ilman päivityksiä. Ensimmäisessä versiossa T1b olisi silloin osunut, T3a jäänyt osumatta ja T5 jäänyt osumatta: lähtötasoa verrattiin itseensä, joten kasvu oli 0 %.
- Arvo: nyt kaikki muut kuin ei-negatiiviset kokonaisluvut ovat puuttuvia arvoja. Ensimmäinen versio hyväksyi arvoksi myös JSON-lukuna annetun negatiivisen kokonaisluvun ja merkkijonon, jonka numerot eivät ole ASCII-numeroita. Muut kelvottomat arvot, kuten `..`, `"-1"` ja `1.0`, kaatoivat sen ajon.

Muut muutokset kirjasivat tekstiin sen, minkä ensimmäinen versio jo teki, tai lisäsivät raportoitavia lukuja ja eheystarkistuksia. Lisäksi ensimmäinen versio luki kaikkien päivien manifestit, joten rikkinäinen manifesti missä tahansa kansiossa kaatoi ajon. Nyt luetaan vain päivät lähtötasosta jakson loppuun. Ensimmäisen version skripti ei ole julkinen. Sen sha256 oli `aca2027ff7e76da574a04c70eb48011a82fa6b46225945b6f3084260d32c52e9`.

**Tarkastuskierros 2** (raportin tiedostoaika klo 12.31Z) ei löytänyt korjattavaa. Sen ehdotuksista lisättiin testejä ja tarkennettiin tekstiä klo 12.38–12.42Z (mitattu). Skripti ei muuttunut.

**Tarkastuskierros 3** (raportin tiedostoaika klo 12.52Z) antoi arvion "valmis korjauksin". Korjattavat koskivat vain tekstiä: voimassaolon sääntö tarkennettiin, ja tästä listasta puuttunut T5:n muutos lisättiin. Korjaukset tehtiin klo 12.54–12.55Z (mitattu). Skripti, testit ja mutaatiot eivät muuttuneet.

Kun versioita kirjoitettiin, yhtään arvioitavaa muutosta ei ollut katsottu.

## Mitä datasta tiedettiin ennen kirjausta

Tämä kohta kertoo kaiken, mitä datasta tiedettiin ennen kirjausta.

- **12.12. tilannekuvan tasot.** Ne eivät sisällä vertailua. Nähtiin seuraavat asiat:
  - Ulottuvuudet: 98 raportointiryhmää, joista 96:lla on lukuja, ja 12 kuukautta sekä vuosi.
  - Vuosisolu oli kuukausien summa 96 ryhmällä 96:sta.
  - Kaikissa kymmenessä alueellisessa tiedostossa rivi "Kaikki Alueet" oli 23 alueen summa 12 kuukaudella 12:sta.
  - Vuoden 2026 kuukausien summat 96 ryhmän yli. Esimerkiksi syyskuu 5 369, lokakuu 5 676, marraskuu 6 045 ja joulukuu 3 032 (kesken).
- **13.12. tilannekuva** oli tavu tavulta sama kuin 12.12., koska THL ei päivittänyt viikonloppuna.
- **14.12. verrattuna 13.12. tiedostotasolla.** Keräin hakee vuosittain kuusi datatiedostoa: kansallisen tiedoston ja viisi alueellista tiedostoa (ryhmät 1135, 1170, 2801, 1350 ja 1230).
  - Vuoden 2026 kuusi datatiedostoa muuttuivat. Purettuina ne kasvoivat 0–5 tavua.
  - Kuution sivu muuttui, mutta sen koko pysyi samana.
  - Vuoden 2025 kuusi datatiedostoa pysyivät tavulleen samoina. Samoin pysyivät ulottuvuustiedosto ja tarkistustiedosto. Tarkistustiedosto on vuoden 2025 kansallisen tiedoston toistohaku, jolla keräin varmistaa, että sama haku antaa samat tavut.
  - `thl_updated_date` muuttui 11.12. → 14.12.
- **Solutasolla ei ole verrattu yhtään kahta eri sisältöistä tilannekuvaa.**

Osa näistä tiedoista helpottaa joitakin ennusteita:

- Viikonloppuna THL ei päivittänyt, ja päiväys hyppäsi perjantaista maanantaihin. Tämä tukee T1b:tä.
- Vuoden 2025 tiedostot eivät muuttuneet 14.12. Silloin yksikään solu, jonka viive on vähintään 12, ei muuttunut. Tämä tukee T3b:tä.
- Vuoden 2026 tiedostot kasvoivat vain muutaman tavun. Tämä viittaa pieniin muutoksiin, ja se oli tiedossa T5:n väliä valittaessa.

**Tarkastuksen aikana katsottu (14.12. klo 12.09–12.22Z välillä).** Tarkastaja kysyi, ovatko kansalliset luvut ja "Kaikki Alueet" -luvut samat. Ne katsottiin 12.12. tilannekuvasta: viiden T6-ryhmän kaikissa 120 kuukausisolussa (2025 ja 2026) luvut olivat samat. T6 testaa siis, päivittyvätkö kaksi poimintaa samassa päivityksessä. Se ei testaa alueellista jakautumista.

T6:n ennustelause ja 95 %:n kynnys ovat sanasta sanaan samat kuin ensimmäisessä versiossa, joka kirjoitettiin ennen tätä katsomista. Samalla korjauskierroksella T6 sai uuden otsikon ja kaksi tarkennusta: puuttuvan alueellisen arvon säännön ja yksisuuntaisuuden. Ne tulivat kierroksen 1 raportin kohdista 4 ja 20. Puuttuvan alueen sääntö kirjasi tekstiin version 1 käytöksen.

## Data

- **Keräin:** `E:\HBase-Admin\thl\thl_keruu.py`, sha256 `207b15d6184b1f56a0ab873c98b6c604e141c6e253aa4445528047bf48d6ecce`. Asetukset `config.json`, sha256 `9306243a40efa5ee6d04a3f29f5b151dc2d4bc97c09c3037ab39757114892781`. Jos keräin muuttuu jakson aikana, muutos ja sen päivä raportoidaan.
- **Ajo:** keräin hakee yhdessä ajossa 15 tiedostoa vähintään 5 sekunnin välein. 12.12. ja 13.12. ajot kestivät noin 70 sekuntia.
  - Järjestys: kuution sivu (josta päiväys luetaan), ulottuvuustiedosto, kansalliset tiedostot, alueelliset tiedostot ja lopuksi tarkistustiedosto.
  - Saman vuoden kansallinen tiedosto ja alueelliset tiedostot haetaan noin 10–50 sekunnin välein.
  - Tarkistustiedosto on edellisen vuoden kansallisen tiedoston toistohaku. Jos sen tavut eroavat ensimmäisestä hausta, ajo on `straddled`. Tarkistus ei huomaa THL:n päivitystä, joka muuttaa ajon aikana vain kuluvan vuoden tiedostoja.
- **Manifestit ennusteita kirjoitettaessa:**

| päivä | manifesti | sha256 |
|---|---|---|
| 2026-12-12 | `run_644eae1f02c64c4ab25a7ed297bce0cd.json` | `2707006ffe47002967e75c58596bff8b18d012fed0d3fc758bf96d3b0457e85d` |
| 2026-12-13 | `run_429a8dbe3b7e47c3bcceb358ad0b5b7a.json` | `d97114ae7ce79c64e13c5da932e7af56112e8d23c5c1b834bd68eeefc88a98b3` |
| 2026-12-14 | `run_d359b4765bd74aebb2f3bbfbcf550832.json` | `cf56bc3417e0b6695acbdaa31ccd472bcddaa87faef7cd65b944b4ed41907e93` |

- **Tilannekuva** on keräimen ajo, jonka tulos on `ok` ja jolla on kelvollinen `thl_updated_date` (muotoa VVVV-KK-PP).
  - Muita ajoja ei käytetä, mutta niiden määrä raportoidaan syittäin: `partial`, `straddled`, `failed` ja `ok` ilman päiväystä.
  - Jos samalle päivälle on useampi tilannekuva, käytetään aikaisimmin alkanutta (`started_at_utc`). Muiden määrä raportoidaan.
  - Ajosta luetaan vain tiedostot, joiden haku on `complete`.
- **Lähtötaso** on 14.12. tilannekuva, eli yllä olevan taulukon viimeinen ajo. Skripti tarkistaa sen ajotunnuksen ja manifestin sha256:n. Muutos 11.12. → 14.12. ei ole arvioinnissa, koska sen tiedostotaso nähtiin.
- **Arviointijakso** kattaa tilannekuvat, joiden `day_utc` on 2026-12-15 tai myöhempi ja enintään 2027-01-31.
- **Vuodet:** tammikuusta alkaen keräin hakee vuodet 2026 ja 2027 (`years_back` 1). Viimeinen tilannekuva, jossa vuoden 2025 tiedostot ovat, on siis 31.12. ajo. Vuoden 2026 kuukaudet ovat mukana koko jakson.

## Määritelmät

- **Solu:** raportointiryhmä × kuukausi kansallisessa tiedostossa. Vuosisolu ei ole solu, eikä myöskään rivi "Kaikki raportointiryhmät". Ryhmä, kuukausi ja alue tunnistetaan saman ajon ulottuvuustiedoston koodeista, ei THL:n vaihtuvista tunnisteista.
- **Arvo:** ei-negatiivinen kokonaisluku. Tyhjä arvo (`null`) ja muut merkinnät (esim. `..`) ovat puuttuvia arvoja, eivät nollia. Niiden määrä raportoidaan.
- **Vertailtavat vuodet:** solua verrataan vain, jos sen vuoden tiedosto on molemmissa tilannekuvissa. Vuodenvaihteessa vuoden 2025 solut jäävät siis pois.
- **Päivitys:** kahden peräkkäisen tilannekuvan pari, joiden `thl_updated_date` eroaa.
  - Jos välistä puuttuu päiviä, pari voi kattaa useamman THL:n päivityksen. Tällaisten päivitysten määrä raportoidaan.
  - Myös parit, joiden päiväys ei muuttunut mutta joiden luvut muuttuivat, raportoidaan. Ne eivät ole päivityksiä.
- **Viive:** kuukausia solun kuukaudesta uudemman tilannekuvan `thl_updated_date`-kuukauteen.
  - Viive 0 on kuluva kuukausi. Sen luku kertyy koko kuukauden, joten sitä ei arvioida jälkikäteisenä muutoksena.
  - Viive 1 on edellinen kuukausi.
- **Muutos:** solun arvo eroaa päivityksen kahdessa tilannekuvassa.
  - Jos solulla on arvo vain toisessa tilannekuvassa, se on ilmestynyt tai kadonnut solu.
  - Ilmestynyt tai kadonnut solu on muutos T2:ssa ja T3:ssa. Sillä ei ole suuntaa eikä erotusta, joten T4 ja T6 eivät laske sitä.
- **Kynnykset** verrataan tarkoilla luvuilla. Raportin prosentit on pyöristetty vain näyttämistä varten.

## Arviointi

- **Menetelmä:** `analyysi/thl_analyysi.py`, sha256 `a2f06446114e2865d9f406b82fbb67231f8036dc870c63c944c6a1b8eeb8d86d`. Menetelmää ei muuteta. Jos jokin muuttuu, kirjaan uuden ennusteen uudella päivämäärällä.
  - Komento: `python -B thl_analyysi.py --data-root E:\HBase-thl-data --json <uusi tiedosto>`. Lähtötaso, jakso, poisjätetyt päivät, ryhmät ja kynnykset ovat skriptissä vakioina.
  - Testit: `analyysi/tests/test_thl_analyysi.py` (56 synteettistä testiä, sha256 `737d1a518348d60eee725516d8982670dd2962b5ae62fa283d21401620424ae9`) ja `analyysi/tests/mutaatiot.py` (80 mutaatiota, jokainen kaataa testit; sha256 `e225dbd59dd51cc09aa9aaf68c56c19b00171953ed1a1b3cfca72d01d7c8183c`). Jokaiselle prosenttirajalle (T1a, T2, T3b, T4a, T4b, T5 ja T6) on mutaatio, joka siirtää rajaa yhdellä yksiköllä.
  - Ennen kirjausta skripti on ajettu vain kopiolle, jossa on 12.12. ja 13.12. tilannekuvat. Ne ovat tavu tavulta samat, joten tulos oli 1 pari, 0 päivitystä ja 0 muutosta. Tarkistuksissa 864 vuosisolua ja 260 alueiden summaa täsmäsivät, koodit eivät muuttuneet, eikä puuttuvia arvoja ollut.
- **Osuma:** ennuste osuu vain, jos sen kaikki ehdot täyttyvät. Jos jokin ehto on "ei arvioitavissa" eikä mikään ehto jää osumatta, koko ennuste on "ei arvioitavissa".
- **Raportointi:** kaikki ennusteet raportoidaan, myös ne, jotka eivät osu.
- **Aikataulu:** arviointi tehdään 31.1.2027 jälkeen.

## T1. Päivitystahti

a. Arkipäivinä (ma–pe) vähintään 90 %:ssa tilannekuvista `thl_updated_date` on sama kuin tilannekuvan päivä. Päivät 24.12., 25.12., 31.12., 1.1. ja 6.1. eivät ole mukana.
b. Yhdessäkään jakson tilannekuvassa `thl_updated_date` ei ole lauantai tai sunnuntai. Tähän lasketaan myös viikonlopun tilannekuvat.

T1a:n nimittäjä on niiden arkipäivien määrä, joilta on tilannekuva. Arkipäivät ilman tilannekuvaa raportoidaan. Jos arkipäivän tilannekuvia ei ole, T1a ei ole arvioitavissa. Jos jakson tilannekuvia ei ole lainkaan, T1b ei ole arvioitavissa.

Keräin ajaa klo 10.45Z. T1a mittaa siis myös sitä, päivittääkö THL ennen klo 12.45:tä Suomen aikaa.

## T2. Edellinen kuukausi muuttuu lähes joka päivityksessä

Vähintään 80 %:ssa päivityksistä vähintään yksi viiveen 1 solu muuttuu.

Jos päivityksiä ei ole, T2 ja T3 eivät ole arvioitavissa.

## T3. Muutokset ulottuvat puolen vuoden taakse, mutta harvoin

a. Jakson aikana muuttuu vähintään yksi solu, jonka viive on vähintään 6.
b. Alle 30 %:ssa päivityksistä muuttuu vähintään yksi tällainen solu.

## T4. Suunta

a. Kun solun viive on 1–2, vähintään 90 % muutoksista on kasvuja.
b. Kun solun viive on vähintään 3, vähintään 20 % muutoksista on laskuja.

Jos tällaisia muutoksia on alle 10, kyseinen kohta on "ei arvioitavissa".

## T5. Marraskuun koko

Marraskuun 2026 summa kasvaa lähtötasosta jakson viimeiseen tilannekuvaan vähintään 0,5 % ja enintään 5 %.

- Summa lasketaan niiden ryhmien yli, joilla lähtötasossa on marraskuun arvo. Ryhmät menevät osin päällekkäin, joten summa on indeksi eikä tapausmäärä.
- Jakson viimeinen tilannekuva on 31.1.2027 tilannekuva tai, jos sitä ei ole, sitä edeltävä. 31.1. on sunnuntai, joten luvut ovat käytännössä perjantain 29.1. päivityksestä.
- Jos jonkin lähtötason ryhmän marraskuun arvo puuttuu viimeisestä tilannekuvasta, T5 ei ole arvioitavissa. Yksikin puuttuva arvo riittää, myös `null` tai merkintä. Samoin käy, jos jakson tilannekuvia ei ole.

## T6. Kansallinen muutos näkyy alueellisessa summassa

Ennuste koskee viittä ryhmää: influenssa (1135), RSV (1170), koronavirus (2801), klamydia (1350) ja kampylobakteeri (1230).

Kun kansallinen solu, jonka viive on vähintään 1, muuttuu päivityksessä, saman ryhmän ja kuukauden "Kaikki Alueet" -solu muuttuu samassa päivityksessä yhtä paljon vähintään 95 %:ssa tapauksista.

- Jos "Kaikki Alueet" -arvo tai koko alueellinen tiedosto puuttuu toisesta tilannekuvasta, tapaus lasketaan mukaan, mutta se ei ole osuma. Tällaisten tapausten määrä raportoidaan.
- Ennuste on yksisuuntainen: alueellinen muutos ilman kansallista muutosta ei vaikuta tulokseen.
- Kansallinen ja alueellinen tiedosto haetaan samassa ajossa noin 10–50 sekunnin välein (katso Data). T6 mittaa siis lähinnä THL:n kahden poiminnan johdonmukaisuutta. Jos THL päivittää ajon aikana vain kuluvan vuoden tiedostoja, kansallinen ja alueellinen tiedosto voivat olla eri versioista. Se näkyy T6:ssa tapauksena, joka ei osu.
- Jos tapauksia on alle 10, T6 on "ei arvioitavissa".

## Tarkistukset (eivät ole ennusteita)

Nämä raportoidaan jokaisesta tilannekuvasta:

- Vuosisolu on kuukausien summa.
- "Kaikki Alueet" on 23 alueen summa.
- Ryhmien, kuukausien ja alueiden koodit pysyvät samoina. Jos ne muuttuvat, raportoidaan lisätyt ja poistetut koodit.
- Puuttuvien arvojen määrä.
