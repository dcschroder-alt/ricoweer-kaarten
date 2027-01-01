"""Avond, nacht, dagdelen en middernacht uit dezelfde pluimuren (Randstad).

manifest['uren'] = {'2026-12-27T13:00': [temp, neerslag, kans, zon, wind, windstoot]}
Neerslag, zon en windstoten horen bij het uur vóór het tijdstip. Per dag worden
de uren geschaald naar de gezamenlijke dagcijfers, zodat alles bij elkaar past.
"""
import re
from datetime import date, datetime, timedelta

from cijfers import daglengte, finite, heel, holiday, naam, valid

T, R, K, Z, W, G = range(6)


def _uur(d, u):
    return (datetime(d.year, d.month, d.day) + timedelta(hours=u)).isoformat(timespec='minutes')


def geschaald(manifest):
    """Uren waarvan maximum, minimum, regen en zon bij de dagcijfers passen."""
    ruw = manifest.get('uren') or {}
    uit = {k: list(v) for k, v in ruw.items() if isinstance(v, list) and len(v) == 6 and finite(v[T]) and finite(v[R])}
    for r in valid(manifest.get('days', [])):
        temps = [_uur(r['d'], u) for u in range(24) if _uur(r['d'], u) in uit]
        som = [_uur(r['d'], u) for u in range(1, 25) if _uur(r['d'], u) in uit]
        if len(temps) < 23 or len(som) < 23:
            continue
        t = [ruw[k][T] for k in temps]
        lo, hi = min(t), max(t)
        f = (r['max'] - r['min']) / (hi - lo) if hi - lo >= 1 else 0
        for k in temps:
            uit[k][T] = r['min'] + (ruw[k][T] - lo) * f if .3 <= f <= 4 else ruw[k][T] + (r['max'] + r['min'] - hi - lo) / 2
        for veld, doel, grens in ((R, r['rain'], 99), (Z, r['sun'], 1)):
            waarden = [ruw[k][veld] for k in som]
            if not all(finite(v) for v in waarden) or sum(waarden) < .05:
                continue
            for k in som:
                uit[k][veld] = min(grens, ruw[k][veld] * doel / sum(waarden))
    return uit


def deel(uren, d, a, b):
    """Samenvatting van uur a tot b (b mag na middernacht liggen), of None."""
    temp = [uren.get(_uur(d, u)) for u in range(a, b)]
    eind = [uren.get(_uur(d, u)) for u in range(a + 1, b + 1)]
    if not temp or not all(temp) or not all(eind):
        return None
    lijst = lambda rij, i: [x[i] for x in rij] if all(finite(x[i]) for x in rij) else None
    wind, stoot, zon, kans = lijst(temp, W), lijst(eind, G), lijst(eind, Z), lijst(eind, K)
    return {'lo': min(x[T] for x in temp), 'hi': max(x[T] for x in temp), 'rain': sum(x[R] for x in eind),
            'kans': max(kans) if kans else None, 'zon': sum(zon) if zon else None,
            'wind': sum(wind) / len(wind) if wind else None, 'stoot': max(stoot) if stoot else None}


def licht(d, a, b):
    """Uren daglicht tussen a en b, met de zon op zijn hoogst rond 12:40 of 13:40."""
    midden, half = 13.67 if _zomer(d) else 12.67, daglengte(d) / 2
    return max(0, min(b, midden + half) - max(a, midden - half))


def _tz():
    from geschiedenis import TZ
    return TZ


def _zomer(d):
    return bool(datetime(d.year, d.month, d.day, 12, tzinfo=_tz()).dst())


def is_nat(s):
    return s['rain'] >= .3 and (s['kans'] is None or s['kans'] >= 30)


