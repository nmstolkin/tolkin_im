import json

import extraktion as e


def test_zahlen():
    assert e.zahl_aus_text("1.890,00 €") == 1890
    assert e.zahl_aus_text("1890.00") == 1890
    assert e.zahl_aus_text("1.890") == 1890
    assert e.zahl_aus_text("2,5 Zimmer") == 2.5
    assert e.zahl_aus_text("85,5 m²") == 85.5


def test_normalisierung_text_zu_zahl():
    l = e.normalisiere_inserat({"title": "Whg", "rooms": "3,5", "size_qm": "92 m²",
                                "rent": "1.850 €", "plz": "Berlin 10437", "wbs": "nein"})
    assert l["rooms"] == 3.5 and l["size_qm"] == 92 and l["rent"] == 1850
    assert l["plz"] == "10437" and l["wbs"] is False


def test_normalisierung_unplausible_werte():
    l = e.normalisiere_inserat({"rooms": 85, "rent": 450000})
    assert l["rooms"] is None and l["rent"] is None


def test_abgeschnittenes_json_wird_gerettet():
    roh = '[{"title":"A","rooms":3},{"title":"B","rooms":4},{"title":"C","roo'
    assert [x["title"] for x in e._rette_json_array(roh)] == ["A", "B"]


def test_json_mit_codeblock():
    assert e._rette_json_array('```json\n[{"title":"A"}]\n```') == [{"title": "A"}]


def test_vorfilter():
    assert e.sieht_leer_aus("Impressum Kontakt Über uns")
    assert e.sieht_leer_aus("Derzeit keine freien Wohnungen. Kontakt: 030 123 €")
    assert not e.sieht_leer_aus("3 Zimmer, 90 m², 1.800 € Kaltmiete; 2 Zimmer 60 m² 1.200 €")


def test_jsonld_apartment():
    html = """<script type="application/ld+json">{"@type":"Apartment","name":"Altbau",
      "numberOfRooms":3,"floorSize":{"value":91},"address":{"postalCode":"10435",
      "streetAddress":"Rykestraße 1"},"offers":{"price":"1.790"}}</script>"""
    l, art = e.strukturierte_inserate(html, "https://x.de/")
    assert art == "json-ld" and l[0]["rooms"] == 3 and l[0]["rent"] == 1790


def test_jsonld_product_mit_wohnungstext():
    html = """<script type="application/ld+json">{"@type":"Product",
      "name":"3-Zimmer-Wohnung, 88 m² in Mitte","offers":{"price":1650}}</script>"""
    l, art = e.strukturierte_inserate(html, "https://x.de/")
    assert l[0]["rooms"] == 3 and l[0]["size_qm"] == 88


def test_microdata():
    html = """<div itemscope itemtype="https://schema.org/Apartment">
      <span itemprop="name">Dachgeschoss</span><meta itemprop="numberOfRooms" content="4">
      <span itemprop="floorSize">110 m²</span><span itemprop="postalCode">10119</span></div>"""
    l, art = e.strukturierte_inserate(html, "https://x.de/")
    assert art == "microdata" and l[0]["rooms"] == 4 and l[0]["plz"] == "10119"


def test_eingebettetes_json():
    daten = {"props": {"pageProps": {"objects": [
        {"title": "Whg 1", "rooms": 3, "livingSpace": 85, "address": {"zip": "10405",
         "street": "Winsstraße", "houseNumber": "7"}, "price": {"coldRent": 1700}, "url": "/expose/1"},
        {"title": "Whg 2", "rooms": 2, "livingSpace": 55, "address": {"zip": "10405"},
         "price": {"coldRent": 1100}, "url": "/expose/2"},
    ]}}}
    html = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(daten)}</script>'
    l, art = e.strukturierte_inserate(html, "https://x.de/liste")
    assert art == "eingebettetes json" and len(l) == 2
    assert l[0]["street"] == "Winsstraße 7" and l[0]["rent"] == 1700
    assert l[0]["url"] == "https://x.de/expose/1"


def test_xhr_kaufobjekte_werden_ignoriert():
    daten = [{"title": "ETW", "rooms": 3, "livingSpace": 80, "price": 450000, "zip": "10115"}]
    l, _ = e.strukturierte_inserate("<html></html>", "https://x.de/", xhr_daten=[daten])
    assert l == []


