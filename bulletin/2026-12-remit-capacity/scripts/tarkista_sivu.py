"""Tarkistaa valmiin REMIT-tiedotteen sivun ja etusivun kortin tiedostoa tilastot.json vasten.

Tämä ei käytä tee_sivu.py:n koodia. Odotetut lauseet, taulukoiden solut ja luvut muodostetaan
tässä uudelleen suoraan tilastoista. Osuudet lasketaan lukumääristä, ei tilastojen osuuskentistä.
Niitä verrataan siihen tekstiin, jonka selain näyttää (tyylit ja tagit pois).

Tarkistukset:
  1. jokainen odotettu lause on sivulla sellaisenaan, myös varaumat ja lähdemerkintä;
  2. kolmen taulukon jokainen solu on odotettu, oikeassa järjestyksessä;
  3. sivulla ei ole yhtään lukua, jota odotetut lauseet ja taulukot eivät tuota;
  4. sivulla ja kortissa ei ole sanoja, jotka väittäisivät ilmoitusta vääräksi (sallitut kieltolauseet pois);
  5. etusivun kortti (ja etusivulla lähdemerkintä ja lisenssilinkki);
  6. sivun ja kortin sanamuoto on tarkalleen katselmoitu: näkyvä teksti, jossa jokainen numero on
     korvattu merkillä #, on RUNKO_SHA256:n mukainen. Lisätty, poistettu tai muutettu sana pysäyttää,
     myös lukusana. Luvut tarkistetaan kohdissa 1–3 tilastoja vasten;
  7. sivulla ei ole HTML-kommentteja eikä skriptejä (niihin voisi jäädä tunniste).

Kun sanamuotoa muutetaan tarkoituksella, katso uusi runko komennolla
  python -B tarkista_sivu.py --runko <tiedotteen index.html> <etusivun index.html tai kortti>
ja päivitä RUNKO_SHA256 vasta, kun runko on luettu.

Tarkistus ei voi huomata virhettä, joka on jo tilastot.json-tiedostossa ja on sisäisesti
johdonmukainen. Sen tarkistaa laske_tilastot.py kannasta, joka ei ole julkinen.

Aja:  python -B tarkista_sivu.py <tiedotteen index.html> <etusivun index.html tai kortti> <tilastot.json>
"""
import hashlib, json, re, sys
from html.parser import HTMLParser

LICENCE = "https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/"
ATTRIBUTION = "Contains BMRS data © Elexon Limited copyright and database right "
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
WORD = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}
FINAL_RUNS, PROVISIONAL_RUNS = ["RF", "DF"], ["II", "SF", "R1", "R2", "R3"]
PART = [("available", "available capacity"), ("unavailable", "unavailable capacity"),
        ("normal", "normal capacity"), ("type", "outage type"), ("profile", "outage profile")]
BLOCK = {"p", "li", "ul", "div", "h1", "h2", "td", "th", "tr", "table", "summary", "details", "nav", "br"}
ALLOWED_SENTENCES = ["this does not mean that those notices were wrong.",
                     "an exceedance is not a finding that a notice was wrong.",
                     "does not show that provisional data overstates anything.",
                     "we saw no sign of a unit mix-up or a metering error."]
FORBIDDEN = ["wrong", "understat", "overstat", "underreport", "under-report", "misreport", "inaccura", "incorrect",
             "false", "mislead", "breach", "violat", "fail", "should have", "complian", "regulator", "discrepanc",
             "error", "delivered", "erroneous", "misdeclar", "mis-declar", "truth", "untrue", "lower figure",
             "underestimat", "overestimat", "fault", "blame", "should not have", "ought to"]
# katselmoidun sanamuodon tiivisteet (kohta 6); päivitä vain --runko-tulosteen lukemisen jälkeen
RUNKO_SHA256 = {"page": "c5d1fd5dec24db2657bd74079ff53548b256ab77950829708d26b36137167691",
               "card": "84a2f61fdbe408d72f8d87acd52fa7ca9c3d54cea4615c5f26b5f8be3c309d88"}
