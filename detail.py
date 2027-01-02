"""Detailseiten: fehlende Mieten nachlesen und Quellen auswerten, deren
Uebersicht weder Preis noch Flaeche nennt. Alles per Regex, ohne KI."""
import json
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin

from bs4 import BeautifulSoup

import abruf
import extraktion
import kriterien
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

# Quellen, deren Uebersicht auch Vermietetes als verfuegbar auszeichnet:
# Element der Detailseite, das den Status traegt
STATUS_SEITEN = {
    "https://www.klingerimmobilien.de/immobilienangebote/mietobjekte/": ".wlac-shortexpose",
}
GILT_STATUS_TAGE = 1

# Quellen mit eigener Datenschnittstelle; die Seite selbst enthaelt keine Inserate
SCHNITTSTELLEN = {
    "https://www.covivio.immo/wohnen/immobilie-finden/":
        "https://www.covivio.immo/wp/wp-admin/admin-ajax.php?action=search_object_list",
}

abrufe = 0


def lese(url, status_element=None):
    """{rent, rent_warm, size_qm, rooms, plz, street, moebliert} der Detailseite (leer, wenn nichts da).
    Ein alter Stand ueberbrueckt Abruffehler und das Abruflimit."""
    global abrufe
    cache = util.load_json(DATEI, {})
    alt = cache.get(url)
    jetzt = datetime.now(timezone.utc)
    if alt:
        tage = GILT_TAGE if alt["werte"] else GILT_LEER_TAGE
        if status_element:
            tage = GILT_STATUS_TAGE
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
    out.update(_adresse(text))
    if _moebliert(text):
        out["moebliert"] = True
    if status_element:
        el = BeautifulSoup(html, "html.parser").select_one(status_element)
        if el and re.match(r"(Vermietet|Verkauft|Reserviert)\b", el.get_text(" ", strip=True), re.I):
            out["vergeben"] = True
    alt_datum = _bezug(text)
    if alt_datum:
        out["frei_ab"] = alt_datum
    if _GEFOERDERT.search(text):
        out["wbs"] = True
    out.update(_zahlen(text))
    cache[url] = {"ts": jetzt.isoformat(), "werte": out}
    util.save_json(DATEI, cache)
    return out


_PLZ = re.compile(r"\b(1[0-4]\d{3})\s+Berlin\b")
_STRASSE_NR = re.compile(
    r"([A-ZÄÖÜ][\wäöüß.\-]*(?:[ \-][A-ZÄÖÜ]?[\wäöüß.\-]+){0,2}?[ \-]?"
    r"(?:[Ss]tra(?:ß|ss)e|[Ss]tr\.|[Aa]llee|[Pp]latz|[Dd]amm|[Uu]fer|[Ww]eg)\s*\d{1,3}\s?[a-z]?),?\s*$")
_ANBIETER = re.compile(r"gmbh|impressum|telefon|\btel\b|e-?mail|kontakt|büro|ansprechpartner", re.I)
_MOEBEL = re.compile(r"\b(?:voll|teil)[\s\-]?m(?:ö|oe)bliert|\bm(?:ö|oe)bliert\w{0,2}\s+(?:wohnung|apartment)|"
                     r"\bm(?:ö|oe)blierung:?\s*(?:voll|ja)\b", re.I)


def _adresse(text):
    """PLZ (und Strasse davor), wenn die Seite genau eine Berliner PLZ nennt,
    die nicht erkennbar zur Anschrift des Anbieters gehoert."""
    funde = [m for m in _PLZ.finditer(text)
             if not _ANBIETER.search(text[max(0, m.start() - 100):m.end() + 60])]
    if len({m.group(1) for m in funde}) != 1:
        return {}
    out = {"plz": funde[0].group(1)}
    davor = _STRASSE_NR.search(text[max(0, funde[0].start() - 60):funde[0].start()])
    if davor:
        out["street"] = davor.group(1).strip()
    return out


def _moebliert(text):
    return any(not re.search(r"(nicht|un|optional|wahlweise|auf wunsch)\W*$",
                             text[max(0, m.start() - 20):m.start()], re.I)
               for m in _MOEBEL.finditer(text))


def vergeben(site, url):
    """True, wenn die Detailseite das Objekt als vermietet o. ae. ausweist."""
    return bool(lese(url, STATUS_SEITEN[site]).get("vergeben"))


