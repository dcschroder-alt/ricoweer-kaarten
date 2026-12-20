"""Build the weather site preview, independently of optional sections."""
import asyncio
import html
import json
import os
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
    if dates[0] not in (now.date(), now.date() + timedelta(days=1)) or dates[1] - dates[0] != timedelta(days=6):
        raise ValueError('Regionale tekst heeft geen actuele zevendaagse termijn')
    title = w['title'].strip()
    paragraphs = w.get('paragraphs')
    text = '\n\n'.join(paragraphs) if paragraphs else w['text']
    if not title or len(text.strip()) < 80:
        raise ValueError('Regionale tekst onvolledig')
    return dict(title=title, text=text, place='Randstad', model='mix',
                source='regional_fallback', capturedAt=stamp.isoformat(),
                manifestPublishedAt=manifest['publishedAt'], previousDays=[])


def text_html(data):
    e=html.escape
    stamp=datetime.fromisoformat(data['capturedAt']).astimezone(TZ)
    updated=f'Bijgewerkt op {DAYS[stamp.weekday()]} {stamp.day} {MONTHS[stamp.month-1]} om {stamp:%H:%M} uur.'
    note=''
    if data.get('source') == 'regional_fallback':
        updated=updated.replace('Bijgewerkt op', 'Regionale modelscan van')
        note='<p><small>De lokale apptekst is tijdelijk niet beschikbaar. Hieronder staat de actuele regionale verwachting voor de Randstad.</small></p>'
    display_text=data['text']
    try:
        from weer_extra import polish_weather_text
        display_text=polish_weather_text(display_text)
    except Exception as exc:
        print(f'::warning::Eindredactie overgeslagen: {type(exc).__name__}: {exc}',flush=True)
    return '<h2>'+e(data['title'])+'</h2><p>'+e(updated)+'</p>'+note+''.join('<p>'+e(x)+'</p>' for x in display_text.splitlines() if x.strip())


async def main():
    out=Path(os.environ.get('OUTPUT_DIR','public'))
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
        captured['capturedAt']=datetime.now(TZ).isoformat()
        captured['manifestPublishedAt']=manifest['publishedAt']
        captured['source']='app'
        captured['previousDays']=[]
        write_json(out/'apptekst.json',captured)
        data=captured
        print('Originele Ricoweer-apptekst opgeslagen.',flush=True)
    except Exception as exc:
        warn('Apptekst niet beschikbaar; gebruik regionale reservetekst indien geldig',exc)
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
        warn('Vorige publicatie niet beschikbaar',exc)
    fragment=text_html(data)
    try:
        from weer_extra import render_extra
        fragment+=render_extra(manifest,{'days':data['previousDays']})
    except Exception as exc:
        warn('Extra weerblokken overgeslagen',exc)
    e=html.escape
    for key,title in [('overzicht','Randstad – 10 dagen in één oogopslag'),('pluimen','Ensemblepluimen'),('ec46','EC46')]:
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
