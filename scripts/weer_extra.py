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

def label(d):return f'{"maandag dinsdag woensdag donderdag vrijdag zaterdag zondag".split()[d.weekday()]} {d.day} {"januari februari maart april mei juni juli augustus september oktober november december".split()[d.month-1]}'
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
def repair_weather_paragraphs(text):
    """Repair known clashes between app weather labels and its detailed prose.

    Preserve day names, amounts, temperature qualifications and uncertainty.
    Do not infer new weather from a synonym or mix local and regional data.
    """
    single_shower=(
        r'(?:Een enkele bui is mogelijk, maar een groot deel van de tijd blijft het droog'
        r'|Een enkele bui is niet uitgesloten, al is het een groot deel van de tijd droog'
        r'|Hoewel er soms een bui mogelijk is, blijft het een groot deel van de tijd droog)\.'
    )
    wet_label=r'(?:is het bewolkt met regen of buien|is het bewolkt en valt af en toe regen|is het regenachtig)'
    # The detailed rain sentence is more specific than the generic weather
    # label. If it says only a possible shower, don't announce rainy weather.
    first_pair=re.compile(r'(?m)^([^\n.!?]+?) ('+wet_label+r')\.\s+'+single_shower)
    def single(m):
        lead,sky=m.groups()
        if 'bewolkt' in sky:
            return f'{lead} overheerst de bewolking. Het blijft grotendeels droog, al is een enkele bui mogelijk.'
        return f'{lead} blijft het grotendeels droog, al is een enkele bui mogelijk.'
    # The app occasionally appends "en blijft het droog" to a conflicting
    # central weather label. Keep the more specific, explicit dry category.
    dry_pair=re.compile(r'(?m)^([^\n.!?]+?) ('+wet_label+r') en (?:blijft het droog|het blijft droog)\.')
    def dry(m):
        lead,sky=m.groups()
        return f'{lead} is het bewolkt en blijft het droog.' if 'bewolkt' in sky else f'{lead} blijft het droog.'
    # Other detailed rain phrases: remove redundant broad precipitation
    # wording, but retain the particular rain intensity/timing sentence.
    detail=(r'Er kunnen enkele stevige buien vallen|Er zijn perioden met regen|'
            r'Af en toe valt regen|Af en toe kan wat regen vallen|'
            r'Lokaal kan wat lichte regen vallen|Soms kan er een bui of wat regen vallen')
    cloudy_detail=re.compile(r'(?m)^([^\n.!?]+?) (?:is het bewolkt met regen of buien|is het bewolkt en valt af en toe regen)\.[ \t]+(?='+detail+r')')
    text=first_pair.sub(single,text)
    text=dry_pair.sub(dry,text)
    text=cloudy_detail.sub(r'\1 is het bewolkt. ',text)

    # A dry transition can be expressed in one natural daily forecast,
    # rather than an ambiguous "rustiger" followed by a broken inversion.
    text=re.sub(
        r'(?m)^([^\n.!?]+?) wordt het weer rustiger\. +Hebben wolken vaak de overhand, al breekt de zon soms door en het blijft droog\.',
        r'\1 overheerst de bewolking, maar af en toe breekt de zon door. Het blijft droog.',
        text,flags=re.I)
    # The app's transition generator removes a weekday prefix from a
    # sentence. Restore normal subject-verb order only at sentence starts.
    for pattern,replacement in (
        (r'Hebben wolken vaak de overhand, al breekt de zon soms door', 'Wolken hebben vaak de overhand, maar af en toe breekt de zon door'),
        (r'Hebben wolken vaak de overhand', 'Wolken hebben vaak de overhand'),
        (r'Overheerst de bewolking', 'De bewolking overheerst'),
        (r'Is het veelal bewolkt', 'Het is veelal bewolkt'),
        (r'Gaat de zon vaak schuil', 'De zon gaat vaak schuil'),
        (r'Krijgt de zon (geregeld )?veel ruimte', r'De zon krijgt \1veel ruimte'),
        (r'Laat de zon zich geregeld zien', 'De zon laat zich geregeld zien'),
        (r'Wisselen zon en wolken elkaar af', 'Zon en wolken wisselen elkaar af'),
        (r'Is er veel bewolking', 'Er is veel bewolking'),
        (r'Zijn er (flinke |geregeld |regelmatig )?(zonnige )?perioden', r'Er zijn \1\2perioden'),
        (r'Neemt de buienkans toe', 'Er is kans op buien'),
        (r'Is het overwegend droog', 'Het is overwegend droog'),
    ):
        # Keep the sentence separator outside the match so backreferences
        # refer solely to the phrase's own optional captures.
        text=re.sub(r'(?:(?<=^)|(?<=[.!?] ))'+pattern,replacement,text,flags=re.M|re.I)
    # "neemt toe" was originally generated for every showery day, not
    # necessarily an increase compared with the previous day.
    text=re.sub(r'\bneemt de buienkans toe\b','is er kans op buien',text)
    text=text.replace('door en het blijft droog.','door. Het blijft droog.')
    text=text.replace('door en neerslag blijft uit.','door. Het blijft droog.')
    text=text.replace('In de modelberekeningen duikt vaker een signaal voor buien of regen op.','Regen of buien blijven mogelijk.')
    text=re.sub(r'\bMet ongeveer (-?\d+(?:[,.]\d+)?) graden is het normaal\.',r'Met ongeveer \1 graden is het normaal voor de tijd van het jaar.',text)
    text=re.sub(r'\bMet ongeveer (-?\d+(?:[,.]\d+)?) graden is het (vrij zacht|zeer zacht|zacht|vrij warm|zeer warm|warm|vrij koud|zeer koud|koud|zeer koel|koel)\.',r'Met ongeveer \1 graden is het \2 voor de tijd van het jaar.',text)

    # Compare only unambiguous directly preceding paragraph temperatures.
    # A stable tail does not imply stability compared with the earlier days.
    paragraphs=text.split('\n')
    previous=None
    for i,para in enumerate(paragraphs):
        if not para.strip():continue
        def tail(m):
            t=int(m[1])
            if previous is not None and previous-t>=3:
                return f'Het lijkt dan af te koelen tot maxima rond {t} graden.'
            if previous is not None and t-previous>=3:
                return f'Het lijkt dan zachter te worden, met maxima rond {t} graden.'
            return f'Voor deze laatste dagen liggen de maxima waarschijnlijk rond {t} graden.'
        para=re.sub(r'De temperatuur verandert waarschijnlijk weinig en ligt overdag rond (-?\d+) graden\.',tail,para)
        matches=re.findall(r'(?:Met ongeveer|Met zo.n|Het wordt rond|De maxima liggen rond|Het kwik komt rond|Overdag wordt het ongeveer|De temperatuur bereikt ongeveer) (-?\d+) graden',para)
        previous=int(matches[-1]) if len(matches)==1 else None
        paragraphs[i]=para
    return '\n'.join(paragraphs)

