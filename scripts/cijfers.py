"""Eén set dagcijfers voor de Randstad, met het weerbericht dat daarbij hoort.

Dag 1-2:   de mix van weermodellen (zelfde scan als de kaarten).
Dag 3-5:   het gemiddelde van die mix en de middelste pluimberekening.
Vanaf dag 6: de middelste pluimberekening, met bandbreedte.
Icoontjes, cijfers, lijstjes en tekst gebruiken allemaal deze set. Ontbreekt de
pluim voor een dag, dan blijft de modelmix staan. Geen nieuwe weerdata.
"""
import math
import re
from datetime import date, datetime, timedelta

from weer_extra import ensemble_by_date, finite, holiday, quantiles, valid

DAG = 'maandag dinsdag woensdag donderdag vrijdag zaterdag zondag'.split()
MAAND = 'januari februari maart april mei juni juli augustus september oktober november december'.split()
RICHTING = 'noorden noordoosten oosten zuidoosten zuiden zuidwesten westen noordwesten'.split()


def heel(v):
    return math.floor(v + .5)


def daglengte(d, breedte=52.1):
    n = d.timetuple().tm_yday
    dec = math.radians(23.44 * math.sin(2 * math.pi * (n - 81) / 365))
    phi, zenit = math.radians(breedte), math.radians(90.833)
    c = (math.cos(zenit) - math.sin(phi) * math.sin(dec)) / (math.cos(phi) * math.cos(dec))
    return 24 * math.acos(max(-1, min(1, c))) / math.pi


def deel_overdag(manifest, d):
    """Deel van de neerslag dat tussen 6 en 18 uur valt (0-1), of None. Een uurwaarde hoort bij het uur ervoor."""
    uren, nul = manifest.get('uren') or {}, datetime(d.year, d.month, d.day)
    rij = [(uren.get((nul + timedelta(hours=i)).isoformat(timespec='minutes')) or [None, None])[1] for i in range(1, 25)]
    if not all(finite(v) for v in rij) or sum(rij) < .05:
        return None
    return sum(rij[6:18]) / sum(rij)


def regen_overdag(mm, deel):
    """Valt het meeste 's avonds of 's nachts, dan telt voor het symbool alleen wat er overdag valt."""
    if not finite(deel) or deel >= .35:
        return mm
    v = mm * deel
    return 0 if deel <= .25 and v < .5 else v


def gelijk(manifest):
    """Kopie van het manifest waarin 'days' de gezamenlijke dagcijfers bevat."""
    rijen, ens, uit = valid(manifest.get('days', [])), ensemble_by_date(manifest), []
    for r in rijen:
        k = (r['d'] - rijen[0]['d']).days
        n = {a: b for a, b in r.items() if a != 'd'}
        if k >= 2:
            for eigen, pluim in (('max', 'tx'), ('min', 'tn'), ('rain', 'rain'), ('sun', 'sun')):
                q = quantiles(ens.get(r['d']), pluim)
                if q:
                    n[eigen] = q[1] if k >= 5 else (r[eigen] + q[1]) / 2
            n['min'] = min(n['min'], n['max'])
        n['overdag'] = regen_overdag(n['rain'], deel_overdag(manifest, r['d']))
        uit.append(n)
    return {**manifest, 'days': uit}


def neerslag(rij, k, q=None):
    """Zelfde afronding op elke plek van de pagina."""
    if k >= 5 and q:
        lo, hi = math.floor(q[0]), math.ceil(q[2])
        return f'{lo}–{hi} mm' if hi > lo else 'droog' if hi == 0 else f'± {hi} mm'
    v = rij['rain']
    return 'droog' if v < .3 else '<1 mm' if v < .95 else f'± {heel(v)} mm'


def lucht(rij, d):
    f = rij['sun'] / daglengte(d)
    return 0 if f <= .2 else 1 if f < .4 else 2 if f < .6 else 3 if f < .8 else 4


def nat(rij):
    """0 droog, 1 een enkele bui, 2 buien of regen, 3 een natte dag."""
    v = rij['rain']
    return 0 if v < .3 else 1 if v < .95 else 2 if v < 5 else 3


