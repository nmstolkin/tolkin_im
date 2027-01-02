import pytest

import detail
import kriterien as k

SEITE = ("<html><body><h1>4-Zimmerwohnung</h1><p>Größe 105,88 m²</p>"
         "<p>Miete (kalt) 1450 € / Monat</p><p>Nebenkosten ca. 255 € / Monat</p></body></html>")
UEBERSICHT = next(iter(detail.QUELLEN))


@pytest.fixture(autouse=True)
def ohne_netz(monkeypatch, tmp_path):
    monkeypatch.setattr(detail, "DATEI", str(tmp_path / "c.json"))
    monkeypatch.setattr(detail, "abrufe", 0)
    monkeypatch.setattr(detail.time, "sleep", lambda s: None)
    monkeypatch.setattr(detail.abruf, "fetch", lambda u: (SEITE, 200))


def test_inserate_aus_detailseiten():
    html = '<a href="wohnungen/hadlichstrasse-30/vorderhaus-links-4-zimmer.php">Pankow</a><a href="kontakt.php">x</a>'
    (l,) = detail.inserate(UEBERSICHT, html, UEBERSICHT)
    assert (l["rooms"], l["size_qm"], l["rent"], l["street"]) == (4, 105.88, 1450, "Hadlichstrasse 30")
    assert l["title"] == "4-Zimmer-Wohnung Hadlichstrasse 30"


def test_fehlende_miete_wird_ergaenzt_und_gemerkt(monkeypatch):
    listing = {"size_qm": 105}
    assert detail.ergaenze_miete(listing, "https://x.de/1") and listing["rent"] == 1450
    monkeypatch.setattr(detail.abruf, "fetch", lambda u: pytest.fail("steht im Cache"))
    assert detail.ergaenze_miete({"size_qm": 105}, "https://x.de/1")


def test_ohne_miete_und_mit_unklarer_lage_bleibt_sichtbar():
    assert k.is_near_miss({}, ["miete_unklar", "lage_unklar"])
    assert not k.is_near_miss({}, ["miete_unklar", "lage"])


@pytest.mark.parametrize("text", [
    "Netto Kaltmiete: 2.232 € Warmmiete: 2.781 €",
    "Netto Kaltmiete 2.232 €\nWarmmiete 2.781 € Nebenkosten: 549 €",
    "Kaltmiete: 2.232,00 EUR\nNebenkosten: 549 EUR\nWarmmiete: 2.781 EUR",
    "2.232 € kalt, 2.781 € warm",
])
def test_kalt_und_warm_werden_nicht_vertauscht(text):
    m = detail.extraktion.mieten_aus_text(text)
    assert (m.get("rent"), m.get("rent_warm")) == (2232, 2781)


def test_bekannter_treffer_unter_knapp_kommt_zurueck(monkeypatch):
    import scrape
    from collections import Counter
    gespeichert = []
    monkeypatch.setattr(scrape, "update_app_data", gespeichert.extend)
    monkeypatch.setattr(scrape.kriterien, "matches_criteria", lambda l: (True, []))
    site = "https://x.de/"
    listing = {"title": "Penthouse", "url": "https://x.de/1", "rent": 2232}
    key = scrape.listing_key(listing, site)
    scrape.S.update(seen={}, seen_keys=set(), listings_seen=0, rejected={}, near=[], treffer=[],
                    umzug={}, zaehler=Counter(), gemeldet={key: "2026-10-27T00:00:00"}, near_keys={key})
    scrape.pruefe_inserate(site, [listing])
    (rec,) = gespeichert
    assert rec["key"] == key and rec["found_at"] == "2026-10-27T00:00:00"


@pytest.mark.parametrize("roh", ["HeidestraØe 39", "Heidestrae 39", "Heidestra\x9fe 39", "Heidestraße 39"])
def test_strasse_reparieren(roh):
    assert k.repariere_strasse(roh) == "Heidestraße 39"


def test_strasse_strasse_bleibt():
    assert k.repariere_strasse("Torstrasse 1") == "Torstrasse 1"


def test_umland_und_moebliert():
    assert k.pruefe_lage({"district": "Rüdersdorf bei Berlin"}) == "lage"
    assert k.looks_furnished({"title": "Vollmöbliertes Penthouse"})
    assert not k.looks_furnished({"title": "Unmöblierte Wohnung mit möblierter Küche"})
    assert detail._moebliert("Die Wohnung ist voll möbliert.")
    assert not detail._moebliert("Die Wohnung wird nicht voll möbliert vermietet.")


def test_adresse_von_der_detailseite():
    assert detail._adresse("Lage: Greifswalder Straße 148, 10409 Berlin") == \
        {"plz": "10409", "street": "Greifswalder Straße 148"}
    assert detail._adresse("Muster GmbH, Torstraße 1, 10119 Berlin") == {}
    assert detail._adresse("10119 Berlin oder 10115 Berlin") == {}