def _nachtkou(t, kies, gelijk=False):
    """De nachttemperatuur: (vervolg na 'In de nacht ...', losse zin), met afwisseling per dag."""
    g = heel(t)
    if g <= -1:
        z = f'vriest het {"licht" if g > -5 else "matig" if g > -10 else "streng"}, rond {g} graden'
        return z, 'Het ' + z.replace(' het', '', 1) + '.'
    if g == 0:
        return 'daalt de temperatuur tot rond het vriespunt', 'De temperatuur daalt tot rond het vriespunt.'
    if gelijk:
        return f'blijft het rond {g} graden', f'Het blijft rond {g} graden.'
    return kies('kou', ((f'koelt het af naar ongeveer {g} graden', f'Het koelt af naar ongeveer {g} graden.'),
                        (f'ligt het minimum rond {g} graden', f'Het minimum ligt rond {g} graden.'),
                        (f'daalt de temperatuur tot ongeveer {g} graden', f'De temperatuur daalt tot ongeveer {g} graden.')))


def avond_nacht(*args, **kw):
    """Avond- en nachtzinnen, met '1 graad' en rond of onder het vriespunt 'neerslag' in plaats van regen."""
    uit = _avond_nacht(*args, **kw)
    if re.search(r'vriest het|Het vriest|vriespunt', uit):
        uit = uit.replace('regent het van tijd tot tijd', 'valt er van tijd tot tijd neerslag').replace('af en toe regen', 'af en toe neerslag').replace('nog regen', 'nog neerslag')
    return re.sub(r'((?:rond|ongeveer) -?1) graden', r'\1 graad', uit)


def _avond_nacht(uren, d, dag_nat, vandaag, kies, vanaf=18, sneeuw=0, nu=False, avond_al=False):
    """Eén of twee zinnen over de avond en de nacht na dag d. Leeg zonder uren."""
    av = deel(uren, d, vanaf, 24) if vanaf < 23 else None
    na = deel(uren, d, 24, 32 if d.month in (10, 11, 12, 1, 2, 3) else 31)
    if not na:
        return ''
    heden = d == vandaag and not nu      # overdag geschreven: 'vanavond en de komende nacht'
    nacht = 'Vannacht' if nu else 'De komende nacht' if heden else f'In de nacht naar {naam(d + timedelta(days=1), vandaag)}'
    # 'Blijft rond' alleen als het echt gelijk blijft: overdag niet meer dan een graad warmer.
    dag = av if nu else deel(uren, d, 12, 24)
    kou, los = _nachtkou(na['lo'], kies, bool(dag) and heel(dag['hi']) - heel(na['lo']) <= 1)
    nn = is_nat(na)
    wit = ', mogelijk ook met sneeuw' if sneeuw >= 40 and na['lo'] <= 1.5 else ''
    if not av:
        return f'{nacht} {kou}.' + ((' Er valt dan af en toe regen' if na['rain'] >= 2 else ' Er kan dan een bui vallen') + wit + '.' if nn else '')
    an = is_nat(av)
    if avond_al and nn:
        # De dagzin noemt de avond al: dan alleen nog de nacht.
        return f'{nacht} ' + ('valt er nog af en toe regen' if na['rain'] >= 2 else 'kan er nog een bui vallen') + wit.replace('mogelijk ook', 'misschien') + '. ' + los
    if an and nn:
        # Avond en nacht allebei nat: samen in een zin.
        wie = 'Vanavond en vannacht' if nu else 'Vanavond en de komende nacht' if heden else kies('avw', (f"'s Avonds en {nacht[0].lower()}{nacht[1:]}", f'Ook in de avond en {nacht[0].lower()}{nacht[1:]}'))
        if av['rain'] >= 2 and na['rain'] >= 2:
            uit = f'{wie} regent het van tijd tot tijd'
        elif av['rain'] >= 2:
            uit = f'{wie} valt er nog regen, later wordt het minder'
        elif na['rain'] >= 2:
            uit = f'{wie} valt er af en toe regen, later wat meer'
        else:
            uit = f'{wie} ' + kies('avn', ('kan er een bui vallen', 'is een bui mogelijk'))
            wit = wit.replace('mogelijk ook', 'misschien')
        return uit + wit + '. ' + los
    if not an and not nn and not dag_nat:
        # Hele etmaal droog: in één zin.
        if nu:
            return f'Vanavond en vannacht blijft het droog. {los}'
        if heden:
            return f'Vanavond en de komende nacht blijft het droog. {los}'
        return kies('avd', ('De avond en nacht verlopen droog. ', 'Ook in de avond en nacht blijft het droog. ')) + los
    wie = 'Vanavond' if nu or heden else "'s Avonds"
    if an and avond_al:
        return f'{nacht} {kou}' + (' en wordt het droog.' if heel(na['lo']) >= 1 else '. Het wordt dan droog.')
    if an:
        uit = f'{wie} ' + ('regent het van tijd tot tijd. ' if av['rain'] >= 2 else kies('avn', ('kan er een bui vallen. ', 'is een bui mogelijk. ')))
        return uit + f'{nacht} {kou}' + (' en wordt het droog.' if heel(na['lo']) >= 1 else '. Het wordt dan droog.')
    uit = f'{wie} ' + ('is het droog. ' if nu or not dag_nat else kies('avo', ('is het overwegend droog. ', 'wordt het droger. '))) + f'{nacht} {kou}'
    return uit + (('. Er valt dan af en toe regen' if na['rain'] >= 2 else '. Er kan dan een bui vallen') + wit if nn else '') + '.'