def symboolcode(rij, d, sneeuw=None, onweer=None, mist=False):
    """Naam van het eigen weersymbool. sneeuw is een kans in procenten, onweer een deel van de dag (0-1)."""
    regen = rij.get('overdag', rij['rain'])
    s, n, koud = lucht(rij, d), nat({'rain': regen}), rij['max']
    if n:
        # Met flink wat zon blijft de zon in het symbool staan.
        if s >= 2 and finite(sneeuw) and (sneeuw >= 40 and koud < 6.5 or sneeuw >= 35 and koud < 5):
            return 'sneeuwbui'
        if finite(sneeuw) and sneeuw >= 50 and koud < 6.5:
            return 'nattesneeuw' if koud >= 3 else 'sneeuw'
        # Vanaf 40% kleuren ook de balkjes in de grafiek paars; dan hoort er een vlok bij.
        if finite(sneeuw) and (sneeuw >= 40 and koud < 6.5 or sneeuw >= 35 and koud < 5):
            return 'nattesneeuw'
        if finite(onweer) and onweer >= .15:
            return 'onweer'
        if regen >= 10 and s < 2:
            return 'hevig'
        zon = s >= (2 if n == 3 else 1)
        if regen < 1.5:   # wat als 1 mm in de tabel staat, krijgt minder druppels
            return 'buitje' if zon else 'lichteregen'
        return 'buien' if zon else 'regen'
    if mist and s <= 1:
        return 'mist'
    return ('bewolkt', 'veel', 'half', 'licht', 'zon')[s]


def symbool(rij, d):
    s, n = lucht(rij, d), nat(rij)
    if n:
        return '🌦️' if s >= (2 if n == 3 else 1) else '🌧️'
    return ('☁️', '🌥️', '⛅', '🌤️', '☀️')[s]


def naam(d, vandaag=None):
    if d == vandaag:
        return 'vandaag'
    return holiday(d) or DAG[d.weekday()]


def hoofd(t):
    return t[:1].upper() + t[1:]


def kwalificatie(t, normaal, d):
    """Zelfde grenzen als de app."""
    if not finite(normaal):
        return ''
    v = t - normaal
    if 4 <= d.month <= 10:
        return 'zeer warm' if v >= 8 else 'warm' if v >= 5 else 'vrij warm' if v >= 2 else '' if v > -2 else 'koel' if v > -5 else 'zeer koel'
    return 'zeer zacht' if v >= 7 else 'zacht' if v >= 4 else 'vrij zacht' if v >= 1.5 else '' if v > -1.5 else 'vrij koud' if v > -4 else 'koud' if v > -7 else 'zeer koud'


LUCHT = (('is het bewolkt', 'is het vrijwel de hele dag grijs'),
         ('overheerst de bewolking, met af en toe wat zon', 'is er veel bewolking, al breekt de zon soms door'),
         ('wisselen wolken en zon elkaar af', 'is er een mix van wolken en zon'),
         ('schijnt de zon geregeld', 'is er flink wat ruimte voor de zon'),
         ('is het zonnig', 'schijnt de zon volop'))


