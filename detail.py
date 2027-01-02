"""Detailseiten: fehlende Mieten nachlesen und Quellen auswerten, deren
Uebersicht weder Preis noch Flaeche nennt. Alles per Regex, ohne KI."""
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin

import abruf
import extraktion
import util

DATEI = "data/detail_cache.json"
MAX_ABRUFE = 40                       # je Lauf
GILT_TAGE, GILT_LEER_TAGE = 7, 2
PAUSE = 1.0

# Quellen, deren Inserate nur aus den Detailseiten lesbar sind: Muster der Links
QUELLEN = {
    "https://www.hausverwaltung-bauriedel.de/de/wohungen-mieten.php":
        r"wohnungen/[^\"'#?]+/[^\"'#?]+\.php",
}

abrufe = 0


def lese(url):
    """{rent, rent_warm, size_qm, rooms} der Detailseite (leer, wenn nichts da).
    Ein alter Stand ueberbrueckt Abruffehler und das Abruflimit."""
    global abrufe
    cache = util.load_json(DATEI, {})
    alt = cache.get(url)
    jetzt = datetime.now(timezone.utc)
    if alt:
        tage = GILT_TAGE if alt["werte"] else GILT_LEER_TAGE
        if jetzt - datetime.fromisoformat(alt["ts"]) < timedelta(days=tage):
            return alt["werte"]
    if abrufe >= MAX_ABRUFE:
        return alt["werte"] if alt else {}
    abrufe += 1
    time.sleep(PAUSE)
    try:
        html, _ = abruf.fetch(url)
    except Exception as e:
        print(f"     Detailseite nicht abrufbar: {url} ({str(e)[:80]})")
        return alt["werte"] if alt else {}
    text = extraktion.extract_text(html)
    mieten = extraktion.mieten_aus_text(text)
    werte = extraktion._werte_aus_freitext(text)
    out = {k: werte[k] for k in ("size_qm", "rooms") if werte.get(k)}
    if not mieten.get("rent_unmarkiert"):      # nur beschriftete Betraege
        out.update({k: mieten[k] for k in ("rent", "rent_warm") if k in mieten})
    cache[url] = {"ts": jetzt.isoformat(), "werte": out}
    util.save_json(DATEI, cache)
    return out


def ergaenze_miete(listing, url):
    """Traegt die Miete der Detailseite ein, wenn sie zur Flaeche passt."""
    werte = lese(url)
    qm = extraktion._wert_zahl(listing.get("size_qm")) or werte.get("size_qm")
    fund = False
    for feld, grenzen in (("rent", extraktion._PRO_QM_KALT),
                          ("rent_warm", extraktion._PRO_QM_WARM)):
        if extraktion._miete_plausibel(werte.get(feld), qm, grenzen):
            listing[feld] = werte[feld]
            listing["rent_quelle"] = "detailseite"
            fund = True
    return fund


def inserate(site, html, page_url):
    """Ein Inserat je Detaillink der Uebersicht."""
    links = dict.fromkeys(
        urljoin(page_url, h) for h in re.findall(r'href=["\']([^"\']+)["\']', html or "")
        if re.search(QUELLEN[site], h))
    ergebnis = []
    for url in links:
        werte = lese(url)
        if not werte:
            continue
        ordner, datei = url.split("/")[-2:]
        zimmer = re.search(r"(\d(?:-5)?)-zimmer", datei, re.IGNORECASE)
        rooms = float(zimmer.group(1).replace("-", ".")) if zimmer else werte.get("rooms")
        strasse = " ".join(w.capitalize() for w in ordner.split("-"))
        ergebnis.append({
            **werte, "url": url, "street": strasse, "rooms": rooms,
            "title": f"{f'{rooms:g}-Zimmer-' if rooms else ''}Wohnung {strasse}",
        })
    return ergebnis
