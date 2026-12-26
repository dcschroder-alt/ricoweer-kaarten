"""Indeling en opmaak van de weerberichtpagina. Geen nieuwe weerdata of berekeningen.

WordPress.com Free staat geen eigen stylesheet toe; daarom alleen eenvoudige
HTML-tabellen, uitklapblokken en inline stijlen die WordPress doorlaat.
"""
import re
from datetime import date, datetime
from html import escape, unescape

from cijfers import gelijk, heel, neerslag, symbool, weerbericht
from weer_extra import ensemble_by_date, holiday, label, outdoor_day, quantiles, rain_display, valid

BASE = 'https://dcschroder-alt.github.io/ricoweer-kaarten/'
KORT = 'ma di wo do vr za zo'.split()
ROOD, BLAUW, RAND, INKT, ZACHT = '#b81742', '#126b9e', '#d8cfc0', '#2f3a42', '#5f6468'
FEEST = {'Eerste kerstdag': '1e kerst', 'Tweede kerstdag': '2e kerst', 'Oudejaarsdag': 'Oudjaar',
         'Nieuwjaarsdag': 'Nieuwjaar', 'Koningsdag': 'Koningsdag', 'Eerste paasdag': '1e paasdag',
         'Tweede paasdag': '2e paasdag', 'Hemelvaartsdag': 'Hemelvaart', 'Eerste pinksterdag': '1e pinkster',
         'Tweede pinksterdag': '2e pinkster', 'Bevrijdingsdag': 'Bevrijding', 'Goede Vrijdag': 'Goede Vr.'}


def klein(tekst):
    return f'<p style="font-size:14px;line-height:1.5;color:{ZACHT}">{tekst}</p>'


def tabel(rijen):
    return ('<figure class="wp-block-table"><table style="width:100%;border-collapse:separate;border-spacing:4px;border:0"><tbody>'
            + ''.join('<tr>' + ''.join(r) + '</tr>' for r in rijen) + '</tbody></table></figure>')


def cel(inhoud, breedte, tekst=13, vulling='8px 2px'):
    return (f'<td style="width:{breedte}%;padding:{vulling};text-align:center;vertical-align:top;background:#ffffff;'
            f'border:1px solid {RAND};border-radius:8px;color:{INKT};font-size:{tekst}px;line-height:1.35">{inhoud}</td>')


def dagstrook(manifest):
    rijen = valid(manifest.get('days', []))[:10]
    if not rijen:
        return ''
    ens, eerste, cellen = ensemble_by_date(manifest), rijen[0]['d'], []
    for r in rijen:
        d, h = r['d'], holiday(r['d'])
        nat = neerslag(r, (d - eerste).days, quantiles(ens.get(d), 'rain'))
        onder = f'<br><span style="font-size:11px;color:{ZACHT}">{escape(FEEST.get(h, h))}</span>' if h else '<br><span style="font-size:11px">&nbsp;</span>'
        cellen.append(cel(
            f'<strong>{KORT[d.weekday()]} {d.day}</strong>{onder}<br><span style="font-size:26px;line-height:1.5">{symbool(r, d)}</span><br>'
            f'<strong style="font-size:22px;color:{ROOD}">{heel(r["max"])}°</strong><br>'
            f'<strong style="font-size:16px;color:{BLAUW}">{heel(r["min"])}°</strong><br>'
            f'<span style="font-size:12px">{escape(nat)}</span>', 20))
    uit = tabel([cellen[i:i + 5] + ['<td style="border:0"></td>'] * (5 - len(cellen[i:i + 5])) for i in range(0, len(cellen), 5)])
    return uit + klein('Rood is het maximum, blauw het minimum. Bij de laatste vijf dagen staat de middelste uitkomst; de verwachting kan daar nog flink veranderen.')


DAGWOORD = r'(?:maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag)'
AANHEF = re.compile(r'^((?:Vandaag|Vanavond en vannacht|Vanavond|Vannacht|Morgen|Overmorgen|(?:Eerste|Tweede) (?:kerst|paas|pinkster)dag|Oudejaarsdag|Nieuwjaarsdag|Koningsdag|Hemelvaartsdag|'
                    + DAGWOORD + r')(?:(?:, | en | tot en met | t/m )' + DAGWOORD + r')*)\b', re.I)


def bericht(titel, alineas):
    uit = f'<h2>{escape(titel)}</h2>'
    for a in alineas:
        a = escape(a.strip())
        if a:
            uit += '<p>' + AANHEF.sub(r'<strong>\1</strong>', a, count=1) + '</p>'
    return uit


