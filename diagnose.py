import json, re, signal, requests
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import abruf

def zahlen(html):
    s = BeautifulSoup(html or "", "html.parser")
    for t in s(["script", "style", "noscript"]):
        t.decompose()
    text = " ".join(s.get_text(" ").split())
    links = {}
    for a in s.find_all("a", href=True):
        u = urljoin(basis, a["href"])
        if re.search(r"miet|wohnung|angebot|vermiet|wohnungssuche|objekt", u + " " + a.get_text(" "), re.I):
            links.setdefault(u[:140], " ".join(a.get_text(" ").split())[:40])
    return {"len": len(text), "qm": len(re.findall(r"m²|\bqm\b|m2\b", text)), "eur": text.count("€"),
            "zimmer": len(re.findall(r"Zimmer", text)),
            "leer": (re.search(r".{0,80}(keine|derzeit nicht|momentan nicht|aktuell nicht).{0,100}(Angebot|Wohnung|Objekt|Immobili|Ergebnis|Treffer|verfügbar).{0,40}", text, re.I) or [""])[0],
            "links": list(links.items())[:14]}

class Zeit(Exception): pass
def alarm(*a): raise Zeit()
signal.signal(signal.SIGALRM, alarm)

cache = json.load(open("data/site_cache.json"))
urls = [u for u in json.load(open("sites.json")) if not (cache.get(u) or {}).get("inserate")]
urls += ["https://berolina.info/", "https://www.1892.de/", "https://stadtundland.de/", "https://heimstaden.com/de/"]
for u in urls:
    e = {"url": u}
    basis = u
    signal.alarm(75)
    try:
        r = requests.get(u, headers=abruf.HEADERS, timeout=(8, 20))
        basis = r.url
        e.update(status=r.status_code, ziel=r.url if r.url != u else None, statisch=zahlen(r.text))
    except Zeit:
        e["fehler"] = "Zeit"
    except Exception as x:
        e["fehler"] = type(x).__name__
    try:
        st = e.get("statisch") or {}
        if st.get("qm", 0) < 3:
            html, xhr = abruf.fetch_rendered(u)
            if html:
                e["browser"] = zahlen(html)
                e["browser"]["xhr"] = len(xhr)
    except Zeit:
        e["browser_fehler"] = "Zeit"
        abruf.browser_abschalten()
    except Exception as x:
        e["browser_fehler"] = type(x).__name__
    finally:
        signal.alarm(0)
    print("ERGEBNIS " + json.dumps(e, ensure_ascii=False), flush=True)
