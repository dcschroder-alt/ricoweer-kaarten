"""Seizoenswijzer en het blok voor oud en nieuw. Zelfde pluimgegevens als de rest van de pagina.

De wijzer toont per seizoen andere kansen, met erbij of ze groeien of afnemen.
"""
import json
import time
import urllib.request
from datetime import date, datetime, timedelta

from cijfers import finite, heel, holiday

MAAND = 'januari februari maart april mei juni juli augustus september oktober november december'.split()
KORT = 'ma di wo do vr za zo'.split()
# soort: (icoon, naam, kleur, enkelvoud, meervoud)
SOORT = {
    'vorst': ('❄️', 'Vorst', '#3b5bb5', 'nacht met vorst', 'nachten met vorst'),
    'nachtvorst': ('❄️', 'Nachtvorst', '#3b5bb5', 'nacht met vorst', 'nachten met vorst'),
    'sneeuw': ('🌨️', 'Sneeuw', '#5d7fa3', 'dag met sneeuw', 'dagen met sneeuw'),
    'ijs': ('🧊', 'IJsdag', '#2a7f9e', 'ijsdag', 'ijsdagen'),
    't20': ('🌷', '20 graden of meer', '#cf6a1a', 'dag met 20 graden of meer', 'dagen met 20 graden of meer'),
    't25': ('☀️', 'Zomerse dag', '#cf6a1a', 'zomerse dag', 'zomerse dagen'),
    't30': ('🔥', 'Tropische dag', '#c0392b', 'tropische dag', 'tropische dagen'),
    'r10': ('🌧️', 'Veel regen', '#1c6fb5', 'dag met veel regen', 'dagen met veel regen'),
    'g75': ('💨', 'Zware windstoten', '#8a5a00', 'dag met zware windstoten', 'dagen met zware windstoten'),
}
SEIZOEN = {
    'winter': ('Winterwijzer', '❄️', ('vorst', 'sneeuw', 'ijs')),
    'lente': ('Lentewijzer', '🌷', ('t20', 't25', 'nachtvorst')),
    'zomer': ('Zomerwijzer', '☀️', ('t25', 't30', 'r10')),
    'herfst': ('Herfstwijzer', '🍂', ('r10', 'g75', 'nachtvorst')),
}
UITLEG = {'ijs': 'ijsdag: de hele dag onder 0°', 't25': 'zomers: 25° of meer', 't30': 'tropisch: 30° of meer',
          'r10': 'veel regen: 10 mm of meer op een dag', 'g75': 'zware windstoten: 75 km/u of meer'}