class Schrijver:
    """Wisselt formuleringen af; dezelfde cijfers geven altijd dezelfde tekst."""

    def __init__(self, extra, kansen, vandaag):
        self.extra, self.kansen, self.vandaag, self.teller, self.vorige, self.vorige_wind = extra, kansen, vandaag, {}, None, None
        self.nacht_beschreven, self.uren = set(), {}

    def kies(self, soort, opties):
        i = self.teller.get(soort, 0)
        self.teller[soort] = i + 1
        return opties[i % len(opties)]

    def kans(self, soort, d):
        v = (self.kansen.get(soort) or {}).get(d.isoformat())
        return v if finite(v) else 0

    def weer(self, r, d):
        zin = self._weer(r, d)
        # Valt er overdag ook wat, maar het meeste erbuiten, dan hoort dat erbij.
        if self.uren and nat(r) >= 2 and r.get('overdag', r['rain']) < r['rain'] and ' vooral in de ' not in zin:
            from uren import deel
            a, c = deel(self.uren, d, 0, 6), deel(self.uren, d, 18, 24)
            if a and c:
                a, c = a['rain'], c['rain']
                if a >= 2 * c:
                    zin += ' Het meeste viel al in de afgelopen nacht.' if d == self.vandaag else f' Het meeste valt al in de nacht naar {naam(d, self.vandaag)}.'
                else:
                    zin += ' Het meeste valt ' + ('in de avond.' if c >= 2 * a else 'vóór de ochtend en in de avond.')
        return zin

    def _weer(self, r, d):
        s, n = lucht(r, d), nat(r)
        zin = self.kies(f'l{s}', LUCHT[s])
        sneeuw = self.kans('sneeuw', d) >= 40
        if n == 0:
            return zin + (' en blijft het droog.' if ',' not in zin else '. Het blijft droog.')
        vlok = 'natte sneeuw' if r['max'] >= 3 else 'sneeuw'
        hagel = self.kans('hagel', d) >= 30
        klap = ' en een klap onweer' if ((self.extra.get(d.isoformat()) or {}).get('onweer') or 0) > 0 else ''
        buiten = ''
        if self.uren:
            from uren import buiten_overdag
            buiten = buiten_overdag(self.uren, d)
        if n == 1 and buiten:
            return zin + '. Overdag is het waarschijnlijk droog; ' + ('een enkele bui valt vooral in de avond.' if buiten == 'avond' else 'de meeste buien vielen in de afgelopen nacht.' if d == self.vandaag else f'een enkele bui valt vooral in de nacht naar {naam(d, self.vandaag)}.')
        if n == 1 and hagel:
            return zin + f'. Er kan een enkele bui vallen, mogelijk met hagel{klap}.'
        if n == 1 and sneeuw:
            return zin + f'. Er kan een enkele bui vallen, mogelijk ook met {vlok}.'
        if n == 1:
            return zin + '. ' + self.kies('n1', ('Er kan een enkele bui vallen, maar meestal is het droog.', 'Een buitje is mogelijk, al is het vaker droog dan nat.'))
        hoeveel = f'ongeveer {heel(r["rain"])} mm'
        if buiten:
            return zin + '. Overdag is het meestal droog; de neerslag ' + ('valt vooral in de avond' if buiten == 'avond' else 'viel vooral in de afgelopen nacht' if d == self.vandaag else f'valt vooral in de nacht naar {naam(d, self.vandaag)}') + f', samen {hoeveel}.'
        if sneeuw:
            if s >= 2:
                return zin + f'. Er trekken buien over, samen {hoeveel}, mogelijk ook met {vlok}.'
            return zin + f'. Er valt af en toe neerslag, samen {hoeveel}. Daarbij is ook {vlok} mogelijk.'
        if hagel:
            return zin + f'. Er trekken buien over, samen {hoeveel}. Daarbij is kans op hagel{klap}.'
        if s >= 2:
            return zin + (f'. Daarnaast trekken er stevige buien over, goed voor {hoeveel}.' if n == 3 else
                          '. ' + self.kies('b', (f'Tussendoor vallen ook buien, samen {hoeveel}.', f'Af en toe valt er een bui, met in totaal {hoeveel}.')))
        return zin + (f'. Het is een natte dag met langere tijd regen, samen {hoeveel}.' if n == 3 else
                      '. ' + self.kies('r', (f'Af en toe regent het, samen {hoeveel}.', f'Van tijd tot tijd valt er regen, in totaal {hoeveel}.')))

    def warmte(self, r, d):
        t, q = heel(r['max']), kwalificatie(heel(r['max']), (self.extra.get(d.isoformat()) or {}).get('normaal'), d)
        zelfde, self.vorige = q == self.vorige, q
        if q and not zelfde:
            uit = self.kies('t', (f' Met ongeveer {t} graden is het {q} voor de tijd van het jaar.', f' Het wordt rond {t} graden, {q} voor de tijd van het jaar.'))
        else:
            uit = self.kies('u', (f' Het wordt rond {t} graden.', f' De temperatuur komt uit op ongeveer {t} graden.'))
        m = heel(r['min'])
        if d in self.nacht_beschreven:
            pass  # de nacht ervoor staat al in de tekst
        elif m <= -1:
            uit += f' Vroeg op de dag vriest het {"licht" if m > -5 else "matig" if m > -10 else "streng"}, rond {m} graden.'
        elif m <= 0:
            uit += ' Vroeg op de dag ligt de temperatuur rond het vriespunt.'
        return uit

    def wind(self, d, r):
        e = self.extra.get(d.isoformat()) or {}
        v, a, uit = e.get('wind'), e.get('dir'), ''
        if finite(v) and v >= 12:
            sterkte = 'matig' if v < 29 else 'vrij krachtig' if v < 39 else 'krachtig' if v < 50 else 'hard' if v < 62 else 'stormachtig'
            hoek = f' uit het {RICHTING[round(a / 45) % 8]}' if finite(a) else ''
            # Alleen noemen als de wind anders is dan de dag ervoor.
            if self.vorige_wind != (sterkte, hoek):
                uit = self.kies('w', (f' De wind waait {sterkte}{hoek}.', f' Er staat een {sterkte}e wind{hoek}.'))
            self.vorige_wind = (sterkte, hoek)
        stoot = self.kans('stoten', d)
        if stoot >= 60:
            uit += f' Er zijn zware windstoten mogelijk, rond {5 * round(stoot / 5)} km/u.' if stoot >= 75 else f' Er kunnen windstoten voorkomen rond {5 * round(stoot / 5)} km/u.'
        if e.get('mist') is True:
            uit += ' In de ochtend kan plaatselijk mist voorkomen.'
        if finite(e.get('onweer')) and e['onweer'] >= .15 and nat(r) and not self.kans('hagel', d) >= 30:
            uit += ' Er is ook kans op onweer.'
        return uit

    def wind_samen(self, da, db, r):
        """Eén windzin voor twee dagen; draait de wind duidelijk, dan beide richtingen."""
        a, b = ((self.extra.get(d.isoformat()) or {}).get('dir') for d in (da, db))
        if finite(a) and finite(b):
            i, j = round(a / 45) % 8, round(b / 45) % 8
            if min((i - j) % 8, (j - i) % 8) >= 2:
                self.vorige_wind = None
                uit = self.wind(da, r)
                self.vorige_wind = None
                return re.sub(rf' uit het {RICHTING[i]}\.', f', eerst uit het {RICHTING[i]} en later uit het {RICHTING[j]}.', uit, count=1)
        return self.wind(da, r)

    def dag(self, r, d):
        return hoofd(naam(d, self.vandaag)) + ' ' + self.weer(r, d) + self.warmte(r, d) + self.wind(d, r)