def test_feed_erkennung_nur_inseratsfeeds():
    html = """<link rel="alternate" type="application/rss+xml" href="/feed/">
              <link rel="alternate" type="application/rss+xml" href="/comments/feed/">
              <link rel="alternate" type="application/rss+xml" href="/objektstatus/miete/feed/">"""
    assert e.finde_inserats_feeds(html, "https://x.de/") == ["https://x.de/objektstatus/miete/feed/"]


def test_feed_auswertung():
    xml = """<rss><channel><item><title>3-Zimmer-Wohnung, 92 m², 10437 Berlin</title>
      <link>https://x.de/obj/1</link><description>Kaltmiete: 1.850 €</description></item>
      </channel></rss>"""
    l = e.inserate_aus_feed(xml, "https://x.de/feed/")
    assert l[0]["rooms"] == 3 and l[0]["size_qm"] == 92 and l[0]["rent"] == 1850
    assert l[0]["plz"] == "10437"


def test_rate_limiter_misst_ab_letztem_start():
    import time
    from util import RateLimiter
    r = RateLimiter(0.2)
    r.warte()
    time.sleep(0.15)
    t = time.time()
    r.warte()
    assert time.time() - t < 0.1


def test_feed_link_wird_uebernommen():
    xml = """<rss><channel><item><title>3 Zimmer, 90 m²</title>
      <link>https://x.de/obj/7</link></item></channel></rss>"""
    assert e.inserate_aus_feed(xml, "https://x.de/feed/")[0]["url"] == "https://x.de/obj/7"


class _Antwort:
    def __init__(self, status, body):
        self.status_code, self._body, self.text = status, body, json.dumps(body)

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.exceptions.HTTPError(str(self.status_code))


def test_gemini_abgeschnitten_und_schema_fallback(monkeypatch):
    aufrufe = []

    def fake_post(url, headers=None, params=None, json=None, timeout=None):
        aufrufe.append(json["generationConfig"])
        if len(aufrufe) == 1:
            return _Antwort(400, {"error": {"message": "Invalid responseSchema"}})
        return _Antwort(200, {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [
            {"text": '[{"title":"A","rooms":3},{"title":"B","ro'}]}}]})

    monkeypatch.setattr(e.requests, "post", fake_post)
    monkeypatch.setattr(e, "_schema_abgelehnt", False)
    monkeypatch.setattr(e._gemini_takt, "min_abstand_s", 0)
    ergebnis = e.call_gemini_extract("https://x.de", "x" * 100)
    assert [r["title"] for r in ergebnis] == ["A"]
    assert "responseSchema" in aufrufe[0] and "responseSchema" not in aufrufe[1]
    assert e.ki_abgeschnitten >= 1


# ---------------------------------------------------------------------------
# Mietpreiserkennung
# ---------------------------------------------------------------------------
# Echte Schreibweisen aus den Quellen. Frueher verlangte der Ausdruck das Label
# unmittelbar VOR dem Betrag - 41 % der Inserate blieben dadurch ohne Miete.

def test_miete_label_vor_betrag():
    assert e.mieten_aus_text("3 Zimmer, 90 m², Kaltmiete 1.450 €") == {"rent": 1450}
    assert e.mieten_aus_text("Grundmiete 1.980 Euro") == {"rent": 1980}
    assert e.mieten_aus_text("Kaltmiete € 1.450") == {"rent": 1450}


def test_miete_label_nach_betrag():
    """Kachel-Layouts (kip.net) stellen den Betrag voran."""
    assert e.mieten_aus_text("1.299,00 € Kaltmiete 2 Anzahl Zimmer") == {"rent": 1299}
    assert e.mieten_aus_text("1.790,00 € Warmmiete 65 m²") == {"rent_warm": 1790}
    assert e.mieten_aus_text("1.650,00 EUR Nettokaltmiete") == {"rent": 1650}


def test_miete_mit_ab_praefix():
    """Wohnungsbaugesellschaften schreiben 'Gesamtmiete ab 2.028,80€'."""
    t = "Schönhauser Allee 102 Gesamtmiete ab 2.028,80€ 3 Zimmer | 89,13 m²"
    assert e.mieten_aus_text(t) == {"rent_warm": 2028.8}


def test_miete_kalt_und_warm():
    assert e.mieten_aus_text("Kaltmiete 1.800 € Warmmiete 2.150 €") == \
        {"rent": 1800, "rent_warm": 2150}


