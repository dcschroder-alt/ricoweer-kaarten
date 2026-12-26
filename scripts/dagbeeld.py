"""Grafiek van de komende 24 uur voor de site, uit de uren die al berekend zijn.

Temperatuur, kans op neerslag, zon en wind per uur (Randstad), geschaald naar
dezelfde dagcijfers als de tekst en de dagstrook. Geen nieuwe weerdata.
"""
from datetime import datetime, timedelta
from pathlib import Path

from cijfers import daglengte, finite, gelijk, heel
from pluimen import B, INKT, LIJN, ZACHT, Doek
from uren import G, K, T, W, Z, _zomer, geschaald
from weer_detail import bft

NAAM = 'dag24.png'
L = R = 8                      # smalle marges: er zijn geen getallen langs de as
ROOD, BLAUW, GEEL, NACHT = '#c8102e', '#2f8fd0', '#f5b921', '#e6ebf3'


def verzamel(manifest, nu=None):
    """25 tijdstippen vanaf het volgende hele uur, of [] als er iets ontbreekt."""
    nu = nu or datetime.fromisoformat(manifest['publishedAt'])
    start = nu.replace(tzinfo=None, minute=0, second=0, microsecond=0) + timedelta(hours=1 if nu.minute > 20 else 0)
    uren, uit = geschaald(gelijk(manifest)), []
    for i in range(25):
        t = start + timedelta(hours=i)
        u = uren.get(t.isoformat(timespec='minutes'))
        if not u:
            return []
        uit.append((t, u))
    return uit


def is_dag(t):
    midden, half = 13.67 if _zomer(t) else 12.67, daglengte(t.date()) / 2
    return midden - half <= t.hour + t.minute / 60 <= midden + half