def beeld(bestand, alt):
    return (f'<!-- wp:image {{"sizeSlug":"full","linkDestination":"none"}} -->\n<figure class="wp-block-image size-full">'
            f'<img src="{BASE}{bestand}" alt="{escape(alt, quote=True)}" loading="lazy"/></figure>\n<!-- /wp:image -->\n')


def uitklap(titel, inhoud, open_=False, groep=None):
    attr = ' {"showContent":true}' if open_ else ''
    naam = f' name="{groep}"' if groep else ''
    return (f'<!-- wp:details{attr} -->\n<details class="wp-block-details"{naam}{" open" if open_ else ""}>'
            f'<summary><strong>{escape(titel)}</strong></summary>\n{inhoud}</details>\n<!-- /wp:details -->\n')


def kaarten(manifest):
    assets, dagen = manifest.get('assets', {}), valid(manifest.get('days', []))
    morgen = assets.get('kaart_morgen')
    if not morgen:
        return ''
    namen = manifest.get('kaartDagen') or []
    def naam(i, anders):
        try:
            return label(date.fromisoformat(namen[i])).capitalize()
        except (IndexError, ValueError, TypeError):
            return anders
    uit = '<h2>Weerkaart van Nederland</h2>' + beeld(morgen, 'Weerkaart ' + naam(0, 'morgen'))
    if assets.get('kaart_overmorgen'):
        uit += uitklap(naam(1, 'Overmorgen'), beeld(assets['kaart_overmorgen'], 'Weerkaart ' + naam(1, 'overmorgen')))
    return uit


def op_dagcijfers(rows, dag, manifest):
    """Schuif de uurtemperaturen zo dat het hoogste en laagste uur bij de dagcijfers passen."""
    r = next((x for x in valid(manifest.get('days', [])) if x['date'] == dag), None)
    t = [x['temperature_2m'] for x in rows if str(x.get('time', ''))[:10] == dag and isinstance(x.get('temperature_2m'), (int, float))]
    if not r or len(t) < 23:
        return rows
    lo, hi = min(t), max(t)
    # Bij een groot verschil of een vlakke dag alleen verschuiven of niets doen.
    if abs(r['max'] - hi) > 2.5 or abs(r['min'] - lo) > 2.5:
        return rows
    f = (r['max'] - r['min']) / (hi - lo) if hi - lo >= 1 else 0
    pas = (lambda v: r['min'] + (v - lo) * f) if .5 <= f <= 2 else (lambda v: v + r['max'] - hi)
    return [{**x, 'temperature_2m': pas(x['temperature_2m'])} if str(x.get('time', ''))[:10] == dag and isinstance(x.get('temperature_2m'), (int, float)) else x for x in rows]


def dagdelen_randstad(rows, data, manifest):
    """Dagdelen uit de pluimuren, geschaald naar de dagcijfers. Alleen de
    windrichting en de bewolking in het donker komen uit de app."""
    from uren import beste_moment, deel, geschaald, licht
    from weer_detail import bft, period_stats
    uren, uit, start = geschaald(manifest), '', date.fromisoformat(data['firstForecastDate'])
    for i in range(2):
        d, cellen = date.fromordinal(start.toordinal() + i), []
        for naam, a, b in (('Nacht', 0, 6), ('Ochtend', 6, 12), ('Middag', 12, 18), ('Avond', 18, 24)):
            s = deel(uren, d, a, b)
            if not s:
                return ''
            app = period_stats(rows, d.isoformat(), a, b) if rows else None
            nat, dag = s['rain'] if s['rain'] >= .15 and (s['kans'] is None or s['kans'] >= 25) else 0, licht(d, a, b)
            if nat >= .3:
                icoon = '🌧️' if nat >= 1 else '🌦️' if dag >= 2 and s['zon'] is not None and s['zon'] / dag > .25 else '🌧️'
            elif dag >= 2 and s['zon'] is not None:
                f = s['zon'] / dag
                icoon = '☁️' if f <= .2 else '🌥️' if f < .4 else '⛅' if f < .6 else '🌤️' if f < .8 else '☀️'
            else:
                icoon = '☁️' if app and app['icon'] in ('☁️', '🌥️', '🌧️', '🌦️') else '🌙'
            lo, hi, kracht = heel(s['lo']), heel(s['hi']), bft(s['wind']) if s['wind'] is not None else app['bft'] if app else None
            wind = '—' if kracht is None else f'{app["direction"] if app else ""} {kracht} Bft'.strip()
            regen = 'droog' if nat == 0 else '<1 mm' if nat < .95 else f'± {heel(nat)} mm'
            stoot = f'<br>stoten {heel(s["stoot"])} km/u' if s['stoot'] is not None and s['stoot'] >= 45 else ''
            cellen.append(cel(f'<strong>{naam}</strong><br><span style="font-size:26px;line-height:1.5">{icoon}</span><br>'
                              f'<strong style="font-size:17px;white-space:nowrap">{lo if lo == hi else f"{lo}–{hi}"}°</strong><br>{escape(regen)}<br>{escape(wind)}{stoot}', 25))
        blok = tabel([cellen])
        nu = datetime.fromisoformat(manifest['publishedAt'])
        moment = beste_moment(uren, d, nu.hour + 1 if d == nu.date() else 8)
        if moment:
            blok += f'<p>🌳 <strong>Beste moment om naar buiten te gaan:</strong> {escape(moment)}</p>'
        titel = label(d).capitalize()
        uit += f'<h3>{escape(titel)}</h3>' + blok if i == 0 else uitklap(titel, blok)
    return '<h2>Verloop van de dag</h2>' + uit