def seizoen(d):
    return ('winter', 'lente', 'zomer', 'herfst')[d.month % 12 // 3]


def _reeks(kansen, soort):
    return {d: v for d, v in ((kansen or {}).get('vorst' if soort == 'nachtvorst' else soort) or {}).items() if finite(v)}


def richting(nu, eerder):
    """'groeit', 'neemt af' of 'gelijk' over dezelfde dagen; None zonder vergelijking."""
    samen = [d for d in nu if finite((eerder or {}).get(d))]
    if len(samen) < 7:
        return None
    verschil = sum(nu[d] - eerder[d] for d in samen) / len(samen)
    return 'groeit' if verschil >= 4 else 'neemt af' if verschil <= -4 else 'gelijk'


def gegevens(manifest):
    """Titel, zin en regels van de wijzer, of None als de kansen ontbreken."""
    kansen, vandaag = manifest.get('kansen') or {}, datetime.fromisoformat(manifest['publishedAt']).date()
    titel, icoon, soorten = SEIZOEN[seizoen(vandaag)]
    regels, eerder = [], manifest.get('kansenEerder') or {}
    for soort in soorten:
        nu = {d: v for d, v in _reeks(kansen, soort).items() if d >= vandaag.isoformat()}
        if len(nu) < 7:
            continue
        dag, top = max(nu.items(), key=lambda p: (p[1], -date.fromisoformat(p[0]).toordinal()))
        regels.append({'soort': soort, 'top': top, 'dag': dag, 'aantal': sum(nu.values()) / 100, 'n': len(nu),
                       'richting': richting(nu, _reeks(eerder, soort))})
    if not regels:
        return None
    a = regels[0]
    _, _, _, een, meer = SOORT[a['soort']]
    termijn = f'de komende {"twee weken" if a["n"] >= 13 else str(a["n"]) + " dagen"}'
    if a['top'] < 10:
        zin = f'De kans op een {een} is {termijn} heel klein.'
    elif a['aantal'] < .75 or a['top'] < 40:
        zin = f'Een {een} is {termijn} mogelijk, maar op geen enkele dag is de kans groot.'
    else:
        k = heel(a['aantal'])
        zin = f'Reken op ongeveer {k} {een if k == 1 else meer} in {termijn}.'
    return {'titel': titel, 'icoon': icoon, 'zin': zin, 'regels': regels}


def _pct(v):
    return 'minder dan 5%' if v < 2.5 else f'{min(95, max(5, 5 * heel(v / 5)))}%'


def dagtekst(d):
    d = date.fromisoformat(d)
    return holiday(d) or f'{KORT[d.weekday()]} {d.day} {MAAND[d.month - 1]}'


def sneeuwnaam(manifest, dag):
    """'Natte sneeuw' als het op die dag overdag 3 graden of warmer wordt."""
    for r in manifest.get('days') or []:
        if r.get('date') == dag and finite(r.get('max')):
            return 'Natte sneeuw' if r['max'] >= 3 else 'Sneeuw'
    for r in manifest.get('ensembleDays') or []:
        q = r.get('tx') if r.get('date') == dag else None
        if isinstance(q, list) and len(q) == 3 and finite(q[1]):
            return 'Natte sneeuw' if q[1] >= 3 else 'Sneeuw'
    return 'Sneeuw'


def wijzerblok(manifest, klein, zacht, rand):
    g = gegevens(manifest)
    if not g:
        return ''
    rijen, uitleg = '', []
    for r in g['regels']:
        icoon, naam, kleur, _, _ = SOORT[r['soort']]
        if r['soort'] == 'sneeuw':
            naam = sneeuwnaam(manifest, r['dag'])
        vol = 0 if r['top'] < 2.5 else max(1, min(10, heel(r['top'] / 10)))
        balk = f'<span style="color:{kleur};font-size:22px;line-height:1.1">{"■" * vol}</span><span style="color:#d9dfe3;font-size:22px;line-height:1.1">{"■" * (10 - vol)}</span>'
        trend = {'groeit': '↗ kans groeit', 'neemt af': '↘ kans neemt af', 'gelijk': '→ weinig veranderd'}.get(r['richting'], '') if r['top'] >= 5 else ''
        onder = ' · '.join(x for x in ('grootst vandaag' if r['dag'] == manifest['publishedAt'][:10] and r['top'] >= 5 else f'grootst op {dagtekst(r["dag"])}' if r['top'] >= 5 else '', trend) if x)
        rijen += (f'<tr><td style="padding:9px 10px;background:#ffffff;border:1px solid {rand};border-radius:8px;line-height:1.45;font-size:15px;color:#2f3a42">'
                  f'{icoon} <strong>{naam}: {_pct(r["top"])}</strong><br>{balk}' + (f'<br><span style="font-size:13px;color:{zacht}">{onder}</span>' if onder else '') + '</td></tr>')
        if r['soort'] in UITLEG:
            uitleg.append(UITLEG[r['soort']])
    return (f'<h2>{g["titel"]}</h2><p>{g["icoon"]} {g["zin"]}</p>'
            '<figure class="wp-block-table"><table style="width:100%;border-collapse:separate;border-spacing:4px;border:0"><tbody>' + rijen + '</tbody></table></figure>'
            + klein('De kans geldt voor de dag waarop die het grootst is.' + (' ' + (lambda t: 'IJ' + t[2:] if t.startswith('ij') else t[0].upper() + t[1:])('; '.join(uitleg)) + '.' if uitleg else '')))


# ---------- Oud en nieuw ----------

RICHTING = 'noorden noordoosten oosten zuidoosten zuiden zuidwesten westen noordwesten'.split()


def gevoel(t, w):
    """Gevoelstemperatuur zoals het KNMI die berekent; alleen zinvol als het koud is en waait."""
    if t >= 10 or w < 5:
        return t
    return min(t, 13.12 + .6215 * t - 11.37 * w ** .16 + .3965 * t * w ** .16)


def bft(w):
    return next((i for i, g in enumerate((1, 6, 12, 20, 29, 39, 50, 62, 75, 89, 103, 118)) if w < g), 12)


def nieuwjaarsnacht(nu, haal=None):
    """Zicht, vochtigheid en windrichting rond middernacht voor de Randstad. None buiten 26-31 december."""
    if nu.month != 12 or nu.day < 26:
        return None
    url = ('https://api.open-meteo.com/v1/forecast?latitude=52.1&longitude=4.75&hourly=wind_direction_10m,visibility,relative_humidity_2m,wind_speed_10m'
           f'&timezone=Europe%2FAmsterdam&wind_speed_unit=kmh&start_date={nu.year}-12-31&end_date={nu.year + 1}-01-01')
    if haal is None:
        def haal(u):
            # Vlak na de kaarten kan de limiet per minuut even bereikt zijn.
            for poging in range(3):
                try:
                    with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Ricoweer/1.0'}), timeout=8) as r:
                        return json.load(r)
                except Exception as fout:
                    print(f'Oudejaarsnacht poging {poging + 1}: {type(fout).__name__}: {fout}', flush=True)
                    if poging == 2:
                        raise
                    time.sleep(22)
    h = haal(url)['hourly']
    i = h['time'].index(f'{nu.year + 1}-01-01T00:00')
    vak = lambda k: [v for v in (h.get(k) or [])[i - 1:i + 3] if finite(v)]
    richting_, zicht, vocht, wind = (h.get('wind_direction_10m') or [None] * (i + 1))[i], vak('visibility'), vak('relative_humidity_2m'), vak('wind_speed_10m')
    return {'richting': richting_ if finite(richting_) else None, 'zicht': min(zicht) if zicht else None,
            'vocht': max(vocht) if vocht else None, 'wind': min(wind) if wind else None}


def nachttegels(manifest):
    """[(kop, temperatuur, gevoel, kans, bft)] voor oudejaarsavond, alleen uren die nog komen."""
    nu, uren = datetime.fromisoformat(manifest['publishedAt']).replace(tzinfo=None), manifest.get('uren') or {}
    oud, uit = date(nu.year, 12, 31), []
    for u in (18, 20, 22, 24, 26):
        t = datetime(oud.year, 12, 31) + timedelta(hours=u)
        v = uren.get(t.isoformat(timespec='minutes'))
        if t < nu or not v or len(v) < 6 or not finite(v[0]) or not finite(v[2]):
            continue
        w = v[4] if finite(v[4]) else None
        uit.append((f'{u % 24} uur', v[0], gevoel(v[0], w) if w is not None else None, v[2], bft(w) if w is not None else None))
    return uit


def extra_zin(manifest, ver):
    """Windrichting en mist, pas vanaf drie dagen vooruit."""
    x = manifest.get('nieuwjaarsnacht') or {}
    if ver > 3:
        return ''
    s = ''
    if finite(x.get('richting')) and (not finite(x.get('wind')) or x['wind'] >= 6):
        s += f' De wind komt uit het {RICHTING[heel(x["richting"] / 45) % 8]}.'
    if finite(x.get('zicht')) and x['zicht'] < 1000 and (not finite(x.get('wind')) or x['wind'] < 15) or finite(x.get('vocht')) and x['vocht'] >= 98 and finite(x.get('wind')) and x['wind'] < 9:
        s += ' Er is kans op mist. Samen met vuurwerkrook kan het zicht dan heel slecht worden.'
    return s
