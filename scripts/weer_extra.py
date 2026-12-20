"""Additional website sections from validated regional daily forecasts."""
from datetime import date, timedelta, datetime
from html import escape
import math
import re

def holiday(d):
    fixed={(1,1):'Nieuwjaarsdag',(5,5):'Bevrijdingsdag',(12,31):'Oudejaarsdag',(12,25):'Eerste kerstdag',(12,26):'Tweede kerstdag'}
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
def polish_weather_text(text):
    """Eindredactie voor publicatie: uitsluitend taal, geen nieuwe weersfeiten.

    Het origineel blijft intact in apptekst.json. We herschrijven alleen
    bekende, volledige formuleringen uit de Ricoweer-tekstgenerator.
    Varianten rouleren binnen één bericht; identieke input geeft identieke output.
    """
    used = {}

    def next_variant(key, variants):
        count=used.get(key,0)
        used[key]=count+1
        return variants[count%len(variants)]

    # Vervang specifieke vaste zinsdelen. Geen bewerkingen op losse getallen,
    # neerslaghoeveelheden, dagen, kanspercentages of kwalificaties.
    clauses = (
        ('hebben wolken vaak de overhand, al breekt de zon soms door', (
            'overheerst de bewolking, maar af en toe breekt de zon door',
            'gaat de zon vaak schuil achter de wolken, al breekt ze soms door',
            'is het veelal bewolkt, met af en toe wat zon',
        )),
        ('krijgt de zon geregeld veel ruimte', (
            'schijnt geregeld de zon', 'zijn er geregeld flinke zonnige perioden',
        )),
        ('krijgt de zon veel ruimte', (
            'is er veel ruimte voor de zon', 'schijnt vaak de zon',
        )),
        ('laat de zon zich geregeld zien', (
            'wisselen zon en wolken elkaar af', 'schijnt geregeld de zon tussen de wolken door',
            'zijn er regelmatig zonnige perioden',
        )),
        ('is er veel bewolking, maar af en toe schijnt de zon', (
            'is het vaak bewolkt, met nu en dan wat zon',
            'overheersen de wolken, maar af en toe piept de zon ertussendoor',
        )),
        ('Er kunnen enkele buien vallen, maar tussendoor zijn er langere droge perioden.', (
            'Een paar buien zijn mogelijk, maar er zijn ook langere droge perioden.',
            'Enkele buien zijn mogelijk; het blijft tussendoor langere tijd droog.',
            'Af en toe kan een bui vallen; tussendoor zijn er langere droge perioden.',
        )),
        ('Er zijn perioden met regen, afgewisseld door drogere momenten.', (
            'Perioden met regen wisselen af met drogere momenten.',
            'Van tijd tot tijd regent het, maar soms is het ook droog.',
            'Het blijft niet de hele tijd nat: regen wordt afgewisseld door drogere momenten.',
        )),
        ('Een enkele bui is mogelijk, maar een groot deel van de tijd blijft het droog.', (
            'Een enkele bui is niet uitgesloten, al is het een groot deel van de tijd droog.',
            'Hoewel er soms een bui mogelijk is, blijft het een groot deel van de tijd droog.',
        )),
        ('Af en toe is een bui of wat regen mogelijk.', (
            'Soms kan er een bui of wat regen vallen.',
            'Helemaal droog blijft het mogelijk niet: af en toe is er kans op wat regen of een bui.',
        )),
        ('In deze periode wordt het geleidelijk warmer, van ongeveer ', (
            'Het kwik loopt geleidelijk op, van ongeveer ',
            'Stap voor stap wordt het warmer, van ongeveer ',
        )),
        ('In deze periode wordt het geleidelijk koeler, van ongeveer ', (
            'Het kwik zakt geleidelijk, van ongeveer ',
            'Het wordt stap voor stap koeler, van ongeveer ',
        )),
        ('Verder vooruit neemt de onzekerheid geleidelijk toe.', (
            'Hoe verder we vooruitkijken, hoe onzekerder de verwachting wordt.',
        )),
        ('De modellen laten vaker een signaal voor buien of regen zien.', (
            'In de modelberekeningen duikt vaker een signaal voor buien of regen op.',
        )),
        ('en het blijft droog.', (
            'en het blijft droog.', 'en neerslag blijft uit.',
        )),
    )
    # Eén regex-pass voorkomt dat een nieuwe formulering opnieuw wordt vervangen.
    substitutions=dict(clauses)
    clause_pattern=re.compile('|'.join(re.escape(k) for k,_ in clauses))

    # De kwalificatie ("zacht", "zeer koud", enz.) wordt letterlijk meegenomen.
    temp_pattern=re.compile(r'Het wordt rond (-?\d+(?:[,.]\d+)?) graden(?:, wat ([^,.]+?) is voor de tijd van het jaar)?\.')
    def temperature(m):
        t,q=m.groups()
        k=used.get('temperature',0)
        used['temperature']=k+1
        if q:
            return (
                f'Met zo\'n {t} graden is het {q} voor de tijd van het jaar.',
                f'Het kwik komt rond {t} graden uit. Dat is {q} voor de tijd van het jaar.',
                f'Overdag wordt het ongeveer {t} graden, {q} voor de tijd van het jaar.',
            )[k%3]
        return (
            f'Het kwik komt rond {t} graden uit.',
            f'Overdag wordt het ongeveer {t} graden.',
            f'De temperatuur bereikt ongeveer {t} graden.',
        )[k%3]

    # Geen herinterpretatie van de Beaufort-klasse of de richting.
    strengths={'zwakke':'zwak','matige':'matig','vrij krachtige':'vrij krachtig',
               'krachtige':'krachtig','harde':'hard','stormachtige':'stormachtig'}
    directions={'noordelijke':'noorden','noordoostelijke':'noordoosten',
                'oostelijke':'oosten','zuidoostelijke':'zuidoosten',
                'zuidelijke':'zuiden','zuidwestelijke':'zuidwesten',
                'westelijke':'westen','noordwestelijke':'noordwesten'}
    wind_pattern=re.compile(r'Er staat een (zwakke|matige|vrij krachtige|krachtige|harde|stormachtige) (noordelijke|noordoostelijke|oostelijke|zuidoostelijke|zuidelijke|zuidwestelijke|westelijke|noordwestelijke) wind\.')
    def wind(m):
        strength,direction=m.groups()
        k=used.get('wind',0)
        used['wind']=k+1
        if k%2==0:
            return f'De wind waait {strengths[strength]} uit het {directions[direction]}.'
        return f'Daarbij waait een {strength} wind uit het {directions[direction]}.'

    # Alinea's en tijdsaanduidingen blijven behouden. Niet-herkende tekst
    # (ook als de app later nieuwe formuleringen krijgt) gaat onveranderd door.
    return wind_pattern.sub(wind,temp_pattern.sub(temperature,clause_pattern.sub(
        lambda m:next_variant(m.group(),substitutions[m.group()]),text)))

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
    def tile(r, ensemble=False):
        tx,tn,rain,sun=(r['tx'][1],r['tn'][1],r['rain'][1],r['sun'][1]) if ensemble else (r['max'],r['min'],r['rain'],r['sun'])
        icon='🌦️' if rain>=1 and sun>=2 else '🌧️' if rain>=1 else '☀️' if sun>=6 else '🌤️' if sun>=1 else '☁️'
        name=escape(dayname(r).capitalize())
        spread=f'<br><small>Temperatuurindicatie {round(r["tx"][0])}–{round(r["tx"][2])}°</small>' if ensemble else ''
        return (f'<td style="text-align:center;vertical-align:top;padding:8px;background:#edf5fa;border:1px solid #cbdde7;width:50%">'
                f'<strong>{name}</strong><br><span style="font-size:30px">{icon}</span><br>'
                f'<strong style="color:#b81742;font-size:25px">{round(tx)}°</strong> '
                f'<span style="color:#126b9e">{round(tn)}°</span><br>💧 {fmt(rain)} mm · ☀️ {fmt(sun)} uur{spread}</td>')
    def cards(entries):
        return '<figure class="wp-block-table"><table style="width:100%;border-collapse:separate;border-spacing:4px"><tbody>'+''.join('<tr>'+''.join(tile(r,e) for r,e in entries[i:i+2])+'</tr>' for i in range(0,len(entries),2))+'</tbody></table></figure>'
    combined=[(r,False) for r in rows]+[(r,True) for r in extended]
    holidays=[(r,e) for r,e in combined if holiday(r['d'])]
    for title, entries in [('🎄 Kerstweer',[(r,e) for r,e in holidays if r['d'].month==12 and r['d'].day in (25,26)]),('🎆 Oud en nieuw',[(r,e) for r,e in holidays if (r['d'].month,r['d'].day) in ((12,31),(1,1))]),('Feestdagen',[(r,e) for r,e in holidays if (r['d'].month,r['d'].day) not in ((12,25),(12,26),(12,31),(1,1))])]:
        if entries:out.append(section(title,cards(entries)+(para('Indicatieve verwachting; kan nog sterk veranderen.') if any(e for r,e in entries) else '')))
    def wind(r):
        v=r.get('windBft',r.get('wind_bft'))
        return v if isinstance(v,(int,float)) and math.isfinite(v) and 0<=v<=12 else None
    has_wind=all(wind(r) is not None for r in first)
    best=min(first,key=lambda r:(r['rain']>=1, (wind(r)>=5) if has_wind else False,-r['sun'],r['rain'],wind(r) if has_wind else 0))
    sunny=max(rows,key=lambda r:r['sun']); warm=max(rows,key=lambda r:r['max']); wet=max(rows,key=lambda r:r['rain'])
    out.append(section(f'Opvallend in de komende {len(rows)} dagen',items([f"☀️ Zonnigste dag: {dayname(sunny)}, met {fmt(sunny['sun'])} uur zon.",f"🌡️ Zachtste dag: {dayname(warm)}, met {round(warm['max'])} graden.",f"💧 Natste dag: {dayname(wet)}, met {fmt(wet['rain'])} mm neerslag.",f"🌳 Gunstige buitendag: {dayname(best)}. "+('Zon, neerslag en wind meegewogen.' if has_wind else 'Op basis van zon en neerslag; windgegevens ontbreken.')])+uncertainty([sunny,warm,wet])))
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
