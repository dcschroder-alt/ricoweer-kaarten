"""Maand- en jaaroverzicht van De Bilt uit KNMI-daggegevens.

klimaat.json bevat het normaal 1991-2020 per dag en de dagrecords 1901-2025.
De metingen worden bij elke publicatie opgehaald; lukt dat niet, dan vervallen
de blokken. Metingen lopen één tot twee dagen achter.
"""
import json
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

from cijfers import MAAND, heel
from geschiedenis import KNMI, TZ, lees
from weer_extra import finite

VELDEN = ('TG', 'TX', 'TN', 'RH', 'SQ')


def nl(v):
    return f'{v:.1f}'.replace('.', ',').replace('-0,0', '0,0')


def dag(d, jaar=False):
    return f'{d.day} {MAAND[d.month - 1]}' + (f' {d.year}' if jaar else '')


def meting(vanaf, tot, haal=lees):
    uit = {}
    for r in haal(f'{KNMI}?stns=260&vars={":".join(VELDEN)}&start={vanaf:%Y%m%d}&end={tot:%Y%m%d}&fmt=json', 12):
        # Tienden; -1 bij neerslag en zon betekent minder dan 0,05.
        uit[date.fromisoformat(str(r['date'])[:10])] = {
            k: (max(0, r[k]) if k in ('RH', 'SQ') else r[k]) / 10 if finite(r.get(k)) else None for k in VELDEN}
    return uit


def vergelijk(m, dagen, normaal):
    """Gemiddelde temperatuur en sommen naast het normaal over precies dezelfde dagen."""
    uit = {}
    for i, k in enumerate(('TG', 'RH', 'SQ')):
        goed = [d for d in dagen if (m.get(d) or {}).get(k) is not None]
        if len(goed) < .9 * len(dagen):
            return None
        a, b = sum(m[d][k] for d in goed), sum(normaal[f'{d:%m%d}'][i] for d in goed)
        uit[k] = [round(a / len(goed), 2), round(b / len(goed), 2)] if k == 'TG' else [round(a, 1), round(b, 1)]
    return uit


def uiterste(m, dagen, k, hoog):
    w = [(m[d][k], d) for d in dagen if (m.get(d) or {}).get(k) is not None]
    if not w:
        return None
    v = (max if hoog else min)(x[0] for x in w)
    return [v, next(d for x, d in w if x == v).isoformat()]


def reeks(a, b):
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def glad(normaal, d, n=10):
    """Normale temperatuur, gemiddeld over drie weken rond de dag: zonder toevallige bultjes."""
    return round(sum(normaal[f'{d + timedelta(days=i):%m%d}'][0] for i in range(-n, n + 1)) / (2 * n + 1), 2)