KNMI_NU = 'https://www.knmi.nl/nederland-nu/weer/waarschuwingen'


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
            f'⚠️ <strong>Let op:</strong> er is kans op {escape(lijst)}. <a href="{KNMI_NU}">Bekijk of het KNMI een waarschuwing heeft gegeven</a>.</p>')


def kort(manifest, data):
    from cijfers import in_het_kort
    zin = in_het_kort(manifest, data)
    return f'<p style="font-size:19px;line-height:1.5;color:{INKT}">{escape(zin)}</p>' if zin else ''


def dag24(manifest):
    assets, reeksen = manifest.get('assets', {}), manifest.get('uurgrafiek') or {}
    if assets.get('dag24') != 'dag24.png' or '24' not in reeksen:
        return ''
    def plaat(n):
        a, b = (datetime.fromisoformat(t) for t in reeksen[n])
        return beeld(f'dag{n}.png', f'Temperatuur, kans op neerslag, zon en wind per uur van {label(a.date())} {a.hour} uur tot {label(b.date())} {b.hour} uur')
    uit = '<h2>De komende 24 uur</h2>' + plaat('24')
    for n, naam in (('48', '48 uur'), ('72', '72 uur'), ('120', '5 dagen'), ('168', '7 dagen'), ('240', '10 dagen')):
        if n in reeksen and assets.get(f'dag{n}') == f'dag{n}.png':
            uit += uitklap(f'De komende {naam}', plaat(n), groep='ricoweer-uurtermijn')
    return uit + klein('Randstad. De donkere vlakken zijn de avond en nacht. De temperatuur past bij de dagcijfers hierboven. Hoe verder vooruit, hoe onzekerder: daar zie je de middelste uitkomst.')


def overzicht(manifest, soort):
    import klimaat
    return getattr(klimaat, soort)(manifest, tabel, cel, klein)


def oudjaar(manifest):
    from uren import oud_en_nieuw
    n = oud_en_nieuw(manifest)
    if not n:
        return ''
    tekst, ver, kans = n
    rand = f'<h2>Oud en nieuw</h2><p style="background:#ffffff;border:1px solid {RAND};border-left:4px solid {ROOD};border-radius:8px;padding:10px 12px;line-height:1.55;color:{INKT}">🎆 {escape(tekst)}</p>'
    cijfer = f'Kans op neerslag tussen 23 en 2 uur: ongeveer {5 * heel(kans / 5)}%. ' if kans is not None else ''
    return rand + klein(cijfer + ('Dit is een eerste indicatie en kan nog veranderen.' if ver >= 3 else ''))


