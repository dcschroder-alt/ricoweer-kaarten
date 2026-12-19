import asyncio, json, html, os
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from wordpress_preview import capture
from zonpluim import summarize, render

async def main():
    out=Path(os.environ.get('OUTPUT_DIR','public'))
    manifest=json.loads((out/'weerbericht.json').read_text())
    data=await capture('https://dcschroder-alt.github.io/Regioweer/index.html')
    if data['place'].strip().casefold()!='houten' or data['model']!='mix' or len(data['text'])<80 or not data['title']:raise ValueError('Apptekst niet bruikbaar')
    data['capturedAt']=datetime.now(ZoneInfo('Europe/Amsterdam')).isoformat()
    e=html.escape
    fragment='<h2>'+e(data['title'])+'</h2><p>Apptekst Houten · '+e(data['appStatus'])+' · '+e(data['capturedAt'])+'</p>'+''.join('<p>'+e(x)+'</p>' for x in data['text'].splitlines() if x.strip())
    fragment+='<p>Kaarten gegenereerd: '+e(manifest['publishedAt'])+'</p>'
    for key,title in [('randstad','Randstad – 7 dagen'),('nederland','Nederland – 3 dagen'),('pluimen','Ensemblepluimen'),('ec46','EC46')]:
        name=manifest['assets'].get(key)
        if name and (out/name).is_file():fragment+=f'<h2>{title}</h2><img src="{e(name)}" alt="{title}" style="max-width:100%;height:auto">'
        else:fragment+=f'<p>{title}: niet beschikbaar in deze export.</p>'
    if (out/'zonleden.json').exists():
        raw=json.loads((out/'zonleden.json').read_text()); rows=summarize(raw['models']);fragment+='<p>Ensemble opgehaald: '+e(str(raw.get('fetchedAt') or 'onbekend'))+' (geen modelrun).</p>'+render(rows);(out/'zonpluim.json').write_text(json.dumps(rows,ensure_ascii=False))
    else:fragment+='<p>Zonpluim: geen gegevens beschikbaar.</p>'
    (out/'apptekst.json').write_text(json.dumps(data,ensure_ascii=False,indent=2))
    (out/'wordpress-fragment.html').write_text(fragment)
    (out/'voorbeeld.html').write_text('<!doctype html><html lang="nl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ricoweer – actuele verwachting</title><body style="max-width:850px;margin:20px auto;padding:12px;font:17px system-ui">'+fragment+'</body></html>')
if __name__=='__main__':asyncio.run(main())
