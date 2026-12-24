import pytest

import kriterien as k


@pytest.mark.parametrize("ort", ["Finkenkrug", "Falkensee-Finkenkrug", "Teltow", "Kleinmachnow"])
def test_umland_ist_nicht_berlin(ort):
    assert k.ausserhalb_berlins({"district": ort}) == "lage"


@pytest.mark.parametrize("ort", ["Blankenfelde", "Falkenberg", "Buch", "Schöneberg", "Mitte"])
def test_berliner_ortsteile_bleiben(ort):
    assert k.ausserhalb_berlins({"district": ort}) is None
