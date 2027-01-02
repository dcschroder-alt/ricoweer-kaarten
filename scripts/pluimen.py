"""Pluimgrafieken voor de site: compact, leesbaar op een telefoon.

Gebruikt uitsluitend de kansen en spreiding die maak_kaarten.py in dezelfde run
al uit de ensembles heeft berekend (pluimdata.json). Geen nieuwe weerdata.
"""
import json
import math
from datetime import date, datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

B, L, R = 480, 40, 12          # breedte, linkermarge, rechtermarge
KORT = 'ma di wo do vr za zo'.split()
MAAND = 'januari februari maart april mei juni juli augustus september oktober november december'.split()
INKT, ZACHT, LIJN = '#17344a', '#5c6b76', '#e3e8ec'


def goed(v):
    return type(v) in (int, float) and math.isfinite(v)


def band(v):
    return v if isinstance(v, list) and len(v) == 3 and all(map(goed, v)) else None


def nl(v, n=0):
    return f'{v:.{n}f}'.replace('.', ',') if n else str(math.floor(v + .5))


def dagnaam(d):
    d = date.fromisoformat(d)
    return f'{["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"][d.weekday()]} {d.day} {MAAND[d.month - 1]}'


def meng(a, b, t):
    c = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{round(x + (y - x) * t):02x}' for x, y in zip(c(a), c(b)))


class Doek:
    """Kleine hulpklasse: elke grafiek krijgt dezelfde dagkolommen."""

    def __init__(self, dagen):
        self.dagen, self.n, self.y, self.uit = dagen, len(dagen), 0, []
        self.stap = (B - L - R) / self.n

    def x(self, i):
        return L + (i + .5) * self.stap

    def tekst(self, x, y, t, grootte=14, kleur=INKT, dik=400, anker='start', extra=''):
        self.uit.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{grootte}" fill="{kleur}" font-weight="{dik}" text-anchor="{anker}"{extra}>{escape(str(t))}</text>')

    def halo(self, x, y, t, grootte, kleur, dik=700):
        self.tekst(x, y, t, grootte, kleur, dik, 'middle', ' stroke="#ffffff" stroke-width="4" stroke-linejoin="round" paint-order="stroke"')

    def rect(self, x, y, b, h, kleur, r=0, op=1):
        if h > 0 and b > 0:
            self.uit.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{b:.1f}" height="{h:.1f}" rx="{r}" fill="{kleur}" fill-opacity="{op}"/>')

    def weekend(self, y0, y1):
        for i, d in enumerate(self.dagen):
            if date.fromisoformat(d).weekday() >= 5:
                self.rect(L + i * self.stap, y0, self.stap, y1 - y0, '#f2f5f7')

    def dagen_as(self, y):
        for i, d in enumerate(self.dagen):
            dd = date.fromisoformat(d)
            weekend = dd.weekday() >= 5
            self.tekst(self.x(i), y, KORT[dd.weekday()], 14, INKT if weekend else ZACHT, 700 if weekend else 400, 'middle')
            self.tekst(self.x(i), y + 17, dd.day, 14, INKT, 700, 'middle')

    def as_y(self, waarden, y, eenheid='', nul=False):
        for v in waarden:
            sterk = nul and v == 0
            self.uit.append(f'<line x1="{L}" x2="{B - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{"#6d8596" if sterk else LIJN}" stroke-width="{1.6 if sterk else 1}"/>')
            self.tekst(L - 6, y(v) + 4.5, f'{nl(v, 1 if v % 1 else 0)}{eenheid}', 13, ZACHT, 400, 'end')

    def pluim(self, reeks, y, lijn, vlak):
        stuk, stukken = [], []
        for i, v in enumerate(reeks):
            if band(v):
                stuk.append((self.x(i), v))
            elif stuk:
                stukken.append(stuk); stuk = []
        if stuk:
            stukken.append(stuk)
        for s in stukken:
            if len(s) == 1:
                self.rect(s[0][0] - 5, y(s[0][1][2]), 10, y(s[0][1][0]) - y(s[0][1][2]), vlak, 5)
            p = ' '.join(f'{x:.1f},{y(v[2]):.1f}' for x, v in s) + ' ' + ' '.join(f'{x:.1f},{y(v[0]):.1f}' for x, v in reversed(s))
            self.uit.append(f'<polygon points="{p}" fill="{vlak}" fill-opacity=".75"/>')
            self.uit.append(f'<polyline points="{" ".join(f"{x:.1f},{y(v[1]):.1f}" for x, v in s)}" fill="none" stroke="{lijn}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>')
            for x, v in s:
                self.uit.append(f'<circle cx="{x:.1f}" cy="{y(v[1]):.1f}" r="3.4" fill="{lijn}" stroke="#fff" stroke-width="1.4"/>')

    def kansrij(self, y, naam, waarden, kleur):
        """Een rij met kansen: hoe donkerder, hoe groter de kans."""
        self.tekst(L, y + 12, naam, 13, ZACHT)
        for i, v in enumerate(waarden):
            b = min(self.stap - 3, 74)
            x0 = self.x(i) - b / 2
            if not goed(v):
                self.tekst(self.x(i), y + 34, '–', 13, ZACHT, 400, 'middle')
                continue
            t = max(0, min(1, v / 100))
            self.rect(x0, y + 18, b, 24, meng('#f4f7f9', kleur, t ** .8) if v >= 1 else '#f4f7f9', 5)
            self.tekst(self.x(i), y + 35, f'{nl(v)}%' if self.n <= 10 else nl(v), 13 if self.n <= 10 else 12, '#ffffff' if t > .5 else INKT, 700 if v >= 50 else 400, 'middle')
        return y + 48

    def svg(self, hoogte):
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {B} {hoogte:.0f}" width="{B}" height="{hoogte:.0f}">{"".join(self.uit)}</svg>'


