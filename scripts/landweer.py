"""Korte verwachting voor heel Nederland, bij de weerkaart.

Gebruikt dezelfde landelijke scan als de kaart; de begintijd van de neerslag komt uit de app.
"""
import math
from datetime import date

from cijfers import RICHTING, daglengte, finite, heel, hoofd, samen
from kust import _bft, _midden

EILAND = {'Texel', 'Vlieland', 'Terschelling', 'Ameland', 'Schiermonnikoog'}
ZEE = EILAND | {'Den Helder', 'IJmuiden', 'Scheveningen', 'Hoek van Holland', 'Vlissingen', 'Middelburg', 'Harlingen'}
VOLGORDE = ['het westen', 'het noorden', 'het midden', 'het oosten', 'het zuiden']
KRACHT = ['zwak', 'zwak', 'zwak', 'matig', 'matig', 'vrij krachtig', 'krachtig', 'hard', 'stormachtig']


def streek(p):
    """Zelfde indeling als de regenzin in de app."""
    la, lo = p['lat'], p['lon']
    return 'het noorden' if la >= 52.75 else 'het westen' if lo < 4.95 else 'het oosten' if lo > 5.9 and la >= 51.75 else 'het zuiden' if la < 51.75 else 'het midden'


def _in(namen):
    return 'in ' + samen([n for n in VOLGORDE if n in namen])


def _plek(p):
    return ('op ' if p['point']['n'] in EILAND else 'in ') + p['point']['n']


def _neerslag(vak, Z, sneeuw):
    """Zin over neerslag per streek, en of er neerslag valt."""
    r = {n: v['rain'] for n, v in vak.items()}
    bui = Z >= .3
    hoog, laag = max(r.values()), min(r.values())
    if hoog < .3:
        return ('Het is overal droog, met veel zon.' if Z >= .6 else 'Het blijft droog en de zon schijnt geregeld.' if Z >= .35
                else 'Het blijft droog, maar de wolken hebben de overhand.' if Z >= .12 else 'Het blijft droog, maar het is vrijwel overal grijs.'), False
    nat = [n for n, v in r.items() if v >= 1.5]
    wat = 'valt sneeuw' if sneeuw else 'vallen buien' if bui else 'valt regen'
    if not nat:
        licht = [n for n, v in r.items() if v >= .3]
        iets = 'wat lichte sneeuw' if sneeuw else 'een enkele bui' if bui else 'wat lichte regen'
        if len(licht) >= 4:
            return f'Op veel plaatsen valt {iets}.', True
        return f'{hoofd(_in(licht))} valt {iets}, elders blijft het vrijwel droog.', True
    rest = [n for n in r if n not in nat]
    if rest:
        droog, minder = [n for n in rest if r[n] < .5], [n for n in rest if r[n] >= .5]
        if all(r[n] < .8 for n in rest):
            droog, minder = rest, []
        if not minder:
            slot = ('elders' if len(rest) > 2 else _in(rest)) + ' blijft het meestal droog.'
        elif droog:
            slot = f'{_in(droog)} blijft het meestal droog.'
        else:
            slot = ('elders' if len(rest) > 2 else _in(rest)) + ' valt er minder.'
        return f'Vooral {_in(nat)} {wat}, {slot}', True
    meest = [n for n, v in r.items() if v >= .85 * hoog]
    if hoog >= 4 and hoog >= 1.8 * laag and len(meest) <= 2:
        return f'In het hele land {wat}, het meest {_in(meest)}.', True
    return f'In het hele land {wat}.', True


def _zon(vak, Z, nat):
    z = {n: v['zon'] for n, v in vak.items()}
    top, laag = max(z.values()), min(z.values())
    if top - laag >= .35 and top >= .45:
        return f'De meeste zon is er {_in([n for n, v in z.items() if v >= top - .12][:3])}.'
    if not nat:
        return ''      # staat al in de eerste zin
    return ('Tussendoor is er flink wat ruimte voor de zon.' if Z >= .6 else 'Ook de zon schijnt geregeld.' if Z >= .35
            else 'De zon laat zich af en toe zien.' if Z >= .12 else 'De zon laat zich nauwelijks zien.')


def _sneeuw(pts):
    """Alleen bij echt koud weer; boven 5 graden is 'sneeuw' in de modellen vooral hagel."""
    wit = [p for p in pts if finite(p.get('snow')) and p['snow'] >= .3 and p['tx'] < 5]
    if len(wit) < 4:
        return '', False
    soort = 'sneeuw' if _midden([p['tx'] for p in wit]) <= 1.5 else 'natte sneeuw'
    waar = {n for n in VOLGORDE if (a := [p for p in pts if streek(p['point']) == n]) and sum(p in wit for p in a) >= .5 * len(a)}
    plek = 'op veel plaatsen' if len(wit) >= .4 * len(pts) or not waar else _in(waar)
    return f'Er kan {plek} ook {soort} vallen.', soort == 'sneeuw' and len(wit) >= .6 * len(pts)


