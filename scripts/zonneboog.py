"""Zonneboog: opkomst, ondergang, stand van de zon en hoeveel langer of korter de dag wordt."""
import math
from datetime import date, datetime, timedelta
from pathlib import Path

INKT, ZACHT = '#20303c', '#5b6b76'
B, H = 480, 176


def zontijden(d):
    """(op, onder) in lokale tijd, op de minuut."""
    from nacht import zonhoogte
    b = datetime(d.year, d.month, d.day)

    def zoek(laag, hoog, stijgt):
        for _ in range(20):
            m = laag + (hoog - laag) / 2
            if (zonhoogte(m) > -.833) == stijgt:
                hoog = m
            else:
                laag = m
        return laag

    midden = b + timedelta(hours=13)
    return zoek(b + timedelta(hours=3), midden, True), zoek(midden, b + timedelta(hours=23, minutes=30), False)


def lengte(d):
    op, onder = zontijden(d)
    return (onder - op).total_seconds() / 60


def verschil(d):
    v = lengte(d) - lengte(d - timedelta(days=1))
    # Rond het verzetten van de klok kan de lokale tijd een uur springen.
    n = int(math.floor(abs(v) + .5))
    return 'bijna even lang als gisteren' if n == 0 else f'{n} {"minuut" if n == 1 else "minuten"} {"langer" if v > 0 else "korter"} dan gisteren'


def gegevens(nu):
    d, kop = nu.date(), 'Vandaag'
    if nu > zontijden(d)[1]:
        d, kop = d + timedelta(days=1), 'Morgen'
    op, onder = zontijden(d)
    m = int(math.floor(lengte(d) + .5))
    tekst = verschil(d) if kop == 'Vandaag' else verschil(d).replace('gisteren', 'vandaag')
    deel = (nu - op) / (onder - op) if op <= nu <= onder else None
    klok = lambda t: f'{t + timedelta(seconds=30):%H:%M}'.lstrip('0')
    return {'kop': kop, 'op': klok(op), 'onder': klok(onder), 'uur': m // 60, 'min': m % 60, 'tekst': tekst, 'deel': deel}


def teken(g):
    cx, y0, rx, ry = B / 2, 128, 168, 96
    f = g['deel']
    plek = lambda p: (cx - rx * math.cos(math.pi * p), y0 - ry * math.sin(math.pi * p))
    boog = f'M{cx - rx} {y0}A{rx} {ry} 0 0 1 {cx + rx} {y0}'
    uit = [f'<path d="{boog}Z" fill="#fff6da"/><path d="{boog}" fill="none" stroke="#e8d9a8" stroke-width="4" stroke-linecap="round"/>']
    if f is not None:
        x, y = plek(f)
        uit.append(f'<path d="M{cx - rx} {y0}A{rx} {ry} 0 0 1 {x:.1f} {y:.1f}" fill="none" stroke="#f5a91d" stroke-width="5" stroke-linecap="round"/>'
                   f'<circle cx="{x:.1f}" cy="{y:.1f}" r="19" fill="#ffd54a" fill-opacity=".35"/><circle cx="{x:.1f}" cy="{y:.1f}" r="11" fill="#ffc42e" stroke="#ee9413" stroke-width="2"/>')
    t = lambda x, y, s, g_=16, dik=400, k=INKT, a='middle': f'<text x="{x}" y="{y}" font-size="{g_}" font-weight="{dik}" fill="{k}" text-anchor="{a}">{s}</text>'
    uit += [f'<line x1="30" x2="{B - 30}" y1="{y0}" y2="{y0}" stroke="#b9c4cd" stroke-width="1.5"/>',
            t(cx, 88, f'{g["uur"]} uur en {g["min"]} min licht', 19, 700), t(cx, 112, g['tekst'], 15, 400, ZACHT),
            t(cx - rx, y0 + 25, g['op'], 19, 700), t(cx - rx, y0 + 43, 'zon op', 14, 400, ZACHT),
            t(cx + rx, y0 + 25, g['onder'], 19, 700), t(cx + rx, y0 + 43, 'zon onder', 14, 400, ZACHT), t(cx, y0 + 25, g['kop'], 16, 700)]
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {B} {H}" width="{B}" height="{H}" font-family="Liberation Sans,Arial,Helvetica,sans-serif">{"".join(uit)}</svg>'


async def maak_zonneboog(uit, manifest, executable_path=None):
    from playwright.async_api import async_playwright
    g = gegevens(datetime.fromisoformat(manifest['publishedAt']).replace(tzinfo=None))
    async with async_playwright() as p:
        b = await p.chromium.launch(**({'executable_path': executable_path, 'args': ['--no-sandbox']} if executable_path else {}))
        try:
            q = await b.new_page(viewport={'width': B + 32, 'height': H + 28}, device_scale_factor=2, java_script_enabled=False)
            await q.set_content(f'<body style="margin:0;background:#fff"><div style="padding:16px 16px 12px"><style>svg{{display:block}}</style>{teken(g)}</div></body>', wait_until='load', timeout=6000)
            beeld = await q.screenshot(type='png', timeout=8000)
        finally:
            await b.close()
    (Path(uit) / 'zonneboog.png').write_bytes(beeld)
    alt = f'{g["kop"]} komt de zon op om {g["op"]} en gaat onder om {g["onder"]}. Er is {g["uur"]} uur en {g["min"]} minuten licht, {g["tekst"]}.'
    return {**manifest, 'zonneboog': {'alt': alt}, 'assets': {**manifest.get('assets', {}), 'zonneboog': 'zonneboog.png'}}