def dagdelen(data, manifest):
    from weer_detail import details, period_stats, whole, mm
    raw = details(data)
    rows = raw.get('hourly') or []
    try:
        eigen = dagdelen_randstad(rows if isinstance(rows, list) else [], data, manifest)
        if eigen:
            return eigen
    except Exception as fout:
        print(f'::warning::Dagdelen Randstad overgeslagen: {type(fout).__name__}: {fout}', flush=True)
    if not isinstance(rows, list) or not rows:
        return ''
    uit = ''
    for i, dag in enumerate(raw['dates'][:2]):
        cellen, uren = [], op_dagcijfers(rows, dag, manifest)
        for naam, a, b in (('Nacht', 0, 6), ('Ochtend', 6, 12), ('Middag', 12, 18), ('Avond', 18, 24)):
            s = period_stats(uren, dag, a, b)
            if not s:
                cellen.append(cel(f'<strong>{naam}</strong><br>—', 25))
                continue
            lo, hi = whole(s['lo']), whole(s['hi'])
            icoon = '🌙' if naam == 'Avond' and s['icon'] in ('☀️', '🌤️', '⛅') and date.fromisoformat(dag).month in (10, 11, 12, 1, 2, 3) else s['icon']
            wind = '—' if s['bft'] is None else f'{s["direction"]} {s["bft"]} Bft'.strip()
            nat = 'droog' if s['rain'] is not None and s['rain'] < .05 else mm(s['rain'])
            stoot = f'<br>stoten {whole(s["gust"])} km/u' if s['gust'] is not None and s['gust'] >= 45 else ''
            cellen.append(cel(f'<strong>{naam}</strong><br><span style="font-size:26px;line-height:1.5">{icoon}</span><br>'
                              f'<strong style="font-size:17px;white-space:nowrap">{lo if lo == hi else lo + "–" + hi}°</strong><br>{nat}<br>{escape(wind)}{stoot}', 25))
        if any('—' not in c for c in cellen):
            uit += f'<h3>{escape(label(date.fromisoformat(dag)).capitalize())}</h3>' + tabel([cellen])
    return '<h2>Verloop van de dag</h2>' + uit if uit else ''


def feestdagen(manifest):
    rijen = valid(manifest.get('days', []))
    if not rijen:
        return ''
    eerste, laatste, ens, tegels = rijen[0]['d'], rijen[-1]['d'], ensemble_by_date(manifest), []
    # Feestdagen binnen tien dagen staan al in de strook bovenaan.
    for d, r in sorted(ens.items()):
        tx, tn = quantiles(r, 'tx'), quantiles(r, 'tn')
        if d <= laatste or not holiday(d) or not tx or not tn:
            continue
        nat = rain_display(None, (d - eerste).days, r)
        tegels.append(cel(f'<strong>{escape(holiday(d))}</strong><br><span style="color:{ZACHT}">{escape(label(d))}</span><br>'
                          f'<strong style="font-size:19px;color:{ROOD}">{round(tx[0])} tot {round(tx[2])}°</strong><br>'
                          f'<strong style="color:{BLAUW}">{round(tn[0])} tot {round(tn[2])}°</strong><br>{escape(nat)}', 50, 14))
    return '<h2>Feestdagen in zicht</h2>' + tabel([tegels[i:i + 2] for i in range(0, len(tegels), 2)]) + klein('Dit is een eerste indicatie en kan nog flink veranderen.') if tegels else ''


def uitschieters(manifest, data=None):
    rijen = valid(manifest.get('days', []))[:10]
    if len(rijen) < 3:
        return ''
    eerste, ens = rijen[0]['d'], ensemble_by_date(manifest)
    naam = lambda r: (holiday(r['d']) or label(r['d'])).lower() if not holiday(r['d']) else holiday(r['d'])
    zon, warm = max(rijen, key=lambda r: r['sun']), max(rijen, key=lambda r: r['max'])
    koud, nat = min(rijen, key=lambda r: r['min']), max(rijen, key=lambda r: r['rain'])
    regels = []
    if zon['sun'] >= 1:
        regels.append(f'☀️ <strong>Meeste zon:</strong> {escape(naam(zon))}, ongeveer {heel(zon["sun"])} uur')
    if heel(warm['max']) - heel(min(r['max'] for r in rijen)) >= 2:
        regels.append(f'🌡️ <strong>Warmste dag:</strong> {escape(naam(warm))}, rond {heel(warm["max"])}°')
    if koud['min'] < 5:
        regels.append(f'❄️ <strong>Koudste nacht:</strong> {escape(naam(koud))}, rond {heel(koud["min"])}°')
    if nat['rain'] >= 1:
        regels.append(f'💧 <strong>Natste dag:</strong> {escape(naam(nat))}, {escape(neerslag(nat, (nat["d"] - eerste).days, quantiles(ens.get(nat["d"]), "rain")))}')
    buiten = re.match(r'🌳 [^:]+: ([^.]+)\.', outdoor_day(rijen[:5]))
    if buiten:
        regels.append(f'🌳 <strong>Beste dag om naar buiten te gaan:</strong> {escape(buiten.group(1))}')
    try:
        from uren import kansregels
        regels += [f'{i} <strong>{escape(k)}:</strong> {escape(t)}' for i, k, t in kansregels(manifest, data or {})]
        komma = lambda v: f'{v:.1f}'.replace('.', ',')
        for r in reversed(manifest.get('records') or []):
            d = date.fromisoformat(r['dag'])
            regels.insert(0, f'🏆 <strong>Dagrecord {"in zicht" if r["verwacht"] else "mogelijk"} in De Bilt:</strong> {escape(holiday(d) or label(d))}, {r["naam"]}. '
                          f'De verwachting is {komma(r["v"])}°, het record {komma(r["record"])}° uit {r["jaar"]}')
    except Exception as fout:
        print(f'::warning::Kansen of records overgeslagen: {type(fout).__name__}: {fout}', flush=True)
    return '<h2>Wat valt op de komende tien dagen</h2><ul>' + ''.join(f'<li>{r}</li>' for r in regels) + '</ul>'