def samen(namen):
    return namen[0] if len(namen) == 1 else ', '.join(namen[:-1]) + ' en ' + namen[-1]


def verder(rijen, ens, vandaag, sneeuw=None):
    """Dag 6-7: alleen grote lijnen, met bandbreedte."""
    qs = [quantiles(ens.get(d), 'tx') for _, d in rijen]
    tx = [heel(r['max']) for r, _ in rijen]
    namen = samen([naam(d, vandaag) for _, d in rijen])
    zin = hoofd(namen) + (' zijn' if len(rijen) > 1 else ' is') + ' nog onzeker. '
    if all(qs):
        lo, hi = heel(min(q[0] for q in qs)), heel(max(q[2] for q in qs))
        zin += f'De maxima liggen waarschijnlijk tussen {lo} en {hi} graden. ' if hi > lo else f'Het wordt waarschijnlijk rond {lo} graden. '
    else:
        zin += f'Het wordt waarschijnlijk rond {tx[0]} graden. ' if min(tx) == max(tx) else f'De maxima liggen waarschijnlijk tussen {min(tx)} en {max(tx)} graden. '
    n = [nat(r) for r, _ in rijen]
    if min(n) >= 2:
        zin += 'Er is een flinke kans op regen of buien.'
    elif max(n) >= 2:
        zin += f'De kans op regen of buien is het grootst op {naam(rijen[n.index(max(n))][1], vandaag)}.'
    elif max(n) == 1:
        zin += 'Een enkele bui is mogelijk.'
    else:
        zin += 'Het lijkt droog te blijven.'
    if min(r['min'] for r, _ in rijen) < .5:
        zin += ' In de nachten is vorst mogelijk.'
    kans = [(v, d) for _, d in rijen if finite(v := (sneeuw or {}).get(d.isoformat())) and v >= 30]
    if kans:
        dag = naam(max(kans)[1], vandaag)
        zin += ' Er is ook kans op sneeuw.' if len(kans) == len(rijen) else ' Dan is er ook kans op sneeuw.' if zin.endswith(f'het grootst op {dag}.') else f' Op {dag} is er ook kans op sneeuw.'
    return zin