def kaart(titel, uitleg, svg, legenda=''):
    return (f'<div class="k"><h2>{escape(titel)}</h2><p>{escape(uitleg)}</p>{svg}' + (f'<div class="l">{legenda}</div>' if legenda else '') + '</div>')


def sleutel(*delen):
    return ''.join(f'<span><i style="background:{k}"></i>{escape(t)}</span>' for k, t in delen)


def stappen(laag, hoog, keuze=(1, 2, 5, 10, 20, 25, 50), doel=5):
    stap = next((s for s in keuze if (hoog - laag) / s <= doel), keuze[-1])
    a, b = math.floor(laag / stap) * stap, math.ceil(hoog / stap) * stap
    return [a + i * stap for i in range(int(round((b - a) / stap)) + 1)]


def temp_zin(rij):
    """Het verloop van de maxima in gewone taal: weinig, geleidelijk, een sprong of eerst op en dan neer."""
    week = lambda i: ('maandag', 'dinsdag', 'woensdag', 'donderdag', 'vrijdag', 'zaterdag', 'zondag')[date.fromisoformat(rij[i][0]).weekday()]
    # Boven de week is alleen de naam niet genoeg.
    dag = lambda i: week(i) if i < 7 else f'{week(i)} {date.fromisoformat(rij[i][0]).day}'
    w = [v for _, v in rij]
    n = len(w) - 1
    tussen = lambda a: (lambda q: f'rond {nl(q[0])}°' if nl(q[0]) == nl(q[-1]) else f'tussen {nl(q[0])} en {nl(q[-1])}°')(sorted(a))
    if max(w) - min(w) < 1.5:
        return f'De temperatuur verandert weinig, met maxima {tussen(w)}.'
    verschil = w[-1] - w[0]
    op = 1 if verschil >= 0 else -1
    woord = {1: 'zachter', -1: 'kouder'}
    # Grootste beweging tegen de richting in.
    terug = max((op * (w[i] - w[k]) for i in range(n) for k in range(i + 1, n + 1)), default=0)
    if abs(verschil) >= 1.5 and terug < 1.5:
        sprong = max(range(1, n + 1), key=lambda i: op * (w[i] - w[i - 1]))
        if n > 1 and op * (w[sprong] - w[sprong - 1]) >= max(2.5, .6 * abs(verschil)):
            if sprong == 1:
                return f'Vanaf {dag(1)} is het duidelijk {woord[op]}: van {nl(w[0])}° naar {nl(w[1])}°.'
            return f'Tot en met {dag(sprong - 1)} liggen de maxima {tussen(w[:sprong])}. {dag(sprong).capitalize()} wordt het duidelijk {woord[op]}, met {nl(w[sprong])}°.'
        return f'Het wordt geleidelijk {woord[op]}: maxima van {nl(w[0])}° naar {nl(w[-1])}°.'
    for teken in (1, -1):
        k = max(range(n + 1), key=lambda i: teken * w[i])
        if not 0 < k < n:
            continue
        # Gaat het onderweg nog eens flink op en neer, dan is 'eerst ... daarna' te mooi.
        slinger = max([teken * (w[i] - w[j]) for i in range(k) for j in range(i + 1, k + 1)] + [teken * (w[j] - w[i]) for i in range(k, n) for j in range(i + 1, n + 1)])
        if slinger < 2 and teken * (w[k] - w[0]) >= 1.5 and teken * (w[k] - w[-1]) >= 1.5:
            return f'Het wordt eerst {woord[teken]}, met {nl(w[k])}° op {dag(k)}. Daarna wordt het weer {woord[-teken]}, tot {nl(w[-1])}° aan het eind.'
    return f'De temperatuur wisselt, met maxima {tussen(w)}.'


