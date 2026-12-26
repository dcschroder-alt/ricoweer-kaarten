"""Grafieken van de komende 24 uur tot en met 10 dagen voor de site, uit de uren die al berekend zijn.

Temperatuur, kans op neerslag, zon en wind per uur (Randstad), geschaald naar
dezelfde dagcijfers als de tekst en de dagstrook. Geen nieuwe weerdata.
"""
from datetime import datetime, timedelta
from pathlib import Path

from cijfers import daglengte, finite, gelijk, heel
from pluimen import B, INKT, KORT, LIJN, ZACHT, Doek
from uren import G, K, T, W, Z, _zomer, geschaald
from weer_detail import bft

TERMIJNEN = (24, 48, 72, 120, 168, 240)
L = R = 8                      # smalle marges: er zijn geen getallen langs de as
ROOD, BLAUW, GEEL, NACHT = '#c8102e', '#2f8fd0', '#f5b921', '#e6ebf3'


def verzamel(manifest, n=24, nu=None):
    """n + 1 tijdstippen vanaf het volgende hele uur, of [] als er iets ontbreekt."""
    nu = nu or datetime.fromisoformat(manifest['publishedAt'])
    start = nu.replace(tzinfo=None, minute=0, second=0, microsecond=0) + timedelta(hours=1 if nu.minute > 20 else 0)
    uren, uit = geschaald(gelijk(manifest)), []
    for i in range(n + 1):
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
    n = len(rij) - 1
    d = Doek(list(range(n)))
    stap = (B - L - R) / n
    lang = n >= 120                                # per dag een hoogste en laagste getal
    om, blok = (24, 24) if lang else (3, 3) if n == 24 else (6, 6)       # afstand tussen de getallen in uren
    spleet, groot = (1, 20) if n == 24 else (.5, 18) if n == 48 else (.25, 16) if n == 72 else (0, 18 if n < 240 else 16)
    x = lambda i: L + i * stap
    boven, hoog = 70, 118
    onder_regen, h_regen, h_zon = boven + hoog + 118, 64, 40
    onder_zon = onder_regen + 34 + h_zon
    w = 50 if lang else 74
    einde = onder_zon + w + 34
    # Nacht iets donkerder, in halve uren zodat de overgang klopt.
    for i in range(2 * n):
        t = rij[0][0] + timedelta(minutes=30 * i + 15)
        if not is_dag(t):
            d.rect(L + i * stap / 2, 30, stap / 2 + .3, onder_zon - 30, NACHT)
    drie = [i for i, (t, _) in enumerate(rij) if t.hour % om == 0]
    for i in drie:
        t = rij[i][0]
        sterk = t.hour == 0
        d.uit.append(f'<line x1="{x(i):.1f}" x2="{x(i):.1f}" y1="30" y2="{onder_zon}" stroke="{"#9fb0bf" if sterk else LIJN}" stroke-width="{1.4 if sterk else 1}"/>')
        if not lang and (n < 72 or t.hour % 12 == 0):
            d.tekst(min(max(x(i), L + 6), B - R - 6), onder_zon + 21, t.hour, 17, INKT, 700 if sterk else 400, 'middle')
    # Dagnamen boven het vlak.
    delen, vorige = [], 0
    for i, (t, _) in enumerate(rij[1:], 1):
        if t.hour == 0:
            delen.append((vorige, i, rij[vorige][0])); vorige = i
    delen.append((vorige, n, rij[vorige][0]))
    vol = 'maandag dinsdag woensdag donderdag vrijdag zaterdag zondag'.split()
    for a, b, t in delen:
        if lang:
            if b - a >= 14:
                d.tekst((x(a) + x(b)) / 2, 22, f'{KORT[t.weekday()]} {t.day}', 17 if n < 240 else 14, INKT, 700, 'middle')
        elif (b - a) * stap >= 82:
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
    if lang:
        for a, b, _ in delen:
            if b - a < 14:
                continue
            # Midden in de dagkolom, boven en onder de lijn: zo botsen getallen nooit.
            dag, m = temps[a:b], (x(a) + x(b)) / 2
            dicht = [temps[i] for i in range(a, b) if abs(x(i) - m) <= 18]
            d.halo(m, min(y(max(dicht)), y(max(dag)) + 14) - 9, f'{heel(max(dag))}°', groot, ROOD)
            d.halo(m, max(y(min(dicht)), y(min(dag)) - 14) + 20, f'{heel(min(dag))}°', groot, '#126b9e')
    for i in [] if lang else drie:
        if 14 < x(i) - L < B - L - R - 12:
            d.uit.append(f'<circle cx="{x(i):.1f}" cy="{y(temps[i]):.1f}" r="3.5" fill="{ROOD}"/>')
            d.halo(x(i), y(temps[i]) - 12, f'{heel(temps[i])}°', groot, INKT)
    # Kans op neerslag; hoort bij het uur vóór het tijdstip.
    kop = lambda yy, t: d.tekst(L + 4, yy, t, 16, INKT, 700, 'start', ' stroke="#ffffff" stroke-width="3" stroke-linejoin="round" paint-order="stroke"')
    kop(50, 'Temperatuur')
    kansen = [rij[i + 1][1][K] if finite(rij[i + 1][1][K]) else 0 for i in range(n)]
    kop(onder_regen - h_regen - 26, 'Kans op neerslag')
    d.uit.append(f'<line x1="{L}" x2="{B - R}" y1="{onder_regen}" y2="{onder_regen}" stroke="#b9c4cd"/>')
    for i, k in enumerate(kansen):
        if k < 3:
            continue
        d.rect(x(i) + spleet, onder_regen - h_regen * k / 100, stap - 2 * spleet, h_regen * k / 100, BLAUW, 2)
    # Eén getal per blok van drie uur, alleen als de kans telt.
    for a, b in [(p, q) for p, q, _ in delen if q - p >= 14] if lang else [(p, min(n, p + blok)) for p in range(0, n, blok)]:
        k = max(kansen[a:b])
        if k >= 15:
            d.halo((x(a) + x(b)) / 2, onder_regen - h_regen * k / 100 - 6, f'{5 * heel(k / 5)}%', 16 if n < 72 else 14, '#1b5f8f')
    # Zon als deel van het uur
    zon = [rij[i + 1][1][Z] if finite(rij[i + 1][1][Z]) else 0 for i in range(n)]
    kop(onder_zon - h_zon - 6, 'Zon')
    d.uit.append(f'<line x1="{L}" x2="{B - R}" y1="{onder_zon}" y2="{onder_zon}" stroke="#b9c4cd"/>')
    for i, z in enumerate(zon):
        if z >= .03:
            d.rect(x(i) + spleet, onder_zon - h_zon * min(1, z), stap - 2 * spleet, h_zon * min(1, z), GEEL, 2)
    # Wind per drie uur in Beaufort
    winden = [u[W] for _, u in rij]
    if all(finite(v) for v in winden):
        d.tekst(L + 4, onder_zon + w - 24, 'Hoogste wind per dag in Beaufort' if lang else 'Wind in Beaufort', 16, INKT, 700)
        for a, b, _ in delen if lang else []:
            if b - a >= 14:
                d.tekst((x(a) + x(b)) / 2, onder_zon + w, bft(max(winden[a:b])), 18, INKT, 700, 'middle')
        for i in drie:
            if i < n and not lang:
                d.tekst(max(x(i), L + 6), onder_zon + w, bft(winden[i]), 18, INKT, 700, 'middle')
    stoot = max((u[G] for _, u in rij[1:] if finite(u[G])), default=0)
    if stoot >= 50:
        d.tekst(L + 4, onder_zon + w + 26, f'Windstoten tot ongeveer {5 * heel(stoot / 5)} km/u', 16, ZACHT)
    else:
        einde -= 24
    return f'<svg width="{B}" height="{einde}" viewBox="0 0 {B} {einde}">{"".join(d.uit)}</svg>'


