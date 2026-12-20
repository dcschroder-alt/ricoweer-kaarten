"""Optional WordPress.com REST update of one explicitly configured page."""
import os, json, html, time, urllib.request, urllib.error
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
BASE='https://dcschroder-alt.github.io/ricoweer-kaarten/'
SITE='regioweer.wordpress.com'
def request(url, token=None, data=None):
    headers={'User-Agent':'Ricoweer-publicatie/2.0'}
    if token: headers['Authorization']='Bearer '+token
    if data is not None: headers['Content-Type']='application/json'
    with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, headers=headers),timeout=30) as r:
        return json.load(r)
def figure(filename,title):
    return f'<figure class="wp-block-image"><img src="{BASE}{filename}" alt="{html.escape(title,quote=True)}" style="max-width:100%;height:auto"></figure>'


def plume_choice(assets):
    """Native WordPress Details blocks, no JavaScript and no external links."""
    if assets.get('pluimen')!='pluimen.png':
        return '<p>Ensemblepluimen: tijdelijk niet beschikbaar.</p>'
    available=[(n,f'pluimen-{n}dagen.png') for n in (5,6,7,10)
               if assets.get(f'pluimen_{n}')==f'pluimen-{n}dagen.png']
    if not available:
        return figure('pluimen.png','Ensemblepluimen: 15 dagen')
    available.append((15,'pluimen.png'))
    out='<h2>Pluimen en kansen Randstad</h2><p>Kies de termijn:</p>'
    for n,name in available:
        attrs={'showContent':True} if n==15 else {}
        attr_json=(' '+json.dumps(attrs,separators=(',',':'))) if attrs else ''
        title=f'{n} dagen'
        opened=' open' if n==15 else ''
        out+=f'<!-- wp:details{attr_json} -->\n<details class="wp-block-details" name="ricoweer-pluimtermijn"{opened}><summary>{title}</summary>\n'
        out+='<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n'
        out+=f'<figure class="wp-block-image size-full"><img src="{BASE}{name}" alt="Randstad: pluimen en kansen ({n} dagen)" loading="lazy"/></figure>\n'
        out+='<!-- /wp:image -->\n</details>\n<!-- /wp:details -->\n'
    return out


