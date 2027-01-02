"""Indeling en opmaak van de weerberichtpagina. Geen nieuwe weerdata of berekeningen.

WordPress.com Free staat geen eigen stylesheet toe; daarom alleen eenvoudige
HTML-tabellen, uitklapblokken en inline stijlen die WordPress doorlaat.
"""
import re
from datetime import date, datetime, timedelta
from html import escape, unescape

from cijfers import gelijk, heel, neerslag, symboolcode, weerbericht
from weer_extra import ensemble_by_date, holiday, label, quantiles, rain_display, valid

BASE = 'https://dcschroder-alt.github.io/ricoweer-kaarten/'
KORT = 'ma di wo do vr za zo'.split()
ROOD, BLAUW, RAND, INKT, ZACHT = '#b81742', '#126b9e', '#d8cfc0', '#2f3a42', '#5f6468'
FEEST = {'Eerste kerstdag': '1e kerst', 'Tweede kerstdag': '2e kerst', 'Oudejaarsdag': 'Oudjaar',
         'Nieuwjaarsdag': 'Nieuwjaar', 'Koningsdag': 'Koningsdag', 'Eerste paasdag': '1e paasdag',
         'Tweede paasdag': '2e paasdag', 'Hemelvaartsdag': 'Hemelvaart', 'Eerste pinksterdag': '1e pinkster',
         'Tweede pinksterdag': '2e pinkster', 'Bevrijdingsdag': 'Bevrijding', 'Goede Vrijdag': 'Goede Vr.'}


def klein(tekst):
    return f'<p style="font-size:14px;line-height:1.5;color:{ZACHT}">{tekst}</p>'


def tabel(rijen, ruimte=4):
    return (f'<figure class="wp-block-table"><table style="width:100%;border-collapse:separate;border-spacing:{ruimte}px;border:0"><tbody>'
            + ''.join('<tr>' + ''.join(r) + '</tr>' for r in rijen) + '</tbody></table></figure>')


# Dezelfde temperatuurkleuren als op de weerkaart (RICO_TEMP_STOPS in de app).
TEMPKLEUR = [(-15, '#5b3b9b'), (-5, '#8d78d6'), (0, '#6fa8e8'), (5, '#86d3e6'), (8, '#8edcc2'), (11, '#9fdc8a'), (14, '#dbe36c'),
             (18, '#f8cf55'), (23, '#f79c45'), (28, '#e8603f'), (34, '#b52a45')]


def tint(t, dek=.26):
    """Zachte achtergrond bij temperatuur t: de kaartkleur, gemengd met wit."""
    if not isinstance(t, (int, float)) or t != t:
        return '#ffffff'
    rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    st = TEMPKLEUR
    t = min(max(t, st[0][0]), st[-1][0])
    i = next((k for k in range(1, len(st)) if t <= st[k][0]), len(st) - 1)
    (a, ka), (b, kb) = st[i - 1], st[i]
    f = (t - a) / (b - a)
    return '#' + ''.join(f'{round(255 + ((x + (y - x) * f) - 255) * dek):02x}' for x, y in zip(rgb(ka), rgb(kb)))


def cel(inhoud, breedte, tekst=13, vulling='8px 2px', kleur='#ffffff'):
    return (f'<td style="width:{breedte}%;padding:{vulling};text-align:center;vertical-align:top;background:{kleur};'
            f'border:1px solid {RAND};border-radius:8px;color:{INKT};font-size:{tekst}px;line-height:1.35">{inhoud}</td>')


def weersymbool(r, manifest, extra, maat=44):
    """Eigen tekening als die is meegepubliceerd, anders een gewoon teken."""
    from symbolen import EMOJI, NAAM
    d, e = r['d'], extra.get(r['d'].isoformat(), {})
    code = symboolcode(r, d, ((manifest.get('kansen') or {}).get('sneeuw') or {}).get(d.isoformat()), e.get('onweer'), e.get('mist') is True)
    bestand = (manifest.get('symbolen') or {}).get(code)
    if bestand:
        return f'<img src="{BASE}{bestand}" alt="{NAAM[code]}" width="{maat}" height="{maat}" style="width:{maat}px;height:{maat}px;margin:6px auto"/><br>'
    return f'<span style="font-size:26px;line-height:1.5">{EMOJI[code]}</span><br>'


def nachtplaatje(manifest, code, d, maat, marge='2px auto', maan=True):
    """Symbool voor de nacht na dag d, met de maan van die nacht."""
    from nacht import nachtnaam
    s = manifest.get('symbolen') or {}
    bestand = (None if maan else s.get(f'nacht-{code}@ster')) or s.get(f'nacht-{code}@{d.isoformat()}') or s.get(code)
    return f'<img src="{BASE}{bestand}" alt="{nachtnaam(code)}" width="{maat}" height="{maat}" style="width:{maat}px;height:{maat}px;margin:{marge}"/>' if bestand else ''


