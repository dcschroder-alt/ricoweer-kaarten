"""Additional website sections from validated regional daily forecasts."""
from datetime import date, timedelta, datetime
from html import escape
import math

def holiday(d):
    fixed={(1,1):'Nieuwjaarsdag',(5,5):'Bevrijdingsdag',(12,25):'Eerste kerstdag',(12,26):'Tweede kerstdag'}
    k=date(d.year,4,27); k-=timedelta(days=k.weekday()==6)
    if d==k:return 'Koningsdag'
    y=d.year;a=y%19;b=y//100;c=y%100;h=(19*a+b-b//4-(b-(b+8)//25+1)//3+15)%30;l=(32+2*(b%4)+2*(c//4)-h-c%4)%7;m=(a+11*h+22*l)//451;n=h+l-7*m+114
    easter=date(y,n//31,n%31+1)
    return fixed.get((d.month,d.day)) or {-2:'Goede Vrijdag',0:'Eerste paasdag',1:'Tweede paasdag',39:'Hemelvaartsdag',49:'Eerste pinksterdag',50:'Tweede pinksterdag'}.get((d-easter).days)

def label(d):return f'{"maandag dinsdag woensdag donderdag vrijdag zaterdag zondag".split()[d.weekday()]} {d.day} {"jan feb mrt apr mei jun jul aug sep okt nov dec".split()[d.month-1]}'
def fmt(v):return f'{v:.1f}'.replace('.',',').removesuffix(',0')
def valid(rows):
    result=[]
    for r in rows:
        try:
            d=date.fromisoformat(r['date']); vals=[r[k] for k in ('max','min','rain','sun')]
            if not all(isinstance(v,(float,int)) and math.isfinite(v) for v in vals) or r['rain']<0 or not 0<=r['sun']<=24 or r['min']>r['max']:continue
            result.append(dict(r,d=d))
        except (KeyError,ValueError,TypeError):continue
    return sorted(result,key=lambda r:r['d'])
def render_extra(manifest,previous=None):
    rows=valid(manifest.get('days',[])); out=[]
    if not rows:return ''
    def section(title,body):return '<h3>'+escape(title)+'</h3>'+body
    def para(s):return '<p>'+escape(s)+'</p>'
    def dayline(r):return f"{holiday(r['d']) or label(r['d']).capitalize()}: {r['type'] or 'Weersverwachting'}, {round(r['max'])} °C, minimum {round(r['min'])} °C, {fmt(r['rain'])} mm neerslag en {fmt(r['sun'])} uur zon."
    def items(lines):return '<ul>'+''.join('<li>'+escape(s)+'</li>' for s in lines)+'</ul>'
    first=rows[:5]; signals=[]
    for key,threshold,desc in [('rain',10,'Veel neerslag mogelijk'),('max',30,'Tropische warmte mogelijk')]:
        r=max(first,key=lambda x:x[key]);
        if r[key]>=threshold:signals.append(desc+' op '+label(r['d'])+'.')
    r=min(first,key=lambda x:x['min']);
    if r['min']<0:signals.append('Vorst mogelijk in de nacht naar '+label(r['d'])+'.')
    for a,b in zip(first,first[1:]):
        if (b['d']-a['d']).days==1 and abs(b['max']-a['max'])>=4:signals.append(f"Omslag op {label(b['d'])}: van {round(a['max'])} naar {round(b['max'])} graden.");break
    if signals:out.append(section('Opvallend weer',items(signals)+para('Signalen uit de regionale dagverwachting, geen officiële waarschuwingen.')))
    weekends={}
    for r in rows:
        if r['d'].weekday()>=5:weekends.setdefault(r['d']-timedelta(days=r['d'].weekday()-5),[]).append(r)
    for i,(start,days) in enumerate(sorted(weekends.items())[:2]):
        title=('Komend weekend' if i==0 else 'Daaropvolgend weekend') if len(days)==2 else 'Weekendvooruitblik (gedeeltelijk)'
        out.append(section(title+' · '+label(start),items([dayline(r) for r in days])+para('Indicatief; onzekerheid neemt toe op langere termijn.' if (start-rows[0]['d']).days>=5 else 'Regionale dagverwachting.')))
    holidays=[dayline(r) for r in rows if holiday(r['d'])]
    if holidays:out.append(section('Feestdagen in zicht',items(holidays)))
    best=min(first,key=lambda r:(r['rain']>=1,-r['sun'],r['rain']))
    out.append(section('Vooruitblik Randstad',items([f"Meeste zon: {label(max(rows,key=lambda r:r['sun'])['d'])} ({fmt(max(r['sun'] for r in rows))} uur).",f"Hoogste maximum: {round(max(r['max'] for r in rows))} °C op {label(max(rows,key=lambda r:r['max'])['d'])}.",f"Natste dag: {label(max(rows,key=lambda r:r['rain'])['d'])} ({fmt(max(r['rain'] for r in rows))} mm).",f"Gunstige buitendag op basis van zon en neerslag: {label(best['d'])}. Wind niet meegewogen."])))
    old={r['d']:r for r in valid((previous or {}).get('days',[]))}; changes=[]
    for r in rows:
        p=old.get(r['d'])
        if not p:continue
        for k,lim,name,unit in [('max',2,'maximum','°C'),('rain',3,'neerslag','mm'),('sun',2,'zon','uur')]:
            if abs(r[k]-p[k])>=lim:changes.append(f"{label(r['d'])}: {name} van {fmt(p[k])} naar {fmt(r[k])} {unit}.")
    if old:out.append(section('Veranderingen sinds vorige publicatie',items(changes[:8]) if changes else para('Geen grote veranderingen op overlappende dagen.') if any(r['d'] in old for r in rows) else para('Geen overlappende dagen beschikbaar.')))
    confidence=[f"{label(r['d'])}: {r['confidence']}" for r in rows if r.get('confidence')]
    if confidence:out.append(section('Modelzekerheid',items(confidence)))
    return ''.join(out)
