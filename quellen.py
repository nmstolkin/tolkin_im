"""Trefferbilanz je Quelle: jede Wohnung, die je passend oder knapp daneben war.

Die App bewertet die Eintraege mit den aktuellen Kriterien und bildet daraus
die Rangliste. data.json allein reicht dafuer nicht, weil knapp verfehlte
Inserate dort nach 14 Tagen verschwinden."""
import re

import kriterien
import util

DATEI = "data/quellen_bilanz.json"


def _schluessel(m):
    titel = " ".join(re.sub(r"[^\w]+", " ", str(m.get("title") or "").lower()).split())
    zahl = kriterien._num
    return f"{titel[:40]}|{round(zahl(m.get('size_qm')) or 0)}|{zahl(m.get('rooms')) or 0:g}"


def _gleiche(a, b):
    """Gleiche Zimmer und Flaeche, Miete passt: dieselbe Wohnung unter anderem Titel."""
    return a[0] == b[0] and bool(a[1]) and bool(b[1]) and abs(a[1] - b[1]) < 1 \
        and (not a[2] or not b[2] or abs(a[2] - b[2]) <= 25)


def _taugt(m):
    return not (m.get("miss_reason") == "lage_unklar"   # Lage nie bestaetigt
                or kriterien.ausserhalb_berlins(m)
                or kriterien.looks_commercial(m) or kriterien.looks_furnished(m)
                or kriterien.looks_temporary(m) or kriterien.looks_shared(m))


def ergaenze(bilanz, eintraege):
    """Traegt Inserate ein; dieselbe Wohnung zaehlt je Quelle nur einmal."""
    for m in eintraege:
        name = m.get("source_name")
        if not name or not _taugt(m):
            continue
        quelle = bilanz.setdefault(name, {"url": m.get("site_url"), "wohnungen": {}})
        miete, _ = kriterien.effektive_kaltmiete(m)
        neu = [kriterien._num(m.get("rooms")), kriterien._num(m.get("size_qm")),
               round(miete) if miete else None, str(m.get("found_at") or "")[:10],
               str(m.get("title") or "")[:80]]
        wohnungen = quelle["wohnungen"]
        schluessel = _schluessel(m)
        if schluessel not in wohnungen:
            schluessel = next((k for k, w in wohnungen.items() if _gleiche(w, neu)), schluessel)
        alt = wohnungen.get(schluessel)
        if alt:
            neu[2] = neu[2] or alt[2]
            neu[3] = max(neu[3], alt[3])
        wohnungen[schluessel] = neu
    return bilanz


def speichern(eintraege):
    util.save_json(DATEI, ergaenze(util.load_json(DATEI, {}), eintraege))
