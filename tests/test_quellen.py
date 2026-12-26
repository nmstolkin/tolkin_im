import quellen


def _m(**kw):
    m = {"source_name": "x.de", "site_url": "https://x.de/", "title": "Altbau in Mitte",
         "rooms": 4, "size_qm": 100, "rent": None, "found_at": "2026-10-01T10:00:00"}
    m.update(kw)
    return m


def test_dieselbe_wohnung_zaehlt_einmal_und_behaelt_die_miete():
    b = quellen.ergaenze({}, [_m(rent=2000), _m(found_at="2026-11-01T10:00:00")])
    (w,) = b["x.de"]["wohnungen"].values()
    assert w[2] == 2000 and w[3] == "2026-11-01"


def test_gewerbe_und_unklare_lage_zaehlen_nicht():
    assert quellen.ergaenze({}, [_m(title="Teilgewerbe am Ufer"), _m(miss_reason="lage_unklar")]) == {}


def test_anderer_titel_gleiche_eckdaten_ist_dieselbe_wohnung():
    b = quellen.ergaenze({}, [_m(rent=2001, size_qm=122), _m(title="Neubau-DG", rent=2001, size_qm=122.0),
                              _m(title="Andere", rent=2400, size_qm=122)])
    assert len(b["x.de"]["wohnungen"]) == 2
