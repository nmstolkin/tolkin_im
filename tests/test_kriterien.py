import pytest

import kriterien as k


@pytest.fixture(autouse=True)
def kein_netz(monkeypatch):
    """Geocoding nie ins Netz - feste Testkoordinaten."""
    orte = {
        "Kantstraße 50, 10625, Berlin, Germany": (52.5058, 13.3180),   # nahe Savignyplatz
        "Kaiserdamm 100, 14057, Berlin, Germany": (52.5100, 13.2700),  # weit weg
        "Zehdenicker Straße 5, Berlin, Germany": (52.5310, 13.4040),   # Mitte/PB
    }
    monkeypatch.setattr(k, "geocode_address", lambda q: orte.get(q))


def basis(**kw):
    l = {"title": "Schöne Altbauwohnung", "rooms": 3, "size_qm": 90, "rent": 1800,
         "plz": "10435", "status": "verfuegbar"}
    l.update(kw)
    return l


def test_passt():
    assert k.matches_criteria(basis()) == (True, [])


def test_zimmer_knapp():
    ok, g = k.matches_criteria(basis(rooms=2.5))
    assert not ok and g == ["zimmer"]
    assert k.is_near_miss(basis(rooms=2.5), g)


def test_mehrere_gruende_keine_geocodierung():
    ok, g = k.matches_criteria(basis(rooms=1, size_qm=30))
    assert "lage_ungeprueft" in g and not k.is_near_miss(basis(), g)


def test_warmmiete_wird_geprueft():
    # 3200 warm bei 90 qm -> ca. 2930 kalt -> zu teuer (frueher: ungeprueft durch)
    ok, g = k.matches_criteria(basis(rent=None, rent_warm=3200))
    assert not ok and "miete" in g


def test_warmmiete_passend():
    assert k.matches_criteria(basis(rent=None, rent_warm=2000))[0]


@pytest.mark.parametrize("titel,erwartet", [
    ("Wohnung, WBS erforderlich", True),
    ("Wohnung, kein WBS nötig", False),
    ("Wohnung ohne WBS", False),
    ("WBS-frei, 3 Zimmer", False),
])
def test_wbs(titel, erwartet):
    assert k.needs_wbs({"title": titel}) is erwartet


def test_wbs_feld_der_ki():
    ok, g = k.matches_criteria(basis(wbs=True))
    assert g == ["wbs"]


def test_unbefristet_ist_nicht_befristet():
    assert not k.looks_temporary({"title": "unbefristeter Mietvertrag"})
    assert k.looks_temporary({"title": "befristet bis 2027"})
    assert k.looks_temporary({"befristet": True, "title": "Wohnung"})


def test_stellplatz_macht_wohnung_nicht_zu_gewerbe():
    assert not k.looks_commercial({"title": "3-Zimmer-Wohnung mit Tiefgaragenstellplatz"})
    assert k.looks_commercial({"title": "Bürofläche in Mitte"})


def test_charlottenburg_mit_adresse():
    assert k.pruefe_lage(basis(plz="10625", street="Kantstraße 50")) == "ok"


def test_charlottenburg_ohne_adresse_ist_unklar():
    l = basis(plz="10625", street=None, title="Traumwohnung in Charlottenburg")
    ok, g = k.matches_criteria(l)
    assert g == ["lage_unklar"] and k.is_near_miss(l, g)


def test_titel_wird_nur_als_adresse_geocodiert():
    assert k.geocode_query({"title": "Traumhafte 3-Zimmer-Wohnung mit Balkon"}) is None
    assert k.geocode_query({"title": "Altbau in der Zehdenicker Straße 5"}) == \
        "Zehdenicker Straße 5, Berlin, Germany"


def test_ohne_plz_mit_strasse_wird_geocodiert():
    assert k.pruefe_lage(basis(plz=None, street="Zehdenicker Straße 5", title="Wohnung")) == "ok"


def test_zehlendorf_mitte_ist_nicht_mitte():
    assert not k.mentions_area("mitte", "zehlendorf-mitte")
    assert k.mentions_area("mitte", "berlin-mitte")


def test_falsche_plz():
    assert k.matches_criteria(basis(plz="12049"))[1] == ["lage"]


# ---------------------------------------------------------------------------
# Inserate ohne Mietangabe
# ---------------------------------------------------------------------------