def temperatuur(D, dagen):
    tx, tn = [band(D['tx'].get(d)) for d in dagen], [band(D['tn'].get(d)) for d in dagen]
    alles = [w for v in tx + tn if v for w in v]
    if not any(tx) or not alles:
        return ''
    marks = stappen(min(alles) - 1.5, max(alles) + 1.5)
    boven, onder = 14, 204
    y = lambda v: onder - (v - marks[0]) / (marks[-1] - marks[0]) * (onder - boven)
    s = Doek(dagen)
    s.weekend(boven, onder); s.as_y(marks, y, '°', True)
    s.pluim(tn, y, '#1f6fb2', '#c4def2'); s.pluim(tx, y, '#c8322f', '#f6cbc2')
    for i in range(len(dagen)):
        if s.n > 10 and i % 2:
            continue
        if tx[i]: s.halo(s.x(i), max(12, y(tx[i][1]) - 9), f'{nl(tx[i][1])}°', 14, '#a82321')
        if tn[i]: s.halo(s.x(i), min(onder - 2, y(tn[i][1]) + 19), f'{nl(tn[i][1])}°', 14, '#1a5c94')
    s.dagen_as(onder + 18)
    e, l = next(v for v in tx if v), [v for v in tx if v][-1]
    zin = temp_zin([(d, v[1]) for d, v in zip(dagen, tx) if v])
    breed = l[2] - l[0]
    if breed >= 4:
        zin += f' Aan het eind loopt de verwachting uiteen van {nl(l[0])} tot {nl(l[2])}°.'
    return kaart('Temperatuur', zin, s.svg(onder + 40), sleutel(('#c8322f', 'maximum'), ('#1f6fb2', 'minimum')))