def nachtregel(manifest, n, d):
    from nacht import nachtcode
    code = nachtcode(n, d) if n else None
    plaatje = nachtplaatje(manifest, code, d, 28) if code else ''
    return f'<br><span style="font-size:11px;color:{ZACHT}">nacht</span><br>{plaatje}' if plaatje else ''


def dagstrook(manifest, data=None):
    rijen = valid(manifest.get('days', []))[:7]
    if not rijen:
        return ''
    ens, eerste, cellen = ensemble_by_date(manifest), rijen[0]['d'], []
    extra = {x['date']: x for x in ((data or {}).get('localDetails') or {}).get('dagen') or [] if isinstance(x, dict) and x.get('date')}
    try:
        from nacht import Nacht
        nachten = Nacht(manifest)
    except Exception:
        nachten = None
    smal = len(rijen) > 5
    for r in rijen:
        d, h = r['d'], holiday(r['d'])
        nat = neerslag(r, (d - eerste).days, quantiles(ens.get(d), 'rain'))
        if smal:
            nat = nat.replace('± ', '')
        onder = f'<br><span style="font-size:{9 if smal else 11}px;color:{ZACHT}">{escape(FEEST.get(h, h))}</span>' if h else '<br><span style="font-size:{9 if smal else 11}px">&nbsp;</span>'
        cellen.append(cel(
            f'<strong>{KORT[d.weekday()]} {d.day}</strong>{onder}<br>{weersymbool(r, manifest, extra, 34 if smal else 44)}'
            f'<strong style="font-size:{19 if smal else 22}px;color:{ROOD}">{heel(r["max"])}°</strong><br>'
            f'<strong style="font-size:{15 if smal else 16}px;color:{BLAUW}">{heel(r["min"])}°</strong><br>'
            f'<span style="font-size:{11 if smal else 12}px">{escape(nat)}</span>{nachtregel(manifest, nachten, d)}', 100 // len(rijen), 12 if smal else 13, '7px 0' if smal else '8px 2px', tint(r['max'])))
    uit = tabel([cellen], 2 if smal else 4)
    return uit + klein('Rood is het maximum, blauw het minimum. De achtergrond kleurt mee met de temperatuur, net als op de weerkaart.' + (' Onderaan staat de nacht na die dag, met de maan zoals hij er dan uitziet.' if '>nacht<' in uit else ''))


DAGWOORD = r'(?:maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag)'
AANHEF = re.compile(r'^((?:Vandaag|Vanavond en vannacht|Vanavond|Vannacht|Morgen|Overmorgen|(?:Eerste|Tweede) (?:kerst|paas|pinkster)dag|Oudejaarsdag|Nieuwjaarsdag|Koningsdag|Hemelvaartsdag|'
                    + DAGWOORD + r')(?:(?:, | en | tot en met | t/m )' + DAGWOORD + r')*)\b', re.I)


def dagen_in(aanhef, rijen, vandaag):
    """De dagen die een alinea in de aanhef noemt."""
    from cijfers import naam
    woorden = [x.strip().lower() for x in re.split(r',| en ', aanhef)]
    gevonden = {}
    for r in rijen:
        # Alleen de eerste: anders hoort ook zaterdag over een week bij 'zaterdag'.
        gevonden.setdefault(naam(r['d'], vandaag).lower(), r)
    return [r for n, r in gevonden.items() if n in woorden]


def dagkaarten(titel, alineas, manifest, data=None):
    """Het weerbericht als kaarten: links symbool en temperatuur, rechts de tekst."""
    vandaag = date.fromisoformat(manifest['publishedAt'][:10])
    # Zonder gisteren: anders hoort 'dinsdag' vlak na middernacht bij de verkeerde week.
    rijen = [r for r in valid(manifest.get('days', [])) if r['d'] >= vandaag][:8]
    extra = {x['date']: x for x in ((data or {}).get('localDetails') or {}).get('dagen') or [] if isinstance(x, dict) and x.get('date')}
    if not manifest.get('symbolen'):
        return bericht(titel, alineas)
    rand, kaarten_ = f'1px solid {RAND}', []
    for a in alineas:
        a = a.strip()
        if not a:
            continue
        aanhef = AANHEF.match(a)
        dagen = dagen_in(aanhef.group(1), rijen, vandaag) if aanhef else []
        if dagen:
            if len(dagen) == 1:
                r = dagen[0]
                links = (weersymbool(r, manifest, extra, 46).replace('margin:6px auto', 'margin:0 auto')
                         + f'<strong style="font-size:18px;color:{ROOD}">{heel(r["max"])}°</strong> <strong style="font-size:14px;color:{BLAUW}">{heel(r["min"])}°</strong>')
            else:
                # Twee dagen samen: smalle kolommetjes naast elkaar.
                links = ''.join(
                    f'<span style="display:inline-block;width:32px;vertical-align:top;line-height:1.3"><strong style="font-size:12px;color:{ZACHT}">{KORT[r["d"].weekday()]}</strong><br>'
                    + weersymbool(r, manifest, extra, 30).replace('margin:6px auto', 'margin:2px auto')
                    + f'<strong style="font-size:15px;color:{ROOD}">{heel(r["max"])}°</strong><br><strong style="font-size:12px;color:{BLAUW}">{heel(r["min"])}°</strong></span>' for r in dagen[:2])
        elif aanhef and aanhef.group(1).lower().startswith(('vanavond', 'vannacht')):
            links = nachtregel(manifest, _nachten(manifest), vandaag).split('</span><br>')[-1].replace('width="28" height="28"', 'width="46" height="46"').replace('28px', '46px')
        else:
            links = ''
        achter = tint(sum(r['max'] for r in dagen[:2]) / len(dagen[:2])) if dagen else '#e3e8f5' if links else '#ffffff'
        tekst = AANHEF.sub(r'<strong>\1</strong>', escape(a), count=1)
        kaarten_.append([
            f'<td style="width:72px;padding:12px 0 12px 6px;text-align:center;vertical-align:top;background:{achter};border:{rand};border-right:0;border-radius:8px 0 0 8px;line-height:1.35">{links}</td>',
            f'<td style="padding:12px 14px 12px 10px;text-align:left;vertical-align:top;background:#ffffff;border:{rand};border-left:0;border-radius:0 8px 8px 0;color:{INKT};font-size:16px;line-height:1.6">{tekst}</td>'])
    blok = tabel(kaarten_).replace('border-spacing:4px', 'border-spacing:0 8px')
    return f'<h2>{escape(titel)}</h2>' + blok


def _nachten(manifest):
    try:
        from nacht import Nacht
        return Nacht(manifest)
    except Exception:
        return None


def bericht(titel, alineas):
    uit = f'<h2>{escape(titel)}</h2>'
    for a in alineas:
        a = escape(a.strip())
        if a:
            uit += '<p>' + AANHEF.sub(r'<strong>\1</strong>', a, count=1) + '</p>'
    return uit


def beeld(bestand, alt, stijl=''):
    return (f'<!-- wp:image {{"sizeSlug":"full","linkDestination":"none"}} -->\n<figure class="wp-block-image size-full">'
            f'<img src="{BASE}{bestand}" alt="{escape(alt, quote=True)}" loading="lazy"{stijl}/></figure>\n<!-- /wp:image -->\n')


def uitklap(titel, inhoud, open_=False, groep=None):
    attr = ' {"showContent":true}' if open_ else ''
    naam = f' name="{groep}"' if groep else ''
    return (f'<!-- wp:details{attr} -->\n<details class="wp-block-details"{naam}{" open" if open_ else ""}>'
            f'<summary><strong>{escape(titel)}</strong></summary>\n{inhoud}</details>\n<!-- /wp:details -->\n')


def kaarten(manifest):
    assets = manifest.get('assets', {})
    if not assets.get('kaart_morgen'):
        return ''
    namen = manifest.get('kaartDagen') or []
    def naam(i, anders):
        try:
            return label(date.fromisoformat(namen[i])).capitalize()
        except (IndexError, ValueError, TypeError):
            return anders
    # Vaste breedte per kaart: naast elkaar als de kolom breed genoeg is, op de
    # telefoon vanzelf onder elkaar. Werkt zonder eigen CSS in WordPress.
    stijl = 'display:inline-block;width:360px;max-width:100%;height:auto;margin:0 2px 8px;border-radius:12px;vertical-align:top'
    img = ''.join(f'<img src="{BASE}{assets[k]}" alt="{escape("Weerkaart " + naam(i, w), quote=True)}" loading="lazy" style="{stijl}"/>'
                  for i, (k, w) in enumerate((('kaart_morgen', 'morgen'), ('kaart_overmorgen', 'overmorgen'))) if assets.get(k))
    # Neerslag- of windkaart, alleen als kaart_app.py die de moeite waard vond.
    for x in manifest.get('kaartExtra') or []:
        soort = {'rain': 'neerslag', 'wind': 'windkracht', 'gust': 'windstoten'}.get(x.get('laag'))
        if soort and re.fullmatch(r'kaart-[a-z]+\.png', x.get('bestand') or ''):
            alt = f"Kaart met de {soort} op {label(date.fromisoformat(x['dag']))}"
            img += f'<img src="{BASE}{x["bestand"]}" alt="{escape(alt, quote=True)}" loading="lazy" style="{stijl}"/>'
    # Korte verwachting voor het hele land, per dag van de kaarten.
    vandaag, tekst = datetime.fromisoformat(manifest['publishedAt']).date(), ''
    for x in manifest.get('landweer') or []:
        d = date.fromisoformat(x['dag'])
        if d >= vandaag and x.get('tekst'):
            n = (d - vandaag).days
            kop = {0: 'Vandaag', 1: 'Morgen', 2: 'Overmorgen'}.get(n)
            kop = f'{kop}, {label(d)}' if kop else label(d).capitalize()
            tekst += f'<p><strong>{escape(kop)}</strong><br>{escape(x["tekst"])}</p>'
    return ('<h2>Weerkaart van Nederland</h2>' + tekst + '<!-- wp:html -->\n<div style="text-align:center;margin:0 0 20px">' + img + '</div>\n<!-- /wp:html -->\n')


WAARSCHUWING = 'https://www.weeronline.nl/waarschuwing/135'


def waarschuwing(manifest, data):
    """Opvallend blok als de eigen verwachting op gevaarlijk weer wijst. De
    officiële code staat er bewust niet in: die kan elk moment veranderen."""
    from uren import gevaar
    redenen = gevaar(manifest, data)
    if not redenen:
        return ''
    vandaag = datetime.fromisoformat(manifest['publishedAt']).date()
    wanneer = lambda d: 'vandaag' if d == vandaag else 'op ' + (holiday(d) or label(d))
    delen = [f'{w} {wanneer(d)}' for w, d in redenen]
    lijst = delen[0] if len(delen) == 1 else ', '.join(delen[:-1]) + ' en ' + delen[-1]
    return (f'<p style="background:#fff4d6;border:1px solid #e2b93b;border-left:6px solid #d98a00;border-radius:8px;padding:10px 12px;line-height:1.5;color:{INKT}">'
            f'⚠️ <strong>Let op:</strong> er is kans op {escape(lijst)}. <a href="{WAARSCHUWING}">Bekijk op Weeronline of er een waarschuwing geldt</a>.</p>')


def kort(manifest, data):
    from cijfers import in_het_kort
    zin = in_het_kort(manifest, data)
    return f'<p style="font-size:19px;line-height:1.5;color:{INKT}">{escape(zin)}</p>' if zin else ''


def weerbeeld(manifest):
    alt = (manifest.get('weerbeeld') or {}).get('alt')
    if manifest.get('assets', {}).get('weerbeeld') != 'weerbeeld.jpg' or not alt:
        return ''
    return beeld('weerbeeld.jpg', alt).replace(' loading="lazy"', '')


def nachtsymbool(manifest, t, kans, uur):
    """Klein symbool bij een tijdstip op oudejaarsavond."""
    sneeuw = (manifest.get('nieuwjaar') or {}).get('sneeuw') or 0
    from nacht import Nacht
    jaar = int(manifest['publishedAt'][:4])
    dag = date(jaar, 12, 31)
    code = 'half' if kans < 35 else 'nattesneeuw' if sneeuw >= 35 and t < 4 and not uur.startswith(('18', '20')) else 'buitje' if kans < 60 else 'regen'
    if code == 'half':
        u = Nacht(manifest).uur(datetime(jaar, 12, 31) + timedelta(hours=int(uur.split()[0]) + (24 if int(uur.split()[0]) < 12 else 0)))
        if u and u['wolk'] is not None:
            code = 'zon' if u['wolk'] < 20 else 'licht' if u['wolk'] < 40 else 'half' if u['wolk'] < 65 else 'veel' if u['wolk'] < 85 else 'bewolkt'
    plaatje = nachtplaatje(manifest, code, dag, 34)
    return plaatje + '<br>' if plaatje else ''


def vannacht(manifest):
    from nacht import maanzin, vannacht as nachtcijfers
    v = nachtcijfers(manifest)
    if not v:
        return ''
    delen = []
    for x in v['delen']:
        code = x['code']
        plaatje = nachtplaatje(manifest, code, v['dag'], 48, '4px auto', x['maan']) if x['donker'] else nachtplaatje({'symbolen': {code: (manifest.get('symbolen') or {}).get(code)}}, code, v['dag'], 48, '4px auto')
        delen.append(cel(f'<strong>{x["naam"]}</strong><br><span style="font-size:12px;color:{ZACHT}">rond {x["om"]}</span><br>{plaatje}<br><strong style="font-size:22px;color:{ROOD if x["t"] >= 0 else BLAUW}">{heel(x["t"])}°</strong>', 100 // len(v['delen']), 15, kleur='#e3e8f5' if x['donker'] else tint(x['t'])))
    zin = ' '.join([v['koel'], *v['zinnen']])
    return (f'<h2>Vannacht</h2>{tabel([delen])}<p style="background:#ffffff;border:1px solid {RAND};border-left:4px solid #2d4a7c;border-radius:8px;padding:10px 12px;line-height:1.55;color:{INKT}">'
            f'🌡️ {zin}' + (f'<br>{escape(v["regel"])}' if v['regel'] else '') + f'<br>🌙 {escape(maanzin(v["dag"]))}</p>')


def sneeuwblok(manifest):
    from sneeuw import kop as sneeuwkop, regels as sneeuwregels, verwachting
    rij = verwachting(manifest)
    if not rij:
        return ''
    regels = ''.join(f'<br>{escape(t)}' for t in sneeuwregels(rij))
    return (f'<p style="background:#ffffff;border:1px solid {RAND};border-left:4px solid #11a3cf;border-radius:8px;padding:10px 12px;line-height:1.6;color:{INKT}">'
            f'<strong>❄️ Blijft de sneeuw liggen? {sneeuwkop(rij)}</strong>{regels}</p>')


def zonneboog(manifest):
    alt = (manifest.get('zonneboog') or {}).get('alt')
    return beeld('zonneboog.png', alt, f' style="display:block;width:100%;max-width:420px;margin:20px auto 0;border-radius:8px;border:1px solid {RAND}"') if alt and manifest.get('assets', {}).get('zonneboog') == 'zonneboog.png' else ''


def sterren(manifest):
    from nacht import fasenaam, sterren as nachten, sterrenkop, zwermzin
    if not manifest.get('nachturen'):
        return ''
    rij = nachten(manifest)
    if len(rij) < 3:
        return ''
    kleur, cellen = {'goed': '#2f7d3f', 'redelijk': '#8a5a00', 'slecht': ZACHT}, []
    for r in rij:
        d = r['dag']
        bestand = (manifest.get('symbolen') or {}).get(f'nacht-zon@{d.isoformat()}')
        maan_ = f'<img src="{BASE}{bestand}" alt="{fasenaam(r["k"], r["wassend"])}" width="38" height="38" style="width:38px;height:38px;margin:4px auto"/><br>' if bestand else ''
        cellen.append(cel(f'<strong>{KORT[d.weekday()]} {d.day}</strong><br>{maan_}<strong style="font-size:13px;color:{kleur[r["soort"]]}">{ {"goed": "goed", "redelijk": "redelijk", "slecht": "wolken"}[r["soort"]]}</strong><br>'
                          f'<span style="font-size:12px">{str(r["van"] % 24) + "–" + str(r["tot"] % 24) + " u" if "van" in r else "–"}</span>', 100 // len(rij)))
    zwerm = zwermzin(datetime.fromisoformat(manifest['publishedAt']).replace(tzinfo=None), rij)
    licht = any(r.get('maanlicht') for r in rij)
    return uitklap('Sterren kijken: ' + sterrenkop(rij), tabel([cellen]) + (f'<p>{escape(zwerm)}</p>' if zwerm else '')
                   + klein('De dag is de avond waarop de nacht begint. Het plaatje laat zien hoe de maan er dan uitziet.' + (' Bij veel maanlicht zie je minder sterren.' if licht else '')))


def datumblok(manifest):
    from klimaat import datumzin
    z = datumzin(manifest)
    return (f'<p style="background:#ffffff;border:1px solid {RAND};border-left:4px solid #b0762a;border-radius:8px;padding:10px 12px;margin-top:20px;font-size:16px;line-height:1.55;color:{INKT}">'
            f'📅 <strong>Deze datum vroeger.</strong> {escape(z)}</p>') if z else ''


def kustblok(manifest):
    from kust import zin
    z = zin(manifest)
    return (f'<p style="background:#ffffff;border:1px solid {RAND};border-left:4px solid {BLAUW};border-radius:8px;padding:10px 12px;font-size:16px;line-height:1.55;color:{INKT}">'
            f'🌊 {escape(z)}</p>') if z else ''


def uurgrafiek(manifest):
    n, x = next(((k, v) for k, v in (manifest.get('uurgrafiek') or {}).items() if manifest.get('assets', {}).get(f'dag{k}') == f'dag{k}.png'), (0, None))
    if not x:
        return ''
    aantal = {5: 'vijf', 6: 'zes', 7: 'zeven'}[int(n) // 24]
    alt = f'Temperatuur, kans op neerslag, zon en wind per uur voor de komende {aantal} dagen.'
    return (f'<h2>{aantal.capitalize()} dagen in beeld</h2>' + beeld(f'dag{n}.png', alt, ' style="display:block;width:100%;margin:0 auto;border-radius:8px"')
            + klein('Het verloop van uur tot uur. Donker is avond en nacht, de gele strook is zon.' + (' Paars: daar kan natte sneeuw of sneeuw vallen.' if x.get('sneeuw') else '') + ' De pijl wijst met de wind mee, met de hoogste windkracht van de dag.'))


def overzicht(manifest, soort):
    import klimaat
    return getattr(klimaat, soort)(manifest, tabel, cel, klein)


def oudjaar(manifest):
    from uren import oud_en_nieuw
    n = oud_en_nieuw(manifest)
    if not n:
        return ''
    tekst, ver, kans = n
    strook = ''
    try:
        from wijzer import extra_zin, nachttegels
        tekst += extra_zin(manifest, ver)
        # Windkracht en richting in één zin.
        tekst = re.sub(r'(Er staat een [a-z ]*wind)\.( Windstoten[^.]*\.)? De wind komt (uit het \w+)\.', lambda q: f'{q[1]} {q[3]}.{q[2] or ""}', tekst)
        tegels = nachttegels(manifest) if ver <= 5 else []
        if len(tegels) >= 2:
            strook = tabel([[cel(f'<strong>{k}</strong><br>{nachtsymbool(manifest, t, p, k)}<strong style="font-size:19px;color:{ROOD if t >= 0 else BLAUW}">{heel(t)}°</strong><br>'
                                 + (f'<span style="font-size:12px;color:{ZACHT}">voelt als {heel(g)}°</span><br>' if g is not None and t - g >= 1 else '')
                                 + f'<span style="font-size:13px;color:{BLAUW}">☂ {5 * heel(p / 5)}%</span>' + (f'<br><span style="font-size:13px">💨 {b} Bft</span>' if b is not None else ''), 100 // len(tegels))
                             for k, t, g, p, b in tegels]])
    except Exception as fout:
        print(f'::warning::Uren oud en nieuw overgeslagen: {type(fout).__name__}: {fout}', flush=True)
    rand = f'<h2>Oud en nieuw</h2><p style="background:#ffffff;border:1px solid {RAND};border-left:4px solid {ROOD};border-radius:8px;padding:10px 12px;line-height:1.55;color:{INKT}">🎆 {escape(tekst)}</p>'
    cijfer = f'Kans op neerslag tussen 23 en 2 uur: ongeveer {5 * heel(kans / 5)}%. ' if kans is not None else ''
    return rand + strook + klein(cijfer + ('☂ is de kans op neerslag in dat uur. ' if strook else '') + ('Dit is een eerste indicatie en kan nog veranderen.' if ver >= 3 else ''))


def seizoenswijzer(manifest):
    from wijzer import wijzerblok
    return wijzerblok(manifest, klein, ZACHT, RAND)


def verschilblok(manifest):
    """Alleen als de weermodellen het over de eerstvolgende neerslag echt niet eens zijn."""
    from kanten import verschil
    zin = verschil(manifest)
    return (f'<p style="background:#ffffff;border:1px solid {RAND};border-left:5px solid #d98200;border-radius:8px;padding:10px 12px;line-height:1.55;color:{INKT}">'
            f'🧭 <strong>Nog onzeker:</strong> {escape(zin[0].lower() + zin[1:])}</p>') if zin else ''


def kantenblok(manifest):
    from kanten import blok

    def plaatje(code, teken):
        bestand = (manifest.get('symbolen') or {}).get(code)
        return (f'<img src="{BASE}{bestand}" alt="" width="52" height="52" style="width:52px;height:52px;margin:2px auto"/><br>' if bestand
                else f'<span style="font-size:28px;line-height:1.5">{teken}</span><br>')
    return blok(manifest, plaatje, klein, ZACHT, RAND, INKT)


def feestdagen(manifest):
    rijen = valid(manifest.get('days', []))
    if not rijen:
        return ''
    eerste, laatste, ens, tegels = rijen[0]['d'], rijen[:7][-1]['d'], ensemble_by_date(manifest), []
    # Feestdagen in de eerste week staan al in de tekst.
    for d, r in sorted(ens.items()):
        tx, tn = quantiles(r, 'tx'), quantiles(r, 'tn')
        if d <= laatste or not holiday(d) or not tx or not tn:
            continue
        nat = rain_display(None, (d - eerste).days, r)
        tegels.append(cel(f'<strong>{escape(holiday(d))}</strong><br><span style="color:{ZACHT}">{escape(label(d))}</span><br>'
                          f'<strong style="font-size:19px;color:{ROOD}">{round(tx[0])} tot {round(tx[2])}°</strong><br>'
                          f'<strong style="color:{BLAUW}">{round(tn[0])} tot {round(tn[2])}°</strong><br>{escape(nat)}', 50, 14))
    return '<h2>Feestdagen in zicht</h2>' + tabel([tegels[i:i + 2] for i in range(0, len(tegels), 2)]) + klein('Dit is een eerste indicatie en kan nog flink veranderen.') if tegels else ''


def uitschieters(manifest):
    """Alleen bijzondere dingen: dagrecords, strenge vorst en erg natte dagen. Is er niets, dan geen blok."""
    rijen = valid(manifest.get('days', []))[:10]
    if len(rijen) < 3:
        return ''
    naam = lambda r: holiday(r['d']) or label(r['d'])
    nat, koud, regels = max(rijen, key=lambda r: r['rain']), min(rijen, key=lambda r: r['min']), []
    komma = lambda v: f'{v:.1f}'.replace('.', ',')
    for r in manifest.get('records') or []:
        d = date.fromisoformat(r['dag'])
        regels.append(f'🏆 <strong>Dagrecord {"in zicht" if r["verwacht"] else "mogelijk"} in De Bilt:</strong> {escape(holiday(d) or label(d))}, {r["naam"]}. '
                      f'De verwachting is {komma(r["v"])}°, het record {komma(r["record"])}° uit {r["jaar"]}')
    if nat['rain'] >= 15:
        regels.append(f'💧 <strong>Veel regen:</strong> {escape(naam(nat))}, ongeveer {heel(nat["rain"])} mm')
    if koud['min'] <= -5:
        regels.append(f'❄️ <strong>Koudste nacht:</strong> {escape(naam(koud))}, rond {heel(koud["min"])}°')
    return '<h2>Wat valt op de komende tien dagen</h2><ul>' + ''.join(f'<li>{r}</li>' for r in regels) + '</ul>' if regels else ''


def nieuws(manifest):
    regel = (manifest.get('terugblik') or {}).get('verandering')
    return (f'<p style="background:#ffffff;border:1px solid {RAND};border-left:4px solid {BLAUW};border-radius:8px;padding:8px 12px;font-size:15px;line-height:1.5;color:{INKT}">'
            f'{escape(regel)}</p>') if isinstance(regel, str) and regel else ''


def terugblik(manifest):
    from geschiedenis import controleblok
    return controleblok(manifest, tabel, cel, klein)


def verdieping(data, manifest):
    assets, uit = manifest.get('assets', {}), ''
    try:
        blok = re.match(r'<h2>(.*?)</h2>(.*)', terugblik(manifest), re.S)
        if blok:
            uit += uitklap(unescape(blok.group(1)), blok.group(2))
    except Exception as fout:
        print(f'::warning::Terugblik overgeslagen: {type(fout).__name__}: {fout}', flush=True)
    for soort in ('maandblok', 'jaarblok'):
        try:
            blok = re.match(r'<h2>(.*?)</h2>(.*)', overzicht(manifest, soort), re.S)
            if blok:
                kop, plaat = unescape(blok.group(1)), ''
                if soort == 'maandblok' and assets.get('maand') == 'maand.png':
                    plaat = beeld('maand.png', manifest['maandgrafiek']['alt'], f' style="display:block;width:100%;border-radius:8px;border:1px solid {RAND}"') + klein('Elke staaf is één dag: de gemiddelde temperatuur ten opzichte van normaal.')
                uit += uitklap(kop + (' in De Bilt' if soort == 'maandblok' else ''), blok.group(2) + plaat)
        except Exception as fout:
            print(f'::warning::Overzicht {soort} overgeslagen: {type(fout).__name__}', flush=True)
    pluimen = [(n, f'pluimen-{n}dagen.png') for n in (5, 10) if assets.get(f'pluimen_{n}') == f'pluimen-{n}dagen.png']
    if assets.get('pluimen') == 'pluimen.png':
        pluimen.append((15, 'pluimen.png'))
    # Eén kopje; daarbinnen staat de kortste termijn open en kun je wisselen.
    if pluimen:
        uit += uitklap('Pluimen en kansen', '<div style="padding-left:16px">' + ''.join(uitklap(f'{n} dagen', beeld(bestand, f'Pluimen en kansen voor de Randstad, {n} dagen'), open_=i == 0, groep='ricoweer-pluimtermijn')
                                                    for i, (n, bestand) in enumerate(pluimen)) + '</div>')
    if assets.get('ec46') == 'ec46.png':
        uit += uitklap('Zes weken vooruit (EC46)', beeld('ec46.png', 'Verwachting voor zes weken, EC46'))
    try:
        from weer_detail import render_models
        modellen = render_models(data)
        modellen = re.sub(r'<!-- /?wp:details[^>]*-->\n?|</?details[^>]*>\n?|<summary>.*?</summary>\n?|<h2>.*?</h2>', '', modellen, flags=re.S)
        for a, b in (('Grootste TX-spreiding', 'Grootste verschil in maximumtemperatuur'), ('grootste TX-verschil', 'grootste verschil'), ('ECMWF IFS vs. GFS', 'ECMWF tegenover GFS')):
            modellen = modellen.replace(a, b)
        if modellen:
            uit += uitklap('Alle weermodellen vergeleken', modellen)
    except Exception as fout:
        print(f'::warning::Modelvergelijking overgeslagen: {type(fout).__name__}', flush=True)
    return ('<h2>Meer weten?</h2><p>Tik op een onderwerp om het te openen.</p>' + uit) if uit else ''


def toelichting(data, eigen):
    bron = ('Het overzicht, het weerbericht en de lijst met opvallende dagen gebruiken dezelfde cijfers voor de Randstad.' if eigen
            else 'Het weerbericht en het overzicht zijn dit keer apart gemaakt en kunnen iets van elkaar afwijken.')
    return uitklap('Over deze verwachting', f'<p>{bron} De eerste twee dagen komen uit een mix van weermodellen. Daarna tellen ook de pluimen mee, en vanaf dag zes geldt de middelste uitkomst van alle pluimberekeningen.</p>'
                   '<p>Vanaf dag zes staat bij neerslag een bandbreedte, zoals 1–6 mm. Daar komt de middelste 60 procent van de berekeningen op uit.</p>'
                   '<p>De vergelijking van weermodellen geldt voor een punt in het midden van het land. De dagrecords zijn die van De Bilt sinds 1901.</p>'
                   '<p>Weerdata: <a href="https://open-meteo.com/">Open-Meteo</a> (CC BY 4.0). Metingen: KNMI. Kaartondergrond: © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-bijdragers. '
                   f'Let bij gevaarlijk weer op de <a href="{WAARSCHUWING}">waarschuwingen op Weeronline</a>.</p>')


def pagina(data, manifest):
    """Volledige inhoud; elk los onderdeel mag ontbreken, het weerbericht niet."""
    from html import unescape
    from bouw_preview import text_html
    from weer_extra import regional_outlook
    def veilig(naam, functie, *args):
        try:
            return functie(*args)
        except Exception as fout:
            print(f'::warning::{naam} overgeslagen: {type(fout).__name__}: {fout}', flush=True)
            return ''
    basis = text_html(data, manifest)
    bijgewerkt = re.search(r'Bijgewerkt: ([^<]+)', basis).group(1)
    manifest = veilig('Gezamenlijke cijfers', gelijk, manifest) or manifest
    eigen = veilig('Weerbericht uit dagcijfers', weerbericht, manifest, data)
    if eigen:
        titel, alineas = eigen
    else:
        # Terugval: de tekst uit de app of de regionale reservetekst.
        titel = unescape(re.search(r'<h2>(.*?)</h2>', basis, re.S).group(1))
        na = basis.split('</h2>', 1)[1]
        alineas = [unescape(re.sub(r'<[^>]+>', '', a)) for a in re.findall(r'<p>(?!<small>|<strong>)(.*?)</p>', na, re.S)]
    if len(alineas) < 1 or sum(map(len, alineas)) < 60:
        raise ValueError('Weerbericht onvolledig')
    kop, rest = bericht(titel, alineas).split('</h2>', 1)
    if eigen:
        rest = (veilig('Dagkaarten', dagkaarten, titel, alineas, manifest, data) or kop + '</h2>' + rest).split('</h2>', 1)[1]
    return ''.join([
        veilig('Weerbeeld', weerbeeld, manifest),
        klein(f'Bijgewerkt: {escape(unescape(bijgewerkt))} · Randstad · <a href="{WAARSCHUWING}">Actuele waarschuwingen op Weeronline</a>'),
        kop + '</h2>',
        veilig('Waarschuwing', waarschuwing, manifest, data),
        veilig('In het kort', kort, manifest, data),
        veilig('Nieuws', nieuws, manifest),
        veilig('Dagstrook', dagstrook, manifest, data),
        '<h2>Het weerbericht</h2>',
        rest,
        veilig('Nog onzeker', verschilblok, manifest),
        veilig('Verder vooruit', regional_outlook, data, manifest).replace(' · Randstad:', ':'),
        veilig('Kust en binnenland', kustblok, manifest),
        veilig('Uurgrafiek', uurgrafiek, manifest),
        veilig('Sneeuw', sneeuwblok, manifest),
        veilig('Vannacht', vannacht, manifest),
        veilig('Sterren kijken', sterren, manifest),
        veilig('Zonneboog', zonneboog, manifest),
        veilig('Deze datum vroeger', datumblok, manifest),
        veilig('Oud en nieuw', oudjaar, manifest),
        veilig('Weerkaart', kaarten, manifest),
        veilig('Welke kant kan het op', kantenblok, manifest),
        veilig('Seizoenswijzer', seizoenswijzer, manifest),
        veilig('Feestdagen', feestdagen, manifest),
        veilig('Uitschieters', uitschieters, manifest),
        veilig('Verdieping', verdieping, data, manifest),
        toelichting(data, bool(eigen)),
    ])
