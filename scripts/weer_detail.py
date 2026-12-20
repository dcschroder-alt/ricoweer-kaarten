"""Optional website details from the LOCAL Houten capture, not regional daily rows."""
from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo
import html, math, re

TZ=ZoneInfo('Europe/Amsterdam')
DAYS='ma di wo do vr za zo'.split()
MONTHS='januari februari maart april mei juni juli augustus september oktober november december'.split()
MODEL_NAMES={'harmonie':'HARMONIE NL','icon_d2':'ICON-D2','arome':'AROME','icon':'ICON-EU','arpege':'ARPEGE',
             'ecmwf':'ECMWF IFS','gfs':'GFS','aifs':'ECMWF AIFS','gem':'GEM','ec_ens_p50':'ECMWF ENS P50','gefs_p50':'GEFS P50'}
def num(x):
    return float(x) if type(x) in (int,float) and math.isfinite(x) else None

def whole(x):
    return '—' if num(x) is None else str(math.floor(x+.5))

def mm(x):
    if num(x) is None:return '—'
    return ('0' if x==0 else f'{x:.1f}'.replace('.',','))+' mm'

def date_label(d):
    dt=date.fromisoformat(d)
    return f'{DAYS[dt.weekday()]} {dt.day} {MONTHS[dt.month-1]}'

def e(x):return html.escape(str(x),quote=True)

def details(data):
    if data.get('source')!='app' or data.get('place','').strip().casefold()!='houten':
        return {}
    raw=data.get('localDetails')
    if not isinstance(raw,dict):return {}
    dates=raw.get('dates')
    if not isinstance(dates,list) or not dates or len(dates)>5 or dates[0]!=data.get('firstForecastDate'):
        return {}
    try:
        if [date.fromisoformat(d) for d in dates]!=[date.fromisoformat(dates[0])+timedelta(days=i) for i in range(len(dates))]:
            return {}
    except (TypeError,ValueError):return {}
    return raw

def bft(kmh):
    return next((i for i,x in enumerate((1,6,12,20,29,39,50,62,75,89,103,118)) if kmh<x),12)

