"""Tekening bovenaan de site: een Hollands landschap dat meekleurt met weer, uur en seizoen.

Alles komt uit manifest['uren'] en de dagcijfers; er worden geen nieuwe weerdata opgehaald.
"""
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from cijfers import daglengte, finite, gelijk, heel, symboolcode, valid
from symbolen import NAAM, maanvorm
from uren import K, R, T, Z, _zomer, geschaald

W, H, HOR = 900, 420, 292            # breedte, hoogte en horizon
WEEKDAG = 'maandag dinsdag woensdag donderdag vrijdag zaterdag zondag'.split()
MAAND = 'januari februari maart april mei juni juli augustus september oktober november december'.split()


def zonnetijden(d):
    midden, half = (13.67 if _zomer(datetime(d.year, d.month, d.day, 12)) else 12.67), daglengte(d) / 2
    return midden - half, midden + half


def blokcode(uren, van, tot, sneeuw=0, nacht=False):
    """Symbool voor de uren van..tot (datetimes) uit de pluimuren, of None."""
    n = int((tot - van).total_seconds() // 3600)
    eind = [uren.get((van + timedelta(hours=i + 1)).isoformat(timespec='minutes')) for i in range(n)]
    if not eind or not all(eind):
        return None
    mm, kans = sum(u[R] for u in eind if finite(u[R])), max((u[K] for u in eind if finite(u[K])), default=0)
    zonuren = [u[Z] for u in eind if finite(u[Z])]
    zon = sum(zonuren) / len(zonuren) if zonuren else 0
    warmst = max((u[T] for u in eind if finite(u[T])), default=10)
    if kans >= 40 and mm >= .06 * n or kans >= 65:
        helder = nacht or zon >= .3
        if finite(sneeuw) and sneeuw >= 45 and warmst < 5:
            return 'nattesneeuw' if warmst >= 2.5 else 'sneeuwbui' if helder else 'sneeuw'
        per_uur = mm / n
        if per_uur >= .9:
            return 'hevig'
        if per_uur < .12:
            return 'buitje' if helder else 'lichteregen'
        return 'buien' if not nacht and helder else 'regen'
    if nacht:
        return 'half'
    return next(c for g, c in ((.75, 'zon'), (.55, 'licht'), (.3, 'half'), (.12, 'veel'), (-1, 'bewolkt')) if zon >= g)


def _meng(a, b, f):
    p = lambda k: [int(k[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{heel(x + (y - x) * f):02x}' for x, y in zip(p(a), p(b)))


def gegevens(manifest):
    """Wat er op de tekening staat, of None als de uren ontbreken."""
    nu = datetime.fromisoformat(manifest['publishedAt']).replace(tzinfo=None)
    m = gelijk(manifest)
    uren, dagen = geschaald(m), {r['d']: r for r in valid(m.get('days', []))}
    vandaag, uur = dagen.get(nu.date()), nu.replace(minute=0, second=0, microsecond=0)
    kans = lambda d: ((manifest.get('kansen') or {}).get('sneeuw') or {}).get(d.isoformat()) or 0
    op, onder = zonnetijden(nu.date())
    u = nu.hour + nu.minute / 60
    donker = not op - .5 <= u <= onder + .5
    from nacht import Nacht, maanfase, maanplek, nachtnaam
    n = Nacht(manifest)
    code = n.code(uur, uur + timedelta(hours=2)) if donker else blokcode(uren, uur, uur + timedelta(hours=2), kans(nu.date()))
    if code is None:
        return None
    if code in ('bewolkt', 'veel') and nu.date().isoformat() in (manifest.get('mistdagen') or []) and nu.hour < 11:
        code = 'mist'
    avond = nu.hour >= 18 or not vandaag          # 's avonds begint de lijst met dagen bij morgen
    if nu.hour < 12 and not vandaag:
        return None
    if avond:
        nacht = [uren.get((uur + timedelta(hours=i)).isoformat(timespec='minutes')) for i in range(0, 32 - nu.hour)]
        if not all(nacht):
            return None
        kop, temp = 'Vanavond en vannacht', min(x[T] for x in nacht)
        tekst = n.code(uur, datetime.combine(nu.date(), datetime.min.time()) + timedelta(hours=30))
    else:
        kop, temp = 'Vandaag', vandaag['max']
        tekst = symboolcode(vandaag, nu.date(), kans(nu.date()))   # zelfde als in de dagstrook
    if tekst is None:
        return None
    woord = ('Kans op een bui' if tekst == 'buitje' else nachtnaam(tekst)) if avond else NAAM[tekst]
    return {'nu': nu, 'code': code, 'kop': kop, 'temp': heel(temp), 'weer': woord, 'op': op, 'onder': onder, 'u': u, 'donker': donker, 'maan': (*maanfase(nu), *maanplek(nu))}


def _wolk(x, y, s, vul, onder, dek=1.0):
    return (f'<g transform="translate({x} {y}) scale({s})" opacity="{dek}"><path d="M-78 22a26 26 0 0 1 4-51 40 40 0 0 1 66-26 48 48 0 0 1 78 22 28 28 0 0 1 12 55Z" fill="{vul}"/>'
            f'<path d="M-78 22a26 26 0 0 1-22-18c30 12 150 14 204-6a28 28 0 0 1-22 24Z" fill="{onder}" opacity=".6"/></g>')


def teken(g, seizoen=None):
    rnd, d = random.Random(g['nu'].toordinal()), g['nu'].date()
    seizoen = seizoen or ('winter', 'lente', 'zomer', 'herfst')[d.month % 12 // 3]
    code, u, op, onder = g['code'], g['u'], g['op'], g['onder']
    nat = code in ('regen', 'hevig', 'lichteregen', 'buien', 'buitje', 'nattesneeuw', 'onweer', 'ijzel')
    sneeuwt = code in ('sneeuw', 'sneeuwbui', 'nattesneeuw')
    wit = code in ('sneeuw', 'sneeuwbui')
    grauw = {'zon': 0, 'licht': .05, 'half': .15, 'buitje': .3, 'veel': .4, 'buien': .4, 'sneeuwbui': .4}.get(code, .8)
    # Licht: 0 is nacht, 1 is volle dag; schemer rond opkomst en ondergang.
    rand = min(u - op, onder - u)
    licht = max(0, min(1, (rand + .7) / 1.5))
    schemer = max(0, 1 - abs(rand - .1) / 1.1)
    boven = _meng(_meng('#0b1a33', '#2f86cc', licht), _meng('#141c28', '#8495a4', licht), grauw)
    laag = _meng(_meng('#22395c', '#bfe2f5', licht), _meng('#28323f', '#d3dce3', licht), grauw)
    if schemer:
        laag = _meng(laag, '#f6a15c', schemer * (1 - grauw) * .85)
        boven = _meng(boven, '#4a4f8c', schemer * (1 - grauw) * .5)
    dim = .32 + .68 * licht                         # het land wordt donkerder in de nacht
    kleur = lambda k: _meng('#0d1826', k, dim)
    uit = [f'<defs><linearGradient id="l" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{boven}"/><stop offset="1" stop-color="{laag}"/></linearGradient>'
           '<radialGradient id="g"><stop offset="0" stop-color="#fff3b8" stop-opacity=".95"/><stop offset=".35" stop-color="#ffd978" stop-opacity=".45"/><stop offset="1" stop-color="#ffd978" stop-opacity="0"/></radialGradient>'
           '<linearGradient id="t" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#0c2238" stop-opacity=".5"/><stop offset=".5" stop-color="#0c2238" stop-opacity=".16"/><stop offset=".8" stop-color="#0c2238" stop-opacity="0"/></linearGradient><filter id="s" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="1.5" stdDeviation="4" flood-color="#0a1d30" flood-opacity=".6"/></filter></defs>'
           f'<rect width="{W}" height="{HOR + 6}" fill="url(#l)"/>']
    if licht < .35 and grauw < .7:
        for _ in range(60):
            uit.append(f'<circle cx="{rnd.uniform(0, W):.0f}" cy="{rnd.uniform(6, 215):.0f}" r="{rnd.choice((.9, 1.2, 1.7))}" fill="#fff" opacity="{rnd.uniform(.4, .95) * (1 - licht * 2):.2f}"/>')
    # Zon of maan, op zijn plek in de lucht.
    if grauw < .75:
        if licht > .15:
            f = max(0, min(1, (u - op) / (onder - op)))
            zx, zy = 470 + 380 * f, 268 - 200 * (1 - (2 * f - 1) ** 2) * (.62 if seizoen == 'winter' else 1)
            uit.append(f'<circle cx="{zx:.0f}" cy="{zy:.0f}" r="120" fill="url(#g)"/><circle cx="{zx:.0f}" cy="{zy:.0f}" r="33" fill="{_meng("#ffe27a", "#ff9a4d", schemer)}"/>')
        else:
            # Zoals hij er nu echt bij staat: vorm, hoogte en richting (oost links, west rechts).
            k, wassend, hoogte, richting = g.get('maan') or (.2, True, 40, 180)
            if hoogte > 2 and k >= .02:
                mx, my = 430 + 420 * max(0, min(1, (richting - 60) / 240)), max(56, 262 - 3.6 * hoogte)
                uit.append(f'<circle cx="{mx:.0f}" cy="{my:.0f}" r="92" fill="url(#g)" opacity="{.1 + .3 * k:.2f}"/><circle cx="{mx:.0f}" cy="{my:.0f}" r="34" fill="#aebdd0" opacity=".13"/><path d="{maanvorm(k, wassend, round(mx), round(my), 34)}" fill="#ffeab0"/>')
    # Wolken
    vul, od = _meng('#33465c', '#ffffff', licht), _meng('#1f3044', '#c4d5e2', licht)
    if grauw >= .7:
        donker = code in ('hevig', 'onweer')
        vul, od = _meng('#2a3848', '#8d9daa' if donker else '#c2ccd4', licht), _meng('#1d2835', '#647685' if donker else '#a0aeb9', licht)
    plek = {'zon': [], 'licht': [(800, 150, .55)], 'half': [(800, 128, .9), (560, 82, .6)], 'buitje': [(790, 118, 1.05), (560, 88, .75)],
            'veel': [(800, 118, 1.1), (600, 84, .95), (380, 66, .8), (150, 80, .7)], 'buien': [(800, 112, 1.2), (610, 86, 1.05), (390, 70, .8), (170, 66, .7)],
            'sneeuwbui': [(800, 112, 1.2), (610, 86, 1.05), (390, 70, .8), (170, 66, .7)]}.get(code)
    if plek is None:
        plek = [(860, 96, 1.45), (690, 66, 1.35), (500, 88, 1.3), (300, 58, 1.3), (110, 84, 1.3), (590, 128, 1.0), (790, 146, .95)]
    uit += [_wolk(x + rnd.randint(-14, 14), y + rnd.randint(-6, 6), s, vul, od, .96) for x, y, s in plek]
    # Verre bomenrij, dorp en kerk
    ver = kleur(_meng({'winter': '#6d7f86', 'lente': '#5f8f6a', 'zomer': '#4d8558', 'herfst': '#96794f'}[seizoen], laag, .35))
    pad = f'M0 {HOR + 4}'
    for x in range(0, W + 30, 30):
        pad += f'Q{x + 15} {HOR - rnd.randint(8, 20)} {x + 30} {HOR - 3}'
    uit.append(f'<path d="{pad}V{HOR + 6}H0Z" fill="{ver}"/>')
    steen, dak = kleur('#8d6a58'), kleur('#6b4438' if not wit else '#f0f5f9')
    raam = '#ffd977' if licht < .45 else kleur('#dce8f0')
    uit.append(f'<path d="M452 {HOR}v-46h16v46Z" fill="{steen}"/><path d="M449 {HOR - 46}l11-34 11 34Z" fill="{kleur("#4f6470")}"/><path d="M468 {HOR}v-20h40v20Z" fill="{steen}"/><path d="M465 {HOR - 20}l10-13h27l9 13Z" fill="{dak}"/>'
               f'<rect x="457" y="{HOR - 36}" width="6" height="8" rx="3" fill="{raam}"/><rect x="476" y="{HOR - 14}" width="5" height="8" fill="{raam}"/><rect x="489" y="{HOR - 14}" width="5" height="8" fill="{raam}"/>')
    for hx in (520, 556, 408):
        uit.append(f'<path d="M{hx} {HOR + 1}v-13h26v13Z" fill="{steen}"/><path d="M{hx - 3} {HOR - 12}l16-14 16 14Z" fill="{dak}"/><rect x="{hx + 5}" y="{HOR - 9}" width="5" height="5" fill="{raam}"/><rect x="{hx + 15}" y="{HOR - 9}" width="5" height="5" fill="{raam}"/>')
    # Weiland
    gras = {'winter': ('#8ea77a', '#6f8c60'), 'lente': ('#8fcf6c', '#62ad4b'), 'zomer': ('#86c25c', '#5a9d43'), 'herfst': ('#a5ad62', '#83914c')}[seizoen]
    if wit:
        gras = ('#f7fbfe', '#d5e3ee')
    uit.append(f'<defs><linearGradient id="w" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{kleur(gras[0])}"/><stop offset="1" stop-color="{kleur(gras[1])}"/></linearGradient></defs><rect y="{HOR}" width="{W}" height="{H - HOR}" fill="url(#w)"/>')
    # Tulpenvelden in april en begin mei
    if (d.month == 4 or d.month == 5 and d.day < 8) and not wit:
        for i, k in enumerate(('#e8413c', '#ffcc33', '#e85fa3', '#ff8a3c')):
            a, b = HOR + 6 + i * 7 + i * i * 1.6, HOR + 6 + (i + 1) * 7 + (i + 1) ** 2 * 1.6 - 2
            uit.append(f'<path d="M560 {a:.0f}H{W}V{b:.0f}H{548 - i * 9}Z" fill="{kleur(k)}"/>')
    # Sloot met weerspiegeling
    water = _meng(laag, kleur('#4d86a8'), .45)
    uit.append(f'<path d="M352 {HOR + 1}h14C372 328 470 360 560 {H}H250C330 372 350 330 352 {HOR + 1}Z" fill="{water}" stroke="{kleur("#5d7b4c" if not wit else "#b9cddb")}" stroke-width="3"/>'
               f'<path d="M340 392h62M392 372h54M358 346h26M420 404h70" stroke="#ffffff" stroke-width="2.4" stroke-linecap="round" opacity="{.18 + .3 * licht:.2f}"/>')
    # Knotwilgen langs de sloot
    stam, blad = kleur('#6a5240'), {'lente': '#7cbf58', 'zomer': '#4f9443', 'herfst': '#d08a35'}.get(seizoen)
    for bx, by, bs in ((590, 356, 1.0), (520, 326, .66), (478, 310, .45)):
        tak = ''.join(f'<path d="M0 -40Q{a * .5:.0f} -62 {a} {-78 + abs(a) * .5:.0f}"/>' for a in (-26, -17, -8, 0, 8, 17, 26))
        kruin = f'<ellipse cx="0" cy="-62" rx="31" ry="25" fill="{kleur(blad)}"/><ellipse cx="-9" cy="-69" rx="15" ry="11" fill="{kleur(_meng(blad, "#ffffff", .22))}"/>' if blad and not wit else ''
        kap = '<path d="M-10 -43q10 -8 20 0Z" fill="#fff"/>' if wit else ''
        uit.append(f'<g transform="translate({bx} {by}) scale({bs})"><path d="M-7 0-6-38h12L7 0Z" fill="{stam}"/><circle cx="0" cy="-40" r="9" fill="{stam}"/><g fill="none" stroke="{stam}" stroke-width="2.6" stroke-linecap="round">{tak}</g>{kruin}{kap}</g>')
    # Molen
    m1, m2 = kleur('#5a4a3e'), kleur('#8b5e45')
    wiek = lambda h: f'<g transform="rotate({h})"><path d="M0 0V-88" stroke="{m1}" stroke-width="4"/><path d="M3-20h15v-66H3Z" fill="{kleur("#f4ead6")}" opacity=".93"/><path d="M3-36h15M3-52h15M3-68h15M10-20v-66" stroke="{m1}" stroke-width="1.3"/></g>'
    hoek = rnd.randint(8, 80)
    uit.append(f'<g transform="translate(748 322)"><path d="M-34 0-20-88h40L34 0Z" fill="{m2}"/><path d="M-34 0-20-88h12L-14 0Z" fill="#fff" opacity=".12"/><path d="M-44-34h88l-4 8h-80Z" fill="{m1}"/><path d="M-23-88q23-34 46 0Z" fill="{m1 if not wit else "#eef4f8"}"/>'
               f'<rect x="-7" y="-22" width="14" height="22" rx="6" fill="{m1}"/><rect x="-5" y="-66" width="10" height="13" rx="2" fill="{raam}"/><rect x="12" y="-18" width="8" height="9" fill="{raam}"/><g transform="translate(0 -92)">{"".join(wiek(hoek + 90 * i) for i in range(4))}<circle r="5" fill="{m1}"/></g></g>')
    # Koeien staan buiten van april tot en met oktober
    if 4 <= d.month <= 10 and licht > .4 and not wit:
        for kx, ky, ks, om in ((655, 392, .95, 1), (842, 380, .8, -1), (150, 338, .5, 1)):
            uit.append(f'<g transform="translate({kx} {ky}) scale({ks * om} {ks})"><path d="M-22-6v18M-14-6v18M12-6v18M19-6v18" stroke="{kleur("#3a3533")}" stroke-width="4"/><rect x="-26" y="-24" width="50" height="22" rx="9" fill="{kleur("#fbfaf7")}"/><path d="M-20-24q8 14 16 0ZM4-24q0 18 14 14V-24ZM-26-10q8-4 10 8h-6Z" fill="{kleur("#33302f")}"/>'
                       f'<path d="M22-24l14-6q8 2 8 9t-8 8l-14 1Z" fill="{kleur("#33302f")}"/><ellipse cx="42" cy="-19" rx="4" ry="5" fill="{kleur("#eab9ae")}"/></g>')
    # Vuurwerk rond de jaarwisseling
    if (d.month, d.day) == (12, 31) and u >= 18 or (d.month, d.day) == (1, 1) and u < 3:
        import math
        for fx, fy, fr, k in ((520, 120, 56, '#ffd24a'), (640, 66, 42, '#ff6f91'), (830, 104, 50, '#7fe0ff'), (456, 50, 32, '#b6ff9a')):
            uit.append(f'<g stroke="{k}" stroke-width="2.6" stroke-linecap="round">' + ''.join(
                f'<path d="M{fx + math.cos(a) * fr * .32:.1f} {fy + math.sin(a) * fr * .32:.1f}L{fx + math.cos(a) * fr:.1f} {fy + math.sin(a) * fr:.1f}"/>' for a in (math.pi * i / 8 for i in range(16))) + f'</g><circle cx="{fx}" cy="{fy}" r="4" fill="#fff"/>')
    # Neerslag, mist en onweer
    if code == 'onweer':
        uit.append('<path d="M640 150l-26 62h22l-18 60 58-78h-26l22-44Z" fill="#ffe36b"/>')
    if nat:
        aantal, l = {'hevig': (190, 30), 'onweer': (150, 27), 'regen': (110, 23), 'buien': (80, 22), 'nattesneeuw': (45, 18)}.get(code, (38, 18))
        uit.append(f'<g stroke="{_meng("#8fb3cf", "#e6f3fc", licht) if grauw < .5 else _meng("#8fb3cf", "#f4faff", licht)}" stroke-width="2" stroke-linecap="round" opacity=".72">' + ''.join(
            f'<path d="M{x:.0f} {y:.0f}l{-l * .28:.0f} {l}"/>' for x, y in ((rnd.uniform(0, W + 20), rnd.uniform(110, H - 20)) for _ in range(aantal))) + '</g>')
    if sneeuwt:
        uit += [f'<circle cx="{rnd.uniform(0, W):.0f}" cy="{rnd.uniform(60, H):.0f}" r="{rnd.choice((2.2, 3, 4.2))}" fill="#fff" opacity=".92"/>' for _ in range(70 if code == 'nattesneeuw' else 130)]
    if code == 'mist':
        uit += [f'<rect x="-20" y="{y}" width="{W + 40}" height="{h}" rx="20" fill="{_meng("#5b6b7a", "#eef3f6", licht)}" opacity="{o}"/>' for y, h, o in ((170, 90, .45), (232, 80, .62), (290, 60, .55), (344, 80, .35))]
    # Tekst
    datum = f'{WEEKDAG[d.weekday()]} {d.day} {MAAND[d.month - 1]}'
    uit.append(f'<rect width="{W}" height="{H}" fill="url(#t)"/><g filter="url(#s)" fill="#ffffff" font-family="Liberation Sans,Arial,Helvetica,sans-serif"><text x="40" y="66" font-size="33" font-weight="700">{g["kop"]}</text>'
               f'<text x="34" y="188" font-size="128" font-weight="700">{g["temp"]}°</text><text x="40" y="240" font-size="36" font-weight="700">{g["weer"]}</text><text x="40" y="{H - 26}" font-size="25">Randstad · {datum}</text></g>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" fill="none">{"".join(uit)}</svg>'


async def maak_weerbeeld(uit, manifest, executable_path=None):
    """Schrijft weerbeeld.jpg en geeft het bijgewerkte manifest terug."""
    from playwright.async_api import async_playwright
    g = gegevens(manifest)
    if not g:
        raise ValueError('Uurgegevens onvolledig')
    async with async_playwright() as p:
        b = await p.chromium.launch(**({'executable_path': executable_path, 'args': ['--no-sandbox']} if executable_path else {}))
        try:
            q = await b.new_page(viewport={'width': W, 'height': H}, device_scale_factor=2, java_script_enabled=False)
            await q.set_content(f'<body style="margin:0"><style>svg{{display:block}}</style>{teken(g)}</body>', wait_until='load', timeout=8000)
            beeld = await q.screenshot(type='jpeg', quality=84, timeout=10000)
        finally:
            await b.close()
    if len(beeld) < 20000:
        raise ValueError('Tekening lijkt leeg')
    (Path(uit) / 'weerbeeld.jpg').write_bytes(beeld)
    print(f'Weerbeeld: {g["code"]}, {len(beeld)} bytes', flush=True)
    return {**manifest, 'weerbeeld': {'alt': f'{g["kop"]} in de Randstad: {g["temp"]} graden, {g["weer"][0].lower() + g["weer"][1:]}.'},
            'assets': {**manifest.get('assets', {}), 'weerbeeld': 'weerbeeld.jpg'}}