def maak(nu=None, haal=lees):
    vandaag = (nu or datetime.now(TZ)).date()
    b = json.loads((Path(__file__).parent / 'klimaat.json').read_text(encoding='utf-8'))
    m = meting(date(b['records_tot'] + 1, 1, 1), vandaag - timedelta(days=1), haal)
    compleet = [d for d, w in m.items() if w['TX'] is not None and w['TN'] is not None and w['TG'] is not None]
    if not compleet or (vandaag - max(compleet)).days > 6:
        return {}
    laatst, uit = max(compleet), {}
    # Warmste en koudste keer op deze datum, met de metingen van na het recordbestand erbij.
    c, sleutel = list(b['records'].get(f'{vandaag:%m%d}') or []), f'{vandaag:%m%d}'
    if c:
        for d, w in m.items():
            if f'{d:%m%d}' == sleutel:
                if w['TX'] is not None and w['TX'] > c[0]:
                    c[0:2] = [w['TX'], d.year]
                if w['TN'] is not None and w['TN'] < c[4]:
                    c[4:6] = [w['TN'], d.year]
        uit['datum'] = {'dag': vandaag.isoformat(), 'warm': c[0:2], 'koud': c[4:6]}
    # Maand tot nu toe; de eerste dagen van een maand de vorige maand.
    eerste = vandaag.replace(day=1)
    if (laatst - eerste).days < 4:
        eind = min(laatst, eerste - timedelta(days=1))
        eerste = eind.replace(day=1)
    else:
        eind = laatst
    dagen = reeks(eerste, eind)
    v = vergelijk(m, dagen, b['normaal'])
    if v and len(dagen) >= 5:
        uit['maand'] = {'van': eerste.isoformat(), 'tot': eind.isoformat(), 'heel': (eind + timedelta(days=1)).day == 1, **v,
                        'warm': uiterste(m, dagen, 'TX', True), 'koud': uiterste(m, dagen, 'TN', False),
                        'reeks': [[(m.get(d) or {}).get('TG') if d <= eind else None, glad(b['normaal'], d)] for d in reeks(eerste, date(eerste.year + eerste.month // 12, eerste.month % 12 + 1, 1) - timedelta(days=1))]}
    # In januari het afgelopen jaar; vanaf februari het lopende jaar tot nu toe.
    jaar = vandaag.year - 1 if vandaag.month == 1 else vandaag.year
    if laatst >= date(jaar, 1, 20):
        dagen = reeks(date(jaar, 1, 1), min(laatst, date(jaar, 12, 31)))
        v = vergelijk(m, dagen, b['normaal'])
        if v:
            tel = lambda k, f: sum(1 for d in dagen if (m.get(d) or {}).get(k) is not None and f(m[d][k]))
            records, breuk = {k: list(c) for k, c in b['records'].items()}, {'warm': [], 'koud': []}
            for d in sorted(m):
                c = records.get(f'{d:%m%d}')
                if not c or d.year > jaar:
                    continue
                for k, i, hoog, soort in (('TX', 0, True, 'warm'), ('TN', 4, False, 'koud')):
                    w = m[d][k]
                    if w is not None and c[i] is not None and (w > c[i] if hoog else w < c[i]):
                        if d.year == jaar:
                            breuk[soort].append([d.isoformat(), w, c[i], c[i + 1]])
                        c[i], c[i + 1] = w, d.year
            uit['jaar'] = {'jaar': jaar, 'tot': dagen[-1].isoformat(), 'heel': dagen[-1] == date(jaar, 12, 31), **v,
                           'warm': uiterste(m, dagen, 'TX', True), 'koud': uiterste(m, dagen, 'TN', False),
                           'nat': uiterste(m, dagen, 'RH', True), 'zon': uiterste(m, dagen, 'SQ', True),
                           'aantal': {'warm': tel('TX', lambda x: x >= 20), 'zomers': tel('TX', lambda x: x >= 25), 'tropisch': tel('TX', lambda x: x >= 30),
                                      'vorst': tel('TN', lambda x: x < 0), 'ijs': tel('TX', lambda x: x < 0)}, 'records': breuk}
    return uit


def oordeel(verschil, maand=None):
    """Bijvoorbeeld 'duidelijk zachter dan normaal'."""
    v = abs(verschil)
    if v < .5:
        return 'ongeveer normaal'
    warm = maand is None or 4 <= maand <= 10
    woord = ('warmer' if warm else 'zachter') if verschil > 0 else 'koeler' if warm else 'kouder'
    return ('iets ' if v < 1 else '' if v < 2 else 'duidelijk ' if v < 3 else 'veel ') + woord + ' dan normaal'


def vakken(x, tabel, cel):
    ruim = lambda t, a, b: cel(f'<strong>{t}</strong><br><strong style="font-size:17px">{a}</strong><br>normaal {b}', 33, 14)
    return tabel([[ruim('Temperatuur', f'{nl(x["TG"][0])}°', f'{nl(x["TG"][1])}°'),
                   ruim('Neerslag', f'{heel(x["RH"][0])} mm', f'{heel(x["RH"][1])} mm'),
                   ruim('Zon', f'{heel(x["SQ"][0])} uur', f'{heel(x["SQ"][1])} uur')]])


def maandblok(manifest, tabel, cel, klein):
    x = (manifest.get('klimaat') or {}).get('maand')
    if not x:
        return ''
    a, b = date.fromisoformat(x['van']), date.fromisoformat(x['tot'])
    naam = MAAND[a.month - 1]
    verschil = round(x['TG'][0], 1) - round(x['TG'][1], 1)
    (wv, wd), (kv, kd) = x['warm'], x['koud']
    voorbij = x['heel'] or manifest['publishedAt'][:7] != x['tot'][:7]
    if voorbij:
        kop, begin = f'{naam.capitalize()} {a.year}', f'{naam.capitalize()} was in De Bilt'
    else:
        kop, begin = f'{naam.capitalize()} tot nu toe', f'{naam.capitalize()} is in De Bilt tot nu toe'
    warmste = 'zachtste' if a.month in (11, 12, 1, 2, 3) else 'warmste'
    zin = (f'{begin} {oordeel(verschil, a.month)}. De {warmste} dag was {dag(date.fromisoformat(wd))} met {nl(wv)}°. '
           f'De koudste nacht was op {dag(date.fromisoformat(kd))} met {nl(kv)}°.')
    noot = 'Metingen van het KNMI' + ('' if x['heel'] else f' tot en met {dag(b)}') + '. Normaal is het gemiddelde over 1991 tot en met 2020' + ('.' if x['heel'] else ' voor dezelfde dagen.')
    return f'<h2>{escape(kop)}</h2><p>{escape(zin)}</p>' + vakken(x, tabel, cel) + klein(escape(noot))


def datumzin(manifest):
    """De warmste dag en koudste nacht op deze datum in De Bilt; leeg als de gegevens van een andere dag zijn."""
    x = (manifest.get('klimaat') or {}).get('datum')
    if not x or x['dag'] != manifest['publishedAt'][:10]:
        return ''
    return f'Op {dag(date.fromisoformat(x["dag"]))} werd het in De Bilt nooit warmer dan {nl(x["warm"][0])}° (in {x["warm"][1]}). De koudste nacht was {nl(x["koud"][0])}° (in {x["koud"][1]}). Gemeten sinds 1901.'


def jaarblok(manifest, tabel, cel, klein):
    x = (manifest.get('klimaat') or {}).get('jaar')
    if not x:
        return ''
    n, d, r = x['aantal'], lambda p: dag(date.fromisoformat(p[1])), x['records']
    verschil = round(x['TG'][0], 1) - round(x['TG'][1], 1)
    tel = lambda a, een, meer: f'{a} {een if a == 1 else meer}'
    regels = [f'🌡️ <strong>Warmste dag:</strong> {d(x["warm"])}, {nl(x["warm"][0])}°',
              f'❄️ <strong>Koudste nacht:</strong> {d(x["koud"])}, {nl(x["koud"][0])}°',
              f'💧 <strong>Natste dag:</strong> {d(x["nat"])}, {nl(x["nat"][0])} mm',
              f'☀️ <strong>Zonnigste dag:</strong> {d(x["zon"])}, {nl(x["zon"][0])} uur zon',
              f'🧊 <strong>Vorst:</strong> {tel(n["vorst"], "dag", "dagen")}' + (f', waarvan {n["ijs"]} waarop het de hele dag bleef vriezen' if n['ijs'] else '')]
    if n['warm']:
        erbij = ' en '.join(t for t in (f'{n["zomers"]} met 25 graden of meer' if n['zomers'] else '', f'{n["tropisch"]} met 30 graden of meer' if n['tropisch'] else '') if t)
        regels.insert(4, f'😎 <strong>20 graden of meer:</strong> {tel(n["warm"], "dag", "dagen")}' + (f', waarvan {erbij}' if erbij else ''))
    for soort, icoon, kop in (('warm', '🏆', 'Warmterecords'), ('koud', '🏆', 'Kouderecords')):
        rs = r[soort]
        if rs:
            top = sorted(rs, key=lambda q: -abs(q[1] - q[2]))[0]
            regels.append(f'{icoon} <strong>{kop} voor de datum:</strong> {len(rs)}. Het ruimst op {dag(date.fromisoformat(top[0]))}: {nl(top[1])}°, het oude record was {nl(top[2])}° uit {top[3]}')
    voorbij = x['heel'] or manifest['publishedAt'][:4] != str(x['jaar'])
    begin = f'{x["jaar"]} was in De Bilt' if voorbij else f'{x["jaar"]} is in De Bilt tot nu toe'
    noot = 'Metingen van het KNMI' + ('' if x['heel'] else f' tot en met {dag(date.fromisoformat(x["tot"]))}') + '. Normaal is het gemiddelde over 1991 tot en met 2020. Dagrecords gelden sinds 1901.'
    return (f'<h2>Het weer van {x["jaar"]}{"" if voorbij else " tot nu toe"}</h2><p>{escape(begin)} {oordeel(verschil)}.</p>' + vakken(x, tabel, cel)
            + '<ul>' + ''.join(f'<li>{q}</li>' for q in regels) + '</ul>' + klein(noot))
