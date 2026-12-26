"""Vergelijkt de verwachting met de dagrecords van De Bilt sinds 1901 (KNMI).

dagrecords.json bevat de records tot en met de datum in 'tot'. Nieuwere dagen
worden bij het KNMI opgehaald; lukt dat niet, dan geldt het bestand.
"""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from geschiedenis import KNMI, TZ, lees
from weer_extra import finite

# naam, index in de lijst, veld, uiterste modelwaarde, hoger is record
SOORTEN = (('hoogste maximum', 0, 'max', 'txHoog', True), ('laagste maximum', 2, 'max', 'txLaag', False),
           ('laagste minimum', 4, 'min', 'tnLaag', False), ('hoogste minimum', 6, 'min', 'tnHoog', True))


def laad(vandaag, haal=lees):
    b = json.loads((Path(__file__).parent / 'dagrecords.json').read_text(encoding='utf-8'))
    dagen = b['dagen']
    try:
        van = datetime.strptime(b['tot'], '%Y%m%d').date() + timedelta(days=1)
        for r in haal(f'{KNMI}?stns=260&vars=TX:TN&start={van:%Y%m%d}&end={vandaag - timedelta(days=1):%Y%m%d}&fmt=json'):
            d, c = str(r['date'])[:10], None
            c = dagen.get(d[5:7] + d[8:10])
            if not c:
                continue
            for _, i, veld, _, hoog in SOORTEN:
                v = r.get('TX' if veld == 'max' else 'TN')
                if finite(v) and (v / 10 > c[i] if hoog else v / 10 < c[i]):
                    c[i], c[i + 1] = v / 10, int(d[:4])
    except Exception as fout:
        print(f'::warning::Recente KNMI-dagen niet meegenomen: {type(fout).__name__}: {fout}', flush=True)
    return dagen


def zoek(tekst, nu=None, haal=lees):
    """Lijst met records die verwacht worden of mogelijk zijn, belangrijkste eerst."""
    if tekst.get('source') != 'app' or tekst.get('place') not in ('Houten', 'De Bilt'):
        return []
    vandaag = (nu or datetime.now(TZ)).date()
    rijen = [r for r in (tekst.get('localDetails') or {}).get('dagen', []) if isinstance(r, dict) and r.get('date')]
    if not rijen:
        return []
    records, uit = laad(vandaag, haal), []
    for r in rijen:
        d = date.fromisoformat(r['date'])
        ver, c = (d - vandaag).days, records.get(f'{d.month:02d}{d.day:02d}')
        if not c or not 0 <= ver <= 10:
            continue
        for naam, i, veld, uiterste, hoog in SOORTEN:
            v, u, rec = r.get(veld), r.get(uiterste), c[i]
            if not finite(v) or rec is None:
                continue
            tekort = rec - v if hoog else v - rec
            haalt = finite(u) and (u > rec if hoog else u < rec)
            if tekort < -.05 or (haalt and tekort <= 1.5 and ver <= 6):
                uit.append({'dag': r['date'], 'naam': naam, 'v': round(v, 1), 'record': rec, 'jaar': c[i + 1], 'verwacht': tekort < -.05})
    return sorted(uit, key=lambda x: (not x['verwacht'], x['dag']))[:3]