def kop(rijen):
    n, t = [nat(r) for r, _ in rijen], [r['max'] for r, _ in rijen]
    begin, later = n[:2], n[2:]
    droog1, nat2 = max(begin) <= 1, sum(x >= 2 for x in later)
    verschil = sum(t[-2:]) / 2 - sum(t[:2]) / 2
    warm = 4 <= rijen[0][1].month <= 10
    temp = '' if abs(verschil) < 2.5 else ('kouder' if not warm else 'koeler') if verschil < 0 else 'warmer' if warm else 'zachter'
    wissel = nat2 >= max(2, len(later) / 2)
    if droog1 and wissel:
        return 'Eerst vrij droog, daarna wisselvallig' + (f' en {temp}' if temp else '')
    if not droog1 and not wissel:
        return 'Eerst buien, later droger' + (f' en {temp}' if temp else '')
    basis = 'Wisselvallig' if wissel else 'Overwegend droog'
    return f'{basis} en geleidelijk {temp}' if temp else f'{basis} weer'


def in_het_kort(manifest, data):
    """Eén of twee zinnen met het belangrijkste, uit dezelfde dagcijfers."""
    from uren import buiten_overdag, geschaald
    start, vandaag = date.fromisoformat(data['firstForecastDate']), date.fromisoformat(manifest['publishedAt'][:10])
    rijen = [(r, r['d']) for r in valid(manifest.get('days', [])) if 0 <= (r['d'] - start).days < 7]
    if len(rijen) < 5 or rijen[0][1] != start:
        return ''
    kansen, (r, d) = manifest.get('kansen') or {}, rijen[0]
    kans = lambda soort, dag: v if finite(v := (kansen.get(soort) or {}).get(dag.isoformat())) else 0
    wie = lambda dag: 'morgen' if dag == vandaag + timedelta(days=1) else naam(dag, vandaag)
    s, n, t = lucht(r, d), nat(r), heel(r['max'])
    zon = (', maar grijs', ' met veel wolken', ' met af en toe zon', ' met geregeld zon', ' met veel zon')[s]
    if n == 2 and buiten_overdag(geschaald(manifest), d):
        kern = 'is het overdag meestal droog' + zon
    else:
        kern = ('blijft het droog' + zon, 'is het vaak droog' + zon, 'vallen er buien, met tussendoor zon' if s >= 2 else 'regent het af en toe', 'is het een natte dag')[n]
    uit = f'{hoofd(wie(d))} {kern}, bij ongeveer {t} {"graad" if abs(t) == 1 else "graden"}.'
    if n >= 2 and kans('hagel', d) >= 30:
        uit = uit[:-1] + '. Bij de buien kan hagel vallen.'
    # Het opvallendste daarna: gevaarlijk of nat weer, en een duidelijke omslag.
    later, extra = rijen[1:], []
    for soort, grens, tekst in (('stoten', 75, 'zijn er zware windstoten mogelijk'), ('sneeuw', 40, 'is er kans op sneeuw')):
        top = max(later, key=lambda p: kans(soort, p[1]))
        if kans(soort, top[1]) >= grens:
            extra.append((top[1], tekst.replace('op sneeuw', 'op natte sneeuw') if top[0]['max'] >= 3 else tekst))
    natste = max(later[:5], key=lambda p: p[0]['rain'])
    if natste[0]['rain'] >= 8 and natste[1] not in [x for x, _ in extra]:
        extra.append((natste[1], 'valt er veel regen'))
    extra = sorted(extra[:2])
    if extra:
        uit += ' ' + hoofd(' en '.join(f'{"op " if holiday(a) and wie(a) != "morgen" else ""}{wie(a)} {b}' for a, b in extra)) + '.'
    for i in range(1, len(rijen) - 1):
        voor, na = sum(x['max'] for x, _ in rijen[:i]) / i, [x['max'] for x, _ in rijen[i:]]
        if len(na) >= 2 and abs(sum(na) / len(na) - voor) >= 3 and all(abs(x - voor) >= 2 and (x - voor) * (na[0] - voor) > 0 for x in na):
            warm = 4 <= d.month <= 10
            woord = ('warmer' if warm else 'zachter') if na[0] > voor else 'koeler' if warm else 'kouder'
            uit += f' Vanaf {wie(rijen[i][1])} wordt het {woord}, rond {heel(sum(na) / len(na))} graden.'
            break
    else:
        if not extra:
            uit += ' Daarna verandert het weer weinig.' if max(nat(x) for x, _ in later) - min(nat(x) for x, _ in later) <= 1 else ''
    return re.sub(r'(?<!en )(?<!\d)1 graden', '1 graad', uit)