def pagina(rij):
    return (f'<!doctype html><html lang="nl"><meta charset="utf-8"><style>*{{box-sizing:border-box}}body{{margin:0;background:#eee9e1;font-family:"Liberation Sans",Arial,Helvetica,sans-serif;color:{INKT}}}'
            '#p{width:512px;padding:16px;background:#ffffff}svg{display:block;font-family:inherit}</style>'
            f'<div id="p">{teken(rij)}</div></html>')


async def maak_dagbeeld(uit, manifest, executable_path=None):
    """24 uur is nodig; 48 en 72 uur vervallen als daarvoor uren ontbreken."""
    from playwright.async_api import async_playwright
    reeksen = {n: r for n in TERMIJNEN if (r := verzamel(manifest, n))}
    if 24 not in reeksen:
        raise ValueError('Uurgegevens voor 24 uur onvolledig')
    beelden = {}
    async with async_playwright() as p:
        browser = await p.chromium.launch(**({'executable_path': executable_path} if executable_path else {}))
        try:
            page = await browser.new_page(viewport={'width': 512, 'height': 700}, device_scale_factor=2, java_script_enabled=False)
            for n, rij in reeksen.items():
                await page.set_content(pagina(rij), wait_until='load', timeout=6000)
                beelden[n] = await page.locator('#p').screenshot(type='png', animations='disabled', timeout=8000)
                if len(beelden[n]) < 15000:
                    raise ValueError(f'Grafiek {n} uur lijkt leeg')
        finally:
            await browser.close()
    for n, beeld in beelden.items():
        (Path(uit) / f'dag{n}.png').write_bytes(beeld)
        print(f'Grafiek {n} uur: {len(beeld)} bytes', flush=True)
    return {**manifest, 'uurgrafiek': {str(n): [r[0][0].isoformat(), r[-1][0].isoformat()] for n, r in reeksen.items()},
            'assets': {**manifest.get('assets', {}), **{f'dag{n}': f'dag{n}.png' for n in beelden}}}