def nieuws(manifest):
    regel = (manifest.get('terugblik') or {}).get('verandering')
    return (f'<p style="background:#ffffff;border:1px solid {RAND};border-left:4px solid {BLAUW};border-radius:8px;padding:8px 12px;font-size:15px;line-height:1.5;color:{INKT}">'
            f'{escape(regel)}</p>') if isinstance(regel, str) and regel else ''


def terugblik(manifest):
    from geschiedenis import controleblok
    return controleblok(manifest, tabel, cel, klein)


def verdieping(data, manifest):
    assets, uit = manifest.get('assets', {}), ''
    for soort in ('maandblok', 'jaarblok'):
        try:
            blok = re.match(r'<h2>(.*?)</h2>(.*)', overzicht(manifest, soort), re.S)
            if blok:
                kop = unescape(blok.group(1))
                uit += uitklap(kop + (' in De Bilt' if soort == 'maandblok' else ''), blok.group(2))
        except Exception as fout:
            print(f'::warning::Overzicht {soort} overgeslagen: {type(fout).__name__}', flush=True)
    pluimen = [(n, f'pluimen-{n}dagen.png') for n in (5, 6, 7, 10) if assets.get(f'pluimen_{n}') == f'pluimen-{n}dagen.png']
    if assets.get('pluimen') == 'pluimen.png':
        pluimen.append((15, 'pluimen.png'))
    for n, bestand in pluimen:
        uit += uitklap(f'Pluimen en kansen: {n} dagen', beeld(bestand, f'Pluimen en kansen voor de Randstad, {n} dagen'), groep='ricoweer-pluimtermijn')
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
                   '<p>Het verloop per dagdeel past bij de dagcijfers; de windrichting en de vergelijking van weermodellen gelden voor een punt in het midden van het land. De dagrecords zijn die van De Bilt sinds 1901.</p>'
                   '<p>Weerdata: <a href="https://open-meteo.com/">Open-Meteo</a> (CC BY 4.0). Metingen: KNMI. Kaartondergrond: © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-bijdragers. '
                   'Let bij gevaarlijk weer op de <a href="https://www.knmi.nl/nederland-nu/weer/waarschuwingen">waarschuwingen van het KNMI</a>.</p>')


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
    return ''.join([
        klein(f'Bijgewerkt: {escape(unescape(bijgewerkt))} · Randstad · <a href="{KNMI_NU}">Actuele waarschuwingen van het KNMI</a>'),
        kop + '</h2>',
        veilig('Waarschuwing', waarschuwing, manifest, data),
        veilig('In het kort', kort, manifest, data),
        veilig('Nieuws', nieuws, manifest),
        veilig('Dagstrook', dagstrook, manifest),
        veilig('24 uur', dag24, manifest),
        '<h2>Het weerbericht</h2>' if manifest.get('assets', {}).get('dag24') else '',
        rest,
        veilig('Verder vooruit', regional_outlook, data, manifest).replace(' · Randstad:', ':'),
        veilig('Oud en nieuw', oudjaar, manifest),
        veilig('Weerkaart', kaarten, manifest),
        veilig('Dagdelen', dagdelen, data, manifest),
        veilig('Feestdagen', feestdagen, manifest),
        veilig('Uitschieters', uitschieters, manifest, data),
        veilig('Terugblik', terugblik, manifest),
        veilig('Verdieping', verdieping, data, manifest),
        toelichting(data, bool(eigen)),
    ])
