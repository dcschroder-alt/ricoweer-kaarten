"""Build the weather site preview, independently of optional sections."""
import asyncio
import html
import json
import os
import re
import struct
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Europe/Amsterdam')
APP = 'https://dcschroder-alt.github.io/Regioweer/index.html'
BASE = 'https://dcschroder-alt.github.io/ricoweer-kaarten/'
DAYS = 'maandag dinsdag woensdag donderdag vrijdag zaterdag zondag'.split()
MONTHS = 'januari februari maart april mei juni juli augustus september oktober november december'.split()


def warn(message, exc):
    print(f'::warning::{message}: {type(exc).__name__}: {exc}', flush=True)


def write_json(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    tmp.replace(path)


def text_start_date(now):
    local = now.astimezone(TZ)
    return (local.date() + timedelta(days=int(local.hour >= 17))).isoformat()


def regional_fallback(manifest):
    """Use only the regional text from this run's validated model scan."""
    w = manifest['weather']
    stamp = datetime.fromtimestamp(w['scanAt'] / 1000, TZ)
    published = datetime.fromisoformat(manifest['publishedAt']).astimezone(TZ)
    now = datetime.now(TZ)
    # Same four-hour maximum as the map exporter's validated scan cache.
    if not -60 <= (now - stamp).total_seconds() <= 4 * 3600:
        raise ValueError('Regionale modelscan niet recent')
    if not -60 <= (now - published).total_seconds() <= 3600:
        raise ValueError('Manifest niet recent')
    dates = [datetime.fromisoformat(w[k]).date() for k in ('firstDate', 'lastDate')]
    if dates[0].isoformat() != text_start_date(now) or dates[1] - dates[0] != timedelta(days=6):
        raise ValueError('Regionale tekst heeft geen actuele zevendaagse termijn')
    title = w['title'].strip()
    paragraphs = w.get('paragraphs')
    text = '\n\n'.join(paragraphs) if paragraphs else w['text']
    if not title or len(text.strip()) < 80:
        raise ValueError('Regionale tekst onvolledig')
    return dict(title=title, text=text, place='Randstad', model='mix',
                source='regional_fallback', capturedAt=stamp.isoformat(),
                manifestPublishedAt=manifest['publishedAt'], previousDays=[],
                firstForecastDate=dates[0].isoformat(),lastForecastDate=dates[1].isoformat())


def text_html(data, manifest=None):
    """Same editorial presentation for preview and WordPress; raw data stays intact."""
    e=html.escape
    manifest=manifest or {}
    captured=datetime.fromisoformat(data['capturedAt']).astimezone(TZ)
    stamp=datetime.fromisoformat(manifest.get('publishedAt') or data['capturedAt']).astimezone(TZ)
    if data.get('source')!='regional_fallback':
        stamp=max(captured,stamp)
    def short(dt):
        return f'{"ma di wo do vr za zo".split()[dt.weekday()]} {dt.day} {MONTHS[dt.month-1]}, {dt:%H:%M}'
    updated=f'Bijgewerkt: {short(stamp)}'
    note=''
    if data.get('source') == 'regional_fallback':
        note='<p><small>'+e('Regionale modelscan: '+short(captured))+'. De lokale apptekst is tijdelijk niet beschikbaar. Hieronder staat de actuele regionale verwachting voor de Randstad.</small></p>'
    display_text=data['text']
    scope=outlook=''
    try:
        from weer_extra import editorial_weather_text, forecast_scope, regional_outlook
        scope=forecast_scope(data,manifest)
        display_text=editorial_weather_text(display_text,data,manifest)
        outlook=regional_outlook(data,manifest)
    except Exception as exc:
        warn('Eindredactie overgeslagen',exc)
    # Houten is the underlying validation location, not the public region name.
    # Do NOT recalculate or silently present a point forecast as an area mean.
    title=re.sub(r'\bHouten\b','Randstad',data['title'],flags=re.I)
    display_text=re.sub(r'\bin Houten\b','op het referentiepunt in de Randstad',display_text,flags=re.I)
    display_text=re.sub(r'\bHouten\b','het referentiepunt in de Randstad',display_text,flags=re.I)
    if data.get('source')!='regional_fallback' and not scope:
        scope='Weerbericht Randstad (lokaal referentiepunt).'
    return '<p><strong>'+e(updated)+'</strong></p><h2>'+e(title)+'</h2>'+note+(('<p><small>'+e(scope)+'</small></p>') if scope else '')+''.join('<p>'+e(x)+'</p>' for x in display_text.splitlines() if x.strip())+outlook


def png_size(blob):
    """Read and validate the PNG signature and IHDR dimensions."""
    if len(blob)<33 or blob[:8]!=b'\x89PNG\r\n\x1a\n' or blob[12:16]!=b'IHDR':
        raise ValueError('Ongeldige PNG')
    width,height=struct.unpack('>II',blob[16:24])
    if not 300<=width<=4000 or not 200<=height<=30000:
        raise ValueError('Onverwachte PNG-afmetingen')
    return width,height


async def build_plume_pngs(out, manifest, *, executable_path=None):
    """Turn the *existing* same-run 5/6/7/10-day SVG/HTML into PNGs.

    No model-data fetches, no rerender of the 15-day card, and no effect on
    the existing forecast generation. Advertise only successfully exported
    variants in the same manifest consumed by WordPress.
    """
    base_asset=manifest.get('assets',{}).get('pluimen')
    if base_asset!='pluimen.png' or not (out/base_asset).is_file() or not (out/'pluimvarianten.json').is_file():
        return
    image_width,_=png_size((out/base_asset).read_bytes())
    # The existing map exporter uses device_scale_factor=2. Its card has
    # 8px margins on both sides; keep exactly the same chart width.
    css_width=round(image_width/2)+16
    if css_width<400:
        raise ValueError('Pluimkaart te smal voor termijnafbeeldingen')
    variants=json.loads((out/'pluimvarianten.json').read_text(encoding='utf-8'))
    if not isinstance(variants,dict):
        raise ValueError('Ongeldige termijnvarianten')
    from playwright.async_api import async_playwright
    additions={}
    async with async_playwright() as pw:
        launch={'headless':True}
        if executable_path:
            launch['executable_path']=executable_path
        browser=await pw.chromium.launch(**launch)
        try:
            page=await browser.new_page(viewport={'width':css_width,'height':1000},
                                        device_scale_factor=2,locale='nl-NL',
                                        timezone_id='Europe/Amsterdam',java_script_enabled=False)
            # All charts are already self-contained HTML and SVG. Block
            # external resource requests; no new model or web queries.
            async def block_request(route):
                await route.abort()
            await page.route('**/*',block_request)
            for n in (5,6,7,10):
                try:
                    markup=variants.get(str(n))
                    if not isinstance(markup,str) or not markup.strip():
                        raise ValueError('Termijn ontbreekt')
                    await page.set_content(
                        '<!doctype html><html lang="nl"><meta charset="utf-8">'
                        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:;">'
                        '<body style="margin:0;padding:0;background:#fff;font-family:Arial,sans-serif">'
                        +markup+'</body></html>',wait_until='domcontentloaded',timeout=4000)
                    card=page.locator('#ricoExportRandstadPlumes')
                    if await card.count()!=1:
                        raise ValueError('Onverwacht pluimblok')
                    if f'({n} dagen)' not in await card.locator('div').first.text_content(timeout=3000):
                        raise ValueError('Onjuiste termijn in pluimkop')
                    # The expected sun and temperature sections must be
                    # present, even when their data is temporarily missing.
                    for kind in ('temp','sun-chance','sun-plume'):
                        if await card.locator(f'[data-chart-kind="{kind}"]').count()!=1:
                            raise ValueError('Onvolledig pluimblok: '+kind)
                    blob=await card.screenshot(type='png',animations='disabled',timeout=5000)
                    w,h=png_size(blob)
                    if len(blob)<10000 or abs(w-image_width)>4 or h<700:
                        raise ValueError('Termijn-PNG lijkt leeg of verkeerd geschaald')
                    name=f'pluimen-{n}dagen.png'
                    tmp=out/(name+'.tmp')
                    tmp.write_bytes(blob)
                    tmp.replace(out/name)
                    additions[f'pluimen_{n}']=name
                    print(f'Pluimen {n} dagen: {w}×{h}px, {len(blob)} bytes',flush=True)
                except Exception as exc:
                    warn(f'Pluimen {n} dagen niet beschikbaar',exc)
        finally:
            await browser.close()
    if additions:
        updated=dict(manifest,assets={**manifest['assets'],**additions})
        write_json(out/'weerbericht.json',updated)
        manifest.update(updated)




async def main():
    out=Path(os.environ.get('OUTPUT_DIR','public'))
    begonnen=asyncio.get_running_loop().time()
    manifest=json.loads((out/'weerbericht.json').read_text(encoding='utf-8'))
    # Write a validated alternative FIRST, before the independent browser
    # capture or any optional chart/HTML operation can fail.
    fallback=None
    try:
        fallback=regional_fallback(manifest)
        write_json(out/'apptekst.json',fallback)
        print('Gevalideerde regionale reservetekst beschikbaar.', flush=True)
    except Exception as exc:
        warn('Geen geldige regionale reservetekst',exc)
    data=fallback
    try:
        from wordpress_preview import capture
        # Reserve time for rendering within the five-minute workflow step.
        captured=await asyncio.wait_for(capture(APP),timeout=215)
        if captured['place'].strip().casefold()!='houten' or captured['model']!='mix' or len(captured['text'].strip())<80 or not captured['title'].strip():
            raise ValueError('Apptekst niet bruikbaar')
        now = datetime.now(TZ)
        if captured.get('firstForecastDate') != text_start_date(now):
            raise ValueError('Apptekst begint niet op de vereiste datum (omslag 17:00)')
        captured['capturedAt']=now.isoformat()
        captured['manifestPublishedAt']=manifest['publishedAt']
        captured['source']='app'
        captured['previousDays']=[]
        write_json(out/'apptekst.json',captured)
        data=captured
        print('Originele Ricoweer-apptekst opgeslagen.',flush=True)
    except Exception as exc:
        warn('Apptekst niet beschikbaar; gebruik regionale reservetekst indien geldig',exc)
    # A capture can straddle 17:00 (or midnight). Never reuse an earlier
    # fallback whose first day is no longer the requested first day.
    if data is not None and data.get('firstForecastDate') != text_start_date(datetime.now(TZ)):
        data=None
        try:
            data=regional_fallback(manifest)
            write_json(out/'apptekst.json',data)
        except Exception as exc:
            warn('Geen reservetekst voor gewijzigde startdatum',exc)
    if data is None:
        raise ValueError('Geen gevalideerde tekst beschikbaar; bestaande publicatie behouden')
    # Previous run comparisons are optional; nothing here may prevent JSON.
    try:
        with urllib.request.urlopen(BASE+'weerbericht.json',timeout=8) as response:
            previous=json.load(response)
        if datetime.fromisoformat(previous['publishedAt'])<datetime.fromisoformat(manifest['publishedAt']):
            data['previousDays']=previous.get('days',[])
            write_json(out/'apptekst.json',data)
    except Exception as exc:
        previous=None
        warn('Vorige publicatie niet beschikbaar',exc)
    try:
        # Goede pluimen bewaren; zijn ze deze ronde niet opgehaald, dan de vorige gebruiken.
        from pluimreserve import regel
        print('Pluimen:',await asyncio.wait_for(asyncio.to_thread(regel,out,manifest,BASE),timeout=15),flush=True)
    except Exception as exc:
        warn('Pluimreserve niet verwerkt',exc)
    try:
        # Kansen op sneeuw en windstoten uit de pluimen, voor de tekst.
        pluim=json.loads((out/'pluimdata.json').read_text(encoding='utf-8'))
        manifest['kansen']={**{k:pluim['kans'][k] for k in ('sneeuw','vorst','t25','t30','g75','ijs','t20','r10') if k in pluim['kans']},'stoten':{d:v[1] for d,v in pluim['gust'].items() if v}}
        # Uren vanaf vandaag voor de dagdelen, de avond en de nacht.
        manifest['uren'],manifest['nieuwjaar']=pluim.get('uren') or {},pluim.get('nieuwjaar')
        write_json(out/'weerbericht.json',manifest)
    except Exception as exc:
        warn('Kansen voor de tekst niet beschikbaar',exc)
    nachttaak=None
    try:
        # Bewolking, dauwpunt en zicht per uur, voor de nacht. Loopt op de achtergrond;
        # het resultaat wordt verderop opgehaald, vlak voordat het nodig is.
        from nacht import haal_uren
        nachttaak=asyncio.create_task(asyncio.to_thread(haal_uren))
    except Exception as exc:
        warn('Nachturen niet gestart',exc)
    kantentaak=None
    try:
        # 'Welke kant kan het op?' uit de app, voor de Randstad. Loopt op de achtergrond.
        from kanten import haal as haal_kanten
        kantentaak=asyncio.create_task(asyncio.wait_for(haal_kanten(),timeout=200))
    except Exception as exc:
        warn('Langetermijnkansen niet gestart',exc)
    try:
        # Eigen weersymbolen; zonder deze bestanden gebruikt de pagina gewone tekens.
        from symbolen import maak_symbolen
        manifest['symbolen']=await asyncio.wait_for(maak_symbolen(out,nachten=[datetime.now(TZ).date()+timedelta(days=i) for i in range(-1,9)]),timeout=90)
        write_json(out/'weerbericht.json',manifest)
    except Exception as exc:
        warn('Weersymbolen niet gemaakt',exc)
    try:
        # Zicht en windrichting voor oudejaarsnacht; doet buiten eind december niets.
        from wijzer import nieuwjaarsnacht
        nacht=await asyncio.wait_for(asyncio.to_thread(nieuwjaarsnacht,datetime.now(TZ)),timeout=80)
        if nacht:
            manifest['nieuwjaarsnacht']=nacht
            write_json(out/'weerbericht.json',manifest)
            print('Oudejaarsnacht:',nacht,flush=True)
    except Exception as exc:
        warn('Zicht en windrichting oud en nieuw niet beschikbaar',exc)
    try:
        # Eerdere verwachtingen en KNMI-metingen: verandering en controle.
        from geschiedenis import bijwerken
        verloop,kort=await asyncio.wait_for(asyncio.to_thread(bijwerken,manifest,BASE,previous),timeout=35)
        (out/'geschiedenis.json').write_text(json.dumps(verloop,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf-8')
        manifest['terugblik']=kort
        manifest['kansenEerder']=kort.pop('kansenEerder',None)
        write_json(out/'weerbericht.json',manifest)
        print('Terugblik:',json.dumps(kort,ensure_ascii=False)[:600],flush=True)
    except Exception as exc:
        warn('Geschiedenis niet bijgewerkt',exc)
    try:
        # Dagrecords De Bilt naast de verwachting uit de app.
        from dagrecords import zoek
        tekst=json.loads((out/'apptekst.json').read_text(encoding='utf-8'))
        manifest['records']=await asyncio.wait_for(asyncio.to_thread(zoek,tekst),timeout=15)
        write_json(out/'weerbericht.json',manifest)
        print('Dagrecords:',manifest['records'],flush=True)
    except Exception as exc:
        warn('Dagrecords niet bepaald',exc)
    try:
        # Maand- en jaaroverzicht van De Bilt uit KNMI-metingen.
        from klimaat import maak as klimaat_maak
        manifest['klimaat']=await asyncio.wait_for(asyncio.to_thread(klimaat_maak),timeout=15)
        write_json(out/'weerbericht.json',manifest)
        print('Klimaat:',json.dumps(manifest['klimaat'],ensure_ascii=False)[:500],flush=True)
    except Exception as exc:
        warn('Maand- en jaaroverzicht niet beschikbaar',exc)
    try:
        # Keep a generous reserve inside the existing five-minute preview job.
        # If exporting variants times out, the original 15-day PNG remains.
        await asyncio.wait_for(build_plume_pngs(out,manifest),timeout=30)
    except Exception as exc:
        warn('Korte pluimtermijnen niet beschikbaar; behoud 15-daagse',exc)
    try:
        # Nieuwe, compacte pluimen uit dezelfde ensemblegegevens. Bij een fout
        # blijven de afbeeldingen hierboven staan.
        from pluimen import maak_pluimen
        vernieuwd=await asyncio.wait_for(maak_pluimen(out,manifest),timeout=40)
        write_json(out/'weerbericht.json',vernieuwd)
        manifest.update(vernieuwd)
    except Exception as exc:
        warn('Nieuwe pluimen niet gemaakt; bestaande pluimen blijven',exc)
    try:
        from nacht import bewaarde_uren
        nu_=datetime.now(TZ)
        try:
            manifest['nachturen']=await asyncio.wait_for(nachttaak,timeout=60)
            manifest['nachturenVan']=nu_.isoformat()
        except Exception as exc:
            bewaard=bewaarde_uren(previous,nu_)
            if not bewaard:
                raise
            manifest['nachturen'],manifest['nachturenVan']=bewaard
            print(f'Nachturen van vorige publicatie gebruikt ({type(exc).__name__})',flush=True)
        write_json(out/'weerbericht.json',manifest)
    except Exception as exc:
        # Zonder deze uren vallen alleen krabben en sterren weg.
        warn('Nachturen niet beschikbaar',exc)
    try:
        # Korrelhagel uit winterse buien is geen sneeuw.
        from sneeuw import hagel_apart
        manifest['kansen']=hagel_apart(manifest)
        oud=manifest['publishedAt'][:4]+'-12-31'
        if manifest.get('nieuwjaar') and manifest['kansen']['sneeuw'].get(oud)==0:
            manifest['nieuwjaar']['sneeuw']=0
        write_json(out/'weerbericht.json',manifest)
        print('Hagel in plaats van sneeuw:',manifest['kansen']['hagel'],flush=True)
    except Exception as exc:
        warn('Hagel en sneeuw niet gescheiden',exc)
    try:
        # Zelfde windrichting per dag in de grafiek en het geschreven bericht, ook als de app hem nog niet had.
        from nacht import vul_wind_aan
        manifest['windrichting']=vul_wind_aan(data,manifest.get('nachturen'))
        if data:
            write_json(out/'apptekst.json',data)
        write_json(out/'weerbericht.json',manifest)
        print('Windrichting:',{d:round(r) for d,r in sorted(manifest['windrichting'].items())},flush=True)
    except Exception as exc:
        warn('Windrichting niet bepaald',exc)
    try:
        # Grafiek van de komende 72 uur; zonder uren verschijnt hij niet.
        from dagbeeld import maak_dagbeeld
        nieuw=await asyncio.wait_for(maak_dagbeeld(out,manifest),timeout=40)
        write_json(out/'weerbericht.json',nieuw)
        manifest.update(nieuw)
    except Exception as exc:
        warn('Uurgrafieken niet gemaakt',exc)
    try:
        # Deelplaatje voor Facebook; zonder plaatje verschijnt de knop niet.
        from facebook import maak_facebook
        from cijfers import gelijk,in_het_kort
        try:
            tekst=in_het_kort(gelijk(manifest),data) if data else ''
        except Exception:
            tekst=''
        nieuw=await asyncio.wait_for(maak_facebook(out,manifest,tekst),timeout=30)
        write_json(out/'weerbericht.json',nieuw)
        manifest.update(nieuw)
    except Exception as exc:
        warn('Facebookplaatje niet gemaakt',exc)
    try:
        # Tekening bovenaan de pagina; zonder uren begint de pagina gewoon met de tekst.
        from weerbeeld import maak_weerbeeld
        manifest['mistdagen']=[x['date'] for x in ((data or {}).get('localDetails') or {}).get('dagen') or [] if isinstance(x,dict) and x.get('mist') is True]
        nieuw=await asyncio.wait_for(maak_weerbeeld(out,manifest),timeout=40)
        write_json(out/'weerbericht.json',nieuw)
        manifest.update(nieuw)
    except Exception as exc:
        warn('Weerbeeld niet gemaakt',exc)
    try:
        # Zonneboog met opkomst, ondergang en daglengte.
        from zonneboog import maak_zonneboog
        nieuw=await asyncio.wait_for(maak_zonneboog(out,manifest),timeout=30)
        write_json(out/'weerbericht.json',nieuw)
        manifest.update(nieuw)
    except Exception as exc:
        warn('Zonneboog niet gemaakt',exc)
    try:
        # Maandgrafiek van De Bilt; staat bij de maand onder 'Meer weten?'.
        from maandgrafiek import maak_maandgrafiek
        nieuw=await asyncio.wait_for(maak_maandgrafiek(out,manifest),timeout=25)
        write_json(out/'weerbericht.json',nieuw)
        manifest.update(nieuw)
    except Exception as exc:
        warn('Maandgrafiek niet gemaakt',exc)
    try:
        # Kust en binnenland uit de landelijke scan van deze run.
        from kust import maak as kust_maak
        manifest.update(kust_maak(manifest))
        write_json(out/'weerbericht.json',manifest)
    except Exception as exc:
        warn('Kust en binnenland niet beschikbaar',exc)
    try:
        # EC46 in dezelfde stijl; bij een fout blijft het bestaande beeld.
        from ec46_beeld import maak_ec46
        await asyncio.wait_for(maak_ec46(out,manifest),timeout=25)
    except Exception as exc:
        warn('Nieuw EC46-beeld niet gemaakt; bestaand beeld blijft',exc)
    try:
        from kanten import bewaard as bewaarde_kanten
        manifest.pop('kanten',None)
        try:
            # De hele stap mag zeven minuten duren; hier hooguit tot vijf minuten wachten.
            over=max(1,300-(asyncio.get_running_loop().time()-begonnen))
            manifest['kanten']=await asyncio.wait_for(kantentaak,timeout=over)
            manifest.pop('kantenMelding',None)
        except Exception as exc:
            manifest['kantenMelding']=f'{type(exc).__name__}: {exc}'[:200]
            oud=bewaarde_kanten(previous)
            if not oud:
                raise
            manifest['kanten']=oud
            print(f'Langetermijnkansen van vorige publicatie gebruikt ({type(exc).__name__}: {exc})',flush=True)
        write_json(out/'weerbericht.json',manifest)
        print('Welke kant kan het op:',manifest['kanten']['zin'],flush=True)
    except Exception as exc:
        warn('Welke kant kan het op niet beschikbaar',exc)
    try:
        # De weerkaart uit de app, met dezelfde scan; geen nieuwe weerdata.
        from kaart_app import maak
        nieuw=await asyncio.wait_for(maak(out,manifest),timeout=55)
        write_json(out/'weerbericht.json',nieuw)
        manifest.update(nieuw)
    except Exception as exc:
        warn('Weerkaart uit de app niet beschikbaar; bestaande kaarten blijven',exc)
    try:
        # Exacte inhoud zoals die naar WordPress gaat, om vooraf te bekijken.
        from site_opmaak import pagina
        (out/'nieuwe-pagina.html').write_text('<!doctype html><html lang="nl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><body style="max-width:640px;margin:20px auto;padding:0 14px;font:16px/1.75 sans-serif;background:#eee9e1;color:#444">'+pagina(data,manifest)+'</body></html>',encoding='utf-8')
    except Exception as exc:
        warn('Voorbeeld nieuwe pagina niet gemaakt',exc)
    fragment=text_html(data,manifest)
    try:
        from weer_extra import render_extra
        fragment+=render_extra(manifest,{'days':data['previousDays']})
    except Exception as exc:
        warn('Extra weerblokken overgeslagen',exc)
    try:
        from weer_detail import render_dayparts
        fragment+=render_dayparts(data)
    except Exception as exc:
        warn('Dagdeelblok overgeslagen',exc)
    e=html.escape
    for key,title in [('overzicht','Randstad – 10 dagen in één oogopslag'),('pluimen','Ensemblepluimen'),('ec46','EC46')]:
        if key=='pluimen':
            try:
                from weer_detail import render_models
                fragment+=render_models(data)
            except Exception as exc:
                warn('Modelvergelijking overgeslagen',exc)
        name=manifest.get('assets',{}).get(key)
        if key=='pluimen' and (out/'pluimvarianten.json').exists():
            try:
                variants=json.loads((out/'pluimvarianten.json').read_text(encoding='utf-8'))
                if not all(isinstance(variants.get(str(n)),str) and variants[str(n)] for n in (5,6,7,10,15)):
                    raise ValueError('Pluimvarianten onvolledig')
                fragment+='<section id="allepluimen"><label>Termijn <select onchange="document.querySelectorAll(\'#allepluimen .termijn\').forEach(el=>el.hidden=el.dataset.n!==this.value);const z=document.getElementById(\'zontermijn\');if(z){z.value=this.value;z.onchange()}">'+''.join(f'<option value="{n}"'+(' selected' if n==15 else '')+f'>{n} dagen</option>' for n in (5,6,7,10,15))+'</select></label>'+''.join(f'<div class="termijn" data-n="{n}"'+(' hidden' if n!='15' else '')+'>'+v+'</div>' for n,v in variants.items())+'</section>'
                continue
            except Exception as exc:
                warn('Interactieve pluimvarianten niet beschikbaar; gebruik PNG',exc)
        if name and (out/name).is_file():
            fragment+=f'<img src="{e(name)}" alt="{title}" style="max-width:100%;height:auto">'
        else:
            fragment+=f'<p>{title}: niet beschikbaar in deze export.</p>'
    if (out/'zonleden.json').exists():
        try:
            from zonpluim import summarize, render
            raw=json.loads((out/'zonleden.json').read_text(encoding='utf-8'))
            rows=summarize(raw['models'])
            fragment+='<p>Ensemble opgehaald: '+e(str(raw.get('fetchedAt') or 'onbekend'))+' (geen modelrun).</p>'+render(rows)
            write_json(out/'zonpluim.json',rows)
        except Exception as exc:
            warn('Zonpluim niet beschikbaar',exc)
            fragment+='<p>Zonpluim: tijdelijk niet beschikbaar.</p>'
    else:
        fragment+='<p>Zonpluim: geen gegevens beschikbaar.</p>'
    (out/'wordpress-fragment.html').write_text(fragment,encoding='utf-8')
    (out/'voorbeeld.html').write_text('<!doctype html><html lang="nl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ricoweer – actuele verwachting</title><body style="max-width:850px;margin:20px auto;padding:12px;font:17px system-ui">'+fragment+'</body></html>',encoding='utf-8')
    print(f'Preview voltooid; tekstbron: {data["source"]}',flush=True)


if __name__=='__main__':
    asyncio.run(main())
