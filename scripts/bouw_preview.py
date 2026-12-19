import asyncio, json, html, os
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from wordpress_preview import capture
from zonpluim import summarize, render
from weer_extra import render_extra
import urllib.request

async def main():
    out=Path(os.environ.get('OUTPUT_DIR','public'))
    manifest=json.loads((out/'weerbericht.json').read_text())
    data=await capture('https://dcschroder-alt.github.io/Regioweer/index.html')
    if data['place'].strip().casefold()!='houten' or data['model']!='mix' or len(data['text'])<80 or not data['title']:raise ValueError('Apptekst niet bruikbaar')
    data['capturedAt']=datetime.now(ZoneInfo('Europe/Amsterdam')).isoformat()
    e=html.escape
    stamp=datetime.fromisoformat(data['capturedAt']); days=['maandag','dinsdag','woensdag','donderdag','vrijdag','zaterdag','zondag']; months=['januari','februari','maart','april','mei','juni','juli','augustus','september','oktober','november','december']; updated=f'Bijgewerkt op {days[stamp.weekday()]} {stamp.day} {months[stamp.month-1]} om {stamp:%H:%M} uur.'
    fragment='<h2>'+e(data['title'])+'</h2><p>'+e(updated)+'</p>'+''.join('<p>'+e(x)+'</p>' for x in data['text'].splitlines() if x.strip())
    previous=None
    try:
        with urllib.request.urlopen('https://dcschroder-alt.github.io/ricoweer-kaarten/weerbericht.json',timeout=10) as response: previous=json.load(response)
        if datetime.fromisoformat(previous['publishedAt'])>=datetime.fromisoformat(manifest['publishedAt']):previous=None
    except Exception: previous=None
    data['previousDays']=(previous or {}).get('days',[])
    fragment+=render_extra(manifest,{'days':data['previousDays']})
    for key,title in [('randstad','Randstad – 5 dagen'),('nederland','Nederland – 3 dagen'),('pluimen','Ensemblepluimen'),('ec46','EC46')]:
        name=manifest['assets'].get(key)
        if key=='pluimen' and (out/'pluimvarianten.json').exists():
            variants=json.loads((out/'pluimvarianten.json').read_text()); fragment+='<section id="allepluimen"><label>Termijn <select onchange="document.querySelectorAll(\'#allepluimen .termijn\').forEach(el=>el.hidden=el.dataset.n!==this.value);const z=document.getElementById(\'zontermijn\');if(z){z.value=this.value;z.onchange()}">'+''.join(f'<option value="{n}"'+(' selected' if n==15 else '')+f'>{n} dagen</option>' for n in (5,6,7,10,15))+'</select></label>'+''.join(f'<div class="termijn" data-n="{n}"'+(' hidden' if n!='15' else '')+'>'+v+'</div>' for n,v in variants.items())+'</section>'
        elif name and (out/name).is_file():fragment+=f'<img src="{e(name)}" alt="{title}" style="max-width:100%;height:auto">'
        else:fragment+=f'<p>{title}: niet beschikbaar in deze export.</p>'
    if (out/'zonleden.json').exists():
        raw=json.loads((out/'zonleden.json').read_text()); rows=summarize(raw['models']);fragment+='<p>Ensemble opgehaald: '+e(str(raw.get('fetchedAt') or 'onbekend'))+' (geen modelrun).</p>'+render(rows);(out/'zonpluim.json').write_text(json.dumps(rows,ensure_ascii=False))
    else:fragment+='<p>Zonpluim: geen gegevens beschikbaar.</p>'
    (out/'apptekst.json').write_text(json.dumps(data,ensure_ascii=False,indent=2))
    (out/'wordpress-fragment.html').write_text(fragment)
    (out/'voorbeeld.html').write_text('<!doctype html><html lang="nl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ricoweer – actuele verwachting</title><body style="max-width:850px;margin:20px auto;padding:12px;font:17px system-ui">'+fragment+'</body></html>')
if __name__=='__main__':asyncio.run(main())
