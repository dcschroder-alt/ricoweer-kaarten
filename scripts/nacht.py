"""Alles over de nacht: maan, vannacht, krabben of slapen, en sterren kijken (Randstad).

De app rekent met dezelfde regels (blok rwNachtJs in index.html).
"""
import json
import math
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone

from cijfers import finite, gelijk, heel, valid
from uren import K, R, T, W, geschaald

LAT, LON = 52.1, 4.75
MAAND = 'januari februari maart april mei juni juli augustus september oktober november december'.split()
DAG = 'maandag dinsdag woensdag donderdag vrijdag zaterdag zondag'.split()
VELDEN = ('temperature_2m', 'dew_point_2m', 'cloud_cover', 'visibility', 'relative_humidity_2m', 'wind_speed_10m', 'weather_code', 'wind_direction_10m')
# Nacht met de meeste vallende sterren: (maand, dag van de avond, naam)
ZWERMEN = ((1, 3, 'Boötiden'), (4, 22, 'Lyriden'), (5, 5, 'Eta-Aquariden'), (8, 12, 'Perseïden'),
           (10, 21, 'Orioniden'), (11, 17, 'Leoniden'), (12, 13, 'Geminiden'), (12, 22, 'Ursiden'))
NACHTNAAM = {'zon': 'Helder', 'licht': 'Licht bewolkt', 'half': 'Half bewolkt', 'buien': 'Buien'}
NAT = ('buitje', 'buien', 'lichteregen', 'regen', 'hevig', 'nattesneeuw', 'sneeuwbui', 'sneeuw')


# ---------- Zon en maan ----------

def _tz():
    from geschiedenis import TZ
    return TZ


