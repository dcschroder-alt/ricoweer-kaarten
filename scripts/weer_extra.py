"""Additional website sections from validated regional daily forecasts."""
from datetime import date, timedelta, datetime
from html import escape
import math

def holiday(d):
    fixed={(1,1):'Nieuwjaarsdag',(5,5):'Bevrijdingsdag',(12,24):'Kerstavond',(12,31):'Oudejaarsdag',(12,25):'Eerste kerstdag',(12,26):'Tweede kerstdag'}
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
    def dayname(r):
        return holiday(r['d']) or label(r['d'])
    def dayline(r):
        sun,rain=r['sun'],r['rain']
        if sun>=6: weather='zijn er flinke zonnige perioden'
        elif sun>=3: weather='wisselen zon en wolken elkaar af'
        elif sun>=1: weather='is er veel bewolking, maar schijnt af en toe de zon'
        else: weather='overheerst de bewolking'
        if rain<=0.2: wet='Het blijft overwegend droog.'
        elif rain<1: wet='Er kan wat neerslag vallen.'
        elif 'shower' in str(r.get('type','')).lower(): wet='Er trekken ook buien over de regio.'
        else: wet='Er valt van tijd tot tijd neerslag.'
        return f"{dayname(r).capitalize()} {weather}. {wet} Het wordt ongeveer {round(r['max'])} graden, na een minimum van {round(r['min'])} graden."
    def uncertainty(days):
        return para('De verwachting voor deze termijn is nog onzeker.') if any((r['d']-rows[0]['d']).days>=6 for r in days) else ''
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
    extended=[]
    for r in manifest.get('ensembleDays',[]):
        try:
            d=date.fromisoformat(r['date'])
            if d<=rows[-1]['d'] or not r.get('sources'):continue
            tx=r['tx']; tn=r['tn']; rain=r['rain']; sun=r['sun']
            if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in tx+tn+rain+sun):continue
            extended.append(dict(d=d,tx=tx,tn=tn,rain=rain,sun=sun,sources=r['sources']))
        except (KeyError,TypeError,ValueError):continue
    extended.sort(key=lambda r:r['d'])
    def ensembleline(r):
        return (f"{dayname(r).capitalize()}: indicatief ongeveer {round(r['tx'][1])} graden overdag "
                f"(P20–P80: {round(r['tx'][0])} tot {round(r['tx'][2])} graden), "
                f"minimum rond {round(r['tn'][1])} graden. "
                f"Neerslagmediaan {fmt(r['rain'][1])} mm en zonurenmediaan {fmt(r['sun'][1])} uur. "
                f"Bron: {', '.join(r['sources'])}.")
    holidays=[r for r in rows if holiday(r['d'])]
    if holidays:
        out.append(section('Feestdagen in zicht',para(' '.join(dayline(r) for r in holidays))+uncertainty(holidays)))
    for i,(start,days) in enumerate(sorted(weekends.items())[:2]):
        title=('Komend weekend' if i==0 else 'Daaropvolgend weekend') if len(days)==2 else dayname(days[0]).capitalize()
        if any(holiday(r['d']) for r in days):
            title += ' · '+ ' en '.join(dayname(r) for r in days)
        regular=[r for r in days if not holiday(r['d'])]
        body=' '.join(dayline(r) for r in regular)
        if len(regular)<len(days): body+=(' ' if body else '')+'Voor het weer op de feestdag(en) zie hierboven.'
        out.append(section(title,para(body)+uncertainty(days)))
    long_holidays=[r for r in extended if holiday(r['d'])]
    if long_holidays:
        out.append(section('Feestdagen op langere termijn', ''.join(para(ensembleline(r)) for r in long_holidays)+para('Indicatieve ensembleverwachting; P20–P80 zijn per model berekende en vervolgens gemiddelde percentielen. De verwachting kan nog sterk veranderen.')))
    long_weekends={}
    for r in extended:
        if r['d'].weekday()>=5 and not holiday(r['d']):long_weekends.setdefault(r['d']-timedelta(days=r['d'].weekday()-5),[]).append(r)
    for start,days in sorted(long_weekends.items()):
        out.append(section('Weekend op langere termijn · '+label(start), ''.join(para(ensembleline(r)) for r in days)+para('Indicatief; grote onzekerheid op deze termijn.')))
    def wind(r):
        v=r.get('windBft',r.get('wind_bft'))
        return v if isinstance(v,(int,float)) and math.isfinite(v) and 0<=v<=12 else None
    has_wind=all(wind(r) is not None for r in first)
    best=min(first,key=lambda r:(r['rain']>=1, (wind(r)>=5) if has_wind else False,-r['sun'],r['rain'],wind(r) if has_wind else 0))
    sunny=max(rows,key=lambda r:r['sun']); warm=max(rows,key=lambda r:r['max']); wet=max(rows,key=lambda r:r['rain'])
    out.append(section(f'Opvallend in de komende {len(rows)} dagen',items([f"Zonnigste dag: {dayname(sunny)}, met {fmt(sunny['sun'])} uur zon.",f"Zachtste dag: {dayname(warm)}, met {round(warm['max'])} graden.",f"Natste dag: {dayname(wet)}, met {fmt(wet['rain'])} mm neerslag.",f"Gunstige buitendag in de eerste vijf dagen: {dayname(best)}. "+('Zon, neerslag en wind meegewogen.' if has_wind else 'Op basis van zon en neerslag; windgegevens ontbreken.')])+uncertainty([sunny,warm,wet])))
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
