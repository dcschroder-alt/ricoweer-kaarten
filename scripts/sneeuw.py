"""Blijft de sneeuw liggen? Alleen zichtbaar als er sneeuw in de verwachting zit (Randstad).

De app rekent met dezelfde regels (blok rwSneeuwJs in index.html). De kans komt uit de
pluimen; hoeveel en of het blijft liggen is een schatting uit neerslag, temperatuur en dauwpunt.
"""
from datetime import datetime, timedelta

from cijfers import finite, gelijk, heel, valid
from nacht import DAG, Nacht


def vlokdeel(t, dauw):
    """Deel van de neerslag dat als sneeuw de grond bereikt (0-1), via de natteboltemperatuur."""
    nat = t - (t - dauw) / 3 if finite(dauw) else t - .4
    return max(0, min(1, (1.8 - nat) / 1.6))


def dagcijfers(n, d, nu):
    """(cm, gemiddelde temperatuur, van, tot) voor de rest van dag d."""
    b, uren = datetime(d.year, d.month, d.day), []
    for h in range(24):
        t = b + timedelta(hours=h)
        if t < nu - timedelta(hours=1):
            continue
        u, v = n.uur(t), n.uur(t + timedelta(hours=1))
        if not u or not v or not finite(v['mm']):
            return None
        uren.append((h, .8 * v['mm'] * vlokdeel(u['t'], u['dauw']), u['t']))
    cm = sum(c for _, c, _ in uren)
    if cm < .05:
        return cm, None, None, None
    top = max(c for _, c, _ in uren)
    vak = [h for h, c, _ in uren if c >= .35 * top]
    return cm, sum(c * t for _, c, t in uren) / cm, vak[0], vak[-1] + 1


def te_warm(n, d, tmax, nu):
    """Te zacht voor vlokken? De pluimen tellen korrelhagel uit winterse buien ook als sneeuw.

    Doorslaggevend is de laagste natteboltemperatuur in de uren met neerslag; zonder uren het maximum."""
    b, natte = datetime(d.year, d.month, d.day), []
    for h in range(24):
        u = n.uur(b + timedelta(hours=h))
        if not u or b + timedelta(hours=h) < nu - timedelta(hours=1) or not finite(u['dauw']):
            continue
        if finite(u['code']) and u['code'] >= 51 or finite(u['mm']) and u['mm'] >= .1:
            natte.append(u['t'] - (u['t'] - u['dauw']) / 3)
    return min(natte) >= (1.5 if tmax >= 7 else 3) if len(natte) >= 3 else tmax >= 6.5


def hagel_apart(manifest):
    """Haalt hagel uit de sneeuwkans: {'sneeuw': ..., 'hagel': ...} voor manifest['kansen']."""
    from cijfers import lucht
    nu, n, kansen = datetime.fromisoformat(manifest['publishedAt']).replace(tzinfo=None), Nacht(manifest), manifest.get('kansen') or {}
    sneeuw, hagel = dict(kansen.get('sneeuw') or {}), {}
    for r in valid(gelijk(manifest).get('days', [])):
        k, kans = r['d'].isoformat(), sneeuw.get(r['d'].isoformat())
        if finite(kans) and kans >= 20 and r['d'] >= nu.date() and te_warm(n, r['d'], r['max'], nu):
            sneeuw[k] = 0
            if kans >= 30 and r['rain'] >= 1 and lucht(r, r['d']) >= 1:   # opklaringen: het zijn buien
                hagel[k] = kans
    return {**kansen, 'sneeuw': sneeuw, 'hagel': hagel}


def verwachting(manifest):
    """[{dag, kans, soort, zin}] voor hooguit vier dagen; leeg als er geen sneeuw in zicht is."""
    nu, n, m = datetime.fromisoformat(manifest['publishedAt']).replace(tzinfo=None), Nacht(manifest), gelijk(manifest)
    uit = []
    for r in valid(m.get('days', [])):
        ver, kans = (r['d'] - nu.date()).days, (n.kansen.get('sneeuw') or {}).get(r['d'].isoformat())
        if not 0 <= ver <= 5 or not finite(kans) or kans < 40 or r['rain'] < .3 or te_warm(n, r['d'], r['max'], nu):
            continue
        c = dagcijfers(n, r['d'], nu)
        if not c:
            continue
        cm, t, van, tot = c
        wanneer = '' if t is None or tot - van > 10 else f', vooral tussen {van} en {tot} uur'
        soort = 'nee' if t is None or cm < .5 or t > 1.2 else 'ja' if t <= .3 else 'even'
        if soort == 'ja':
            zin = f'Dan kan er {"een dun laagje" if cm < 1 else f"ongeveer {max(1, heel(.7 * cm))} tot {max(2, heel(1.3 * cm))} cm"} blijven liggen.'
        elif soort == 'even':
            zin = "Het kan even wit worden, vooral op gras en auto's, maar het smelt snel."
        else:
            zin = 'Dat blijft niet liggen.'
        uit.append({'dag': r['d'], 'kans': min(95, 5 * heel(kans / 5)), 'soort': soort, 'nu': ver == 0, 'nat': soort != 'ja', 'wanneer': wanneer, 'zin': zin})
    return uit[:4]


def kop(rij):
    soorten = {r['soort'] for r in rij}
    if 'ja' in soorten:
        r = next(x for x in rij if x['soort'] == 'ja')
        return 'Ja, dat kan vandaag.' if r.get('nu') else f'Ja, dat kan op {DAG[r["dag"].weekday()]}.'
    return "Hooguit even." if 'even' in soorten else 'Waarschijnlijk niet.'


def regel(r):
    return f'{"vandaag" if r.get("nu") else DAG[r["dag"].weekday()] + " " + str(r["dag"].day)}: {r["kans"]}% kans op {"natte sneeuw" if r["nat"] else "sneeuw"}{r["wanneer"]}. {r["zin"]}'


def regels(rij):
    """Een regel per dag, of een enkele zin als het nergens blijft liggen."""
    if len(rij) > 1 and all(r['soort'] == 'nee' for r in rij):
        d = [f'{"vandaag" if r.get("nu") else DAG[r["dag"].weekday()]} {r["kans"]}%' for r in rij]
        return [f'Kans op natte sneeuw: {", ".join(d[:-1])} en {d[-1]}. Die smelt meteen weg.']
    return [t[0].upper() + t[1:] for t in map(regel, rij)]
