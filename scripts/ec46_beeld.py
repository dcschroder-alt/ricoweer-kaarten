"""EC46-vooruitblik (week 2-6) in dezelfde stijl als de pluimen.

Leest ec46-snapshot.json uit dezelfde run; haalt zelf geen weerdata op.
"""
import json
from datetime import date, datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from pluimen import B, INKT, LIJN, MAAND, STIJL, ZACHT, Doek, goed, kaart, meng, nl, sleutel, stappen

WARM, KOUD, NAT, DROOG = '#c8322f', '#1f6fb2', '#125a9c', '#b7791f'


def datums(w):
    a, b = date.fromisoformat(w['start']), date.fromisoformat(w['end'])
    if a.month == b.month:
        return f'{a.day}–{b.day} {MAAND[b.month - 1][:3]}'
    return f'{a.day} {MAAND[a.month - 1][:3]}–{b.day} {MAAND[b.month - 1][:3]}'


def lang(w):
    a = date.fromisoformat(w['start'])
    return f'{a.day} {MAAND[a.month - 1]}'


def afwijking(a):
    """Zelfde grenzen als de app (lr6TempClass)."""
    if not goed(a):
        return 'onbekend', ZACHT
    if abs(a) < .4:
        return 'normaal', ZACHT
    hoe = 'veel ' if abs(a) >= 2.5 else '' if abs(a) >= 1 else 'iets '
    return hoe + ('zachter' if a > 0 else 'kouder'), WARM if a > 0 else KOUD


def samenvatting(weken):
    bekend = [w for w in weken if goed(w.get('anomaly'))]
    if not bekend:
        return 'De temperatuurafwijking is nu niet beschikbaar.'
    warm = [w for w in bekend if w['anomaly'] >= .4]
    koud = [w for w in bekend if w['anomaly'] <= -.4]
    if len(warm) == len(bekend):
        zin = 'Alle weken zijn gemiddeld zachter dan normaal.'
    elif len(koud) == len(bekend):
        zin = 'Alle weken zijn gemiddeld kouder dan normaal.'
    elif not warm and not koud:
        zin = 'De temperatuur ligt alle weken rond normaal.'
    elif warm and koud:
        zin = f'Een wisselend beeld: {len(warm)} van de {len(bekend)} weken zachter en {len(koud)} kouder dan normaal.'
    else:
        zin = f'{len(warm or koud)} van de {len(bekend)} weken zijn {"zachter" if warm else "kouder"} dan normaal, de rest is ongeveer normaal.'
    top = max(bekend, key=lambda w: abs(w['anomaly']))
    if abs(top['anomaly']) >= 1:
        zin += f' De grootste afwijking is in de week van {lang(top)}: {nl(abs(top["anomaly"]), 1)}° {"zachter" if top["anomaly"] > 0 else "kouder"} dan normaal.'
    return zin