def content(data, manifest):
    e=html.escape
    source=data.get('source','app')
    fallback=source=='regional_fallback'
    if source not in ('app','regional_fallback') or data.get('model')!='mix' or len(data.get('text','').strip())<80 or not data.get('title','').strip():
        raise ValueError('Ongeldige weertekst')
    if data.get('manifestPublishedAt')!=manifest.get('publishedAt'):
        raise ValueError('Tekst en kaarten komen niet uit dezelfde export')
    if fallback:
        w=manifest['weather']
        actual='\n\n'.join(w['paragraphs']) if w.get('paragraphs') else w['text']
        scan=datetime.fromtimestamp(w['scanAt']/1000,timezone.utc)
        if data.get('place')!='Randstad' or data['title']!=w['title'].strip() or data['text']!=actual or datetime.fromisoformat(data['capturedAt'])!=scan:
            raise ValueError('Regionale reservetekst komt niet overeen met gevalideerde modelscan')
    elif data.get('place','').strip().casefold()!='houten':
        raise ValueError('Ongeldige appplaats')
    for stamp, max_age in ((data['capturedAt'],14400 if fallback else 3600),(manifest['publishedAt'],3600)):
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(stamp)).total_seconds()
        if not -60<=age<=max_age: raise ValueError('Publicatie niet recent')
    stamp=datetime.fromisoformat(data['capturedAt']).astimezone(ZoneInfo('Europe/Amsterdam'))
    days='maandag dinsdag woensdag donderdag vrijdag zaterdag zondag'.split()
    months='januari februari maart april mei juni juli augustus september oktober november december'.split()
    updated=f'Bijgewerkt op {days[stamp.weekday()]} {stamp.day} {months[stamp.month-1]} om {stamp:%H:%M} uur.'
    note=''
    if fallback:
        updated=updated.replace('Bijgewerkt op','Regionale modelscan van')
        note='<p><small>De lokale apptekst is tijdelijk niet beschikbaar. Hieronder staat de actuele regionale verwachting voor de Randstad.</small></p>'
    display_text=data['text']
    try:
        from weer_extra import polish_weather_text
        display_text=polish_weather_text(display_text)
    except Exception as exc:
        print(f'::warning::Eindredactie overgeslagen: {type(exc).__name__}: {exc}',flush=True)
    out='<h2>'+e(data['title'])+'</h2><p>'+e(updated)+'</p>'+note+''.join('<p>'+e(x)+'</p>' for x in display_text.splitlines() if x.strip())
    try:
        from weer_extra import render_extra
        out+=render_extra(manifest,{'days':data.get('previousDays',[])})
    except Exception as exc:
        print(f'::warning::Extra weerblokken overgeslagen: {type(exc).__name__}: {exc}')
    assets=manifest['assets']; expected={'overzicht':'randstad-overzicht.png','pluimen':'pluimen.png','ec46':'ec46.png'}
    if assets.get('overzicht') != expected['overzicht']: raise ValueError('Tiendaags overzicht ontbreekt of manifest is verouderd')
    for k in ('pluimen','ec46'):
        if assets.get(k) != expected[k]: print(f'::warning::Optionele kaart {k} niet beschikbaar in actuele export')
    out+=figure(expected['overzicht'],'Randstad: 10 dagen in één oogopslag')
    # Sun charts are part of each plume image. Do not send visitors to GitHub.
    out+=plume_choice(assets)
    if assets.get('ec46') == expected['ec46']:
        out+=figure(expected['ec46'],'EC46: zes weken')
    else:
        out+='<p>EC46: zes weken: tijdelijk niet beschikbaar.</p>'
    return out

def main():
    token=os.getenv('WP_TOKEN'); page=os.getenv('WP_PAGE_ID','')
    if not token or not page: print('WordPress niet geconfigureerd; overgeslagen'); return
    if page != '20430': raise ValueError('Ongeldig pagina-ID')
    # Download the exact build artifact, not independently cached public URLs.
    # Check that Pages already serves the same export before publishing links.
    local=Path(os.environ.get('WP_BUILD_DIR','wp-build'))
    data=json.loads((local/'apptekst.json').read_text(encoding='utf-8'))
    manifest=json.loads((local/'weerbericht.json').read_text(encoding='utf-8'))
    body=content(data,manifest)
    for attempt in range(5):
        try:
            remote=request(BASE+'weerbericht.json?run='+os.environ.get('GITHUB_RUN_ID','')+'-'+str(attempt))
            if remote.get('publishedAt')!=manifest['publishedAt']:
                raise ValueError('Pages toont nog een andere export')
            break
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            if attempt==4:
                raise RuntimeError('Actuele Pages-export nog niet zichtbaar; WordPress ongewijzigd') from exc
            print(f'Pages nog niet gereed ({attempt+1}/5); opnieuw controleren')
            time.sleep(8)
    url=f'https://public-api.wordpress.com/rest/v1.1/sites/{SITE}/posts/{page}'
    old=request(url,token)
    if old.get('type')!='page' or old.get('status')!='publish': raise ValueError('Doel is geen gepubliceerde pagina')
    if str(old.get('ID'))!=page: raise ValueError('Onverwacht pagina-ID')
    result=request(url,token,{'content':body})
    if str(result.get('ID'))!=page: raise ValueError('Onverwacht antwoord WordPress')
    print('WordPress bijgewerkt')
    try:
        from weer_artikelen import publish_drafts
        publish_drafts(request, f'https://public-api.wordpress.com/rest/v1.1/sites/{SITE}/posts', token, manifest)
    except Exception as exc:
        print('::warning::Weerconcepten niet voltooid: '+type(exc).__name__)
if __name__=='__main__': main()
