"""Grafiek van de maand in De Bilt: de gemiddelde temperatuur per dag naast het normaal."""
from calendar import monthrange
from datetime import date
from pathlib import Path

from cijfers import MAAND

INKT, ZACHT, WARM, KOUD = '#20303c', '#5b6b76', '#d9472b', '#2b6fc4'
B, H, L, R, T, O = 640, 290, 44, 14, 20, 236


def teken(x):
    van, rij = date.fromisoformat(x['van']), x['reeks']
    n = monthrange(van.year, van.month)[1]
    alles = [v for p in rij for v in p if v is not None]
    lo, hi = min(alles), max(alles)
    stap = 2 if hi - lo <= 9 else 5
    laag, hoog = int((lo - 1) // stap) * stap, int(-(-(hi + 1) // stap)) * stap
    px = lambda i: L + (i + .5) * (B - L - R) / n
    y = lambda v: O - (v - laag) / (hoog - laag) * (O - T)
    t = lambda a, b, s, g=15, dik=400, k=ZACHT, anker='middle': f'<text x="{a:.1f}" y="{b:.1f}" font-size="{g}" font-weight="{dik}" fill="{k}" text-anchor="{anker}">{s}</text>'
    uit = []
    for v in range(laag, hoog + 1, stap):
        uit.append(f'<line x1="{L}" x2="{B - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{"#8fa3b3" if v == 0 else "#e3e8ec"}" stroke-width="{1.5 if v == 0 else 1}"/>' + t(L - 8, y(v) + 5, f'{v}°', 15, anker='end'))
    breed = (B - L - R) / n * .62
    # Staafjes vanaf het normaal: rood is warmer, blauw is kouder dan normaal.
    for i, (tg, nm) in enumerate(rij):
        if tg is None:
            continue
        a, b = y(tg), y(nm)
        uit.append(f'<rect x="{px(i) - breed / 2:.1f}" y="{min(a, b):.1f}" width="{breed:.1f}" height="{max(1.5, abs(a - b)):.1f}" rx="2" fill="{WARM if tg >= nm else KOUD}"/>')
    pad = 'M' + ' L'.join(f'{px(i):.1f},{y(p[1]):.1f}' for i, p in enumerate(rij))
    uit.append(f'<path d="{pad}" fill="none" stroke="{INKT}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>')
    for d in (1, 5, 10, 15, 20, 25, n):
        uit.append(t(px(d - 1), O + 22, d, 15))
    y0 = H - 10
    uit += [f'<rect x="{L}" y="{y0 - 12}" width="13" height="13" rx="2" fill="{WARM}"/>', t(L + 20, y0, 'zachter dan normaal' if van.month in (11, 12, 1, 2, 3) else 'warmer dan normaal', 15, anker='start'),
            f'<rect x="{L + 196}" y="{y0 - 12}" width="13" height="13" rx="2" fill="{KOUD}"/>', t(L + 216, y0, 'kouder' if van.month in (11, 12, 1, 2, 3) else 'koeler', 15, anker='start'),
            f'<line x1="{L + 300}" x2="{L + 326}" y1="{y0 - 5}" y2="{y0 - 5}" stroke="{INKT}" stroke-width="2.5"/>', t(L + 334, y0, 'normaal', 15, anker='start')]
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {B} {H}" width="{B}" height="{H}" font-family="Liberation Sans,Arial,Helvetica,sans-serif">{"".join(uit)}</svg>'


async def maak_maandgrafiek(uit, manifest, executable_path=None):
    from playwright.async_api import async_playwright
    x = (manifest.get('klimaat') or {}).get('maand')
    if not x or sum(1 for p in x.get('reeks') or [] if p[0] is not None) < 5:
        return manifest
    async with async_playwright() as p:
        b = await p.chromium.launch(**({'executable_path': executable_path, 'args': ['--no-sandbox']} if executable_path else {}))
        try:
            q = await b.new_page(viewport={'width': B + 20, 'height': H + 24}, device_scale_factor=2, java_script_enabled=False)
            await q.set_content(f'<body style="margin:0;background:#fff"><div style="padding:12px 10px"><style>svg{{display:block}}</style>{teken(x)}</div></body>', wait_until='load', timeout=6000)
            beeld = await q.screenshot(type='png', timeout=8000)
        finally:
            await b.close()
    (Path(uit) / 'maand.png').write_bytes(beeld)
    m = date.fromisoformat(x['van'])
    boven = sum(1 for p in x['reeks'] if p[0] is not None and p[0] >= p[1])
    tel = sum(1 for p in x['reeks'] if p[0] is not None)
    return {**manifest, 'maandgrafiek': {'alt': f'Gemiddelde temperatuur per dag in {MAAND[m.month - 1]} {m.year} in De Bilt: {boven} van de {tel} dagen boven normaal.'},
            'assets': {**manifest.get('assets', {}), 'maand': 'maand.png'}}
