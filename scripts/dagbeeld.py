"""Grafiek van de komende zeven dagen voor de site, uit de uren die al berekend zijn.

Temperatuur, kans op neerslag, zon en wind per uur (Randstad), geschaald naar
dezelfde dagcijfers als de tekst en de dagstrook. Geen nieuwe weerdata.
"""
from datetime import datetime, timedelta
from pathlib import Path

from cijfers import daglengte, finite, gelijk, heel, symboolcode, valid
from pluimen import B, INKT, KORT, LIJN, ZACHT, Doek
from symbolen import SVG, VERLOPEN, nachtsvg
from uren import G, K, T, W, Z, _zomer, beste_moment, geschaald
from weer_detail import bft

TERMIJNEN = (168, 144, 120)    # zeven hele dagen, zoals het weerbericht; minder als er uren ontbreken
L = R = 8                      # smalle marges: er zijn geen getallen langs de as
ROOD, BLAUW, GEEL, NACHT, GROEN = '#c8102e', '#2f8fd0', '#f5b921', '#e6ebf3', '#3f8f4f'


def verzamel(manifest, n=120):
    """(rij, beste): n + 1 uren vanaf middernacht van de eerste dag, of None."""
    m = gelijk(manifest)
    nu, dagen, uren = datetime.fromisoformat(manifest['publishedAt']), valid(m.get('days', [])), geschaald(m)
    if not dagen:
        return None
    start, rij = datetime.combine(dagen[0]['d'], datetime.min.time()), []
    for i in range(n + 1):
        t = start + timedelta(hours=i)
        u = uren.get(t.isoformat(timespec='minutes'))
        if not u and t.hour == 2 and rij:
            u = rij[-1][1]  # het uur dat bij het ingaan van de zomertijd wegvalt
        if not u:
            return None
        rij.append((t, u))
    beste = [beste_moment(uren, d, nu.hour + 1 if d == nu.date() else 8) or (False if d == nu.date() else None) for d in (start.date() + timedelta(days=i) for i in range(n // 24))]
    return rij, beste


# Kleur van de temperatuurlijn: blauw bij kou, groen bij zacht weer, geel en rood bij warmte.
TEMPKLEUR = ((-10, '#4b3fb0'), (-2, '#2b5fd0'), (3, '#2494d6'), (8, '#23a39a'), (13, '#7fae2e'), (18, '#e3a514'), (24, '#ea6a1c'), (30, '#d0202a'), (36, '#8e0f3a'))


def tempverloop(y):
    van, tot = TEMPKLEUR[-1][0], TEMPKLEUR[0][0]
    stops = ''.join(f'<stop offset="{(van - t) / (van - tot):.3f}" stop-color="{k}"/>' for t, k in reversed(TEMPKLEUR))
    return f'<linearGradient id="tl" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="{y(van):.1f}" y2="{y(tot):.1f}">{stops}</linearGradient>'


def is_dag(t):
    midden, half = 13.67 if _zomer(t) else 12.67, daglengte(t.date()) / 2
    return midden - half <= t.hour + t.minute / 60 <= midden + half


def vloeiend(xs, ys, keer=4):
    """Zachte lijn: kleine uurhobbels gladstrijken en met bogen verbinden.
    Alleen voor het oog; de getallen komen uit de echte dagcijfers."""
    for _ in range(keer):
        ys = [ys[0]] + [(ys[i - 1] + 2 * ys[i] + ys[i + 1]) / 4 for i in range(1, len(ys) - 1)] + [ys[-1]]
    pad = f'M{xs[0]:.1f},{ys[0]:.1f}'
    for i in range(len(xs) - 1):
        h, j = max(0, i - 1), min(len(xs) - 1, i + 2)
        pad += (f' C{xs[i] + (xs[i + 1] - xs[h]) / 6:.1f},{ys[i] + (ys[i + 1] - ys[h]) / 6:.1f}'
                f' {xs[i + 1] - (xs[j] - xs[i]) / 6:.1f},{ys[i + 1] - (ys[j] - ys[i]) / 6:.1f} {xs[i + 1]:.1f},{ys[i + 1]:.1f}')
    return pad


STREEK = ('N', 'NO', 'O', 'ZO', 'Z', 'ZW', 'W', 'NW')


def teken(rij, beste=(), symbolen=(), richting=None):
    n = len(rij) - 1
    d = Doek(list(range(n)))
    zeven = n > 144                                # smallere kolommen: iets kleinere tekst en symbolen
    stap = (B - L - R) / n
    lang = n >= 120                                # per dag een hoogste en laagste getal
    om, blok = (24, 24) if lang else (3, 3) if n == 24 else (6, 6)       # afstand tussen de getallen in uren
    spleet, groot = (1, 20) if n == 24 else (.5, 18) if n == 48 else (.25, 16) if n == 72 else (0, 18 if n < 240 else 16)
    x = lambda i: L + i * stap
    # Compact: zon als strook onder de neerslag, wind op een regel.
    boven, hoog = 56, 86
    onder_regen, h_regen, h_zon = 224, 40, 11
    onder_zon = onder_regen + 4 + h_zon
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
    kopvan = len(d.uit)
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
    # Symbolen: overdag midden in de dagkolom, de nacht kleiner op de grens tussen twee dagen.
    plaatjes = []
    if symbolen:
        for uur, code, nacht in symbolen:
            m = (21 if zeven else 27) if nacht else (36 if zeven else 42)
            plaatjes.append(f'<svg x="{x(uur) - m / 2:.1f}" y="{30 + (42 - m) / 2:.1f}" width="{m}" height="{m}" viewBox="0 0 64 64" fill="none">{nachtsvg(code, (rij[0][0] + timedelta(hours=uur - 24)).date()) if nacht else SVG[code]}</svg>')
    dagkop = d.uit[kopvan:]
    del d.uit[kopvan:]
    # Temperatuur
    temps = [u[T] for _, u in rij]
    lo, hi = min(temps), max(temps)
    span = max(hi - lo, 4)
    mid = (hi + lo) / 2
    zak, ruim = (6, 40) if lang else (0, 36)       # ruimte onder het woord Temperatuur
    y = lambda v: boven + zak + hoog / 2 - (v - mid) / span * (hoog - ruim)
    punten = [(x(i), y(v)) for i, v in enumerate(temps)]
    lijn = vloeiend([a for a, _ in punten], [b for _, b in punten])
    if lo < 0 < hi:
        d.uit.append(f'<line x1="{L}" x2="{B - R}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="{BLAUW}" stroke-dasharray="4 4"/>')
    d.uit.append(f'{tempverloop(y)}<path d="{lijn}" fill="none" stroke="url(#tl)" stroke-width="4.5" stroke-linejoin="round" stroke-linecap="round"/>')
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
    kop(onder_regen - h_regen - 20, 'Kans op neerslag')
    d.uit.append(f'<line x1="{L}" x2="{B - R}" y1="{onder_regen}" y2="{onder_regen}" stroke="#b9c4cd"/>')
    for i, k in enumerate(kansen):
        if k < 3:
            continue
        d.rect(x(i) + spleet, onder_regen - h_regen * k / 100, stap - 2 * spleet, h_regen * k / 100, BLAUW, 2)
    # Eén getal per blok van drie uur, alleen als de kans telt.
    for a, b in [(p, q) for p, q, _ in delen if q - p >= 14] if lang else [(p, min(n, p + blok)) for p in range(0, n, blok)]:
        k = max(kansen[a:b])
        if k >= 15:
            # Bij de hoogste balk, maar binnen het eigen vak.
            top = a + kansen[a:b].index(k)
            breed_ = [i for i in range(top, b) if kansen[i] >= k - 1 and all(kansen[q] >= k - 1 for q in range(top, i + 1))]
            m = min(max(x(top) + len(breed_) * stap / 2, x(a) + 22), x(b) - 22) if lang else (x(a) + x(b)) / 2
            d.halo(m, onder_regen - h_regen * k / 100 - 6, f'{5 * heel(k / 5)}%', 16 if n < 72 else 14, '#1b5f8f')
    # Zon als strook: hoe voller het geel, hoe meer zon in dat uur.
    zon = [rij[i + 1][1][Z] if finite(rij[i + 1][1][Z]) else 0 for i in range(n)]
    d.rect(L, onder_zon - h_zon, B - L - R, h_zon, '#dfe4ea', 0)
    for i, z in enumerate(zon):
        if z >= .05:
            d.uit.append(f'<rect x="{x(i):.1f}" y="{onder_zon - h_zon}" width="{stap + .2:.1f}" height="{h_zon}" fill="{GEEL}" fill-opacity="{.25 + .75 * min(1, z):.2f}"/>')
    # Hoogste wind per dag in Beaufort
    winden, by = [u[W] for _, u in rij], onder_zon + 24
    if all(finite(v) for v in winden):
        for a, b, t in delen:
            if b - a >= 14:
                r = (richting or {}).get(t.date().isoformat())
                d.tekst((x(a) + x(b)) / 2, by, f'{STREEK[round(r / 45) % 8] if finite(r) else "wind"} {bft(max(winden[a:b]))}', 16, INKT, 700, 'middle')
        by += 27
    stoot = max((u[G] for _, u in rij[1:] if finite(u[G])), default=0)
    if beste:
        d.tekst(L + 4, by, 'Beste moment buiten', 16, INKT, 700)
    if stoot >= 50:
        d.tekst(B - R - 4 if beste else L + 4, by, f'windstoten tot {5 * heel(stoot / 5)} km/u', 15, ZACHT, 400, 'end' if beste else 'start')
    einde = by + 10
    # Beste moment om naar buiten te gaan, in het vak van de dag zelf.
    if beste:
        for (a, b, _), moment in zip(delen, beste):
            m = (x(a) + x(b)) / 2
            if not moment:
                d.tekst(m, by + 26, 'geen' if moment is None else '–', 16, ZACHT, 400, 'middle')
                continue
            van, tot, soort = moment
            droog = soort == 'droog'
            d.uit.append(f'<rect x="{x(a) + 4:.1f}" y="{by + 7}" width="{x(b) - x(a) - 8:.1f}" height="27" rx="8" fill="{GROEN if droog else "#ffffff"}" stroke="{GROEN}" stroke-width="2"/>')
            d.tekst(m, by + 26, f'{van}–{tot}' + ('' if zeven else ' u'), 16, '#ffffff' if droog else GROEN, 700, 'middle')
        einde = by + 38
    zak = 46 if symbolen else 0
    return (f'<svg width="{B}" height="{einde + zak}" viewBox="0 0 {B} {einde + zak}"><defs>{VERLOPEN}</defs>{"".join(dagkop)}{"".join(plaatjes)}'
            f'<g transform="translate(0 {zak})">{"".join(d.uit)}</g></svg>')


def dagsymbolen(manifest, rij):
    """[(uur, code, nacht)] uit dezelfde uren als de grafiek; leeg als er iets ontbreekt."""
    from nacht import Nacht, nachtcode
    from weerbeeld import blokcode
    n = Nacht(manifest)
    m = gelijk(manifest)
    uren, start, dagen = geschaald(m), rij[0][0], {r['d']: r for r in valid(m.get('days', []))}
    natte = ('buitje', 'buien', 'lichteregen', 'regen', 'hevig', 'nattesneeuw', 'sneeuwbui', 'sneeuw')
    kans = lambda t: ((manifest.get('kansen') or {}).get('sneeuw') or {}).get(t.date().isoformat()) or 0
    uit = []
    for i in range((len(rij) - 1) // 24):
        d = start + timedelta(days=i)
        code = blokcode(uren, d + timedelta(hours=8), d + timedelta(hours=18), kans(d))
        if code in natte and d.date() in dagen:
            # Valt er overdag iets, dan hetzelfde symbool als in de dagstrook.
            heel_ = symboolcode(dagen[d.date()], d.date(), kans(d))
            code = heel_ if heel_ in natte else code
        uit.append((24 * i + 12, code, False))
        if i:
            uit.append((24 * i, nachtcode(n, d.date() - timedelta(days=1)), True))
    return uit if all(c for _, c, _ in uit) else []


def pagina(rij, beste=(), symbolen=(), richting=None):
    return (f'<!doctype html><html lang="nl"><meta charset="utf-8"><style>*{{box-sizing:border-box}}body{{margin:0;background:#eee9e1;font-family:"Liberation Sans",Arial,Helvetica,sans-serif;color:{INKT}}}'
            '#p{width:512px;padding:14px 16px 10px;background:#ffffff}svg{display:block;font-family:inherit}</style>'
            f'<div id="p">{teken(rij, beste, symbolen, richting)}</div></html>')


async def maak_dagbeeld(uit, manifest, executable_path=None):
    """Zonder volledige uren komt er geen grafiek."""
    from playwright.async_api import async_playwright
    reeksen = next(({n: r} for n in TERMIJNEN if (r := verzamel(manifest, n))), {})
    if not reeksen:
        raise ValueError('Uurgegevens onvolledig')
    beelden = {}
    async with async_playwright() as p:
        browser = await p.chromium.launch(**({'executable_path': executable_path} if executable_path else {}))
        try:
            page = await browser.new_page(viewport={'width': 512, 'height': 700}, device_scale_factor=2, java_script_enabled=False)
            for n, (rij, beste) in reeksen.items():
                try:
                    symbolen = dagsymbolen(manifest, rij)
                except Exception as fout:
                    symbolen = []
                    print(f'::warning::Symbolen in de grafiek overgeslagen: {type(fout).__name__}: {fout}', flush=True)
                await page.set_content(pagina(rij, beste, symbolen, manifest.get('windrichting')), wait_until='load', timeout=6000)
                beelden[n] = await page.locator('#p').screenshot(type='png', animations='disabled', timeout=8000)
                if len(beelden[n]) < 15000:
                    raise ValueError(f'Grafiek {n} uur lijkt leeg')
        finally:
            await browser.close()
    for n, beeld in beelden.items():
        (Path(uit) / f'dag{n}.png').write_bytes(beeld)
        print(f'Grafiek {n} uur: {len(beeld)} bytes', flush=True)
    return {**manifest, 'uurgrafiek': {str(n): {'van': r[0][0][0].isoformat(), 'beste': r[1]} for n, r in reeksen.items()},
            'assets': {**manifest.get('assets', {}), **{f'dag{n}': f'dag{n}.png' for n in beelden}}}
