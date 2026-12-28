"""Onthoudt eerdere verwachtingen en KNMI-metingen in geschiedenis.json.

Daarmee kan de pagina tonen wat er sinds een eerder moment is veranderd en hoe
goed de verwachting klopte. Het bestand staat naast de kaarten op GitHub Pages
en wordt bij elke publicatie opgehaald, aangevuld en opnieuw meegestuurd.
"""
import json
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from html import escape
from zoneinfo import ZoneInfo

from cijfers import gelijk, heel, naam
from weer_extra import ensemble_by_date, finite, label, quantiles, valid

TZ = ZoneInfo('Europe/Amsterdam')
STATIONS = {215: 'Voorschoten', 240: 'Schiphol', 260: 'De Bilt', 344: 'Rotterdam'}
KNMI = 'https://www.daggegevens.knmi.nl/klimatologie/daggegevens'


WIJZER = ('vorst', 'sneeuw', 'ijs', 't20', 't25', 't30', 'r10', 'g75')


def lees(url, tijd=7):
    verzoek = urllib.request.Request(url, headers={'User-Agent': 'Ricoweer-geschiedenis/1.0', 'Cache-Control': 'no-cache'})
    with urllib.request.urlopen(verzoek, timeout=tijd) as r:
        return json.load(r)


def ophalen(basis, vorige=None):
    """Bestaande geschiedenis; bij de allereerste keer beginnen met de vorige publicatie."""
    for poging in range(3):
        try:
            h = lees(f'{basis}geschiedenis.json?t={int(time.time())}')
            if isinstance(h.get('verwachtingen'), list) and isinstance(h.get('controle'), dict):
                return h
            break
        except urllib.error.HTTPError as fout:
            if fout.code == 404:
                break
            time.sleep(2 * poging + 1)
        except (OSError, ValueError):
            time.sleep(2 * poging + 1)
    h = {'verwachtingen': [], 'controle': {}}
    if vorige:
        h['verwachtingen'].append(momentopname(vorige))
    return h


def momentopname(manifest):
    """Per dag [max, min, neerslag] van de site (s), de modelmix (m) en de pluim (p)."""
    r1 = lambda *v: [round(x, 2) for x in v]
    mix, ens, dagen = {r['d']: r for r in valid(manifest.get('days', []))}, ensemble_by_date(manifest), {}
    for r in valid(gelijk(manifest)['days']):
        e, m = ens.get(r['d']), mix[r['d']]
        q = [quantiles(e, k) for k in ('tx', 'tn', 'rain')]
        dagen[r['date']] = {'s': r1(r['max'], r['min'], r['rain']), 'm': r1(m['max'], m['min'], m['rain']),
                            'p': r1(*(x[1] for x in q)) if all(q) else None}
    # Kansen voor de seizoenswijzer, om te zien of ze groeien of afnemen.
    kansen = {k: {d: round(v) for d, v in w.items() if finite(v)} for k, w in (manifest.get('kansen') or {}).items() if k in WIJZER and isinstance(w, dict)}
    return {'at': manifest['publishedAt'], 'dagen': dagen, 'kansen': kansen}


def kansen_gisteren(h, nu):
    """De kansen van ongeveer een etmaal eerder, per soort; leeg als die er niet zijn."""
    oud = [(abs((nu - datetime.fromisoformat(v['at'])).total_seconds() / 3600 - 24), v) for v in h['verwachtingen']
           if v.get('kansen') and 18 <= (nu - datetime.fromisoformat(v['at'])).total_seconds() / 3600 <= 42]
    return min(oud, key=lambda x: x[0])[1]['kansen'] if oud else {}


def opschonen(h, nu):
    """Twee dagen alles, daarna alleen de laatste verwachting van elke dag."""
    recent, per_dag = [], {}
    for v in sorted(h['verwachtingen'], key=lambda v: datetime.fromisoformat(v['at'])):
        t = datetime.fromisoformat(v['at']).astimezone(TZ)
        if nu - t <= timedelta(hours=48):
            recent.append(v)
        elif nu - t <= timedelta(days=10):
            per_dag[t.date()] = v
    h['verwachtingen'] = list(per_dag.values()) + recent
    h['controle'] = {k: v for k, v in h['controle'].items() if k >= (nu.date() - timedelta(days=45)).isoformat()}