def test_miete_ohne_label_wird_gekennzeichnet():
    assert e.mieten_aus_text("3 Zi | 92 m² | 1.750 €") == \
        {"rent": 1750, "rent_unmarkiert": True}


def test_miete_fremde_betraege_werden_nicht_genommen():
    """Das naechstgelegene Label entscheidet - Nebenkosten bleiben aussen vor."""
    assert e.mieten_aus_text("Kaltmiete 1.450 € Nebenkosten 250 € Kaution 4.350 €") == \
        {"rent": 1450}
    assert e.mieten_aus_text("Nebenkosten 250 €") == {}
    assert e.mieten_aus_text("Kaufpreis 890.000 €") == {}
    assert e.mieten_aus_text("Provision 2.380,00 €") == {}


def test_miete_quadratmeterpreis_ist_keine_miete():
    assert e.mieten_aus_text("Kaltmiete 12,50 €/m² bei 90 m²") == {}
    assert e.mieten_aus_text("18,00 € pro m²") == {}


def test_miete_ohne_waehrung_wird_ignoriert():
    assert e.mieten_aus_text("10439 Berlin, 3 Zimmer, Baujahr 1904") == {}


GEWOBAG_TEXT = (
    "Mietangebote "
    "Langer-See-Str. 8 Gesamtmiete ab 1.695,69€ 3 Zimmer | 84,89 m² 12587 Berlin "
    "Daumstr. 203 Gesamtmiete ab 1.196,16€ 2 Zimmer | 59,85 m² 13599 Berlin "
    "Schönhauser Allee 102 Gesamtmiete ab 2.028,80€ 3 Zimmer | 89,13 m² 10439 Berlin"
)


def test_ergaenze_miete_trifft_das_richtige_inserat():
    """Das Fenster endet am naechsten Titel - sonst wandert der Preis des
    Nachbarinserats in den Eintrag."""
    listings = [
        {"title": "Schönhauser Allee 102", "rooms": 3, "size_qm": 89.13},
        {"title": "Daumstr. 203", "rooms": 2, "size_qm": 59.85},
        {"title": "Langer-See-Str. 8", "rooms": 3, "size_qm": 84.89},
    ]
    e.ergaenze_miete(listings, GEWOBAG_TEXT)
    assert listings[0]["rent_warm"] == 2028.8
    assert listings[1]["rent_warm"] == 1196.16
    assert listings[2]["rent_warm"] == 1695.69
    assert all(x["rent_quelle"] == "seitentext" for x in listings)


def test_ergaenze_miete_laesst_vorhandene_werte_stehen():
    listings = [{"title": "Daumstr. 203", "rent": 999, "size_qm": 59.85}]
    e.ergaenze_miete(listings, GEWOBAG_TEXT)
    assert listings[0]["rent"] == 999
    assert "rent_quelle" not in listings[0]


def test_ergaenze_miete_erfindet_nichts():
    listings = [{"title": "Irgendwo ganz anders 5", "rooms": 3, "size_qm": 90}]
    e.ergaenze_miete(listings, GEWOBAG_TEXT)
    assert listings[0].get("rent") is None and listings[0].get("rent_warm") is None


def test_ergaenze_miete_detailseite_preis_vor_titel():
    listings = [{"title": "Moderne 3 Zimmer Dachgeschosswohnung", "size_qm": 101.89}]
    e.ergaenze_miete(listings, "1.681,20 € Kaltmiete Moderne 3 Zimmer "
                               "Dachgeschosswohnung mit Dachterrasse")
    assert listings[0]["rent"] == 1681.2


def test_ergaenze_miete_verwirft_unplausible_betraege():
    """Ein Betrag, der je m² voellig aus dem Rahmen faellt, ist keine Miete."""
    listings = [{"title": "Beispielstraße 7", "size_qm": 90}]
    e.ergaenze_miete(listings, "Beispielstraße 7 Miete 120 € 90 m²")
    assert listings[0].get("rent") is None


def test_ergaenze_miete_ohne_label_bleibt_leer():
    """Unbeschriftete Betraege sind fuer den Seitentext-Rueckfall zu unsicher."""
    listings = [{"title": "Beispielstraße 7", "size_qm": 90}]
    e.ergaenze_miete(listings, "Beispielstraße 7 | 3 Zimmer | 90 m² | 1.750 €")
    assert listings[0].get("rent") is None


def test_werte_aus_freitext_nutzt_neuen_parser():
    got = e._werte_aus_freitext("Schöne 3-Zimmer-Wohnung, 92 m², 1.299,00 € Kaltmiete")
    assert got["rooms"] == 3 and got["size_qm"] == 92 and got["rent"] == 1299


