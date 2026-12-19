"""Optional WordPress.com REST update of one explicitly configured page."""
import os, json, html, re, urllib.request
from weer_extra import render_extra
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
def content(data, manifest):
    e=html.escape
    if data.get('place','').casefold()!='houten' or data.get('model')!='mix' or len(data.get('text',''))<80 or not data.get('title'): raise ValueError('Ongeldige apptekst')
    for stamp in (data['capturedAt'],manifest['publishedAt']):
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(stamp)).total_seconds()
        if not -60<=age<=3600: raise ValueError('Publicatie niet recent')
    stamp=datetime.fromisoformat(data['capturedAt']).astimezone(ZoneInfo('Europe/Amsterdam'))
    days='maandag dinsdag woensdag donderdag vrijdag zaterdag zondag'.split()
    months='januari februari maart april mei juni juli augustus september oktober november december'.split()
    updated=f'Bijgewerkt op {days[stamp.weekday()]} {stamp.day} {months[stamp.month-1]} om {stamp:%H:%M} uur.'
    out='<h2>'+e(data['title'])+'</h2><p>'+e(updated)+'</p>'+''.join('<p>'+e(x)+'</p>' for x in data['text'].splitlines() if x.strip())
    out+=render_extra(manifest,{'days':data.get('previousDays',[])})
    assets=manifest['assets']; expected={'overzicht':'randstad-overzicht.png','pluimen':'pluimen.png','ec46':'ec46.png'}
    if assets.get('overzicht') != expected['overzicht']: raise ValueError('Tiendaags overzicht ontbreekt of manifest is verouderd')
    for k in ('pluimen','ec46'):
        if assets.get(k) != expected[k]: print(f'::warning::Optionele kaart {k} niet beschikbaar in actuele export')
    for k,title in [('overzicht','Randstad: 10 dagen in één oogopslag'),('pluimen','Ensemblepluimen: 15 dagen'),('ec46','EC46: zes weken')]:
        if k=='ec46':
            out+=f'<h2>Zonneschijn Randstad</h2><p><a href="{BASE}voorbeeld.html#zonpluim">Bekijk de interactieve zonpluimen en kies 5, 6, 7, 10 of 15 dagen.</a></p>'
        if assets.get(k) != expected[k]:
            out+=f'<p>{title}: tijdelijk niet beschikbaar.</p>'
            continue
        out+=f'<figure class="wp-block-image"><img src="{BASE}{expected[k]}" alt="{title}" style="max-width:100%;height:auto"></figure>'
    return out+f'<p><a href="{BASE}voorbeeld.html">Bekijk alle interactieve pluimen en de volledige verwachting</a></p>'

def main():
    token=os.getenv('WP_TOKEN'); page=os.getenv('WP_PAGE_ID','')
    if not token or not page: print('WordPress niet geconfigureerd; overgeslagen'); return
    if page != '20430': raise ValueError('Ongeldig pagina-ID')
    data=request(BASE+'apptekst.json'); manifest=request(BASE+'weerbericht.json'); body=content(data,manifest)
    url=f'https://public-api.wordpress.com/rest/v1.1/sites/{SITE}/posts/{page}'
    old=request(url,token)
    if old.get('type')!='page' or old.get('status')!='publish': raise ValueError('Doel is geen gepubliceerde pagina')
    if str(old.get('ID'))!=page: raise ValueError('Onverwacht pagina-ID')
    result=request(url,token,{'content':body})
    if str(result.get('ID'))!=page: raise ValueError('Onverwacht antwoord WordPress')
    print('WordPress bijgewerkt')
    from weer_artikelen import publish_drafts
    try:
        publish_drafts(request, f'https://public-api.wordpress.com/rest/v1.1/sites/{SITE}/posts', token, manifest)
    except Exception as exc:
        print('::warning::Weerconcepten niet voltooid: '+type(exc).__name__)
if __name__=='__main__': main()