def tijdwoord(t, nu):
    if t.date() == nu.date():
        return 'vannacht' if t.hour < 6 else 'vanochtend' if t.hour < 12 else 'vanmiddag'
    if t.date() == nu.date() - timedelta(days=1):
        return 'gisterochtend' if 6 <= t.hour < 12 else 'gistermiddag' if 12 <= t.hour < 17 else 'gisteravond' if t.hour >= 17 else 'gisteren'
    return 'eergisteren'


def verandering(h, manifest, nu):
    """Eén regel: het belangrijkste verschil met ongeveer twaalf uur eerder."""
    oud = [(abs((nu - datetime.fromisoformat(v['at'])).total_seconds() / 3600 - 12), v) for v in h['verwachtingen']
           if 6 <= (nu - datetime.fromisoformat(v['at'])).total_seconds() / 3600 <= 30]
    if not oud:
        return None
    v = min(oud, key=lambda x: x[0])[1]
    wanneer = tijdwoord(datetime.fromisoformat(v['at']).astimezone(TZ), nu)
    nieuw, kandidaten = momentopname(manifest)['dagen'], []
    for i, dag in enumerate(sorted(nieuw)[:8]):
        a, b = v['dagen'].get(dag), nieuw[dag]
        if not a:
            continue
        # Mix met mix en pluim met pluim: een dag die van dag zes naar dag vijf
        # schuift verandert van rekenwijze, en dat is geen nieuw weer.
        bron = 'm' if i < 2 or not (a.get('p') and b.get('p')) else 'p'
        dt, dr, ver = b[bron][0] - a[bron][0], b[bron][2] - a[bron][2], i >= 5
        d, nu_t, nu_r = naam(date.fromisoformat(dag), nu.date()), b['s'][0], b['s'][2]
        was_t, was_r = nu_t - dt, max(0, nu_r - dr)
        if abs(dt) >= (2 if ver else 1.5) and heel(was_t) != heel(nu_t):
            warm = 4 <= date.fromisoformat(dag).month <= 10
            woord = ('warmer' if warm else 'zachter') if dt > 0 else ('koeler' if warm else 'kouder')
            kandidaten.append((abs(dt) / 1.5 - i * .1, dag, f'{d} {woord} ({heel(nu_t)}° in plaats van {heel(was_t)}°)'))
        elif abs(dr) >= (3 if ver else 2) and max(nu_r, was_r) >= 1.5 * max(.5, min(nu_r, was_r)):
            mm = lambda x: 'vrijwel droog' if x < .5 else f'ongeveer {heel(x)} mm'
            kandidaten.append((abs(dr) / 2 - i * .1, dag, f'{d} {"natter" if dr > 0 else "droger"} ({mm(nu_r)}, was {mm(was_r)})'))
    if not kandidaten:
        return f'Sinds {wanneer} is de verwachting weinig veranderd.'
    beste = sorted(sorted(kandidaten, reverse=True)[:2], key=lambda x: x[1])
    return f'Anders dan {wanneer} verwacht: ' + ' en '.join(x[2] for x in beste) + '.'


def metingen(vanaf, tot, haal=lees):
    """Gemiddelde van de vier KNMI-stations; minstens drie moeten een waarde hebben."""
    rijen = haal(f'{KNMI}?stns={":".join(map(str, STATIONS))}&vars=TX:TN:RH&start={vanaf:%Y%m%d}&end={tot:%Y%m%d}&fmt=json')
    per = {}
    for r in rijen:
        if r.get('station_code') in STATIONS:
            per.setdefault(str(r.get('date'))[:10], []).append(r)
    uit = {}
    for dag, rs in per.items():
        w = []
        for k in ('TX', 'TN', 'RH'):
            # KNMI geeft tienden; -1 betekent minder dan 0,05 mm.
            v = [(0 if k == 'RH' and r[k] < 0 else r[k] / 10) for r in rs if finite(r.get(k))]
            w.append(round(sum(v) / len(v), 2) if len(v) >= 3 else None)
        if None not in w:
            uit[dag] = w
    return uit