def test_ohne_miete_kein_treffer():
    """Frueher lief die Mietpruefung ins Leere und solche Inserate wurden
    zu Treffern - obwohl der Preis voellig unbekannt ist."""
    ok, g = k.matches_criteria(basis(rent=None))
    assert not ok
    assert g == ["miete_unklar"]


def test_ohne_miete_ist_knapp_verfehlt():
    """Nicht stillschweigend verschwinden, sondern in der zweiten Liste."""
    l = basis(rent=None)
    _, g = k.matches_criteria(l)
    assert k.is_near_miss(l, g)


def test_ohne_miete_aber_warmmiete_wird_geschaetzt():
    """Warmmiete genuegt weiterhin - geschaetzte Kaltmiete zaehlt."""
    ok, g = k.matches_criteria(basis(rent=None, rent_warm=2000))
    assert ok and g == []


def test_ohne_miete_ausserhalb_bleibt_verworfen():
    ok, g = k.matches_criteria(basis(rent=None, plz="12043", title="Wohnung Neukölln"))
    assert not ok
    assert "miete_unklar" in g and "lage" in g


# ---------------------------------------------------------------------------
# PLZ-Rueckfall statt Umkreispruefung
# ---------------------------------------------------------------------------

def test_umkreisgebiet_ohne_adresse_ist_lage_unklar(monkeypatch):
    """Vorgabe: ohne geocodierbare Adresse bleibt die Lage unklar."""
    monkeypatch.setitem(k.CRITERIA, "plz_statt_umkreis", False)
    ok, g = k.matches_criteria(basis(plz="10707", title="Altbau nahe Olivaer Platz"))
    assert not ok and g == ["lage_unklar"]


def test_plz_statt_umkreis_macht_treffer(monkeypatch):
    """Mit dem Schalter zaehlt die PLZ als Lagenachweis."""
    monkeypatch.setitem(k.CRITERIA, "plz_statt_umkreis", True)
    ok, g = k.matches_criteria(basis(plz="10707", title="Altbau nahe Olivaer Platz"))
    assert ok and g == []


def test_plz_statt_umkreis_nur_bei_aktivem_gebiet(monkeypatch):
    """Abgeschaltetes Gebiet oeffnet der Schalter nicht."""
    monkeypatch.setitem(k.CRITERIA, "plz_statt_umkreis", True)
    monkeypatch.setitem(k.CRITERIA["areas"], "charlottenburg", False)
    ok, g = k.matches_criteria(basis(plz="10707", title="Altbau nahe Olivaer Platz"))
    assert not ok and "lage" in g


def test_plz_statt_umkreis_uebergeht_geocodierung_nicht(monkeypatch):
    """Laesst sich die Adresse aufloesen, entscheidet weiter der Radius."""
    monkeypatch.setitem(k.CRITERIA, "plz_statt_umkreis", True)
    l = basis(plz="14057", street="Kaiserdamm 100", title="Wohnung Charlottenburg")
    ok, g = k.matches_criteria(l)
    assert not ok and g == ["lage"]


def test_polygon_sauber_hat_keine_kreuzungen():
    quadrat = [[52.50, 13.30], [52.50, 13.40], [52.55, 13.40], [52.55, 13.30]]
    assert k.polygon_ueberschneidungen(quadrat) == []


def test_polygon_schleife_wird_erkannt():
    # Schleife: Punkte 1 und 3 vertauscht -> Kanten kreuzen sich
    schleife = [[52.50, 13.30], [52.55, 13.40], [52.55, 13.30], [52.50, 13.40]]
    assert k.polygon_ueberschneidungen(schleife) != []



# --- Inserate von ausserhalb Berlins ---------------------------------------

def test_fremde_plz_wird_gemerkt_und_verworfen():
    import extraktion, kriterien
    l = extraktion.normalisiere_inserat({"title": "Wohnung", "plz": "32425", "street": "Leibnizstr. 1"})
    assert l["plz"] is None and l["plz_fremd"] is True
    assert kriterien.pruefe_lage(l) == "lage"


def test_unbekannter_ortsteil_ohne_plz_ist_kein_treffer():
    import kriterien
    minden = {"district": "Bärenkämpen", "street": "Leibnizstr. 1", "title": "6-Zimmer-Wohnung"}
    assert kriterien.pruefe_lage(minden) == "lage_unklar"
    assert kriterien.pruefe_lage({"district": "Mi-Tiergarten"}) == "lage_unklar"
    assert kriterien.pruefe_lage({"district": "Dresden"}) == "lage"
    for ort in ("Mitte", "Berlin-Mitte", "Prenzlauer Berg", "Charlottenburg", "Kollwitzkiez"):
        assert kriterien.ausserhalb_berlins({"district": ort}) is None, ort