def temperatuur(weken):
    rijen = [w for w in weken if isinstance(w.get('spread'), list) and len(w['spread']) == 5 and all(map(goed, w['spread']))]
    # Alleen als elke week mét gegevens een spreiding heeft; anders overal de eenvoudige band.
    echt = bool(rijen) and all(w in rijen for w in weken if goed(w.get('txMin')))
    def grens(w):
        return ((w['spread'][0], w['spread'][4]) if w in rijen else (None, None)) if echt else (w.get('txMin'), w.get('txMax'))
    vol = [v for w in weken for v in (*grens(w), w.get('normal')) if goed(v)]
    if not any(all(map(goed, grens(w))) for w in weken):
        return ''
    marks = stappen(min(vol) - .4, max(vol) + .4, (1, 2, 5, 10), 7)
    links, rechts, kop, rij = 104, B - 92, 26, 58
    x = lambda v: links + (v - marks[0]) / (marks[-1] - marks[0]) * (rechts - links)
    onder = kop + rij * len(weken)
    s = Doek(['2026-01-01'])
    for v in marks:
        s.uit.append(f'<line x1="{x(v):.1f}" x2="{x(v):.1f}" y1="{kop - 4}" y2="{onder}" stroke="{"#6d8596" if v == 0 else LIJN}" stroke-width="{1.6 if v == 0 else 1}"/>')
        s.tekst(x(v), kop - 11, f'{nl(v)}°', 13, ZACHT, 400, 'middle')
    for i, w in enumerate(weken):
        m = kop + rij * i + rij / 2
        if i:
            s.uit.append(f'<line x1="4" x2="{B - 4}" y1="{m - rij / 2:.1f}" y2="{m - rij / 2:.1f}" stroke="{LIJN}"/>')
        s.tekst(6, m - 2, datums(w), 14, INKT, 700)
        s.tekst(6, m + 16, f'week {w["week"]}', 13, ZACHT)
        a, (lo, hi) = w.get('anomaly'), grens(w)
        woord, kleur = afwijking(a)
        if not (goed(lo) and goed(hi)):
            s.tekst((links + rechts) / 2, m + 5, 'niet beschikbaar', 13, ZACHT, 400, 'middle')
        else:
            s.rect(x(lo), m - 9, x(hi) - x(lo), 18, meng('#ffffff', kleur, .27), 9)
            if echt:
                q1, mid, q3 = w['spread'][1:4]
                s.rect(x(q1), m - 9, x(q3) - x(q1), 18, meng('#ffffff', kleur, .58), 5)
            else:
                mid = (lo + hi) / 2
            if goed(w.get('normal')):
                n = x(w['normal'])
                s.uit.append(f'<line x1="{n:.1f}" x2="{n:.1f}" y1="{m - 15:.1f}" y2="{m + 15:.1f}" stroke="{INKT}" stroke-width="2.4" stroke-dasharray="4 3"/>')
            s.uit.append(f'<circle cx="{x(mid):.1f}" cy="{m:.1f}" r="6" fill="{kleur}" stroke="#fff" stroke-width="2"/>')
        if goed(a):
            s.tekst(B - 6, m - 2, f'{"+" if a >= .05 else "−" if a <= -.05 else ""}{nl(abs(a), 1)}°', 17, kleur, 700, 'end')
        s.tekst(B - 6, m + 16, woord, 13, kleur if goed(a) else ZACHT, 400, 'end')
    legenda = [('#dfe3e6', 'gebruikelijke bandbreedte')]
    if echt:
        legenda = [('#b3bcc3', 'helft van de berekeningen'), ('#dfe3e6', '8 van de 10')]
    extra = '<span><i style="background:#5c6b76;border-radius:50%"></i>verwachting</span>'
    extra += '<span><b style="border-left:2.4px dashed #17344a;height:16px"></b>normaal</span>' if any(goed(w.get('normal')) for w in weken) else ''
    return kaart('Middagtemperatuur per week', samenvatting(weken), s.svg(onder + 4), extra + sleutel(*legenda))


