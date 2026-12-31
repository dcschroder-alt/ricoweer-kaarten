"""Grafiek van de komende zeven dagen voor de site, uit de uren die al berekend zijn.

Temperatuur, kans op neerslag, zon en wind per uur (Randstad), geschaald naar
dezelfde dagcijfers als de tekst en de dagstrook. Geen nieuwe weerdata.
"""
from datetime import datetime, timedelta
from pathlib import Path

from cijfers import daglengte, finite, gelijk, heel, valid
from pluimen import INKT, KORT, ZACHT, Doek
from uren import G, K, T, W, Z, _zomer, beste_moment, geschaald
from weer_detail import bft

TERMIJNEN = (168, 144, 120)    # zeven hele dagen, zoals het weerbericht; minder als er uren ontbreken
BREED = 640                    # even breed als de dagkaartjes erboven, zodat de dagen onder elkaar staan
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


def teken(rij, beste=(), richting=None, vlokken=()):
    """Het verloop per uur. De kolommen vallen onder de dagkaartjes; wat daar al staat, staat hier niet nog eens."""
    n = len(rij) - 1
    d, dagen, stap = Doek(list(range(n))), n // 24, BREED / n
    kol = BREED / dagen
    x, mid = (lambda i: i * stap), (lambda i: (i + .5) * kol)
    RAND_W = ' stroke="#ffffff" stroke-width="4" stroke-linejoin="round" paint-order="stroke"'
    TOP, ONDER, HOOG, ZON = 36, 232, 40, 13
    vlak = ONDER + 4 + ZON
    # Nacht iets donkerder, in halve uren zodat de overgang klopt.
    van = None
    for i in range(2 * n + 1):
        donker = i < 2 * n and not is_dag(rij[0][0] + timedelta(minutes=30 * i + 15))
        if donker and van is None:
            van = i
        if not donker and van is not None:
            d.rect(van * stap / 2, TOP, (i - van) * stap / 2, vlak - TOP, NACHT)
            van = None
    for k in range(dagen):
        t = rij[24 * k][0]
        d.tekst(mid(k), 25, f'{KORT[t.weekday()]} {t.day}', 20, INKT, 700, 'middle')
        if k:
            d.uit.append(f'<line x1="{k * kol:.1f}" x2="{k * kol:.1f}" y1="{TOP}" y2="{vlak}" stroke="#b4c0cc" stroke-width="1.3"/>')
    # Temperatuur: lijn met een zacht gekleurd vlak eronder.
    temps = [u[T] for _, u in rij]
    lo, hi = min(temps), max(temps)
    span, hart = max(hi - lo, 5), (hi + lo) / 2
    y = lambda v: 114 - (v - hart) / span * 50
    for g in range(-30, 45, 10 if span > 14 else 5):
        if hart - span * .62 <= g <= hart + span * .62:
            d.uit.append(f'<line x1="0" x2="{BREED}" y1="{y(g):.1f}" y2="{y(g):.1f}" stroke="{"#2f6fb5" if g == 0 else "#aab6c1"}" stroke-width="1" stroke-dasharray="3 4"/>')
    ys = [y(v) for v in temps]
    lijn, glad = vloeiend([x(i) for i in range(n + 1)], ys), ys
    for _ in range(4):
        glad = [glad[0]] + [(glad[i - 1] + 2 * glad[i] + glad[i + 1]) / 4 for i in range(1, n)] + [glad[-1]]
    d.uit.append(f'{tempverloop(y)}<linearGradient id="tv" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
                 f'<mask id="tm"><rect x="0" y="60" width="{BREED}" height="94" fill="url(#tv)"/></mask>'
                 f'<path d="{lijn} L{BREED},154 L0,154 Z" fill="url(#tl)" mask="url(#tm)"/>'
                 f'<path d="{lijn}" fill="none" stroke="url(#tl)" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"/>')
    for g in range(-30, 45, 10 if span > 14 else 5):
        if hart - span * .62 <= g <= hart + span * .62:
            d.tekst(BREED - 6, y(g) + 5, f'{g}°', 15, ZACHT, 400, 'end', RAND_W)
    # Alleen het zachtste en het koudste moment van de hele periode.
    if heel(hi) - heel(lo) >= 2:
        for v, kleur, onder in ((hi, ROOD, 0), (lo, '#126b9e', 1)):
            i = temps.index(v)
            d.uit.append(f'<circle cx="{min(max(x(i), 7), BREED - 7):.1f}" cy="{glad[i]:.1f}" r="5.5" fill="{kleur}" stroke="#ffffff" stroke-width="2.5"/>')
            d.tekst(min(max(x(i), 22), BREED - 48), glad[i] + (25 if onder and x(i) > 170 else -12), f'{heel(v)}°', 20, kleur, 700, 'middle', RAND_W)
    kop = lambda yy, t: d.tekst(7, yy, t, 17, INKT, 700, 'start', RAND_W)
    kop(55, 'Temperatuur')
    # Kans op neerslag; hoort bij het uur vóór het tijdstip. Paars: koud genoeg voor vlokken.
    kansen = [rij[i + 1][1][K] if finite(rij[i + 1][1][K]) else 0 for i in range(n)]
    d.uit.append('<linearGradient id="rg" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="186" y2="232"><stop offset="0" stop-color="#1f6fc4"/><stop offset="1" stop-color="#6db7ea"/></linearGradient>'
                 '<linearGradient id="sg" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="186" y2="232"><stop offset="0" stop-color="#6b57c9"/><stop offset="1" stop-color="#b3a6ee"/></linearGradient>')
    for i, k in enumerate(kansen):
        if k >= 3:
            d.rect(x(i) + .25, ONDER - HOOG * k / 100, stap - .5, HOOG * k / 100, 'url(#sg)' if i + 1 in vlokken else 'url(#rg)', 1.2)
    d.uit.append(f'<line x1="0" x2="{BREED}" y1="{ONDER}" y2="{ONDER}" stroke="#b9c4cd"/>')
    kop(167, 'Kans op neerslag')
    for a in range(0, n, 24):
        k = max(kansen[a:a + 24])
        if k >= 15:
            top = a + kansen[a:a + 24].index(k)
            eind = top
            while eind + 1 < a + 24 and kansen[eind + 1] >= k - 1:
                eind += 1
            m = min(max(x(top) + (eind - top + 1) * stap / 2, x(a) + 26), x(a) + kol - 26)
            d.tekst(m, ONDER - HOOG * k / 100 - 6, f'{5 * heel(k / 5)}%', 17, '#1b5f8f', 700, 'middle', RAND_W)
    # Zon als strook, met het aantal uren eronder.
    zon = [rij[i + 1][1][Z] if finite(rij[i + 1][1][Z]) else 0 for i in range(n)]
    d.rect(0, vlak - ZON, BREED, ZON, '#dfe4ea')
    for i, z in enumerate(zon):
        if z >= .05:
            d.uit.append(f'<rect x="{x(i):.1f}" y="{vlak - ZON}" width="{stap + .2:.1f}" height="{ZON}" fill="{GEEL}" fill-opacity="{.3 + .7 * min(1, z):.2f}"/>')
    for k in range(dagen):
        u = heel(sum(zon[24 * k:24 * k + 24]))
        d.tekst(mid(k), vlak + 21, f'{u} uur zon' if u else 'geen zon', 16, '#8a5a00' if u else ZACHT, 700 if u else 400, 'middle')
    # Hoogste wind per dag; de pijl wijst met de wind mee en kleurt bij veel wind.
    winden, by = [u[W] for _, u in rij], vlak + 50
    if all(finite(v) for v in winden):
        for k in range(dagen):
            kracht = bft(max(winden[24 * k:24 * k + 25]))
            r = (richting or {}).get(rij[24 * k][0].date().isoformat())
            kleur = '#b3261e' if kracht >= 7 else '#c26a00' if kracht >= 6 else '#3c6e96'
            if finite(r):
                d.uit.append(f'<path d="M0,-10 L6.5,7 L0,3.2 L-6.5,7 Z" fill="{kleur}" transform="translate({mid(k) - 24:.1f} {by - 6}) rotate({(r + 180) % 360:.0f})"/>')
            d.tekst(mid(k) + (10 if finite(r) else 0), by, f'{STREEK[round(r / 45) % 8] if finite(r) else "wind"} {kracht}', 18, kleur if kracht >= 6 else INKT, 700, 'middle')
        by += 33
    stoot = max((u[G] for _, u in rij[1:] if finite(u[G])), default=0)
    if beste:
        d.tekst(7, by, 'Beste moment buiten', 17, INKT, 700)
    if stoot >= 50:
        d.tekst(BREED - 7 if beste else 7, by, f'windstoten tot {5 * heel(stoot / 5)} km/u', 16, ZACHT, 400, 'end' if beste else 'start')
    einde = by + 12
    if beste:
        for k, moment in enumerate(beste):
            if not moment:
                d.tekst(mid(k), by + 30, 'geen' if moment is None else '–', 17, ZACHT, 400, 'middle')
                continue
            a, b, soort = moment
            droog = soort == 'droog'
            d.uit.append(f'<rect x="{k * kol + 6:.1f}" y="{by + 9}" width="{kol - 12:.1f}" height="31" rx="15.5" fill="{GROEN if droog else "#ffffff"}" stroke="{GROEN}" stroke-width="2"/>')
            d.tekst(mid(k), by + 30.5, f'{a}–{b}', 18, '#ffffff' if droog else GROEN, 700, 'middle')
        einde = by + 51
    return f'<svg width="{BREED}" height="{einde}" viewBox="0 0 {BREED} {einde}">{"".join(d.uit)}</svg>'