def neerslag(D, dagen):
    r = [band(D['rain'].get(d)) for d in dagen]
    if not any(r):
        return ''
    top = max(max(v[2] for v in r if v), 2)
    marks = stappen(0, top * 1.05, (.5, 1, 2, 5, 10, 20, 25, 50))
    boven, onder = 16, 156
    y = lambda v: onder - v / marks[-1] * (onder - boven)
    s = Doek(dagen)
    s.weekend(boven, onder); s.as_y(marks, y)
    b = min(26, s.stap * .62)
    for i, v in enumerate(r):
        if not v:
            s.tekst(s.x(i), onder - 6, '–', 14, ZACHT, 400, 'middle'); continue
        s.rect(s.x(i) - b / 2, y(v[2]), b, y(v[0]) - y(v[2]), '#bcdcf3', 4)
        if v[1] >= .05:
            s.rect(s.x(i) - b / 2, y(v[1]), b, onder - y(v[1]), '#1c6fb5', 4, .92)
        if v[1] >= .5 and s.n <= 10:
            s.halo(s.x(i), y(v[1]) - 6, nl(v[1], 1), 13, '#134f84')
    s.dagen_as(onder + 18)
    h = onder + 44
    for naam, k in (('Kans op minstens 1 mm', 'r1'), ('Kans op minstens 3 mm', 'r3'), ('Kans op minstens 10 mm', 'r10')):
        w = [D['kans'][k].get(d) for d in dagen]
        if k == 'r1' or max([v for v in w if goed(v)] or [0]) >= 5:
            h = s.kansrij(h, naam, w, '#125a9c')
    nat = max(((v[1], d, v) for v, d in zip(r, dagen) if v), key=lambda t: t[0])
    zin = f'Natste dag: {dagnaam(nat[1])}, ongeveer {nl(nat[0], 1)} mm (tussen {nl(nat[2][0])} en {nl(nat[2][2])} mm).' if nat[0] >= .5 else 'De meeste berekeningen houden het zo goed als droog.'
    return kaart('Neerslag', zin, s.svg(h), sleutel(('#1c6fb5', 'verwachte hoeveelheid in mm'), ('#bcdcf3', 'spreiding')))


def wind(D, dagen):
    w, g = [band(D['wind'].get(d)) for d in dagen], [band(D['gust'].get(d)) for d in dagen]
    alles = [v[2] for v in w + g if v]
    if not alles:
        return ''
    marks = stappen(0, max(max(alles) * 1.08, 40), (10, 20, 25, 50))
    boven, onder = 14, 164
    y = lambda v: onder - v / marks[-1] * (onder - boven)
    s = Doek(dagen)
    s.weekend(boven, onder); s.as_y(marks, y)
    s.pluim(g, y, '#c2620e', '#f8d5ae'); s.pluim(w, y, '#2b7a78', '#bfe0dc')
    for i, v in enumerate(g):
        if v and not (s.n > 10 and i % 2):
            s.halo(s.x(i), max(12, y(v[1]) - 9), nl(v[1]), 13, '#9a4c08')
    s.dagen_as(onder + 18)
    h, k = onder + 44, [D['kans']['g75'].get(d) for d in dagen]
    if max([v for v in k if goed(v)] or [0]) >= 5:
        h = s.kansrij(h, 'Kans op zware windstoten (75 km/u of meer)', k, '#b04a08')
    piek = max(((v[1], d) for v, d in zip(g, dagen) if v), default=None)
    zin = f'Sterkste windstoten op {dagnaam(piek[1])}: ongeveer {5 * round(piek[0] / 5)} km/u.' if piek else 'Windstoten zijn niet beschikbaar.'
    return kaart('Wind in km/u', zin, s.svg(h), sleutel(('#c2620e', 'windstoten'), ('#2b7a78', 'windsnelheid, hoogste uurwaarde')))