# --- Schluessel bei Uebersichtslinks ----------------------------------------

SEITE = "https://www.beispiel.de/mietangebote/"


def _inserat(titel, qm, url=SEITE):
    return {"title": titel, "rooms": 3, "size_qm": qm, "district": "Mitte", "url": url}


def test_uebersichtslink_ergibt_verschiedene_schluessel():
    import scrape
    a, b = _inserat("A", 90), _inserat("B", 100)
    assert scrape.listing_key(a, SEITE) != scrape.listing_key(b, SEITE)
    c, d = _inserat("C", 90, "/immobilien#angebote"), _inserat("D", 100, "/immobilien#angebote")
    scrape.markiere_uebersichtslinks([c, d], SEITE, SEITE)
    assert scrape.listing_key(c, SEITE) != scrape.listing_key(d, SEITE)


def test_eigener_inseratslink_behaelt_alten_schluessel():
    import scrape
    a = _inserat("A", 90, SEITE + "expose-1")
    scrape.markiere_uebersichtslinks([a], SEITE, SEITE)
    assert scrape.listing_key(a, SEITE) == SEITE + "::" + SEITE + "expose-1"


def test_migration_meldet_nichts_erneut_und_entfernt_fremde_orte():
    import scrape
    alt = SEITE + "::" + SEITE
    gut = dict(_inserat("A", 90), key=alt, site_url=SEITE)
    fremd = dict(_inserat("B", 122), key=alt, site_url=SEITE, district="Bärenkämpen")
    gemeldet = {alt: "2026-12-16T18:00:00+00:00"}
    app = scrape.migriere_app_daten({"matches": [gut, fremd], "near_misses": []}, gemeldet)
    assert [m["title"] for m in app["matches"]] == ["A"]
    neu = app["matches"][0]["key"]
    assert neu == scrape.listing_key(_inserat("A", 90), SEITE) and neu in gemeldet
    assert app["matches"][0]["alias_keys"] == [alt]
    assert scrape.migriere_app_daten(app, gemeldet)["matches"][0]["alias_keys"] == [alt]


def test_potsdamer_plz_ist_nicht_berlin():
    import kriterien
    assert kriterien.pruefe_lage({"plz": "14467", "district": "Potsdam"}) == "lage"


def test_kaufangebot_faellt_raus():
    kauf = {"title": "4 Zimmer mit Balkon", "rooms": 4, "size_qm": 90,
            "url": "https://x.de/immobilien/wohnung-eigentumswohnung-in-berlin-kaufen-fam-1/"}
    assert k.matches_criteria(kauf) == (False, ["kaufangebot"])
    assert not k.looks_for_sale({"title": "Eigentumswohnung zur Miete", "url": "https://x.de/expose/1"})
    assert not k.looks_for_sale({"url": "https://x.de/kaufen-mieten/expose/1"})
    assert not k.looks_for_sale({"url": "https://x.de/nah-am-einkaufen/1"})


def test_gleicher_link_wird_zusammengefasst():
    import scrape
    a = {"key": "a", "url": "https://x.de/e/1", "site_url": "https://x.de/mitte", "rooms": 4,
         "size_qm": 88, "rent": None, "found_at": "2026-01-01"}
    b = dict(a, key="b", site_url="https://x.de/pberg", rent=2000, found_at="2026-02-01")
    c = dict(a, key="c", size_qm=120)
    ergebnis = scrape.fasse_gleiche_links_zusammen([b, a, c])
    assert [m["key"] for m in ergebnis] == ["a", "c"]
    assert ergebnis[0]["alias_keys"] == ["b"] and ergebnis[0]["rent"] == 2000


@pytest.mark.parametrize("titel", [
    "Exklusives Teilgewerbe am Schöneberger Ufer",
    "Ihre neue Praxisadresse im Ärztehaus DANZIGER TOR",
    "Helle Praxisräume in Mitte",
])
def test_teilgewerbe_und_praxis_sind_gewerbe(titel):
    assert k.looks_commercial({"title": titel})