def buiten_overdag(uren, d):
    """'nacht' of 'avond' als de neerslag bijna helemaal buiten 6-18 uur valt."""
    a, b, c = deel(uren, d, 0, 6), deel(uren, d, 6, 18), deel(uren, d, 18, 24)
    if not (a and b and c):
        return ''
    if b['rain'] >= .5 or b['rain'] > .25 * (a['rain'] + b['rain'] + c['rain']):
        return ''
    return 'nacht' if a['rain'] >= c['rain'] else 'avond'


def oud_en_nieuw(manifest):
    """(tekst, dagen vooruit) voor middernacht, alleen van 26 t/m 31 december."""
    n, nu = manifest.get('nieuwjaar'), datetime.fromisoformat(manifest['publishedAt'])
    if not n or not finite((n.get('t') or [None] * 3)[1]):
        return None
    if nu.month != 12 or nu.day < 26 or n['tijd'][:10] != f'{nu.year + 1}-01-01':
        return None
    kans, g = n.get('kans'), heel(n['t'][1])
    weer = 'is het weer nog onzeker' if not finite(kans) else 'is het waarschijnlijk droog' if kans < 25 else 'is het vaker droog dan nat, maar een bui is mogelijk' if kans < 45 else 'is het nog onzeker of het droog blijft' if kans < 60 else 'valt er waarschijnlijk neerslag'
    s = f'Rond middernacht {weer}. ' + (f'Het is dan ongeveer {g} graden.' if g > 0 else 'De temperatuur ligt dan rond het vriespunt.' if g == 0 else f'Het vriest dan, rond {g} graden.')
    if finite(n.get('sneeuw')) and n['sneeuw'] >= 20:
        s += f' Er is ook kans op sneeuw, ongeveer {5 * heel(n["sneeuw"] / 5)} procent.'
    w, stoot = n.get('wind'), n.get('stoot')
    if finite(w):
        s += ' Er staat ' + ('weinig wind, dus rook van vuurwerk kan blijven hangen.' if w < 9 else 'een zwakke wind.' if w < 12 else 'een matige wind.' if w < 29 else 'een vrij krachtige wind.' if w < 39 else 'een krachtige wind.' if w < 50 else 'een harde wind.')
    if finite(stoot) and stoot >= 50:
        s += f' Windstoten zijn mogelijk tot rond {5 * heel(stoot / 5)} km/u.'
    return s, (date(nu.year, 12, 31) - nu.date()).days, kans


# soort, icoon, tekst, drempel in procenten
KANSEN = (('sneeuw', '🌨️', 'Kans op sneeuw', 20), ('vorst', '🧊', 'Kans op vorst', 30),
          ('t30', '🔥', 'Kans op 30 graden of meer', 15), ('t25', '☀️', 'Kans op 25 graden of meer', 30),
          ('g75', '💨', 'Kans op zware windstoten', 15))