def controleer(h, nu, haal=lees):
    """Vergelijk elke gemeten dag met de laatste verwachting van de avond ervoor."""
    for dag, gemeten in metingen(nu.date() - timedelta(days=9), nu.date() - timedelta(days=1), haal).items():
        begin = datetime.combine(date.fromisoformat(dag), datetime.min.time(), tzinfo=TZ)
        eerder = [v for v in h['verwachtingen'] if dag in v['dagen'] and timedelta(0) < begin - datetime.fromisoformat(v['at']) <= timedelta(hours=30)]
        if eerder:
            v = max(eerder, key=lambda v: datetime.fromisoformat(v['at']))
            h['controle'][dag] = {'verwacht': v['dagen'][dag]['s'], 'gemeten': gemeten}
        elif dag in h['controle']:
            h['controle'][dag]['gemeten'] = gemeten       # KNMI kan later nog corrigeren


def bijwerken(manifest, basis, vorige=None, nu=None, haal=lees):
    """Geeft (geschiedenis, samenvatting voor de pagina)."""
    nu = nu or datetime.now(TZ)
    h = ophalen(basis, vorige)
    opschonen(h, nu)
    kort = {}
    try:
        kort['verandering'] = verandering(h, manifest, nu)
    except Exception as fout:
        print(f'::warning::Verandering niet bepaald: {type(fout).__name__}: {fout}', flush=True)
    try:
        controleer(h, nu, haal)
    except Exception as fout:
        print(f'::warning::KNMI-metingen niet beschikbaar: {type(fout).__name__}: {fout}', flush=True)
    kort['kansenEerder'] = kansen_gisteren(h, nu)
    kort['controle'] = [{'dag': k, **h['controle'][k]} for k in sorted(h['controle'])[-7:]]
    if not any(v['at'] == manifest['publishedAt'] for v in h['verwachtingen']):
        h['verwachtingen'].append(momentopname(manifest))
    return h, kort


def nl(v):
    return f'{v:.1f}'.replace('.', ',')


def controleblok(manifest, tabel, cel, klein):
    rijen = (manifest.get('terugblik') or {}).get('controle') or []
    if not rijen:
        return ''
    laatste = rijen[-1]
    d, (vx, vn, vr), (gx, gn, gr) = date.fromisoformat(laatste['dag']), laatste['verwacht'], laatste['gemeten']
    # Te oud om nog 'laatste dag' te heten: dan liever niets tonen.
    if (date.fromisoformat(manifest['publishedAt'][:10]) - d).days > 5:
        return ''
    fout = abs(heel(vx) - gx)
    oordeel = 'zat er bijna precies op' if fout < .75 else 'klopte redelijk goed' if fout < 2 else 'zat er duidelijk naast'
    regen = lambda v: 'droog' if v < .1 else f'{nl(v)} mm'
    verwacht_regen = 'droog' if vr < .3 else '<1 mm' if vr < .95 else f'{heel(vr)} mm'
    vak = lambda t, a, b: cel(f'<strong>{t}</strong><br>verwacht {a}<br><strong style="font-size:17px">{b}</strong><br>gemeten', 33, 14)
    uit = f'<h2>Klopte de verwachting?</h2><p>Het maximum voor {escape(label(d))} {oordeel}. Hieronder staat de verwachting van de avond ervoor naast de meting.</p>'
    uit += tabel([[vak('Maximum', f'{heel(vx)}°', f'{nl(gx)}°'), vak('Minimum', f'{heel(vn)}°', f'{nl(gn)}°'), vak('Neerslag', escape(verwacht_regen), regen(gr))]])
    noot = f'Gemeten door het KNMI: gemiddelde van {", ".join(list(STATIONS.values())[:-1])} en {list(STATIONS.values())[-1]}. Metingen komen één tot twee dagen later binnen.'
    if len(rijen) >= 3:
        noot = f'Over de laatste {len(rijen)} gemeten dagen zat het maximum er gemiddeld {nl(sum(abs(r["verwacht"][0] - r["gemeten"][0]) for r in rijen) / len(rijen))}° naast. ' + noot
    return uit + klein(noot)
