"""Kust en binnenland: alleen een zin als het binnen de Randstad echt verschilt.

Gebruikt de landelijke scan die maak_kaarten.py in dezelfde run heeft gemaakt; geen nieuwe weerdata.
"""
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

from cijfers import finite, heel, hoofd, naam

SCAN = Path(os.environ.get('SCAN_CACHE_PATH', '.cache/rico_national_scan.json'))
GROEP = {'kust': 'Randstad-kust', 'binnen': 'Randstad-oost'}


def _bft(w):
    return next((i for i, g in enumerate((1, 6, 12, 20, 29, 39, 50, 62, 75, 89, 103, 118)) if w < g), 12)


def _midden(a):
    a = sorted(v for v in a if finite(v))
    return None if not a else a[len(a) // 2] if len(a) % 2 else (a[len(a) // 2 - 1] + a[len(a) // 2]) / 2


def verzamel(pack):
    """{dag: {'kust': {...}, 'binnen': {...}}} voor dagen waarop beide kanten genoeg plaatsen hebben."""
    uit = {}
    for d in pack.get('days') or []:
        vak = {}
        for kant, regio in GROEP.items():
            pts = [p for p in d.get('pts') or [] if (p.get('point') or {}).get('r') == regio and finite(p.get('tx'))]
            if len(pts) >= 2:
                vak[kant] = {k: _midden([p.get(k) for p in pts]) for k in ('tx', 'rain', 'wind')}
        if len(vak) == 2:
            uit[d['date']] = vak
    return uit


def verschillen(k, b, maand):
    """Zinsdelen, steeds beginnend met het werkwoord."""
    uit, n = [], heel(abs(k['tx'] - b['tx']))
    if n >= 2:
        warm = k['tx'] > b['tx']
        woord = ('warmer' if warm else 'koeler') if 4 <= maand <= 10 else ('zachter' if warm else 'kouder')
        uit.append(f'is het aan zee ongeveer {n} graden {woord} dan in het binnenland')
    if finite(k['rain']) and finite(b['rain']):
        hoog, laag = max(k['rain'], b['rain']), min(k['rain'], b['rain'])
        if hoog >= 2 and hoog - laag >= 2 and hoog >= 1.6 * laag:
            uit.append(f'valt er {"aan zee" if k["rain"] > b["rain"] else "in het binnenland"} duidelijk meer neerslag')
    if finite(k['wind']) and finite(b['wind']) and _bft(k['wind']) >= 5 and _bft(k['wind']) - _bft(b['wind']) >= 2:
        uit.append(f'waait het aan zee veel harder, windkracht {_bft(k["wind"])} tegen {_bft(b["wind"])}')
    return uit


def zin(manifest):
    """Hooguit twee zinnen, vanaf vandaag (na 15 uur vanaf morgen). Leeg als het weinig scheelt."""
    nu, rij, uit = datetime.fromisoformat(manifest['publishedAt']).replace(tzinfo=None), manifest.get('kust') or {}, []
    for i in range(1 if nu.hour >= 15 else 0, 4):
        d = nu.date() + timedelta(days=i)
        v = rij.get(d.isoformat())
        delen = verschillen(v['kust'], v['binnen'], d.month) if v else []
        if delen and uit and uit[-1][1] == delen:
            uit[-1][0].append(naam(d, nu.date()))      # dagen met hetzelfde verschil in één zin
        elif delen and len(uit) < 2:
            uit.append(([naam(d, nu.date())], delen))
    return ' '.join(f'{hoofd(" en ".join([", ".join(n[:-1]), n[-1]] if n[:-1] else n))} {z[0] if len(z) == 1 else ", ".join(z[:-1]) + " en " + z[-1]}.' for n, z in uit)


def maak(manifest):
    return {**manifest, 'kust': verzamel(json.loads(SCAN.read_text(encoding='utf-8')))}
