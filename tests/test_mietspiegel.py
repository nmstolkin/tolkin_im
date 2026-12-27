import shutil
import subprocess
from pathlib import Path

import pytest

SKRIPT = """
const m = require('./mietspiegel.js'), ok = require('assert');
ok.strictEqual(m.mietvergleich(7.65, 95, 'bis 1918', 'mittel').urteil, 'etwa ortsüblich');
ok.strictEqual(m.mietvergleich(20, 95, 'bis 1918', 'mittel').urteil, 'über der Spanne');
ok.strictEqual(m.mietvergleich(7, 70, 'bis 1918', 'mittel'), null);
ok.deepStrictEqual(m.mieten({rent: 2000, size_qm: 100}), {kalt: 2000, warm: 2300, kaltCa: false, warmCa: true, qm: 100});
ok.strictEqual(m.mieten({rent: 2980, rent_warm: 2980, size_qm: 149}).warm, null);
ok.strictEqual(m.mieten({rent_warm: 2300, size_qm: 100}).kalt, 2000);
ok.strictEqual(m.baujahrAusTitel('Schöner Altbau').klasse, 'bis 1918');
for (const [klasse, lagen] of Object.entries(m.MS_BAUJAHRE))
  for (const zeilen of lagen) for (const [, u, mi, o] of zeilen) ok(u < mi && mi < o, klasse);
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node fehlt")
def test_mietspiegel():
    subprocess.run(["node", "-e", SKRIPT], cwd=Path(__file__).parent.parent, check=True)