def _warmte(pts):
    a = sorted(pts, key=lambda p: p['tx'])
    lo, hi = a[0], a[-1]
    x, y = heel(lo['tx']), heel(hi['tx'])
    graden = lambda v: f'{v} graden'
    uit = f'Het wordt overal ongeveer {graden(heel(_midden([p["tx"] for p in a])))}.' if y - x < 2 else f'De maxima lopen uiteen van {graden(x)} {_plek(lo)} tot {graden(y)} {_plek(hi)}.'
    kou = [p for p in pts if finite(p.get('tn')) and p['tn'] <= -.5]
    if len(kou) >= .2 * len(pts):
        t = min(p['tn'] for p in kou)
        waar = [n for n in VOLGORDE if (b := [p for p in pts if streek(p['point']) == n]) and sum(p in kou for p in b) >= .5 * len(b)]
        uit += f' {hoofd("op veel plaatsen" if len(waar) >= 4 else _in(waar) if waar else "plaatselijk")} kan het {"streng" if t <= -10 else "matig" if t <= -5 else "licht"} vriezen.'
    return uit


def _wind(pts):
    zee, land = ([p for p in pts if (p['point']['n'] in ZEE) == k and finite(p.get('wind'))] for k in (True, False))
    if len(zee) < 3 or len(land) < 5:
        return ''
    bz, bl = (_bft(_midden([p['wind'] for p in a])) for a in (zee, land))
    dx = dy = n = 0
    for p in zee + land:
        if finite(p.get('dir')):
            dx, dy, n = dx + math.sin(math.radians(p['dir'])), dy + math.cos(math.radians(p['dir'])), n + 1
    vast = n and math.hypot(dx, dy) / n >= .7
    uit_het = f' komt uit het {RICHTING[round(math.degrees(math.atan2(dx, dy)) / 45) % 8]} en' if vast else ''
    woord = lambda b: KRACHT[min(b, 8)]
    if bl <= 2 and bz <= 3:
        uit = f'De wind{uit_het} is zwak tot matig.' if bz == 3 else f'Er staat overal weinig wind.'
    elif bl < 9 <= bz:
        uit = f'De wind{uit_het} is in het binnenland {woord(bl)}, windkracht {bl}. Aan zee staat storm, windkracht {bz}.'
    elif bl >= 9:
        uit = 'In het hele land stormt het' + (f', met wind uit het {RICHTING[round(math.degrees(math.atan2(dx, dy)) / 45) % 8]}' if vast else '') + f': windkracht {bl}' + (f' en aan zee {bz}.' if bz > bl else '.')
    elif bz - bl >= 2 or KRACHT[min(bz, 8)] != KRACHT[min(bl, 8)]:
        uit = f'De wind{uit_het} is in het binnenland {woord(bl)}, windkracht {bl}, en aan zee {woord(bz)}, windkracht {bz}.'
    else:
        uit = f'De wind{uit_het} is {woord(bl)}, windkracht {bl if bl == bz else f"{bl} tot {bz}"}.'
    gz, gl = (sorted((p['gust'] for p in a if finite(p.get('gust'))), reverse=True) for a in (zee, land))
    vijf = lambda v: 5 * heel(v / 5)
    if len(gl) >= 5 and gl[len(gl) // 2] >= 70:
        g = vijf(gl[len(gl) // 2])
        uit += (f' In het binnenland zijn windstoten mogelijk rond {g} km/u, aan zee tot ongeveer {vijf(gz[1])} km/u.' if len(gz) > 2 and gz[1] >= g + 10
                else f' In het hele land zijn windstoten mogelijk rond {g} km/u.')
    elif len(gz) > 2 and gz[2] >= 72:
        uit += f' Aan zee zijn windstoten mogelijk tot ongeveer {vijf(gz[1])} km/u.'
    return uit


def tekst(dag, regen=''):
    """Verwachting voor een dag uit de scan; '' als er te weinig gegevens zijn."""
    d = date.fromisoformat(dag['date'])
    pts = [p for p in dag.get('pts') or [] if all(finite(p.get(k)) for k in ('tx', 'rain', 'sun')) and finite((p.get('point') or {}).get('lat'))]
    groep = {}
    for p in pts:
        groep.setdefault(streek(p['point']), []).append(p)
    if len(pts) < 20 or len(groep) < 5 or min(map(len, groep.values())) < 2:
        return ''
    lang = daglengte(d)
    vak = {n: {'rain': _midden([p['rain'] for p in a]), 'zon': _midden([p['sun'] for p in a]) / lang} for n, a in groep.items()}
    Z = _midden([p['sun'] for p in pts]) / lang
    wit, overal = _sneeuw(pts)
    eerste, nat = _neerslag(vak, Z, overal)
    if not nat or overal:
        wit = ''
    regen = regen.removeprefix('Eerst op veel plaatsen droog. ')
    if overal:
        regen = regen.replace('De regen', 'De sneeuw').replace('Regen ', 'Sneeuw ').replace('komt er regen', 'gaat het sneeuwen')
    zinnen = [eerste, regen if nat else '', _zon(vak, Z, nat), wit, _warmte(pts), _wind(pts)]
    return ' '.join(z for z in zinnen if z)


def maak(pack, dagen, regen=None):
    """[{dag, tekst}] voor de dagen van de kaarten."""
    rij = {d.get('date'): d for d in pack.get('days') or []}
    uit = []
    for dag in dagen:
        t = tekst(rij[dag], (regen or {}).get(dag, '')) if dag in rij else ''
        if t:
            uit.append({'dag': dag, 'tekst': t})
    return uit