def zon(D, dagen):
    z, dl = [band(D['sun'].get(d)) for d in dagen], [D['daglengte'].get(d) for d in dagen]
    if not any(z):
        return ''
    top = max([v for v in dl if goed(v)] or [max(v[2] for v in z if v)])
    marks = stappen(0, top, (1, 2, 4))
    boven, onder = 14, 144
    y = lambda v: onder - v / marks[-1] * (onder - boven)
    s = Doek(dagen)
    s.weekend(boven, onder); s.as_y(marks, y)
    b = min(26, s.stap * .62)
    for i, v in enumerate(z):
        if goed(dl[i]):
            s.uit.append(f'<rect x="{s.x(i) - b / 2:.1f}" y="{y(dl[i]):.1f}" width="{b:.1f}" height="{onder - y(dl[i]):.1f}" rx="4" fill="none" stroke="#cfd6db" stroke-dasharray="3 3"/>')
        if not v:
            s.tekst(s.x(i), onder - 6, '–', 14, ZACHT, 400, 'middle'); continue
        s.rect(s.x(i) - b / 2, y(v[2]), b, y(v[0]) - y(v[2]), '#fdeab0', 4)
        if v[1] >= .1:
            s.rect(s.x(i) - b / 2, y(v[1]), b, onder - y(v[1]), '#f2b01e', 4, .92)
        if v[1] >= .5 and s.n <= 10:
            s.halo(s.x(i), y(v[1]) - 6, nl(v[1]), 13, '#8a5a00')
    s.dagen_as(onder + 18)
    h = onder + 44
    for naam, k in (('Kans op minstens zon en wolken (40% zon)', 's40'), ('Kans op vrij zonnig weer (60% zon)', 's60'), ('Kans op een zonnige dag (80% zon)', 's80')):
        w = [D['kans'][k].get(d) for d in dagen]
        if k == 's40' or max([v for v in w if goed(v)] or [0]) >= 5:
            h = s.kansrij(h, naam, w, '#c27c00')
    best = max(((v[1], d) for v, d in zip(z, dagen) if v), key=lambda t: t[0])
    zin = f'Meeste zon op {dagnaam(best[1])}: ongeveer {nl(best[0])} uur.' if best[0] >= 1 else 'De meeste berekeningen geven weinig zon.'
    return kaart('Zonuren', zin, s.svg(h), sleutel(('#f2b01e', 'verwacht aantal uren'), ('#fdeab0', 'spreiding'), ('#cfd6db', 'maximaal mogelijk')))


def seizoen(D, dagen):
    uit = ''
    for titel, rijen, kleur, anders in (
            ('Vorst en sneeuw', (('Kans op vorst (minimum onder 0°)', 'vorst'), ('Kans op een ijsdag (maximum onder 0°)', 'ijs'), ('Kans op sneeuw (0,1 cm of meer)', 'sneeuw'), ('Kans op een sneeuwdek (1 cm of meer, 08:00)', 'dek')), '#3b5bb5', ''),
            ('Warmte', (('Kans op 20° of meer', 't20'), ('Kans op 25° of meer', 't25'), ('Kans op 30° of meer', 't30')), '#cf4a1a', '')):
        toon = [(n, [D['kans'][k].get(d) for d in dagen]) for n, k in rijen]
        toon = [(n, w) for n, w in toon if max([v for v in w if goed(v)] or [0]) >= 5]
        if not toon:
            continue
        s = Doek(dagen)
        s.dagen_as(14)
        h = 42
        for n, w in toon:
            h = s.kansrij(h, n, w, kleur)
        kans, naam, dag = max((v, n, d) for n, w in toon for v, d in zip(w, dagen) if goed(v))
        kort = naam.split(' (')[0].replace('Kans op ', '')
        uit += kaart(titel, f'Grootste kans: {nl(kans)}% op {kort}, {dagnaam(dag)}.', s.svg(h))
    return uit