def direction(values):
    a=sum(math.sin(math.radians(v)) for v in values)
    b=sum(math.cos(math.radians(v)) for v in values)
    if math.hypot(a,b)<.15*len(values):return 'variabel'
    return ('N','NO','O','ZO','Z','ZW','W','NW')[int((math.degrees(math.atan2(a,b))%360+22.5)//45)%8]

def period_stats(rows, day, start, end):
    d=date.fromisoformat(day)
    a=datetime.combine(d,time(start),tzinfo=TZ)
    b=datetime.combine(d+timedelta(days=1),time(0),tzinfo=TZ) if end==24 else datetime.combine(d,time(end),tzinfo=TZ)
    # No calendar-day sum on ambiguous/incomplete DST intervals.
    if (b.astimezone(timezone.utc)-a.astimezone(timezone.utc)).total_seconds()!=(end-start)*3600:
        return None
    selected=[]
    for r in rows:
        t=r.get('time','')
        if not isinstance(t,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:00(?::00)?',t) or t[:10]!=day:
            continue
        hour=int(t[11:13])
        if start<=hour<end:selected.append(r)
    if len(selected)!=end-start or sorted(int(r['time'][11:13]) for r in selected)!=list(range(start,end)):
        return None
    # Open-Meteo precipitation/gust values belong to the preceding hour.
    # Temperature/cloud/mean wind use the six timestamps in the interval.
    ends=[(datetime.combine(d,time(0))+timedelta(hours=h)).isoformat(timespec='minutes') for h in range(start+1,end+1)]
    end_rows=[r for r in rows if isinstance(r.get('time'),str) and r['time'][:16] in ends]
    complete_ends=sorted(r['time'][:16] for r in end_rows)==ends
    def series(k,lower=None,upper=None,previous_hour=False):
        if previous_hour and not complete_ends:return None
        vals=[num(r.get(k)) for r in (end_rows if previous_hour else selected)]
        if not all(v is not None and (lower is None or v>=lower) and (upper is None or v<=upper) for v in vals):
            return None
        return vals
    t=series('temperature_2m')
    pr=series('precipitation',0,previous_hour=True)
    cloud=series('cloud_cover',0,100)
    wind=series('wind_speed_10m',0)
    deg=series('wind_direction_10m',0,360)
    gust=series('wind_gusts_10m',0,previous_hour=True)
    if not t:return None
    rain=sum(pr) if pr is not None else None
    c=sum(cloud)/len(cloud) if cloud is not None else None
    if rain is not None and rain>=.1:icon='🌧️' if rain>=1 else '🌦️'
    elif rain is None or c is None:icon='—'
    elif start==0:icon='🌙' if c<60 else '☁️'
    else:icon='☀️' if c<=20 else '🌤️' if c<40 else '⛅' if c<60 else '🌥️' if c<80 else '☁️'
    w=sum(wind)/len(wind) if wind is not None else None
    return {'icon':icon,'lo':min(t),'hi':max(t),'rain':rain,'bft':bft(w) if w is not None else None,
            'direction':direction(deg) if deg and w is not None and w>=1 else '',
            'gust':max(gust) if gust is not None else None}

def daypart_cell(label,hours,stats):
    sty='background:#eaf3fa;border:1px solid #d5e4ef;padding:8px;text-align:center;vertical-align:top;width:50%;'
    s=f'<td style="{sty}"><strong>{label}</strong> <small>{hours} uur</small>'
    if not stats:return s+'<p><small>Geen volledige uurdata</small></p></td>'
    lo,hi=whole(stats['lo']),whole(stats['hi'])
    temp=f'{lo}°' if lo==hi else f'{lo}–{hi}°'
    wind='—' if stats['bft'] is None else (stats['direction']+' ' if stats['direction'] else '')+str(stats['bft'])+' Bft'
    s+=f'<p style="margin:5px 0"><strong>{stats["icon"]} {temp}</strong></p><small>💧 {mm(stats["rain"])} · 💨 {wind}</small>'
    if stats['gust'] is not None and stats['gust']>=40:
        s+=f'<p style="margin:4px 0"><small>Windstoten {whole(stats["gust"])} km/u</small></p>'
    return s+'</td>'

def render_dayparts(data):
    raw=details(data);rows=raw.get('hourly',[])
    if not isinstance(rows,list) or not rows:return ''
    days=[]
    for day in raw['dates'][:2]:
        periods=[period_stats(rows,day,a,b) for a,b in [(0,6),(6,12),(12,18),(18,24)]]
        if any(periods):days.append((day,periods))
    if not days:return ''
    out='<h2>Weer per dagdeel · Randstad</h2><p><small>Lokale uurverwachting voor één referentiepunt in de Randstad.</small></p>'
    for day,ps in days:
        out+=f'<h3>{e(date_label(day))}</h3><figure class="wp-block-table"><table style="width:100%;border-collapse:separate;border-spacing:4px"><tbody>'
        cells=[daypart_cell(label,hours,st) for label,hours,st in zip(('Nacht','Ochtend','Middag','Avond'),('00–06','06–12','12–18','18–24'),ps)]
        out+='<tr>'+cells[0]+cells[1]+'</tr><tr>'+cells[2]+cells[3]+'</tr></tbody></table></figure>'
    return out+'<p><small>Uurverwachting Open-Meteo (lokale uurbron, niet de gewogen dagmodelmix). Temperatuurbereik, neerslagsom en gemiddelde wind per dagdeel; geen waarnemingen.</small></p>'

def model_values(series,dates):
    vals=series.get('values',[])
    if not isinstance(vals,list):return [{} for _ in dates]
    by={v.get('date'):v for v in vals if isinstance(v,dict)}
    return [by.get(d,{}) for d in dates]

def value_cell(value,anchor=False,central=False):
    tx,tn,rain=(num(value.get(k)) for k in ('max','min','rain'))
    if tx is None and tn is None and rain is None:return '<td>—</td>'
    temp=(whole(tx)+'°' if tx is not None else '—')+'/'+(whole(tn)+'°' if tn is not None else '—')
    marker='' if central or value.get('used') is True else '*'
    extra='' if anchor else f'<br><small>{mm(rain)}</small>'
    return f'<td style="white-space:nowrap;vertical-align:top"><strong>{temp}{marker}</strong>{extra}</td>'

def render_models(data):
    raw=details(data)
    if not raw:return ''
    dates=raw['dates']
    models=raw.get('models')
    if not isinstance(models,list):return ''
    models=[m for m in models if isinstance(m,dict) and isinstance(m.get('key'),str)]
    # At least two distinct model sources provide usable actual values.
    values={m['key']:model_values(m,dates) for m in models}
    if sum(any(num(v.get('max')) is not None for v in vs) for vs in values.values())<2:return ''
    spreads=[]
    for i,d in enumerate(dates):
        vs=[(num(values[m['key']][i].get('max')),MODEL_NAMES.get(m['key'],m.get('name',m['key']))) for m in models if values[m['key']][i].get('used') is True]
        vs=[(v,n) for v,n in vs if v is not None]
        if len(vs)>=2:
            low=min(vs);high=max(vs)
            spreads.append((high[0]-low[0],d,low,high))
    text=''
    if spreads:
        delta,day,low,high=max(spreads,key=lambda t:t[0])
        text=f'<p><strong>Grootste TX-spreiding:</strong> {delta:.1f}'.replace('.',',')+f' °C op {e(date_label(day))} ({e(low[1])} {whole(low[0])}°, {e(high[1])} {whole(high[0])}°).</p>'
    if 'ecmwf' in values and 'gfs' in values:
        comp=[]
        for i,d in enumerate(dates):
            a,b=values['ecmwf'][i],values['gfs'][i]
            x,y=num(a.get('max')),num(b.get('max'))
            if x is not None and y is not None:
                comp.append((abs(x-y),d,x,y,num(a.get('rain')),num(b.get('rain'))))
        if comp:
            delta,day,x,y,r1,r2=max(comp,key=lambda t:t[0])
            text+='<p><strong>ECMWF IFS vs. GFS:</strong> grootste TX-verschil '+f'{delta:.1f}'.replace('.',',')+f' °C op {e(date_label(day))} (EC {whole(x)}°, GFS {whole(y)}°).</p>'
        rain_pairs=[v for v in comp if v[4] is not None and v[5] is not None]
        if rain_pairs:
            _,day,_,_,r1,r2=max(rain_pairs,key=lambda t:abs(t[4]-t[5]))
            text+=f'<p><small>Grootste neerslagverschil EC/GFS: {e(date_label(day))} · {mm(r1)} / {mm(r2)}.</small></p>'
    out='<h2>Modelmix en verschillen · Randstad</h2><p><small>Modelverwachtingen voor één lokaal referentiepunt in de Randstad.</small></p>'+text
    out+='<!-- wp:details -->\n<details class="wp-block-details"><summary>Bekijk alle modellen (maximaal 5 dagen)</summary>\n'
    out+='<p><small>Per dag: maximum/minimum en neerslagsom. * Wel data, maar niet opgenomen in de mix; — geen bruikbare dagdata. ENS P50 telt alleen mee voor temperatuur.</small></p>'
    out+='<figure class="wp-block-table is-style-stripes"><table style="font-size:0.85em"><thead><tr><th>Model</th>'+''.join('<th>'+e(date_label(d))+'</th>' for d in dates)+'</tr></thead><tbody>'
    mix=model_values({'values':raw.get('mix',[])},dates)
    out+='<tr style="background:#e2f1f8"><th>Ricoweer mix</th>'+''.join(value_cell(v,central=True) for v in mix)+'</tr>'
    for m in models:
        key=m['key'];name=MODEL_NAMES.get(key,m.get('name',key))
        out+='<tr><th>'+e(name)+'</th>'+''.join(value_cell(v,anchor=m.get('kind')=='temperatuuranker') for v in values[key])+'</tr>'
    out+='</tbody></table></figure><p><small>Mixwaarden zijn direct overgenomen uit de actieve Ricoweer-modelmix; geen nieuwe berekening of gelijke gewichten aangenomen. Modelbeschikbaarheid kan per dag verschillen.</small></p></details>\n<!-- /wp:details -->'
    return out