def kansen(weken):
    if not any(goed(w.get(k)) for w in weken for k in ('pWarm', 'wet')):
        return ''
    s, rij, kop = Doek(['2026-01-01']), 38, 24
    kol = ((112, 'Temperatuur', 'pWarm', 'zachter', 'kouder', WARM, KOUD), (300, 'Neerslag', 'wet', 'natter', 'droger', NAT, DROOG))
    for x0, titel, *_ in kol:
        s.tekst(x0 + 87, 14, titel, 14, ZACHT, 400, 'middle')
    for i, w in enumerate(weken):
        y = kop + i * rij
        s.tekst(6, y + 21, datums(w), 14, INKT, 700)
        for x0, _, k, meer, minder, kl1, kl2 in kol:
            v = w.get(k)
            if not goed(v):
                s.rect(x0, y, 174, 32, '#f4f7f9', 7)
                s.tekst(x0 + 87, y + 21, 'geen gegevens', 13, ZACHT, 400, 'middle')
                continue
            v = max(0, min(100, v))
            kans, woord, kleur = (v, meer, kl1) if v >= 50 else (100 - v, minder, kl2)
            # 50% zegt niets; pas daarboven krijgt het vak kleur.
            t = max(0, (kans - 50) / 50)
            zwak = kans < 58
            s.rect(x0, y, 174, 32, '#f4f7f9' if zwak else meng('#f4f7f9', kleur, .12 + .88 * t), 7)
            s.tekst(x0 + 87, y + 21, 'geen voorkeur' if zwak else f'{nl(kans)}% {woord}', 14, ZACHT if zwak else '#ffffff' if t >= .6 else INKT, 400 if zwak else 700, 'middle')
    nat = [w for w in weken if goed(w.get('wet')) and w['wet'] >= 58]
    droog = [w for w in weken if goed(w.get('wet')) and w['wet'] <= 42]
    def rijtje(ws):
        n = [datums(w) for w in ws]
        return n[0] if len(n) == 1 else ', '.join(n[:-1]) + ' en ' + n[-1]
    if not any(goed(w.get('wet')) for w in weken):
        zin = 'Neerslaggegevens zijn nu niet beschikbaar.'
    elif not nat and not droog:
        zin = 'Voor neerslag is er geen duidelijke voorkeur.'
    else:
        zin = ' '.join(f'Eerder {n} dan normaal: {rijtje(ws)}.' for n, ws in (('nat', nat), ('droog', droog)) if ws).replace('Eerder nat ', 'Eerder natter ').replace('Eerder droog ', 'Eerder droger ')
    return kaart('Hoe zeker is het?', zin + ' Hoe donkerder het vak, hoe duidelijker het signaal.', s.svg(kop + rij * len(weken)))


def pagina(P):
    weken = P['weeks']
    delen = [temperatuur(weken), kansen(weken)]
    if not delen[0]:
        raise ValueError('Te weinig EC46-gegevens')
    wanneer = ''
    if goed(P.get('sourceAt')):
        t = datetime.fromtimestamp(P['sourceAt'] / 1000, ZoneInfo('Europe/Amsterdam'))
        wanneer = f' Opgehaald op {t.day} {MAAND[t.month - 1]} om {t:%H:%M}.'
    return (f'<!doctype html><html lang="nl"><meta charset="utf-8"><style>{STIJL}.l b{{display:inline-block;width:3px}}</style><div id="p"><h1>Vooruitblik tot {date.fromisoformat(weken[-1]["end"]).day} {MAAND[date.fromisoformat(weken[-1]["end"]).month - 1]}</h1>'
            '<div class="o">Weekgemiddelden voor Midden-Nederland. Losse dagen kunnen flink hoger of lager uitkomen.</div>'
            + ''.join(delen) + f'<div class="o" style="margin-bottom:0">Een onzekere trend, geen dagverwachting. Bron: ECMWF EC46, via Open-Meteo.{wanneer}</div></div></html>')


async def maak_ec46(uit, manifest, executable_path=None):
    """Vervangt ec46.png, alleen als die in deze run ook echt gemaakt is."""
    from playwright.async_api import async_playwright
    uit = Path(uit)
    if manifest.get('assets', {}).get('ec46') != 'ec46.png' or not (uit / 'ec46-snapshot.json').is_file():
        print('EC46-beeld overgeslagen: geen gegevens uit deze run', flush=True)
        return False
    html = pagina(json.loads((uit / 'ec46-snapshot.json').read_text(encoding='utf-8')))
    async with async_playwright() as p:
        browser = await p.chromium.launch(**({'executable_path': executable_path} if executable_path else {}))
        try:
            page = await browser.new_page(viewport={'width': B + 32, 'height': 900}, device_scale_factor=2, java_script_enabled=False)
            await page.set_content(html, wait_until='load', timeout=6000)
            beeld = await page.locator('#p').screenshot(type='png', animations='disabled', timeout=8000)
        finally:
            await browser.close()
    if len(beeld) < 20000:
        raise ValueError('EC46-beeld lijkt leeg')
    (uit / 'ec46.png').write_bytes(beeld)
    print(f'Nieuw EC46-beeld: {len(beeld)} bytes', flush=True)
    return True