def teken(rij):
    d = Doek(list(range(24)))
    stap = (B - L - R) / 24
    x = lambda i: L + i * stap
    boven, hoog = 70, 118
    onder_regen, h_regen, h_zon = boven + hoog + 118, 64, 40
    onder_zon = onder_regen + 34 + h_zon
    einde = onder_zon + 108
    # Nacht iets donkerder, in halve uren zodat de overgang klopt.
    for i in range(48):
        t = rij[0][0] + timedelta(minutes=30 * i + 15)
        if not is_dag(t):
            d.rect(L + i * stap / 2, 30, stap / 2 + .3, onder_zon - 30, NACHT)
    drie = [i for i, (t, _) in enumerate(rij) if t.hour % 3 == 0]
    for i in drie:
        t = rij[i][0]
        sterk = t.hour == 0
        d.uit.append(f'<line x1="{x(i):.1f}" x2="{x(i):.1f}" y1="30" y2="{onder_zon}" stroke="{"#9fb0bf" if sterk else LIJN}" stroke-width="{1.4 if sterk else 1}"/>')
        d.tekst(min(max(x(i), L + 6), B - R - 4), onder_zon + 21, t.hour, 17, INKT, 700 if sterk else 400, 'middle')
    # Dagnamen boven het vlak.
    delen, vorige = [], 0
    for i, (t, _) in enumerate(rij[1:], 1):
        if t.hour == 0:
            delen.append((vorige, i, rij[vorige][0])); vorige = i
    delen.append((vorige, 24, rij[vorige][0]))
    vol = 'maandag dinsdag woensdag donderdag vrijdag zaterdag zondag'.split()
    for a, b, t in delen:
        if b - a >= 4:
            d.tekst((x(a) + x(b)) / 2, 22, vol[t.weekday()], 17, INKT, 700, 'middle')
    # Temperatuur
    temps = [u[T] for _, u in rij]
    lo, hi = min(temps), max(temps)
    span = max(hi - lo, 4)
    mid = (hi + lo) / 2
    y = lambda v: boven + hoog / 2 - (v - mid) / span * (hoog - 34)
    punten = [(x(i), y(v)) for i, v in enumerate(temps)]
    lijn = 'M' + ' L'.join(f'{a:.1f},{b:.1f}' for a, b in punten)
    if lo < 0 < hi:
        d.uit.append(f'<line x1="{L}" x2="{B - R}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="{BLAUW}" stroke-dasharray="4 4"/>')
    d.uit.append(f'<path d="{lijn}" fill="none" stroke="{ROOD}" stroke-width="3.5" stroke-linejoin="round" stroke-linecap="round"/>')
    for i in drie:
        if 0 < i < 24:
            d.uit.append(f'<circle cx="{x(i):.1f}" cy="{y(temps[i]):.1f}" r="3.5" fill="{ROOD}"/>')
            d.halo(x(i), y(temps[i]) - 12, f'{heel(temps[i])}°', 20, INKT)
    # Kans op neerslag; hoort bij het uur vóór het tijdstip.
    kop = lambda yy, t: d.tekst(L + 4, yy, t, 16, INKT, 700, 'start', ' stroke="#ffffff" stroke-width="3" stroke-linejoin="round" paint-order="stroke"')
    kop(50, 'Temperatuur')
    kansen = [rij[i + 1][1][K] if finite(rij[i + 1][1][K]) else 0 for i in range(24)]
    kop(onder_regen - h_regen - 26, 'Kans op neerslag')
    d.uit.append(f'<line x1="{L}" x2="{B - R}" y1="{onder_regen}" y2="{onder_regen}" stroke="#b9c4cd"/>')
    for i, k in enumerate(kansen):
        if k < 3:
            continue
        d.rect(x(i) + 1, onder_regen - h_regen * k / 100, stap - 2, h_regen * k / 100, BLAUW, 2)
    # Eén getal per blok van drie uur, alleen als de kans telt.
    for a in range(0, 24, 3):
        k = max(kansen[a:a + 3])
        if k >= 15:
            d.halo(x(a) + 1.5 * stap, onder_regen - h_regen * k / 100 - 6, f'{5 * heel(k / 5)}%', 16, '#1b5f8f')
    # Zon als deel van het uur
    zon = [rij[i + 1][1][Z] if finite(rij[i + 1][1][Z]) else 0 for i in range(24)]
    kop(onder_zon - h_zon - 6, 'Zon')
    d.uit.append(f'<line x1="{L}" x2="{B - R}" y1="{onder_zon}" y2="{onder_zon}" stroke="#b9c4cd"/>')
    for i, z in enumerate(zon):
        if z >= .03:
            d.rect(x(i) + 1, onder_zon - h_zon * min(1, z), stap - 2, h_zon * min(1, z), GEEL, 2)
    # Wind per drie uur in Beaufort
    winden = [u[W] for _, u in rij]
    if all(finite(v) for v in winden):
        d.tekst(L + 4, onder_zon + 50, 'Wind in Beaufort', 16, INKT, 700)
        for i in drie:
            if i < 24:
                d.tekst(max(x(i), L + 6), onder_zon + 74, bft(winden[i]), 18, INKT, 700, 'middle')
    stoot = max((u[G] for _, u in rij[1:] if finite(u[G])), default=0)
    if stoot >= 50:
        d.tekst(L + 4, onder_zon + 100, f'Windstoten tot ongeveer {5 * heel(stoot / 5)} km/u', 16, ZACHT)
    else:
        einde -= 24
    return f'<svg width="{B}" height="{einde}" viewBox="0 0 {B} {einde}">{"".join(d.uit)}</svg>'


def pagina(rij):
    return (f'<!doctype html><html lang="nl"><meta charset="utf-8"><style>*{{box-sizing:border-box}}body{{margin:0;background:#eee9e1;font-family:"Liberation Sans",Arial,Helvetica,sans-serif;color:{INKT}}}'
            '#p{width:512px;padding:16px;background:#ffffff}svg{display:block;font-family:inherit}</style>'
            f'<div id="p">{teken(rij)}</div></html>')


async def maak_dagbeeld(uit, manifest, executable_path=None):
    from playwright.async_api import async_playwright
    rij = verzamel(manifest)
    if not rij:
        raise ValueError('Uurgegevens voor 24 uur onvolledig')
    async with async_playwright() as p:
        browser = await p.chromium.launch(**({'executable_path': executable_path} if executable_path else {}))
        try:
            page = await browser.new_page(viewport={'width': 512, 'height': 700}, device_scale_factor=2, java_script_enabled=False)
            await page.set_content(pagina(rij), wait_until='load', timeout=6000)
            beeld = await page.locator('#p').screenshot(type='png', animations='disabled', timeout=8000)
        finally:
            await browser.close()
    if len(beeld) < 15000:
        raise ValueError('Dagbeeld lijkt leeg')
    (Path(uit) / NAAM).write_bytes(beeld)
    print(f'Grafiek 24 uur: {len(beeld)} bytes', flush=True)
    return {**manifest, 'dag24': [rij[0][0].isoformat(), rij[-1][0].isoformat()], 'assets': {**manifest.get('assets', {}), 'dag24': NAAM}}