def test_dubletten_trotz_fehlender_kaltmiete():
    import scrape
    a = {"street": "Greifswalder Str. 148", "plz": "10409", "size_qm": 86.68, "rooms": 4}
    b = dict(a, street="Greifswalder Straße 148", rent=781.86)
    assert scrape.adress_signatur(a) == scrape.adress_signatur(b) is not None


def test_bestand_wird_markiert(monkeypatch):
    import scrape
    monkeypatch.setitem(k.CRITERIA, "max_rent", 2500)
    alt = {"title": "Wohnung", "rooms": 4, "size_qm": 100, "rent": 3238, "plz": "10439"}
    gut = dict(alt, rent=2000, passt_nicht=["miete"])
    scrape.pruefe_bestand([alt, gut])
    assert alt["passt_nicht"] == ["miete"] and "passt_nicht" not in gut


def test_vermietet_auf_der_detailseite(monkeypatch):
    site = next(iter(detail.STATUS_SEITEN))
    for status, erwartet in (("Vermietet", True), ("Verkauft", True), ("Eckdaten", False)):
        seite = f'<div class="wlac-main wlac-shortexpose"> <p>{status}</p> Vermietet Nein</div>'
        monkeypatch.setattr(detail.abruf, "fetch", lambda u: (seite, 200))
        assert detail.vergeben(site, f"https://x.de/{status}") is erwartet


def test_jsonld_liste_mit_direktlink_und_ohne_kaufobjekte():
    from bs4 import BeautifulSoup
    def eintrag(url, preis):
        return ('{"@type":"ListItem","url":"%s","item":{"@type":"Apartment","name":"Wohnung",'
                '"numberOfRooms":3,"floorSize":"90","offers":{"price":%s}}}' % (url, preis))
    html = ('<script type="application/ld+json">{"@type":"ItemList","itemListElement":[%s,%s]}</script>'
            % (eintrag("https://x.de/a", 2000), eintrag("https://x.de/b", 399000)))
    (l,) = detail.extraktion.extract_jsonld_listings(BeautifulSoup(html, "html.parser"), "https://x.de/")
    assert l["url"] == "https://x.de/a"


def test_alte_und_gefoerderte_angebote():
    assert detail._bezug("Verfügbarkeit ab 01.03.2024") == "01.03.2024"
    assert detail._bezug("kann ab Februar 2023 neu bezogen werden") == "Februar 2023"
    assert detail._bezug("Baujahr 2019, Energieausweis gültig bis 07.04.2029") is None
    assert k.matches_criteria({"frei_ab": "Februar 2023"}) == (False, ["veraltet"])
    assert not k.ist_veraltet({"frei_ab": "sofort"}) and not k.ist_veraltet({"frei_ab": "01.12.2099"})
    assert detail._GEFOERDERT.search("über 140% der Bundeseinkommensgrenze")


def test_fremde_seite_wird_nicht_uebernommen():
    werte = detail._zahlen("135 m² Pauschalmiete 4.000 € Nebenkosten 600 €")
    assert not detail.passt_zur_seite({"size_qm": 135, "rent_warm": 1831}, werte)
    assert detail.passt_zur_seite({"size_qm": 135, "rent_warm": 4000}, werte)
    assert detail.passt_zur_seite({"size_qm": 135, "rent": 1830.97}, detail._zahlen("135 qm, EUR 1.830,97"))


def test_umzug_nicht_nur_wegen_gleicher_flaeche():
    import scrape
    alt = {"key": "a", "title": "Altbau Olivaer Platz", "size_qm": 135, "rent_warm": 1831}
    scrape.ziehe_um([alt], {"a": ("b", "https://x.de/b", "Kurfürstendamm", 135, {4000})})
    assert alt["key"] == "a"


def test_covivio_schnittstelle(monkeypatch):
    import json
    o = {"title": "Altbau", "ort": "Berlin", "objektart": "wohnung", "plz": "10115", "strasse": "Linienstraße",
         "hausnummer": "1", "anzahl_zimmer": "4", "wohnflaeche": "167.22", "kaltmiete": "2.943,00",
         "warmmiete": "3.400,00", "url": "https://x.de/o"}
    antwort = json.dumps({"success": True, "data": json.dumps({"objects": [o, dict(o, ort="Essen")]})})
    monkeypatch.setattr(detail.abruf, "fetch", lambda u: (antwort, None))
    site = next(iter(detail.SCHNITTSTELLEN))
    (l,) = detail.aus_schnittstelle(site)
    assert (l["rooms"], l["size_qm"], l["rent"], l["street"]) == (4, 167.22, 2943, "Linienstraße 1")
    monkeypatch.setattr(detail.abruf, "fetch", lambda u: (None, "403"))
    assert detail.aus_schnittstelle(site) is None