_BEZUG = re.compile(
    r"(?:verfügbar\w*|frei|bezugsfrei|bezugsfertig|mietbeginn|bezugstermin)\W{0,4}(?:ab\W{1,3})?"
    r"((?:\d{1,2}\.\s?\d{1,2}\.\s?|(?:%(m)s)\s+)20\d\d)"
    r"|\bab\s+((?:\d{1,2}\.\s?\d{1,2}\.\s?|(?:%(m)s)\s+)20\d\d)\s+(?:neu\s+)?"
    r"(?:bezogen|beziehbar|bezugsfrei|verfügbar|frei)" % {"m": "|".join(kriterien.MONATE)}, re.I)
_GEFOERDERT = re.compile(r"bundeseinkommensgrenze|einkommensgrenzen? beachten|"
                         r"(?:wbs|wohnberechtigungsschein)[\s\-]*(?:ist )?erforderlich", re.I)


def _bezug(text):
    m = _BEZUG.search(text)
    return (m.group(1) or m.group(2)) if m else None


def _zahlen(text):
    """Alle Flaechen und Eurobetraege der Seite, fuer den Abgleich mit dem Inserat."""
    def werte(muster):
        treffer = re.findall(muster, text)
        return sorted({float((a or b).replace(".", "").replace(",", "."))
                       for a, b in treffer if (a or b).strip(".,")})[:60]
    zahl = r"(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)"
    return {"flaechen": werte(zahl + r"\s*(?:m²|qm)()"),
            "betraege": werte(zahl + r"(?:,-)?\s*(?:€|EUR)|(?:€|EUR)\s*" + zahl)}


def passt_zur_seite(listing, werte):
    """False, wenn die verlinkte Seite offensichtlich eine andere Wohnung zeigt."""
    def fehlt(gesucht, vorhanden, spanne):
        gesucht = [g for g in gesucht if isinstance(g, (int, float))]
        return bool(gesucht and vorhanden) and not any(
            abs(g - v) <= spanne for g in gesucht for v in vorhanden)
    return not (fehlt([listing.get("size_qm")], werte.get("flaechen"), 1.5)
                or fehlt([listing.get("rent"), listing.get("rent_warm")], werte.get("betraege"), 1.5))


def ergaenze(listing, url):
    """Fuellt fehlende Angaben aus der Detailseite. True, wenn sich etwas aendert."""
    werte = lese(url)
    if not passt_zur_seite(listing, werte):
        # nichts von der fremden Seite uebernehmen, Link auf die Uebersicht
        listing.update(url=None, url_uebersicht=False)
        return True
    neu = False
    for feld in ("frei_ab", "wbs"):
        if werte.get(feld) and (feld == "frei_ab" and not listing.get(feld)
                                or feld == "wbs" and not listing.get(feld)):
            listing[feld] = werte[feld]
            neu = True
    if not listing.get("rent") and not listing.get("rent_warm"):
        neu = ergaenze_miete(listing, url)
    for feld in ("plz", "street", "moebliert"):
        # eine fremde PLZ nie mit der vorhandenen Strasse mischen
        if werte.get(feld) and not listing.get(feld) \
                and not (feld == "street" and listing.get("plz") not in (None, "", werte.get("plz"))):
            listing[feld] = werte[feld]
            neu = True
    return neu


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


def _zahl(s, deutsch=True):
    s = str(s or "").strip()
    if deutsch:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s) or None
    except ValueError:
        return None


def aus_schnittstelle(site):
    """Berliner Wohnungen aus der Schnittstelle, None wenn sie nicht antwortet."""
    antwort, fehler = abruf.fetch(SCHNITTSTELLEN[site])
    try:
        objekte = json.loads(json.loads(antwort)["data"])["objects"]
        return [{
            "title": o.get("title"), "url": o.get("url"), "plz": o.get("plz"),
            "street": f"{o.get('strasse') or ''} {o.get('hausnummer') or ''}".strip() or None,
            "district": o.get("regionaler_zusatz") or o.get("ort"),
            "rooms": _zahl(o.get("anzahl_zimmer"), deutsch=False),
            "size_qm": _zahl(o.get("wohnflaeche"), deutsch=False),
            "rent": _zahl(o.get("kaltmiete")), "rent_warm": _zahl(o.get("warmmiete")),
        } for o in objekte if o.get("ort") == "Berlin" and o.get("objektart") == "wohnung"]
    except Exception as e:
        print(f"     Schnittstelle unbrauchbar: {str(fehler or e)[:100]}")
        return None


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