# --- Direktlinks ------------------------------------------------------------

_KACHELN = """
<nav><a href="/objekt/menue">Schöne Wohnung am Park</a></nav>
<div class="liste">
  <div class="kachel"><h3>Schöne Wohnung am Park</h3><p>90 m²</p><a href="/objekt/1">Details</a></div>
  <div class="kachel"><h3>Helle Altbauwohnung Mitte</h3><p>100 m²</p><a href="/objekt/2">Details</a></div>
  <a href="/objekt/3"><h3>Dachgeschoss mit Terrasse</h3></a>
  <div class="kachel"><h3>Ohne eigenen Link hier</h3></div>
</div>"""
_SEITE = "https://www.beispiel.de/mieten/"


def test_links_aus_der_richtigen_kachel():
    l = [{"title": t, "url": _SEITE} for t in (
        "Schöne Wohnung am Park", "Helle Altbauwohnung Mitte",
        "Dachgeschoss mit Terrasse", "Ohne eigenen Link hier")]
    e.ergaenze_links(l, _KACHELN, _SEITE, _SEITE)
    assert [x["url"].removeprefix("https://www.beispiel.de") for x in l[:3]] == \
        ["/objekt/1", "/objekt/2", "/objekt/3"]
    assert l[3]["url"] == _SEITE and "url_vorher" not in l[3]


def test_vorhandener_direktlink_bleibt():
    l = [{"title": "Schöne Wohnung am Park", "url": "/expose/9"}]
    e.ergaenze_links(l, _KACHELN, _SEITE, _SEITE)
    assert l[0]["url"] == "/expose/9"


def test_direktlink_meldet_nichts_erneut():
    import scrape
    l = {"title": "A", "rooms": 3, "size_qm": 90, "district": "Mitte", "url": _SEITE}
    vorher = scrape.listing_key(l, _SEITE)
    l.update(url_vorher=_SEITE, url=_SEITE + "objekt/1")
    assert vorher in scrape.fruehere_schluessel(l, _SEITE)
    eintrag = {"key": vorher, "title": "A", "url": _SEITE}
    scrape.ziehe_um([eintrag], {vorher: (scrape.listing_key(l, _SEITE), l["url"], "A", 90, {l.get("rent")} - {None})})
    assert eintrag["url"].endswith("objekt/1") and eintrag["alias_keys"] == [vorher]


def test_503_wird_wiederholt_und_als_fehlschlag_gezaehlt(monkeypatch):
    class Antwort:
        status_code = 503
        text = ""
        def raise_for_status(self):
            raise e.requests.exceptions.HTTPError("503")
    anfragen = []
    monkeypatch.setattr(e.requests, "post", lambda u, **k: anfragen.append(u) or Antwort())
    monkeypatch.setattr(e.time, "sleep", lambda s: None)
    monkeypatch.setattr(e._gemini_takt, "warte", lambda: None)
    monkeypatch.setattr(e, "quota_exhausted", False)
    vorher = e.ki_fehlschlaege
    assert e.call_gemini_extract("https://x.de", "x" * 100) == []
    assert len(anfragen) == 4 and e.GEMINI_ERSATZ_MODELL in anfragen[-1] and e.ki_fehlschlaege == vorher + 1


def test_ersatzmodell_springt_ein(monkeypatch):
    class Antwort:
        text = ""
        def __init__(self, code):
            self.status_code = code
        def raise_for_status(self):
            pass
        def json(self):
            if self.status_code != 200:
                return {"error": {"message": "high demand"}}
            return {"candidates": [{"content": {"parts": [{"text": '[{"title": "W"}]'}]}}]}
    monkeypatch.setattr(e.requests, "post", lambda u, **k: Antwort(
        200 if e.GEMINI_ERSATZ_MODELL in u else 503))
    monkeypatch.setattr(e.time, "sleep", lambda s: None)
    monkeypatch.setattr(e._gemini_takt, "warte", lambda: None)
    monkeypatch.setattr(e, "quota_exhausted", False)
    vorher = (e.ki_ersatz, e.ki_fehlschlaege)
    assert e.call_gemini_extract("https://x.de", "x" * 100)[0]["title"] == "W"
    assert (e.ki_ersatz, e.ki_fehlschlaege) == (vorher[0] + 1, vorher[1])