def kansregels(manifest, data):
    """[(icoon, kop, tekst)] voor kansen in de komende tien dagen, passend bij het seizoen."""
    rijen, bron, uit = valid(manifest.get('days', []))[:10], manifest.get('kansen') or {}, []
    wie = lambda d: holiday(d) or f'{naam(d)} {d.day} {("januari februari maart april mei juni juli augustus september oktober november december").split()[d.month - 1]}'
    for soort, icoon, kop, drempel in KANSEN:
        paren = [(v, r['d']) for r in rijen if finite(v := (bron.get(soort) or {}).get(r['date'])) and v >= drempel]
        if not paren or (soort == 't25' and any(k == 'Kans op 30 graden of meer' for _, k, _ in uit)):
            continue
        top, d = max(paren, key=lambda p: (p[0], -p[1].toordinal()))
        if top >= 90 and soort in ('vorst', 't25') and len(paren) >= 5:
            uit.append((icoon, kop, 'vrijwel elke dag'))
            continue
        uit.append((icoon, kop, f'het grootst op {wie(d)}, ongeveer {min(95, 5 * heel(top / 5))}%'))
    dagen = [x for x in (data.get('localDetails') or {}).get('dagen', [])[:7] if isinstance(x, dict) and finite(x.get('onweer')) and x['onweer'] >= .15]
    if dagen:
        d = date.fromisoformat(max(dagen, key=lambda x: x['onweer'])['date'])
        uit.append(('⛈️', 'Kans op onweer', f'vooral op {wie(d)}'))
    return uit


def beste_moment(uren, d, vanaf=8):
    """(van, tot, soort): soort is 'droog' of 'kans' (grootste kans op droog). Anders None."""
    midden, half = 13.67 if _zomer(d) else 12.67, daglengte(d) / 2
    a, b = max(vanaf, 8, int(midden - half) + 1), min(21, int(midden + half) + 1)
    if b - a < 3:
        return None
    vak = {u: uren.get(_uur(d, u + 1)) for u in range(a, b)}
    if not all(vak.values()) or not all(uren.get(_uur(d, u)) for u in range(a, b)):
        return None
    zon = lambda u: vak[u][Z] if finite(vak[u][Z]) else 0
    kans = lambda u: vak[u][K] if finite(vak[u][K]) else 100 if vak[u][R] >= .1 else 0
    droog = lambda u: kans(u) < 30 and vak[u][R] < .15
    blokken = [(i, j) for i in range(a, b) for j in range(i + 2, min(b, i + 5) + 1) if all(droog(u) for u in range(i, j))]
    if not blokken:
        i = min(range(a, b - 2), key=lambda i: (round(sum(kans(u) for u in range(i, i + 3)) / 5), -sum(zon(u) for u in range(i, i + 3))))
        k = max(kans(u) for u in range(i, i + 3))
        if k >= 70:
            return None
        return i, i + 3, 'kans'
    # Lang en zonnig wint; bij gelijke zon telt het warmste deel van de dag.
    def punten(p):
        i, j = p
        return sum(zon(u) + .25 + .02 * uren[_uur(d, u)][T] for u in range(i, j))
    i, j = max(blokken, key=punten)
    return i, j, 'droog'


def gevaar(manifest, data):
    """Redenen om de KNMI-waarschuwingen te bekijken, uit de eigen verwachting tot 48 uur vooruit."""
    rijen, kans, uit = valid(manifest.get('days', [])), manifest.get('kansen') or {}, []
    vandaag = date.fromisoformat(manifest['publishedAt'][:10])
    extra = {x['date']: x for x in (data.get('localDetails') or {}).get('dagen', []) if isinstance(x, dict) and x.get('date')}
    for r in rijen:
        if not 0 <= (r['d'] - vandaag).days <= 2:
            continue
        v = lambda s: x if finite(x := (kans.get(s) or {}).get(r['date'])) else 0
        e = extra.get(r['date']) or {}
        for klopt, woord in ((v('stoten') >= 75 or v('g75') >= 40, 'zware windstoten'), (v('sneeuw') >= 60 and r['min'] <= 1.5, 'sneeuw'),
                             (r['rain'] >= 30, 'veel regen'), (finite(e.get('onweer')) and e['onweer'] >= .25 and r['rain'] >= 1, 'onweer'),
                             (r['max'] >= 35, 'grote hitte'), (r['min'] <= -10, 'strenge vorst')):
            if klopt and woord not in [w for w, _ in uit]:
                uit.append((woord, r['d']))
    return uit