CARD_START = '<a class="item" href="bulletin/2026-12-remit-capacity/">'
MARKER = {"timing": "was producing before its notice", "full_output_no_later_revision": "near full output",
          "single_half_hour": "in a single half hour"}
NUMBER = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.where = []
        self.body, self.title, self.h1 = [], [], []
        self.tables, self.row, self.cell, self.links = [], None, None, []
        self.comments, self.scripts = [], 0

    def handle_comment(self, data):
        self.comments.append(data)

    def handle_starttag(self, tag, attrs):
        self.where.append(tag)
        if tag in ("style", "script"):
            self.skip += 1
            self.scripts += tag == "script"
        if tag in BLOCK:
            self.body.append(" ")
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and "tbody" in self.where:
            self.row = []
        elif tag == "td" and self.row is not None:
            self.cell = []
        elif tag == "a":
            self.links.append(dict(attrs).get("href"))

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.skip -= 1
        if tag in BLOCK:
            self.body.append(" ")
        if tag == "td" and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.tables[-1].append(self.row)
            self.row = None
        while self.where and self.where.pop() != tag:
            pass

    def handle_data(self, d):
        if self.skip:
            return
        if "title" in self.where:
            self.title.append(d)
            return
        if "h1" in self.where:
            self.h1.append(d)
        self.body.append(d)
        if self.cell is not None:
            self.cell.append(d)


def read(path=None, raw=None):
    p = Page()
    p.feed(raw if raw is not None else open(path, encoding="utf-8").read())
    return p, " ".join("".join(p.body).split())


def card_fragment(raw):
    """Etusivulta vain tämän tiedotteen kortti; korttitiedostosta koko tiedosto."""
    if "<html" not in raw:
        return raw
    a = raw.index(CARD_START)
    return raw[a:raw.index("</a>", a) + len("</a>")]


def runko(text):
    return NUMBER.sub("#", text)


def runko_sha(text):
    return hashlib.sha256(runko(text).encode("utf-8")).hexdigest()