def utc(t):
    """Lokale tijd zonder zone naar dagen sinds 2000-01-01 12:00 UTC."""
    return (t.replace(tzinfo=_tz()).astimezone(timezone.utc) - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400


def _hoogte(n, ra, dec):
    st = math.radians((280.46062 + 360.98564737 * n + LON) % 360) - ra
    f = math.radians(LAT)
    h = math.asin(math.sin(f) * math.sin(dec) + math.cos(f) * math.cos(dec) * math.cos(st))
    az = math.atan2(math.sin(st), math.cos(st) * math.sin(f) - math.tan(dec) * math.cos(f))
    return math.degrees(h), (math.degrees(az) + 180) % 360


def _equator(l, b):
    e = math.radians(23.4393)
    return (math.atan2(math.sin(l) * math.cos(e) - math.tan(b) * math.sin(e), math.cos(l)),
            math.asin(math.sin(b) * math.cos(e) + math.cos(b) * math.sin(e) * math.sin(l)))


def _zonlengte(n):
    g = math.radians(357.529 + .98560028 * n)
    return math.radians(280.459 + .98564736 * n + 1.915 * math.sin(g) + .02 * math.sin(2 * g))


def zonhoogte(t):
    n = utc(t)
    return _hoogte(n, *_equator(_zonlengte(n), 0))[0]


def _maan(n):
    s = lambda x: math.sin(math.radians(x))
    L, D, M, Z, F = 218.3165 + 13.17639648 * n, 297.8502 + 12.19074912 * n, 134.9634 + 13.06499295 * n, 357.5291 + .98560028 * n, 93.2721 + 13.22935024 * n
    l = (L + 6.289 * s(M) + 1.274 * s(2 * D - M) + .658 * s(2 * D) + .214 * s(2 * M) - .185 * s(Z) - .114 * s(2 * F)
         + .059 * s(2 * D - 2 * M) + .057 * s(2 * D - Z - M) + .053 * s(2 * D + M) + .046 * s(2 * D - Z) - .041 * s(Z - M) - .035 * s(D) - .03 * s(Z + M))
    b = 5.128 * s(F) + .281 * s(M + F) + .278 * s(M - F) + .173 * s(2 * D - F) + .055 * s(2 * D - M + F) + .046 * s(2 * D - M - F) + .033 * s(2 * D + F)
    return math.radians(l), math.radians(b)


def maanfase(t):
    """(deel verlicht 0-1, wassend) op een lokaal tijdstip."""
    n = utc(t)
    l, b = _maan(n)
    zon = _zonlengte(n)
    return (1 - math.cos(b) * math.cos(l - zon)) / 2, math.sin(l - zon) > 0


def maanplek(t):
    """(hoogte, richting) in graden; de hoogte is gezien vanaf de grond."""
    n = utc(t)
    h, az = _hoogte(n, *_equator(*_maan(n)))
    return h - .95 * math.cos(math.radians(h)), az


def maantijden(d):
    """(op, onder) tussen 12 uur op dag d en 12 uur de dag erna; None als het niet voorkomt."""
    # In echte tijd stappen, zodat ook de nacht met het verzetten van de klok klopt.
    tz, op, onder = _tz(), None, None
    start = datetime(d.year, d.month, d.day, 12, tzinfo=tz).astimezone(timezone.utc)
    lokaal = lambda t: t.astimezone(tz).replace(tzinfo=None)
    vorige = maanplek(lokaal(start))[0] + .83
    for i in range(1, 145):
        t = start + timedelta(minutes=10 * i)
        nu = maanplek(lokaal(t))[0] + .83
        if vorige * nu <= 0 and vorige != nu:
            q = lokaal(t - timedelta(minutes=10 * nu / (nu - vorige)) + timedelta(seconds=30))
            if nu > vorige:
                op = op or q
            else:
                onder = onder or q
        vorige = nu
    return op, onder


def fasenaam(k, wassend):
    if k < .03:
        return 'Nieuwe maan'
    if k > .97:
        return 'Volle maan'
    if .43 < k < .57:
        return 'Eerste kwartier' if wassend else 'Laatste kwartier'
    return ('Wassende' if wassend else 'Afnemende') + (' maansikkel' if k < .43 else ' maan')


def middernacht(d):
    """Moment waarvoor de maan van de nacht na dag d wordt getekend."""
    return datetime(d.year, d.month, d.day) + timedelta(hours=24)


# ---------- Uren ----------

def haal_uren(haal=None):
    """{tijd: [temp, dauwpunt, bewolking, zicht, vochtigheid, wind, weercode, windrichting]} voor negen dagen."""
    url = (f'https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&hourly={",".join(VELDEN)}'
           '&timezone=Europe%2FAmsterdam&wind_speed_unit=kmh&forecast_days=9&past_days=1')
    if haal is None:
        def haal(u):
            for poging in range(4):
                try:
                    with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Ricoweer/1.0'}), timeout=10) as r:
                        return json.load(r)
                except Exception as fout:
                    print(f'Nachturen poging {poging + 1}: {type(fout).__name__}: {fout}', flush=True)
                    if poging == 3:
                        raise
                    time.sleep(12)
    h = haal(url)['hourly']
    uit = {t: [h[v][i] if finite(h[v][i]) else None for v in VELDEN] for i, t in enumerate(h['time'])}
    if sum(1 for x in uit.values() if finite(x[0]) and finite(x[2])) < 48:
        raise ValueError('Nachturen onvolledig')
    return uit


def dagwind(nachturen):
    """{datum: (gemiddelde wind, richting)} overdag van 8 tot 20 uur; harde wind telt zwaarder voor de richting."""
    dagen = {}
    for t, u in (nachturen or {}).items():
        if 8 <= int(t[11:13]) <= 20 and len(u) > 7 and finite(u[5]) and finite(u[7]):
            dagen.setdefault(t[:10], []).append((u[5], math.radians(u[7])))
    uit = {}
    for d, w in dagen.items():
        if len(w) < 10:
            continue
        x, y = sum(v * math.sin(r) for v, r in w), sum(v * math.cos(r) for v, r in w)
        # Draait de wind de hele dag rond, dan is er geen duidelijke richting.
        richting = math.degrees(math.atan2(x, y)) % 360 if math.hypot(x, y) > .25 * sum(v for v, _ in w) else None
        uit[d] = (sum(v for v, _ in w) / len(w), richting)
    return uit


def vul_wind_aan(data, nachturen):
    """Vult wind en richting aan die de app niet op tijd had. Geeft {datum: richting} voor de grafiek."""
    eigen = dagwind(nachturen)
    richting = {d: r for d, (_, r) in eigen.items() if finite(r)}
    for x in ((data or {}).get('localDetails') or {}).get('dagen') or []:
        if not isinstance(x, dict) or not x.get('date'):
            continue
        if x['date'] in eigen and not (finite(x.get('wind')) and finite(x.get('dir'))):
            x['wind'], x['dir'] = eigen[x['date']]
        if finite(x.get('dir')):
            richting[x['date']] = x['dir']
    return richting


def bewaarde_uren(vorige, nu):
    """Uren uit de vorige publicatie, als die hooguit negen uur oud zijn. Anders None."""
    v, opgehaald = vorige or {}, (vorige or {}).get('nachturenVan')
    if not v.get('nachturen') or not opgehaald or not 0 <= (nu - datetime.fromisoformat(opgehaald)).total_seconds() <= 9 * 3600:
        return None
    return v['nachturen'], opgehaald


class Nacht:
    """Uren van de pagina, aangevuld met bewolking, dauwpunt en zicht."""

    def __init__(self, manifest):
        self.uren = geschaald(gelijk(manifest))
        self.extra = manifest.get('nachturen') or {}
        self.kansen = manifest.get('kansen') or {}

    def uur(self, t):
        k = t.isoformat(timespec='minutes')
        u, e = self.uren.get(k), self.extra.get(k) or [None] * 7
        temp = u[T] if u else e[0]
        if not finite(temp):
            return None
        dauw = temp - max(0, e[0] - e[1]) if finite(e[0]) and finite(e[1]) else None
        wind = e[5] if finite(e[5]) else u[W] if u and finite(u[W]) else None
        return {'t': temp, 'dauw': dauw, 'wolk': e[2], 'zicht': e[3], 'vocht': e[4], 'wind': wind, 'code': e[6],
                'mm': u[R] if u else None, 'kans': u[K] if u else None}

    def rij(self, van, tot):
        """Uren van..tot, tot niet meegerekend; alleen compleet."""
        r = [self.uur(van + timedelta(hours=i)) for i in range(int((tot - van).total_seconds() // 3600))]
        return r if r and all(r) else []

    def mistig(self, u):
        return (finite(u['zicht']) and u['zicht'] < 1000 and (not finite(u['wind']) or u['wind'] < 15)
                or finite(u['vocht']) and u['vocht'] >= 98 and finite(u['wind']) and u['wind'] < 9)

    def code(self, van, tot, donker=True):
        """Symbool voor een deel van de nacht: neerslag uit de pluimen, bewolking uit de nachturen."""
        from weerbeeld import blokcode
        kans = (self.kansen.get('sneeuw') or {}).get((tot - timedelta(hours=1)).date().isoformat()) or 0
        code = blokcode(self.uren, van, tot, kans, donker)
        if code is None or code in NAT:
            return code
        rij = self.rij(van, tot)
        if rij and sum(map(self.mistig, rij)) >= len(rij) / 2:
            return 'mist'
        wolk = [u['wolk'] for u in rij if finite(u['wolk'])]
        if len(wolk) < len(rij) or not wolk:
            return code
        g = sum(wolk) / len(wolk)
        return 'zon' if g < 20 else 'licht' if g < 40 else 'half' if g < 65 else 'veel' if g < 85 else 'bewolkt'


def nachtnaam(code):
    from symbolen import NAAM
    return NACHTNAAM.get(code) or NAAM[code]


def nachtcode(n, d):
    """Symbool voor de nacht na dag d (20 tot 6 uur), of None."""
    b = datetime(d.year, d.month, d.day)
    return n.code(b + timedelta(hours=20), b + timedelta(hours=30))


# ---------- Vannacht ----------

def krabben(n, b):
    """('ja' | 'misschien' | 'nee', [extra zinnen]) voor de ochtend; b is middernacht aan het begin van de avond."""
    uren = [(h, n.uur(b + timedelta(hours=h))) for h in range(22, 34)]
    if not all(u and finite(u['wolk']) and finite(u['wind']) and finite(u['dauw']) for _, u in uren):
        return None, []
    rijp = net = 0
    glad = ijzel = False
    mist = []
    for i, (h, u) in enumerate(uren):
        # Een ruit straalt warmte uit en wordt bij helder, rustig weer kouder dan de lucht.
        w = u['wind']
        ruit = u['t'] - .3 - (1 - u['wolk'] / 100) * (4 if w < 8 else 2.5 if w < 15 else 1.2)
        if h >= 26:
            rijp += ruit <= -.5 and u['dauw'] >= ruit - .5
            net += ruit <= .5 and u['dauw'] >= ruit - 1
        nat = sum((x['mm'] or 0) if (x['kans'] is None or x['kans'] >= 30) else 0 for _, x in uren[max(0, i - 5):i + 1])
        glad = glad or u['t'] <= .7 and nat >= .3
        ijzel = ijzel or u['code'] in (56, 57, 66, 67)
        if n.mistig(u):
            mist.append(h % 24)
    zinnen = []
    if ijzel:
        zinnen.append('Er is kans op ijzel. Wegen kunnen dan plotseling heel glad worden.')
    elif glad:
        zinnen.append('Natte wegen kunnen bevriezen en glad worden.')
    if len(mist) >= 2:
        zinnen.append(f'Er is kans op mist, vooral rond {mist[len(mist) // 2]} uur.')
    return 'ja' if rijp >= 2 else 'misschien' if net >= 2 else 'nee', zinnen


def slapen(t23, lo):
    if lo >= 20:
        return 'Slaapt het lekker? Nee, het wordt een tropische nacht en het koelt nauwelijks af.'
    if lo >= 17:
        return 'Slaapt het lekker? Het blijft vrij warm. Pas later in de nacht wordt het wat frisser.'
    if t23 >= 20:
        return 'Slaapt het lekker? De avond is nog warm. Later kun je de ramen openzetten voor frisse lucht.'
    if lo >= 9:
        return 'Slaapt het lekker? Ja, met een raam open wordt het vanzelf fris.'
    return 'Slaapt het lekker? Ja, maar het wordt flink fris. Een extra deken kan geen kwaad.'


def vannacht(manifest):
    """Cijfers en zinnen voor het blok Vannacht, of None."""
    from weerbeeld import zonnetijden
    nu, n = datetime.fromisoformat(manifest['publishedAt']).replace(tzinfo=None), Nacht(manifest)
    d = nu.date() - timedelta(days=1) if nu.hour < 9 else nu.date()
    b = datetime(d.year, d.month, d.day)
    op = zonnetijden(d + timedelta(days=1))[0]
    delen = []
    for naam, van, tot, om in (('Avond', 18, 24, 21), ('Nacht', 24, 30, 27), ('Ochtend', 30, 34, 32)):
        if b + timedelta(hours=tot) <= nu:
            continue
        donker = naam != 'Ochtend' or om - 24 < op
        begin = max(b + timedelta(hours=van), nu.replace(minute=0, second=0, microsecond=0))
        code, u = n.code(begin, b + timedelta(hours=tot), donker), n.uur(b + timedelta(hours=om))
        if not code or not u:
            return None
        delen.append({'naam': naam, 'om': f'{om % 24} uur', 'code': code, 'donker': donker, 't': u['t'], 'maan': maanplek(b + timedelta(hours=om))[0] > 0})
    begin = max(b + timedelta(hours=18), nu.replace(minute=0, second=0, microsecond=0))
    uren = [(begin + timedelta(hours=i), n.uur(begin + timedelta(hours=i))) for i in range(int((b + timedelta(hours=34) - begin).total_seconds() // 3600))]
    if len(uren) < 2 or not all(u for _, u in uren) or not delen:
        return None
    # Zelfde uren als in het weerbericht: van middernacht tot 8 uur.
    kern = [p for p in uren if b + timedelta(hours=24) <= p[0] < b + timedelta(hours=33)]
    if not kern:
        return None
    laag_t, laag = min(kern, key=lambda p: (round(p[1]['t'], 1), p[0]))
    avond = n.uur(max(b + timedelta(hours=21), begin)) or laag
    g = heel(laag['t'])
    nacht3 = n.uur(b + timedelta(hours=27)) if b + timedelta(hours=27) >= begin else None
    koel = (f'Het koelt vannacht niet af. Het wordt juist iets zachter, rond {heel(nacht3["t"])}°.' if nacht3 and g > 0 and avond['t'] <= laag['t'] and nacht3['t'] - avond['t'] >= 1 else
            f'Het koelt vannacht nauwelijks af, tot rond {g}°.' if avond['t'] - laag['t'] < 1 and g > 0 else
            f'Het koudst is het rond {laag_t.hour} uur, ongeveer {g}°.')
    advies, zinnen = krabben(n, b)
    zomer = d.month in (5, 6, 7, 8, 9) and advies in (None, 'nee')
    if zomer:
        t23 = n.uur(b + timedelta(hours=23)) or laag
        regel = '😴 ' + slapen(t23['t'], laag['t'])
    else:
        regel = {'ja': '🧊 Krabben? Ja, reken morgenochtend op een bevroren autoruit.', 'misschien': '🧊 Krabben? Misschien, de autoruit kan net bevriezen.',
                 'nee': '🚗 Krabben? Nee, dat is niet nodig.'}.get(advies, '')
        if nu.hour < 9:
            regel = regel.replace('morgenochtend', 'vanochtend')
    morgen = (d + timedelta(days=1)).isoformat()
    vorst = (n.kansen.get('vorst') or {}).get(morgen)
    if advies and not zomer and finite(vorst) and 10 <= vorst < 90:
        zinnen.insert(0, f'De kans op vorst is ongeveer {min(95, 5 * heel(vorst / 5))}%.')
    return {'dag': d, 'delen': delen, 'koel': koel, 'regel': regel, 'zinnen': zinnen}


def maanzin(d, nu=None):
    k, wassend = maanfase(middernacht(d))
    op, onder = maantijden(d)
    klok = lambda t: f'{t:%H:%M}'
    delen = [f'komt op om {klok(op)}' if op else '', f'gaat onder om {klok(onder)}' if onder else '']
    if op and onder and onder < op:
        # Ondergang van de vorige maan: alleen noemen als het dan al donker is.
        delen = delen[::-1] if zonhoogte(onder) < 0 else delen[:1]
    tijden = ' en '.join(x for x in delen if x)
    return f'{fasenaam(k, wassend)}, {heel(100 * k)}% verlicht.' + (f' De maan {tijden}.' if tijden else '')


# ---------- Sterren kijken ----------

def sterren(manifest, aantal=5):
    """[{dag, soort, van, tot, maan}] voor de komende nachten; soort is goed, redelijk of slecht."""
    nu, n, uit = datetime.fromisoformat(manifest['publishedAt']).replace(tzinfo=None), Nacht(manifest), []
    eerste = nu.date() - timedelta(days=1) if nu.hour < 5 else nu.date()
    for i in range(aantal):
        d = eerste + timedelta(days=i)
        b, best = datetime(d.year, d.month, d.day), None
        vak = []
        for h in range(16, 32):
            t = b + timedelta(hours=h)
            if t < nu - timedelta(hours=1) or zonhoogte(t) > -10 or zonhoogte(t + timedelta(hours=1)) > -10:
                continue
            u, v = n.uur(t), n.uur(t + timedelta(hours=1))
            if not u or not finite(u['wolk']):
                vak = []
                break
            droog = not v or not finite(v['kans']) or v['kans'] < 40
            vak.append((h, u['wolk'] if droog and not n.mistig(u) else 100))
        if len(vak) < 2:
            continue
        for soort, grens in (('goed', 25), ('redelijk', 50)):
            for a in range(len(vak)):
                for z in range(a + 2, len(vak) + 1):
                    stuk = [w for _, w in vak[a:z]]
                    if max(stuk) <= grens and (not best or z - a > best[1] - best[0]):
                        best = (a, z, soort)
            if best:
                break
        k, wassend = maanfase(middernacht(d))
        if best and best[2] == 'goed' and best[1] - best[0] < 3:
            best = (best[0], best[1], 'redelijk')      # een korte opklaring is geen goede sterrennacht
        r = {'dag': d, 'soort': best[2] if best else 'slecht', 'k': k, 'wassend': wassend}
        if best:
            r['van'], r['tot'] = vak[best[0]][0], vak[best[1] - 1][0] + 1
            r['maanlicht'] = k > .4 and sum(maanplek(b + timedelta(hours=h, minutes=30))[0] > 3 for h, _ in vak[best[0]:best[1]]) > (best[1] - best[0]) / 2
            if r['maanlicht'] and k > .75:
                r['soort'] = 'redelijk'                # heldere lucht, maar de volle maan verbleekt de sterren
        uit.append(r)
    return uit


def nachttekst(d):
    m = d + timedelta(days=1)
    return f'{d.day} op {m.day} {MAAND[m.month - 1]}' if m.month == d.month else f'{d.day} {MAAND[d.month - 1]} op {m.day} {MAAND[m.month - 1]}'


def zwermzin(nu, nachten):
    """Zin over de eerstvolgende zwerm vallende sterren, tot tien dagen vooruit."""
    vandaag = nu.date() - timedelta(days=1) if nu.hour < 5 else nu.date()
    for jaar in (vandaag.year, vandaag.year + 1):
        for m, dag, naam in ZWERMEN:
            d = date(jaar, m, dag)
            if not 0 <= (d - vandaag).days <= 10:
                continue
            k, _ = maanfase(middernacht(d))
            op = sum(maanplek(middernacht(d) + timedelta(hours=h))[0] > 3 for h in range(-1, 6))
            zin = f'🌠 In de nacht van {nachttekst(d)} zijn de meeste vallende sterren van de {naam} te zien. ' + ('Het maanlicht stoort dan.' if k > .4 and op >= 3 else 'De maan stoort dan weinig.')
            r = next((x for x in nachten if x['dag'] == d), None)
            if r:
                zin += {'goed': ' Het is dan waarschijnlijk helder genoeg.', 'redelijk': ' Tussen de wolken door zie je er misschien een paar.', 'slecht': ' Waarschijnlijk is het dan te bewolkt.'}[r['soort']]
            return zin
    return ''


def sterrenkop(nachten):
    goed = [r for s in ('goed', 'redelijk') for r in sorted((x for x in nachten if x['soort'] == s), key=lambda x: (x.get('maanlicht', False), x['van'] - x['tot'], x['dag']))]
    if not goed:
        return 'voorlopig te veel wolken'
    r = goed[0]
    return f'{"het best" if r["soort"] == "goed" else "misschien"} in de nacht van {DAG[r["dag"].weekday()]} op {DAG[(r["dag"].weekday() + 1) % 7]}'