def polish_weather_text(text):
    """Eindredactie voor publicatie: uitsluitend taal, geen nieuwe weersfeiten.

    Het origineel blijft intact in apptekst.json. We herschrijven alleen
    bekende, volledige formuleringen uit de Ricoweer-tekstgenerator.
    Varianten rouleren binnen één bericht; identieke input geeft identieke output.
    """
    text=repair_weather_paragraphs(text)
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
            'Regen of buien blijven mogelijk.',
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

def finite(v):
    return type(v) in (int,float) and math.isfinite(v)

def quantiles(row,key):
    vals=row.get(key) if isinstance(row,dict) else None
    if not isinstance(vals,(list,tuple)) or len(vals)!=3 or not all(finite(v) for v in vals):
        return None
    if not vals[0]<=vals[1]<=vals[2] or (key in ('rain','sun') and vals[0]<0):
        return None
    if key=='sun' and vals[2]>24:return None
    return vals

def ensemble_by_date(manifest):
    result={}
    for row in manifest.get('ensembleDays',[]):
        try:
            if row.get('sources'):
                result[date.fromisoformat(row['date'])]=row
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return result

def rain_display(value,lead,ensemble=None,*,allow_band=True):
    """From day six onward, report rounded ensemble bands or coarse dagmix."""
    if lead>=5 and allow_band:
        band=quantiles(ensemble,'rain')
        if band:
            lo,hi=math.floor(band[0]),math.ceil(band[2])
            if hi>lo:return f'{lo}–{hi} mm'
            return '0 mm' if hi==0 else f'circa {hi} mm'
    if not finite(value) or value<0:return '—'
    if lead<5:return fmt(value)+' mm'
    if value==0:return '0 mm'
    if value<1:return 'minder dan 1 mm'
    return f'circa {math.floor(value+.5)} mm'

