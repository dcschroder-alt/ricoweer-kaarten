"""Reserve voor de pluimen: lukt het ophalen een keer niet, dan telt de laatste goede reeks.

Na elke geslaagde ronde gaat pluimreserve.json mee naar GitHub Pages. Mislukt een ronde,
dan haalt het script die terug (hooguit 18 uur oud), zodat de grafiek, de nacht, de
Winterwijzer en de pluimen niet van de site verdwijnen. Het tijdstip van ophalen blijft
het echte tijdstip, dus onder de pluimen staat eerlijk van wanneer ze zijn.
"""
import json
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

NAAM = 'pluimreserve.json'
MAX_UUR = 18


def goed(D):
    """Genoeg gegevens om alle blokken mee te maken."""
    if not isinstance(D, dict):
        return False
    dagen = D.get('dagen') or []
    return len([d for d in dagen if (D.get('tx') or {}).get(d)]) >= 8 and len([u for u in (D.get('uren') or {}).values() if u and u[0] is not None]) >= 150


def _lees(pad):
    try:
        return json.loads(Path(pad).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def regel(uit, manifest, basis, nu=None):
    """Bewaart goede pluimen of zet de vorige terug. Geeft 'nieuw', 'reserve' of 'geen'."""
    uit, nu = Path(uit), nu or datetime.now(ZoneInfo('Europe/Amsterdam'))
    D = _lees(uit / 'pluimdata.json')
    if goed(D):
        R = {'at': nu.isoformat(), 'pluim': D, 'ensembleDays': manifest.get('ensembleDays') or []}
        (uit / NAAM).write_text(json.dumps(R, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        return 'nieuw'
    try:
        with urllib.request.urlopen(f'{basis}{NAAM}?t={int(nu.timestamp())}', timeout=10) as antwoord:
            R = json.load(antwoord)
        uren = (nu - datetime.fromisoformat(R['at'])).total_seconds() / 3600
        if not (0 <= uren <= MAX_UUR and goed(R['pluim'])):
            raise ValueError(f'te oud of onvolledig ({uren:.0f} uur)')
    except Exception as fout:
        print(f'::warning::Geen pluimen en geen bruikbare reserve: {type(fout).__name__}: {fout}', flush=True)
        return 'geen'
    # Onveranderd doorgeven, zodat de leeftijd blijft kloppen bij een volgende misser.
    (uit / NAAM).write_text(json.dumps(R, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    vandaag = nu.date().isoformat()
    P = {**R['pluim'], 'dagen': [d for d in R['pluim']['dagen'] if d >= vandaag]}
    (uit / 'pluimdata.json').write_text(json.dumps(P, ensure_ascii=False), encoding='utf-8')
    if not any(r.get('sources') for r in manifest.get('ensembleDays') or []):
        manifest['ensembleDays'] = [r for r in R['ensembleDays'] if r.get('date', '') >= vandaag]
    print(f'Pluimen niet opgehaald; reserve van {uren:.1f} uur oud gebruikt', flush=True)
    return 'reserve'
