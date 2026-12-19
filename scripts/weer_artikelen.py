"""Draft-only editorial extension. No external AI or additional credentials."""
from datetime import datetime, timedelta
from html import escape
from zoneinfo import ZoneInfo
from weer_extra import valid, holiday, label, fmt

BASE='https://dcschroder-alt.github.io/ricoweer-kaarten/'

def articles(manifest, today):
    rows=[r for r in valid(manifest.get('days',[])) if today<=r['d']<=today+timedelta(days=14)]
    def describe(r):
        name=(holiday(r['d']) or label(r['d'])).capitalize()
        sun,rain=r['sun'],r['rain']
        sky='zijn er flinke zonnige perioden' if sun>=6 else 'wisselen zon en wolken elkaar af' if sun>=3 else 'is er veel bewolking, maar schijnt af en toe de zon' if sun>=1 else 'overheerst de bewolking'
        wet='Het blijft overwegend droog.' if rain<=.2 else 'Er kan wat neerslag vallen.' if rain<1 else f'De verwachte neerslagsom bedraagt {fmt(rain)} mm.'
        return f'{name} {sky}. {wet} Het wordt ongeveer {round(r["max"])} graden. Het minimum ligt rond {round(r["min"])} graden.'
    def make(kind, title, group):
        if not group:return None
        lo=min(round(r['max']) for r in group); hi=max(round(r['max']) for r in group)
        temps=f'rond {lo} graden' if lo==hi else f'tussen {lo} en {hi} graden'
        intro=f'De maximumtemperaturen in de Randstad liggen {temps}. Hieronder lees je de verwachting per dag.'
        body='<p><strong>'+escape(intro)+'</strong></p>'
        for r in group:body+='<h2>'+escape((holiday(r['d']) or label(r['d'])).capitalize())+'</h2><p>'+escape(describe(r))+'</p>'
        if any((r['d']-today).days>=6 for r in group):body+='<p>De verwachting voor deze termijn kan nog veranderen.</p>'
        body+='<p><a href="https://regioweer.wordpress.com/">Bekijk de actuele weerkaarten en pluimen.</a></p>'
        return dict(slug=f'ricoweer-{kind}-{group[0]["d"].isoformat()}',title=title,content=body,status='draft',type='post')
    groups={}
    for r in rows:
        d=r['d']; h=holiday(d)
        if h:
            kind='kerst' if (d.month,d.day) in ((12,25),(12,26)) else 'jaarwisseling' if (d.month,d.day) in ((12,31),(1,1)) else d.isoformat()
            groups.setdefault(kind,[]).append(r)
    for kind,g in groups.items():
        title='Kerstweer: dit kunnen we verwachten' if kind=='kerst' else 'Het weer met oud en nieuw' if kind=='jaarwisseling' else f'Het weer op {holiday(g[0]["d"])}'
        yield make(kind,title,g)
    weekends={}
    for r in rows:
        d=r['d']
        if d.weekday()>=5:weekends.setdefault(d-timedelta(days=d.weekday()-5),[]).append(r)
    for start,g in weekends.items():
        if len(g)==2:yield make('weekend','Weekendweer: de verwachting voor '+label(start)+' en '+label(start+timedelta(days=1)),g)

def publish_drafts(request, endpoint, token, manifest):
    from urllib.parse import quote
    from urllib.error import HTTPError
    today=datetime.now(ZoneInfo('Europe/Amsterdam')).date()
    candidates=list(articles(manifest,today))
    print(f'Artikelgenerator: {len(candidates)} onderwerpen; {len(manifest.get("days", []))} regionale dagen')
    created=updated=skipped=0
    for article in candidates:
        slug=article['slug']
        try:
            existing=request(endpoint+'/slug:'+quote(slug,safe=''),token)
        except HTTPError as exc:
            if exc.code!=404: raise
            existing=None
        if existing is not None:
            if existing.get('slug')!=slug or not existing.get('ID'):
                raise ValueError('Onverwacht antwoord bij slugcontrole')
            if existing.get('status')!='draft' or existing.get('type')!='post':
                skipped+=1; print('Bestaand artikel behouden:',slug); continue
            # Preserve existing drafts, including manual editorial changes.
            skipped+=1; print('Bestaand concept behouden:',slug); continue
        result=request(endpoint+'/new',token,article)
        if result.get('status')!='draft' or not result.get('ID'):
            raise ValueError('Conceptstatus niet bevestigd')
        created+=1
        print('Weerartikel als concept aangemaakt:',slug)
    print(f'Artikelgenerator klaar: {created} aangemaakt, {updated} bijgewerkt, {skipped} overgeslagen')