def forecast_dates(data,manifest):
    try:
        if data.get('source')=='regional_fallback':
            start,end=(date.fromisoformat(manifest['weather'][k]) for k in ('firstDate','lastDate'))
        else:
            start,end=(date.fromisoformat(data[k]) for k in ('firstForecastDate','lastForecastDate'))
        if not 0<=(end-start).days<=14:return None
        return start,end
    except (ValueError,TypeError,KeyError):return None

def forecast_scope(data,manifest):
    span=forecast_dates(data,manifest)
    if not span:return ''
    start,end=span
    area='Randstad' if data.get('source')=='regional_fallback' else 'Randstad (lokaal referentiepunt)'
    return f'Weerbericht {area}: {label(start)} t/m {label(end)}.'

def editorial_weather_text(text,data,manifest):
    span=forecast_dates(data,manifest)
    if span:
        end=span[1]
        # The app's "further ahead" sentence refers strictly to its own
        # five/seven-day text, never to the entire 15-day ensemble horizon.
        text=text.replace('Verder vooruit neemt de onzekerheid geleidelijk toe.',f'Voor de laatste dagen, tot en met {label(end)}, wordt de verwachting onzekerder.')
        # Match the regional generator's first wet day precisely; never
        # substitute Randstad ensemble values into Houten's local text.
        if data.get('source')=='regional_fallback':
            start=span[0]
            wet=next((r for r in valid(manifest.get('days',[])) if start+timedelta(days=2)<=r['d']<=end and r['rain']>=3),None)
            if wet and wet['rain']>=5 and (wet['d']-start).days>=5:
                band=quantiles(ensemble_by_date(manifest).get(wet['d']),'rain')
                if band:
                    amount=rain_display(wet['rain'],(wet['d']-start).days,ensemble_by_date(manifest).get(wet['d']))
                    text=re.sub(r'Er kan dan circa \d+ mm regen vallen\.',f'De pluimen wijzen dan op {amount} neerslag (P20–P80, afgerond).',text,count=1)
    # Fix the known regional generator formulation without guessing dates.
    text=re.sub(r'\bis het kans op buien\b','kunnen buien vallen',text)
    months=dict(zip('jan feb mrt apr mei jun jul aug sep okt nov dec'.split(),'januari februari maart april mei juni juli augustus september oktober november december'.split()))
    months['sept']='september'
    text=re.sub(r'\b(\d{1,2})\s+(jan|feb|mrt|apr|mei|jun|jul|aug|sept|sep|okt|nov|dec)\b',lambda m:m[1]+' '+months[m[2].lower()],text,flags=re.I)
    return polish_weather_text(text)

def regional_outlook(data,manifest):
    """Derive a separate longer-range trend from the SAME regional cards."""
    rows=valid(manifest.get('days',[]))
    if not rows:return ''
    span=forecast_dates(data,manifest)
    if not span:return ''
    end=span[1]
    ensemble=ensemble_by_date(manifest)
    mixed={r['d']:r['max'] for r in rows}
    # Match the holiday cards: daily mix through day ten, ENS P50 afterwards.
    for d,row in ensemble.items():
        tx=quantiles(row,'tx')
        if d>rows[-1]['d'] and tx:mixed[d]=tx[1]
    christmas=[d for d in mixed if (d.month,d.day) in ((12,25),(12,26))]
    turn=[d for d in sorted(mixed) if (d.month,d.day) in ((12,31),(1,1))]
    if christmas and turn and max(turn)>end and min(turn)>max(christmas):
        # No summer time-of-year assertion: compare forecast maxima only.
        a=sum(mixed[d] for d in christmas)/len(christmas)
        b=sum(mixed[d] for d in turn)/len(turn)
        if abs(b-a)>=3:
            direction='kouder' if b<a else 'zachter'
            # "rond de jaarwisseling" only when this window is truly present.
            change='afkoelen' if direction=='kouder' else 'zachter worden'
            return '<p><strong>Verder vooruit · Randstad:</strong> '+escape(f'Richting de jaarwisseling kan het {change}: van ongeveer {round(a)} graden met kerst naar maxima rond {round(b)} graden. Op deze termijn is de verwachting nog onzeker.')+'</p>'
    # Generic beyond-text change: compare at least two valid consecutive days
    # at the end of the text and two immediately following days, not one outlier.
    before=[end-timedelta(days=i) for i in (1,0)]
    after=[end+timedelta(days=i) for i in (1,2)]
    if not all(d in mixed for d in before+after):return ''
    a=sum(mixed[d] for d in before)/2
    b=sum(mixed[d] for d in after)/2
    if abs(b-a)<3:return ''
    direction='kouder' if b<a else 'zachter'
    return '<p><strong>Verder vooruit · Randstad:</strong> '+escape(f'Vanaf {label(after[0])} mogelijk {direction}, met maxima rond {round(b)} graden. De verwachting kan nog veranderen.')+'</p>'

