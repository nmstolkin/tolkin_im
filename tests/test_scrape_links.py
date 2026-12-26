import scrape

SEITE = "https://x.de/mietangebote/"


def _kachel(n):
    return f'<div><a href="/immobilien/wohnung-{n}">Schoene Wohnung Nummer {n:03d}</a></div>'


def test_links_von_folgeseiten_mit_pfeil(monkeypatch):
    def seite(nr):
        weiter = f'<a href="/immobilien?page={nr + 1}">Weiter \u2192</a>' if nr < 4 else ""
        return "".join(_kachel(n) for n in range((nr - 1) * 10, nr * 10)) + weiter

    monkeypatch.setattr(scrape.abruf, "fetch", lambda u: (seite(int(u.split("=")[1])), 200))
    monkeypatch.setattr(scrape.time, "sleep", lambda s: None)
    monkeypatch.setattr(scrape, "budget_exceeded", lambda: False)
    listings = [{"title": f"Schoene Wohnung Nummer {n:03d}", "url": SEITE} for n in range(40)]
    r = {"site": SEITE, "page_url": SEITE, "html": seite(1), "listings": listings,
         "quelle": "eingebettetes json", "gerendert": False}
    scrape.extraktion.ergaenze_links(listings, r["html"], SEITE, SEITE)
    assert scrape.links_nachtragen(r)
    assert [l["url"] for l in listings] == [f"https://x.de/immobilien/wohnung-{n}" for n in range(40)]


def test_links_aus_fester_seitenvorlage(monkeypatch):
    quelle = "https://www.berlinhaus.com/mietangebote/"
    abrufe = []

    def fetch(u):
        abrufe.append(u)
        nr = min(int(u.split("=")[1]), 4)   # hinter Seite 4 wiederholt sich die letzte
        return "".join(_kachel(n) for n in range((nr - 1) * 10, nr * 10)), 200

    monkeypatch.setattr(scrape.abruf, "fetch", fetch)
    monkeypatch.setattr(scrape.time, "sleep", lambda s: None)
    monkeypatch.setattr(scrape, "budget_exceeded", lambda: False)
    # ein Inserat ohne Kachel, damit erst das Seitenende das Blaettern stoppt
    listings = [{"title": f"Schoene Wohnung Nummer {n:03d}", "url": quelle} for n in range(41)]
    r = {"site": quelle, "page_url": quelle, "html": "<p>ohne Weiter-Link</p>",
         "listings": listings, "quelle": "eingebettetes json", "gerendert": False}
    assert scrape.links_nachtragen(r)
    assert [l["url"] for l in listings[:40]] == [
        f"https://www.berlinhaus.com/immobilien/wohnung-{n}" for n in range(40)]
    assert len(abrufe) == 5