def weerbericht(manifest, data):
    """Titel en alinea's uit de gezamenlijke dagcijfers (manifest uit gelijk())."""
    start = date.fromisoformat(data['firstForecastDate'])
    rijen = [(r, r['d']) for r in valid(manifest.get('days', [])) if 0 <= (r['d'] - start).days < 7]
    if len(rijen) < 6 or rijen[0][1] != start or (rijen[-1][1] - start).days != len(rijen) - 1:
        raise ValueError('Te weinig aaneengesloten dagen')
    extra = {x['date']: x for x in (data.get('localDetails') or {}).get('dagen', []) if isinstance(x, dict) and x.get('date')}
    vandaag = date.fromisoformat(manifest['publishedAt'][:10])
    s = Schrijver(extra, manifest.get('kansen') or {}, vandaag)
    dicht = rijen[:5]
    alineas, uren, nu = [], {}, datetime.fromisoformat(manifest['publishedAt'])
    try:
        from uren import avond_nacht, geschaald
        uren = s.uren = geschaald(manifest)
        # Vanaf 17 uur begint het bericht bij morgen; dan eerst de avond en nacht.
        if start == vandaag + timedelta(days=1):
            z = avond_nacht(uren, vandaag, False, vandaag, s.kies, vanaf=max(18, nu.hour + 1), sneeuw=s.kans('sneeuw', start), nu=True)
            if z:
                alineas.append(z)
                s.nacht_beschreven.add(start)
    except Exception as fout:
        print(f'::warning::Avond en nacht niet beschreven: {type(fout).__name__}: {fout}', flush=True)
        uren = s.uren = {}
    for r, d in dicht[:3]:
        zin, morgen = s.dag(r, d), d + timedelta(days=1)
        if uren:
            z = avond_nacht(uren, d, nat(r) >= 2, vandaag, s.kies, sneeuw=s.kans('sneeuw', morgen), avond_al='in de avond' in zin)
            if z:
                zin += ' ' + z
                s.nacht_beschreven.add(morgen)
        alineas.append(zin)
    rest = dicht[3:]
    if len(rest) == 2 and nat(rest[0][0]) == nat(rest[1][0]) and abs(lucht(*rest[0]) - lucht(*rest[1])) <= 1 and abs(rest[0][0]['max'] - rest[1][0]['max']) <= 2:
        (a, da), (b, db) = rest
        m = {k: (a[k] + b[k]) / 2 for k in ('max', 'min', 'rain', 'sun')}
        n, l = nat(m), lucht(m, da)
        zin = hoofd(samen([naam(da, vandaag), naam(db, vandaag)])) + ' ' + ('zijn bewolkte dagen' if l == 0 else 'hebben veel bewolking met soms wat zon' if l == 1 else 'brengen een mix van wolken en zon' if l == 2 else 'verlopen vrij zonnig')
        zin += (' en droog. ' if l >= 3 else '. Het blijft droog. ') if n == 0 else '. Een enkele bui is mogelijk. ' if n == 1 else '. Op beide dagen vallen er buien. ' if n == 2 else '. Het zijn natte dagen. '
        lo, hi = sorted((heel(a['max']), heel(b['max'])))
        zin += f'De maxima liggen rond {lo} graden.' if lo == hi else f'De maxima liggen tussen {lo} en {hi} graden.'
        alineas.append(zin + s.wind_samen(da, db, m))
    else:
        alineas += [s.dag(r, d) for r, d in rest]
    if rijen[5:]:
        alineas.append(verder(rijen[5:], ensemble_by_date(manifest), vandaag, s.kansen.get('sneeuw')))
    return kop(rijen), [re.sub(r'(?<!en )(?<!\d)1 graden', '1 graad', a) for a in alineas]