def wind_info(r):
    """The regional daily scan uses wind_speed_10m_max in km/u."""
    v=r.get('windKmh')
    if not finite(v) or not 0<=v<=250:return None
    bft=next((i for i,x in enumerate((1,6,12,20,29,39,50,62,75,89,103,118)) if v<x),12)
    # A regional daily temperature maximum and the daily wind maximum may
    # occur at different times. This is explicitly an indication, not a
    # genuine synchronized hourly apparent temperature.
    t=r['max']
    chill=13.12+.6215*t-11.37*v**.16+.3965*t*v**.16 if t<=10 and v>=4.8 else None
    return v,bft,chill

def outdoor_day(first):
    eligible=[r for r in first if wind_info(r) is not None]
    if not eligible:
        r=min(first,key=lambda x:(x['rain']>=1,-x['sun'],x['rain']))
        return f'🌳 Droogste/zonnigste kandidaat: {holiday(r["d"]) or label(r["d"])}. Windgegevens ontbreken; buitengeschiktheid niet beoordeeld.'
    # Dryness, stronger wind and low wind-chill weigh against sunshine;
    # rank only days with actual wind data. Don't call a wet or windy day ideal.
    def score(r):
        v,b,chill=wind_info(r)
        feel=chill if chill is not None else r['max']
        return r['sun']*2-min(r['rain'],30)*3-max(0,b-2)*3-max(0,8-feel)*.8
    best=max(eligible,key=score)
    v,b,chill=wind_info(best)
    label_day=holiday(best['d']) or label(best['d'])
    prefix='Gunstigste buitendag' if best['rain']<1 and b<=4 else 'Relatief beste buitendag'
    text=f'🌳 {prefix}: {label_day}. {rain_display(best["rain"],0)} neerslag, {fmt(best["sun"])} uur zon; maximale windsnelheid circa {round(v)} km/u ({b} Bft).'
    if chill is not None:text+=f' Windkou-indicatie circa {round(chill)}° (op basis van dagwaarden, geen uurlijkse gevoelstemperatuur).'
    if len(eligible)<len(first):text+=' Alleen dagen met windinformatie vergeleken.'
    return text