def vlokuren(manifest, rij):
    """Nummers van de uren waarin neerslag als (natte) sneeuw kan vallen."""
    from nacht import Nacht
    n, kansen, uit = Nacht(manifest), (manifest.get('kansen') or {}).get('sneeuw') or {}, set()
    for i, (t, _) in enumerate(rij):
        u = n.uur(t)
        if (kansen.get(t.date().isoformat()) or 0) >= 40 and u and finite(u['dauw']) and u['t'] - (u['t'] - u['dauw']) / 3 <= 2.5:
            uit.add(i)
    return uit


def pagina(rij, beste=(), richting=None, vlokken=()):
    return (f'<!doctype html><html lang="nl"><meta charset="utf-8"><style>*{{box-sizing:border-box}}body{{margin:0;background:#eee9e1;font-family:"Liberation Sans",Arial,Helvetica,sans-serif;color:{INKT}}}'
            f'#p{{width:{BREED}px;background:#ffffff}}svg{{display:block;font-family:inherit}}</style>'
            f'<div id="p">{teken(rij, beste, richting, vlokken)}</div></html>')


async def maak_dagbeeld(uit, manifest, executable_path=None):
    """Zonder volledige uren komt er geen grafiek."""
    from playwright.async_api import async_playwright
    reeksen = next(({n: r} for n in TERMIJNEN if (r := verzamel(manifest, n))), {})
    if not reeksen:
        raise ValueError('Uurgegevens onvolledig')
    beelden, paars = {}, {}
    async with async_playwright() as p:
        browser = await p.chromium.launch(**({'executable_path': executable_path} if executable_path else {}))
        try:
            page = await browser.new_page(viewport={'width': BREED, 'height': 700}, device_scale_factor=2, java_script_enabled=False)
            for n, (rij, beste) in reeksen.items():
                try:
                    vlokken = vlokuren(manifest, rij)
                except Exception as fout:
                    vlokken = set()
                    print(f'::warning::Sneeuwuren in de grafiek overgeslagen: {type(fout).__name__}: {fout}', flush=True)
                await page.set_content(pagina(rij, beste, manifest.get('windrichting'), vlokken), wait_until='load', timeout=6000)
                paars[n] = any(i in vlokken and finite(rij[i][1][K]) and rij[i][1][K] >= 10 for i in range(1, len(rij)))
                beelden[n] = await page.locator('#p').screenshot(type='png', animations='disabled', timeout=8000)
                if len(beelden[n]) < 15000:
                    raise ValueError(f'Grafiek {n} uur lijkt leeg')
        finally:
            await browser.close()
    for n, beeld in beelden.items():
        (Path(uit) / f'dag{n}.png').write_bytes(beeld)
        print(f'Grafiek {n} uur: {len(beeld)} bytes', flush=True)
    return {**manifest, 'uurgrafiek': {str(n): {'van': r[0][0][0].isoformat(), 'beste': r[1], 'sneeuw': paars.get(n, False)} for n, r in reeksen.items()},
            'assets': {**manifest.get('assets', {}), **{f'dag{n}': f'dag{n}.png' for n in beelden}}}
