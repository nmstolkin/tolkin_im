// Berliner Mietspiegel 2026, Nettokaltmiete in Euro je m², nur Wohnungen ab 80 m².
// Zeilen: [ab m², unterer Wert, Mittelwert, oberer Wert]; Lagen: einfach, mittel, gut.
// Abgeschrieben von mietspiegelrechner-berlin.de/mietspiegel-tabelle (Stichproben
// mit mietspiegel.berlin.de verglichen).
const MS_BAUJAHRE = {
  'bis 1918': [
    [[80,5.91,7.56,10.76],[85,5.52,7.19,10.99],[120,5.38,6.48,11.24]],
    [[80,6.66,8.27,11.73],[90,5.95,7.65,11.52],[100,5.95,7.87,12.63],[105,5.48,7.29,11.43],[120,5.75,7.56,11.21]],
    [[80,6.75,8.80,12.17],[90,6.60,8.45,12.99],[110,6.30,8.84,13.24]]],
  '1919 bis 1949': [[[80,5.78,6.99,9.12]], [[80,5.90,7.30,9.55]], [[80,6.37,8.11,11.93]]],
  '1950 bis 1964': [[[80,5.77,6.63,8.00]], [[80,5.90,7.08,9.25]], [[80,6.07,7.56,10.92],[90,7.49,10.00,12.78]]],
  '1965 bis 1972': [[[80,5.54,6.35,7.55],[85,5.45,6.05,6.97]], [[80,5.77,6.65,8.74]], [[80,6.07,7.56,10.92],[90,7.49,10.00,12.78]]],
  '1973 bis 1985 West': [[[80,6.18,7.26,8.43],[90,5.72,6.86,8.76]], [[80,6.65,8.09,10.30],[85,6.79,8.35,10.70]], [[80,7.12,9.42,12.41],[85,7.98,10.39,13.80]]],
  '1986 bis 1990 West': [[[80,7.10,8.63,10.04],[85,5.72,8.47,9.86],[95,6.60,8.75,10.81]], [[80,7.18,9.22,11.31],[105,7.87,9.80,11.58]], [[80,8.40,10.63,13.96],[105,8.82,12.15,16.10],[125,8.07,12.90,16.77]]],
  '1973 bis 1990 Ost': [[[80,5.20,5.77,6.36],[100,5.11,5.60,6.00]], [[80,5.30,5.89,6.63]], [[80,5.51,6.18,7.23],[85,5.26,6.31,9.65]]],
  '1991 bis 2001': [[[80,7.10,8.63,10.04],[85,5.72,8.47,9.86],[95,6.60,8.75,10.81]], [[80,7.91,9.38,10.92],[105,7.87,9.80,11.58]], [[80,8.40,10.63,13.96],[105,8.82,12.15,16.10],[125,8.07,12.90,16.77]]],
  '2002 bis 2009': [[[80,7.10,8.63,10.04],[85,5.72,8.47,9.86],[95,6.60,8.75,10.81]], [[80,6.89,10.61,15.04]], [[80,7.88,11.85,16.83],[105,8.82,12.15,16.10],[125,8.07,12.90,16.77]]],
  '2010 bis 2015': [[[80,7.50,10.38,15.91]], [[80,8.78,11.39,15.64],[95,9.88,12.54,18.79]], [[80,9.99,15.37,17.65],[85,8.89,13.69,19.16],[110,11.26,15.15,17.82]]],
  '2016 bis 2019': [[[80,9.79,12.77,18.19]], [[80,10.24,14.42,17.68],[95,9.24,13.18,20.88]], [[80,12.45,18.94,23.43],[85,10.91,17.47,21.00]]],
  '2020 bis 2024': [[[80,9.11,14.11,19.28]], [[80,12.48,17.33,22.40],[95,11.79,15.15,21.02]], [[80,11.25,19.54,26.69],[85,10.28,18.42,23.49]]],
};
const MS_LAGEN = ['einfach', 'mittel', 'gut'];
const MS_NK_PRO_QM = 3.0;   // wie NEBENKOSTEN_PRO_QM in kriterien.py

// Kalt- und Warmmiete; was das Inserat nicht nennt, wird mit den Nebenkosten geschätzt.
function mieten(m){
  const qm = m.size_qm > 0 ? m.size_qm : null;
  let kalt = m.rent || null, warm = m.rent_warm || null;
  // Warm nicht über kalt: Angabe unbrauchbar, dann lieber nichts als eine Schätzung
  const unklar = !!(kalt && warm && warm <= kalt);
  if(unklar) warm = null;
  let kaltCa = false, warmCa = false;
  if(!kalt && warm){
    const k = m.rent_kalt_geschaetzt || (qm ? Math.round(warm - qm * MS_NK_PRO_QM) : null);
    if(k > 0){ kalt = k; kaltCa = true; }
  }
  if(!warm && !unklar && kalt && qm){ warm = Math.round(kalt + qm * MS_NK_PRO_QM); warmCa = true; }
  return {kalt, warm, kaltCa, warmCa, qm};
}

function baujahrKlasse(jahr){
  const grenzen = [[1918,'bis 1918'],[1949,'1919 bis 1949'],[1964,'1950 bis 1964'],[1972,'1965 bis 1972']];
  const g = grenzen.find(([bis]) => jahr <= bis);
  if(g) return g[1];
  if(jahr <= 1990) return null;              // West oder Ost: nicht erratbar
  return jahr <= 2001 ? '1991 bis 2001' : jahr <= 2009 ? '2002 bis 2009' : jahr <= 2015 ? '2010 bis 2015'
    : jahr <= 2019 ? '2016 bis 2019' : jahr <= 2024 ? '2020 bis 2024' : null;
}

// Was lässt sich aus dem Titel über das Baujahr sagen?
function baujahrAusTitel(titel){
  const t = String(titel || '');
  const j = t.match(/(?:baujahr|bj\.?)\s*:?\s*((?:18|19|20)\d\d)/i);
  if(j) return {klasse: baujahrKlasse(+j[1]), grund: 'Baujahr ' + j[1] + ' laut Titel'};
  if(/altbau/i.test(t)) return {klasse: 'bis 1918', grund: 'wegen „Altbau“ im Titel angenommen'};
  return {klasse: null, grund: ''};
}

function mietvergleich(kaltProQm, qm, klasse, lage){
  const zeilen = (MS_BAUJAHRE[klasse] || [])[MS_LAGEN.indexOf(lage)];
  if(!zeilen || !(qm >= 80) || !kaltProQm) return null;
  const [, unten, mitte, oben] = zeilen.filter(z => qm >= z[0]).pop();
  const prozent = Math.round((kaltProQm / mitte - 1) * 100);
  const urteil = kaltProQm < unten ? 'unter dem üblichen Bereich'
    : kaltProQm <= mitte * 1.1 ? 'etwa ortsüblich'
    : kaltProQm <= oben ? `${prozent} % über dem Mittelwert, noch in der Spanne`
    : 'über der Spanne';
  return {unten, mitte, oben, prozent, urteil};
}

if(typeof module !== 'undefined') module.exports = {MS_BAUJAHRE, mieten, baujahrKlasse, baujahrAusTitel, mietvergleich};