def render_extra(manifest,previous=None):
    rows=valid(manifest.get('days',[])); out=[]
    if not rows:return ''
    def section(title,body):return '<h3>'+escape(title)+'</h3>'+body
    def para(s):return '<p>'+escape(s)+'</p>'
    def dayname(r):
        return holiday(r['d']) or label(r['d'])
    def uncertainty(days):
        return para('De verwachting voor deze termijn is nog onzeker.') if any((r['d']-rows[0]['d']).days>=5 for r in days) else ''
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
    ensemble=ensemble_by_date(manifest)
    extended=[]
    for d,r in sorted(ensemble.items()):
        tx,tn=quantiles(r,'tx'),quantiles(r,'tn')
        if d<=rows[-1]['d'] or not tx or not tn:continue
        extended.append(dict(d=d,tx=tx,tn=tn,rain=quantiles(r,'rain'),sun=quantiles(r,'sun'),sources=r['sources']))
    def tile(r, ensemble_only=False):
        if ensemble_only:
            tx,tn=r['tx'][1],r['tn'][1]
            rain=r['rain'][1] if r['rain'] else None
            sun=r['sun'][1] if r['sun'] else None
        else:tx,tn,rain,sun=r['max'],r['min'],r['rain'],r['sun']
        lead=(r['d']-rows[0]['d']).days
        icon='🌦️' if finite(rain) and rain>=1 and finite(sun) and sun>=2 else '🌧️' if finite(rain) and rain>=1 else '☀️' if finite(sun) and sun>=6 else '🌤️' if finite(sun) and sun>=1 else '☁️' if finite(sun) else '—'
        name=escape(dayname(r).capitalize())
        spread=f'<br><small>Temperatuurindicatie {round(r["tx"][0])}–{round(r["tx"][2])}°</small>' if ensemble_only else ''
        wet=escape(rain_display(rain,lead,ensemble.get(r['d'])))
        sunshine=fmt(sun)+' uur' if finite(sun) and lead<5 else (f'circa {round(sun)} uur' if finite(sun) and sun>=1 else 'minder dan 1 uur' if finite(sun) and sun>0 else '0 uur' if sun==0 else '—')
        return (f'<td style="text-align:center;vertical-align:top;padding:8px;background:#edf5fa;border:1px solid #cbdde7;width:50%">'
                f'<strong>{name}</strong><br><span style="font-size:30px">{icon}</span><br>'
                f'<strong style="color:#b81742;font-size:25px">{round(tx)}°</strong> '
                f'<span style="color:#126b9e">{round(tn)}°</span><br>💧 {wet} · ☀️ {sunshine}{spread}</td>')
    def cards(entries):
        return '<figure class="wp-block-table"><table style="width:100%;border-collapse:separate;border-spacing:4px"><tbody>'+''.join('<tr>'+''.join(tile(r,e) for r,e in entries[i:i+2])+'</tr>' for i in range(0,len(entries),2))+'</tbody></table></figure>'
    combined=[(r,False) for r in rows]+[(r,True) for r in extended]
    holidays=[(r,e) for r,e in combined if holiday(r['d'])]
    for title, entries in [('🎄 Kerstweer',[(r,e) for r,e in holidays if r['d'].month==12 and r['d'].day in (25,26)]),('🎆 Oud en nieuw',[(r,e) for r,e in holidays if (r['d'].month,r['d'].day) in ((12,31),(1,1))]),('Feestdagen',[(r,e) for r,e in holidays if (r['d'].month,r['d'].day) not in ((12,25),(12,26),(12,31),(1,1))])]:
        if entries:
            uncertain=any((r['d']-rows[0]['d']).days>=5 for r,_ in entries)
            note=para('Indicatieve verwachting; kan nog sterk veranderen. Neerslag: afgeronde ensembleband P20–P80 waar beschikbaar, anders een afgeronde dagmix.') if uncertain else ''
            out.append(section(title,cards(entries)+note))
    sunny=max(rows,key=lambda r:r['sun']); warm=max(rows,key=lambda r:r['max']); wet=max(rows,key=lambda r:r['rain'])
    lead_wet=(wet['d']-rows[0]['d']).days
    sunny_hours=fmt(sunny['sun']) if (sunny['d']-rows[0]['d']).days<5 else str(round(sunny['sun']))
    out.append(section(f'Opvallend in de komende {len(rows)} dagen',items([f"☀️ Zonnigste dag volgens de dagmix: {dayname(sunny)}, met circa {sunny_hours} uur zon.",f"🌡️ Zachtste dag volgens de dagmix: {dayname(warm)}, met circa {round(warm['max'])} graden.",f"💧 Natste dag volgens de dagmix: {dayname(wet)}, met {rain_display(wet['rain'],lead_wet,ensemble.get(wet['d']))} neerslag.",outdoor_day(first)])+uncertainty([sunny,warm,wet])+(para('Neerslag vanaf dag 6: afgeronde ensembleband P20–P80 waar beschikbaar, anders een afgeronde dagmix.') if lead_wet>=5 else '')))
    old={r['d']:r for r in valid((previous or {}).get('days',[]))}; changes=[]
    for r in rows:
        p=old.get(r['d'])
        if not p:continue
        for k,lim,name,unit in [('max',2,'maximum','°C'),('rain',3,'neerslag','mm'),('sun',2,'zon','uur')]:
            if abs(r[k]-p[k])>=lim:
                if (r['d']-rows[0]['d']).days>=5:
                    if k=='rain':
                        changes.append(f"{label(r['d'])}: neerslagsignaal van {rain_display(p[k],5,allow_band=False)} naar {rain_display(r[k],5,allow_band=False)}.")
                    else:
                        changes.append(f"{label(r['d'])}: {name} van circa {round(p[k])} naar {round(r[k])} {unit}.")
                else:changes.append(f"{label(r['d'])}: {name} van {fmt(p[k])} naar {fmt(r[k])} {unit}.")
    if old:out.append(section('Veranderingen sinds vorige publicatie',items(changes[:8]) if changes else para('Geen grote veranderingen op overlappende dagen.') if any(r['d'] in old for r in rows) else para('Geen overlappende dagen beschikbaar.')))
    confidence=[f"{label(r['d'])}: {r['confidence']}" for r in rows if r.get('confidence')]
    if confidence:out.append(section('Modelzekerheid',items(confidence)))
    return ''.join(out)
