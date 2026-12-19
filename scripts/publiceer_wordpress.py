"""Optional WordPress.com REST update of one explicitly configured page."""
import os, json, html, re, urllib.request
from datetime import datetime, timezone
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
    out='<h2>'+e(data['title'])+'</h2><p>Houten · '+e(data['capturedAt'])+'</p>'+''.join('<p>'+e(x)+'</p>' for x in data['text'].splitlines() if x.strip())
    assets=manifest['assets']; expected={'randstad':'randstad-7dagen.png','nederland':'nederland-3dagen.png','pluimen':'pluimen.png','ec46':'ec46.png'}
    if any(assets.get(k)!=v for k,v in expected.items()): raise ValueError('Kaarten onvolledig')
    for k,title in [('randstad','Randstad – 7 dagen'),('nederland','Nederland – 3 dagen'),('pluimen','Ensemblepluimen'),('ec46','EC46 – zes weken')]:
        out+=f'<h2>{title}</h2><p><img src="{BASE}{expected[k]}" alt="{title}"></p>'
    return out+f'<p><a href="{BASE}voorbeeld.html#zonpluim">Interactieve zonpluim en termijnselector</a></p>'
def main():
    token=os.getenv('WP_TOKEN'); page=os.getenv('WP_PAGE_ID','')
    if not token or not page: print('WordPress niet geconfigureerd; overgeslagen'); return
    if not re.fullmatch(r'[1-9][0-9]*',page): raise ValueError('Ongeldig pagina-ID')
    data=request(BASE+'apptekst.json'); manifest=request(BASE+'weerbericht.json'); body=content(data,manifest)
    url=f'https://public-api.wordpress.com/rest/v1.1/sites/{SITE}/posts/{page}'
    old=request(url,token)
    if old.get('type')!='page' or old.get('status')!='publish': raise ValueError('Doel is geen gepubliceerde pagina')
    result=request(url,token,{'content':body})
    if str(result.get('ID'))!=page: raise ValueError('Onverwacht antwoord WordPress')
    print('WordPress bijgewerkt')
if __name__=='__main__': main()