STIJL = f'''*{{box-sizing:border-box}}body{{margin:0;background:#eee9e1;font-family:"Liberation Sans",Arial,Helvetica,sans-serif;color:{INKT}}}
#p{{width:{B + 32}px;padding:4px 4px 10px;background:#eee9e1}}h1{{font-size:23px;margin:6px 6px 2px}}.o{{font-size:15px;line-height:1.4;margin:0 6px 12px;color:{ZACHT}}}
.k{{background:#fff;border:1px solid #d8cfc0;border-radius:14px;padding:14px 11px 10px;margin:0 0 12px}}h2{{font-size:20px;margin:0 6px 3px}}.k p{{font-size:16px;line-height:1.35;margin:0 6px 10px;color:#33495a}}
svg{{display:block;font-family:inherit}}.l{{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:14px;margin:8px 6px 2px;color:{ZACHT}}}.l span{{display:flex;align-items:center;gap:6px}}.l i{{width:14px;height:14px;border-radius:4px}}'''


def pagina(D, n):
    dagen = D['dagen'][:n]
    # Een laatste dag zonder enige berekening geeft alleen streepjes.
    while len(dagen) > 5 and not any(band(D[k].get(dagen[-1])) for k in ('tx', 'rain', 'gust', 'sun')):
        dagen = dagen[:-1]
    onderdelen = [f(D, dagen) for f in (temperatuur, neerslag, wind, zon, seizoen)]
    if sum(bool(o) for o in onderdelen[:4]) < 3:
        raise ValueError('Te weinig pluimgegevens')
    wanneer = ''
    if D.get('opgehaald'):
        t = datetime.fromisoformat(str(D['opgehaald']).replace('Z', '+00:00')) if isinstance(D['opgehaald'], str) else datetime.fromtimestamp(D['opgehaald'] / 1000, ZoneInfo('UTC'))
        t = t.astimezone(ZoneInfo('Europe/Amsterdam'))
        wanneer = f' Opgehaald op {t.day} {MAAND[t.month - 1]} om {t:%H:%M}.'
    bron = ' en '.join(D.get('bronnen') or []) or 'ensembles'
    return (f'<!doctype html><html lang="nl"><meta charset="utf-8"><style>{STIJL}</style><div id="p"><h1>Randstad, komende {len(dagen)} dagen</h1>'
            f'<div class="o">Lijn of donkere staaf: de middelste verwachting. Licht vlak: daar komt 60% van de berekeningen op uit.</div>'
            + ''.join(onderdelen) + f'<div class="o" style="margin-bottom:0">Bron: {escape(bron)}, via Open-Meteo.{wanneer}</div></div></html>')


async def maak_pluimen(uit, manifest, executable_path=None):
    from playwright.async_api import async_playwright
    D = json.loads((Path(uit) / 'pluimdata.json').read_text(encoding='utf-8'))
    klaar = {}
    async with async_playwright() as p:
        browser = await p.chromium.launch(**({'executable_path': executable_path} if executable_path else {}))
        try:
            page = await browser.new_page(viewport={'width': B + 32, 'height': 1200}, device_scale_factor=2, java_script_enabled=False)
            beelden = {}
            for n in (5, 6, 7, 10, 15):
                if len(D['dagen']) < n:
                    continue
                await page.set_content(pagina(D, n), wait_until='load', timeout=6000)
                beeld = await page.locator('#p').screenshot(type='png', animations='disabled', timeout=8000)
                if len(beeld) < 25000:
                    raise ValueError(f'Pluim {n} dagen lijkt leeg')
                beelden[n] = beeld
        finally:
            await browser.close()
    # Pas opslaan als alles gelukt is, zodat oude en nieuwe stijl niet door elkaar lopen.
    for n, beeld in beelden.items():
        naam = 'pluimen.png' if n == 15 else f'pluimen-{n}dagen.png'
        (Path(uit) / naam).write_bytes(beeld)
        klaar['pluimen' if n == 15 else f'pluimen_{n}'] = naam
        print(f'Nieuwe pluim {n} dagen: {len(beeld)} bytes', flush=True)
    return {**manifest, 'assets': {**manifest.get('assets', {}), **klaar}}