def tarkista(page_path, card_path, stats_path):
    t = json.load(open(stats_path, encoding="utf-8"))
    made = set()        # jokainen luku, jonka odotetut lauseet ja taulukot tuottavat

    def n(x):
        s = f"{x:,}"
        made.add(s)
        return s

    def share(a, b, nd=1):
        s = f"{100 * a / b:.{nd}f}"
        made.add(s)
        return s + " %"

    def month_list(keys):
        years = {}
        for k in sorted(set(keys)):
            y, m = int(k[:4]), int(k[5:7])
            made.add(str(y))
            spans = years.setdefault(y, [])
            if spans and spans[-1][1] == m - 1:
                spans[-1][1] = m
            else:
                spans.append([m, m])

        def join(xs):
            return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]
        return join([join([MONTHS[a - 1] if a == b else f"{MONTHS[a - 1]}–{MONTHS[b - 1]}" for a, b in spans]) + f" {y}"
                     for y, spans in years.items()])

    def day(iso):
        y, m, d = iso[:10].split("-")
        made.update({y, str(int(d))})
        return f"{int(d)} {MONTHS[int(m) - 1]} {y}"

    problems = []
    S, R, M = t["by_stage"], t["by_run_type"], t["by_month"]
    fe, fw, pe, pw = S["final"]["exceeded"], S["final"]["within"], S["provisional"]["exceeded"], S["provisional"]["within"]
    fn, pn, none = fe + fw, pe + pw, S["none"]["not_observable"]
    F, HC, N, U = t["faithfulness"], t["hand_check"], t["distinct_notices"], t["by_unavailability_type"]
    shape, later = t["exceedance_shape"]["final"], t["later_revision"]
    cat = HC["categories"]
    rules = t["check_rules"]
    checked = day(F["checked_at"])
    title = f"Metered output went above the declared capacity in {n(fe)} of {n(fn)} checked outage notice revisions"
    final_months = [k[:7] for k, v in M.items() if k.endswith(" final") and v["exceeded"] + v["within"]]
    prov_months = [k[:7] for k, v in M.items() if k.endswith(" provisional") and v["exceeded"] + v["within"]]
    pl, pln = U["final Planned exceeded"], U["final Planned exceeded"] + U["final Planned within"]
    un, unn = U["final Unplanned exceeded"], U["final Unplanned exceeded"] + U["final Unplanned within"]
    le, lc = later["final exceeded"]["later_revision_in_ledger"], later["final exceeded"]["claims"]
    li, lic = later["final within"]["later_revision_in_ledger"], later["final within"]["claims"]
    if F["faithful"] != F["audited"]:
        problems.append("tarkistaja osaa vain tapauksen, jossa kaikki otoksen väitteet täsmäsivät")
    cp_low = 0.025 ** (1 / F["audited"])
    made.add(f"{cp_low:.3f}")
    year = F["checked_at"][:4]
    if t["attribution"] != ATTRIBUTION + year:
        problems.append(f"lähdemerkintä ei ole lisenssin muotoinen tai vuosi ei ole {year}: {t['attribution']!r}")
    made.add(year)
    mw, rel = rules["absolute_tolerance_kw"] / 1000, float(rules["relative_tolerance"]) * 100
    made.update({f"{mw:g}", f"{rel:g}"})

    def of_five(k):
        return "all five" if HC[k] == HC["drawn"] == 5 else f"{WORD.get(HC[k], 'none')} of the five"

    parts = [name for key, name in PART if key in t["statement_parts_in_inventory"]]
    if set(t["statement_parts_in_inventory"]) - {key for key, _ in PART}:
        problems.append("tuntematon väitteen osa tilastoissa")
    parts_text = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]

    expected = [
        f"Bulletin, ledger as of {checked}.",
        f"We checked {n(t['resolutions'])} such statements against the unit's metered output, and {n(fn + pn)} of them had metered data for their time.",
        f"in at least one half hour for {n(fe)} of {n(fn)} notice revisions ({share(fe, fn)}).",
        "This does not mean that those notices were wrong.",
        f"Final settlement data: output above the declared capacity {n(fe)} of {n(fn)}",
        f"Provisional settlement data, a later period {n(pe)} of {n(pn)}",
        f"No metered data for the unit and time {n(none)}",
        f"Sampled notice statements that matched Elexon's own message {n(F['faithful'])} of {n(F['audited'])}",
        "The first two figures cover different periods. Do not compare them with each other.",
        f"Our ledger holds {n(t['remit_revisions_in_ledger'])} revisions of REMIT outage notices, published in "
        f"{month_list(t['remit_revisions_by_publication_month'])}.",
        f"{n(t['checked_revisions'])} revisions had such a statement.",
        f"the {n(fn)} checked revisions belong to {n(N['final observed'])} notices, and the {n(fe)} exceedances to {n(N['final exceeded'])} notices.",
        "until its event ends, a revision of the same notice is published after it, or our records end.",
        "Only whole half hours inside that time are compared.",
        f"more than the declared capacity plus {mw:g} MW or {rel:g} %, whichever is larger.",
        "each half hour is compared with the highest step of the profile that overlaps it, and only if the profile covers the whole half hour.",
        "The categories below follow written rules, listed in laske_tilastot.py.",
        "Five cases read by hand is a small sample.",
        "RF and DF are final.",
        f"The final results are for notices in force in {month_list(final_months)}.",
        f"The provisional results are for notices in force in {month_list(prov_months)}.",
        "The two shares cover different periods and should not be compared with each other.",
        f"In final data, metered output was above the declared capacity in {n(pl)} of {n(pln)} revisions of planned outages "
        f"({share(pl, pln)}) and in {n(un)} of {n(unn)} revisions of unplanned outages ({share(un, unn)}).",
        f"Of the {n(fe)} final-data exceedances, {n(shape['one_exceeding_half_hour'])} were above the declared capacity in only one half hour, "
        f"and {n(shape['every_half_hour_exceeding'])} in every half hour the revision was in force. The median exceedance covered "
        f"{share(shape['median_share_of_half_hours_exceeding'], 1, 0)} of the half hours.",
        f"We drew five of the {n(fe)} at random and read them by hand. In {of_five('planned')} the outage was planned, and in "
        f"{of_five('metered_unit_is_notice_unit')} the metered unit was the unit named in the notice.",
        f"In final data, {n(le)} of {n(lc)} exceedances ({share(le, lc, 0)}) have a revision of the same notice published after them "
        f"in our records, against {n(li)} of {n(lic)} ({share(li, lic, 0)}) of the revisions that stayed within.",
        "The difference does not settle whether missing revisions explain some exceedances.",
        "the notice's stated available capacity was, for that half hour, lower than the unit's average metered output.",
        "We do not assess here whether the two figures are meant to be comparable in every respect.",
        "This bulletin compares them and does not judge either.",
        f"Our ledger splits each notice revision into separate statements: its {parts_text}.",
        f"We drew {n(F['sampled'])} of all {n(F['inventory'])} such statements at random",
        f"fetched again on {checked}. All {n(F['faithful'])} matched.",
        f"The 95 % interval for the share that match is {cp_low:.3f} to 1 (Clopper–Pearson).",
        "An exceedance is not a finding that a notice was wrong.",
        "Declared available capacity and metered output are different quantities.",
        "Half hours only partly inside the time a revision was in force are not compared.",
        f"The gap between {share(fe, fn)} and {share(pe, pn)} does not show that provisional data overstates anything.",
        f"For {n(none)} statements there was no metered data for the unit and time.",
        f"({n(t['b1610_unit_days'])} unit-days, {t['b1610_first_day']} to {t['b1610_last_day']})",
        f"{ATTRIBUTION}{year}. Licence: BMRS Data Licence. Elexon has not reviewed or endorsed this bulletin.",
    ]
    made.add("95")
    for d in (t["b1610_first_day"], t["b1610_last_day"]):
        made.update(d.split("-"))
    # viisi käsin luettua: jokainen luokka sanotaan, ja luokka jota ei ole, ei näy
    hand = {"timing": ("read by hand, {w} {v} timing: the unit was running before its notice was updated or withdrawn.",
                       "In {w}, the unit was producing before its notice was updated or withdrawn. The later revision is in our records."),
            "full_output_no_later_revision": ("n {w}, the unit ran at or near full output while the notice in our records still declared a restriction",
                                              "In {w}, the unit ran at or near full output during a declared outage or derating, and our records hold no later revision of the notice."),
            "single_half_hour": ("{w} {v} a single half hour",
                                 "In {w}, output was above the declared capacity in a single half hour.")}
    if set(cat) - set(hand) or sum(cat.values()) != HC["drawn"]:
        problems.append(f"käsin luettujen luokat eivät kata otosta: {cat}")

    page, text = read(page_path)
    for k, (lead, item) in hand.items():
        if cat.get(k):
            for phrase in (lead, item):
                expected.append(phrase.format(w=WORD[cat[k]], v="were" if cat[k] > 1 else "was"))
        elif MARKER[k] in text:
            problems.append(f"sivulla on luokka, jota tilastoissa ei ole: {k}")
    expected = [" ".join(e.split()) for e in expected]

    if " ".join("".join(page.title).split()) != title:
        problems.append("title ei ole odotettu otsikko")
    if " ".join("".join(page.h1).split()) != title:
        problems.append("h1 ei ole odotettu otsikko")
    for e in expected:
        if e not in text and e[0].upper() + e[1:] not in text:
            problems.append("puuttuu tai muuttunut: " + e[:110])

    # taulukot solu solulta
    tables = [
        [["Final (RF, DF)", n(fe), n(fw), share(fe, fn), n(S["final"]["not_observable"])],
         ["Provisional (II to R3)", n(pe), n(pw), share(pe, pn), n(S["provisional"]["not_observable"])],
         ["No run", "–", "–", "–", n(none)]],
        [[r, "final" if r in FINAL_RUNS else "provisional", n(R[r]["exceeded"]), n(R[r]["within"]),
          share(R[r]["exceeded"], R[r]["exceeded"] + R[r]["within"])]
         for r in PROVISIONAL_RUNS + FINAL_RUNS if r in R],
        [[k[:7], {"final": "final", "provisional": "provisional", "none": "no metered data"}[k[8:]],
          n(M[k]["exceeded"]), n(M[k]["within"]), n(M[k]["not_observable"])] for k in sorted(M)],
    ]
    for k in M:
        made.update(k[:7].split("-"))
    if len(page.tables) != len(tables):
        problems.append(f"taulukoita {len(page.tables)}, odotettiin {len(tables)}")
    for i, (got, want) in enumerate(zip(page.tables, tables)):
        if got != want:
            bad = [j for j, (a, b) in enumerate(zip(got, want)) if a != b]
            problems.append(f"taulukko {i + 1}: rivejä {len(got)}/{len(want)}, eroavat rivit {bad[:5]}")

    # jokaisen luvun pitää tulla odotetuista lauseista tai taulukoista
    made.update(str(i) for i in range(1, 8))     # osioiden numerot 1.–7.
    made.add("256")                               # SHA-256
    for x in NUMBER.findall(text):
        if x not in made:
            problems.append(f"luku {x} ei tule tilastoista")

    # ei sanoja, jotka väittäisivät ilmoitusta vääräksi: sivu ja kortti
    raw = open(card_path, encoding="utf-8").read()
    frag, ftext = read(raw=card_fragment(raw))
    for where, body in (("sivu", text), ("kortti", ftext)):
        low = body.lower()
        for s in ALLOWED_SENTENCES:
            low = low.replace(s, " ")
        for w in FORBIDDEN:
            if w in low:
                i = low.index(w)
                problems.append(f"{where}: kielletty sana {w!r}: …{low[max(0, i - 50):i + 50]}…")

    # katselmoitu sanamuoto, kommentit ja skriptit
    for where, body, parsed in (("page", text, page), ("card", ftext, frag)):
        if runko_sha(body) != RUNKO_SHA256[where]:
            problems.append(f"{where}: sanamuoto poikkeaa katselmoidusta rungosta (aja --runko ja lue ero)")
    card_all, _ = read(card_path)
    for where, parsed in (("sivu", page), ("etusivu/kortti", card_all)):
        if parsed.comments:
            problems.append(f"{where}: HTML-kommentti: {parsed.comments[0][:60]!r}")
        if parsed.scripts:
            problems.append(f"{where}: skripti")

    # lähdemerkinnän linkki
    if LICENCE not in page.links:
        problems.append("tiedotteelta puuttuu lisenssilinkki")

    # etusivun kortti (ja etusivu, jos annettiin koko etusivu)
    if title not in ftext:
        problems.append("etusivun kortin otsikko ei ole odotettu")
    if f"for {share(fe, fn)} of checked notice revisions." not in ftext:
        problems.append("etusivun kortin osuus ei ole odotettu")
    if "bulletin/2026-12-remit-capacity/" not in frag.links:
        problems.append("etusivun kortti ei linkitä tiedotteeseen")
    for x in NUMBER.findall(ftext):
        if x not in made:
            problems.append(f"kortti: luku {x} ei tule tilastoista")
    if "<html" in raw:
        _, alltext = read(raw=raw)
        if ATTRIBUTION + year not in alltext:
            problems.append("etusivulta puuttuu BMRS-lähdemerkintä")
        if LICENCE not in card_all.links:
            problems.append("etusivulta puuttuu BMRS-lisenssin linkki")
    return problems


if __name__ == "__main__":
    if sys.argv[1] == "--runko":
        _, ptext = read(sys.argv[2])
        _, ctext = read(raw=card_fragment(open(sys.argv[3], encoding="utf-8").read()))
        for name, body in (("page", ptext), ("card", ctext)):
            print(f"--- {name} {runko_sha(body)}\n" + re.sub(r"(?<=[.:]) (?=[A-Z0-9#\"(])", "\n", runko(body)) + "\n")
        sys.exit(0)
    found = tarkista(*sys.argv[1:4])
    for p in found:
        print("VIRHE:", p)
    print("ok: sivu täsmää tilastoihin" if not found else f"{len(found)} virhettä")
    sys.exit(1 if found else 0)
