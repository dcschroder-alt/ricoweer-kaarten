"""Read-only Ricoweer app capture and WordPress HTML preview. No publishing."""
import argparse
import asyncio
import html
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

APP = 'https://dcschroder-alt.github.io/Regioweer/index.html'
BASE = 'https://dcschroder-alt.github.io/ricoweer-kaarten/'

TZ = ZoneInfo('Europe/Amsterdam')


def text_start_date(now):
    """The publication moves to the next calendar day at 17:00 NL time."""
    local = now.astimezone(TZ)
    return (local.date() + timedelta(days=int(local.hour >= 17))).isoformat()


# The app renders a usable modelmix text synchronously BEFORE fetching
# optional hourly/KNMI context. A stalled refinement must not block export.
BASE_TEXT_READY_JS = r"""() => {
  const title=document.querySelector('#weatherHeadline')?.textContent.trim() || '';
  const text=document.querySelector('#weatherText')?.textContent.trim() || '';
  const status=document.querySelector('#weatherTextUpdated')?.textContent.trim() || '';
  return title.length>0 && text.length>80 &&
    /(?:dagen.*bijgewerkt|weerbericht verfijnen)/i.test(status) &&
    document.querySelector('#place')?.value.trim().toLowerCase()==='houten' &&
    document.querySelector('#model')?.value==='mix' &&
    typeof lastRows!=='undefined' && Array.isArray(lastRows) &&
    lastRows.some(r=>Number.isFinite(r.max));
}"""

REFINED_TEXT_READY_JS = r"""() => {
  const status=document.querySelector('#weatherTextUpdated')?.textContent.trim() || '';
  return /dagen.*bijgewerkt/i.test(status);
}"""

# Some fresh sessions don't load the local forecast automatically. Use the
# app's usual load button once, only when it is idle, never during a fetch.
LOAD_NEEDED_JS = r"""() => {
  const button=document.querySelector('#load');
  const title=document.querySelector('#weatherHeadline')?.textContent.trim() || '';
  const status=document.querySelector('#status')?.textContent.trim() || '';
  const update=document.querySelector('#weatherTextUpdated')?.textContent.trim() || '';
  if (!button || button.disabled || /ophalen|zoeken|laden|opbouwen|bezig|verfijnen/i.test(status+' '+title+' '+update)) return false;
  return /^(?:nog geen weerbericht)?$/i.test(title) &&
    document.querySelector('#place')?.value.trim().toLowerCase()==='houten' &&
    document.querySelector('#model')?.value==='mix' &&
    typeof lastRows!=='undefined' && Array.isArray(lastRows) && !lastRows.length;
}"""


# Only the private export browser is affected. Reuse the app's validated
# daily rows, headline generator and refined weather text, rather than
# editing words like "Vandaag" or shifting the browser clock.
CAPTURE_TEXT_JS = r"""({firstDate, evening}) => {
  const title = document.querySelector('#weatherHeadline');
  const body = document.querySelector('#weatherText');
  const status = document.querySelector('#weatherTextUpdated');
  const place = document.querySelector('#place').value;
  const model = document.querySelector('#model').value;
  const stage = /dagen.*bijgewerkt/i.test(status.textContent.trim()) ? 'verfijnd' : 'basis';
  const read = () => ({title:title.textContent.trim(),text:body.textContent.trim(),
    place,model,appStatus:status.textContent.trim(),firstForecastDate:firstDate,
    lastForecastDate:rows.at(-1).date,captureStage:stage});
  if (typeof forecastStartDate !== 'function' ||
      typeof lastRows === 'undefined' || !Array.isArray(lastRows) ||
      typeof forecastHorizon !== 'function') {
    throw Error('Startdatum van de apptekst niet verifieerbaar');
  }
  const rows = lastRows.filter(r => r.date >= firstDate).slice(0,forecastHorizon());
  if (!rows.length || rows[0].date !== firstDate || !Number.isFinite(rows[0].max)) {
    throw Error('Actuele startdag ontbreekt in de lokale modelmix: '+firstDate);
  }
  // Keep the text actually displayed in the app if its first day is
  // already correct, even if background enhancement is still pending.
  // Between 17:00 and 18:00 the older app may still start today; rebuild
  // from real tomorrow rows instead of accepting or renaming today's text.
  const lead = typeof relativeForecastLead === 'function' ? relativeForecastLead(firstDate) : null;
  if (forecastStartDate()===firstDate && lead &&
      body.textContent.trim().toLowerCase().startsWith(lead.toLowerCase()+' ')) {
    return read();
  }
  if (typeof buildMultiDayWeatherText !== 'function' ||
      typeof buildWeatherHeadline !== 'function') {
    throw Error('Weertekstgenerator ontbreekt');
  }
  const originalStart = forecastStartDate;
  let text, headline;
  try {
    // Synchronous override: only these two text-generation calls use it.
    // No refresh, simulated time, new network requests or model changes.
    forecastStartDate = () => firstDate;
    const context = typeof narrativeContextCache === 'undefined' ? null : narrativeContextCache;
    try { text = buildMultiDayWeatherText(context); }
    catch (e) { console.warn('Uitgebreide avondtekst niet beschikbaar',e); }
    if (!text && typeof fallbackWeatherText === 'function') text=fallbackWeatherText(rows);
    headline=buildWeatherHeadline(rows);
  } finally {
    forecastStartDate = originalStart;
  }
  if (typeof text!=='string' || text.trim().length<80 ||
      typeof headline!=='string' || !headline.trim()) {
    throw Error('Onvolledige weertekst vanaf '+firstDate);
  }
  return {title:headline.trim(),text:text.trim(),place,model,
    appStatus:rows.length+' dagen · '+status.textContent.trim().replace(/^.*?bijgewerkt\s*/,'bijgewerkt '),
    firstForecastDate:firstDate,lastForecastDate:rows.at(-1).date,captureStage:stage};
}"""

# De landelijke scan (35 plaatsen, 8 modellen) is vlak hiervoor al gedaan voor
# de kaarten en is niet nodig voor de tekst van Houten. Nogmaals ophalen vanaf
# hetzelfde adres kan de limiet van Open-Meteo overschrijden.
MULTI_LOCATION = re.compile(r'open-meteo\.com/.*[?&]latitude=[^&]*(?:,|%2C)', re.I)


async def block_national_scan(page):
    async def stop(route):
        await route.abort()
    await page.route(MULTI_LOCATION, stop)


async def capture_page(page):
    limited = []
    page.on('response', lambda r: limited.append(r.url.split('?')[0]) if r.status == 429 else None)
    try:
        return await _capture_page(page)
    except Exception:
        try:
            print('Diagnose app:', json.dumps(await page.evaluate(
                "()=>({status:document.querySelector('#status')?.textContent||'',"
                "kop:document.querySelector('#weatherHeadline')?.textContent||'',"
                "tekst:document.querySelector('#weatherTextUpdated')?.textContent||''})"), ensure_ascii=False), flush=True)
            print(f'Aantal antwoorden met limiet (HTTP 429): {len(limited)}', flush=True)
        except Exception:
            pass
        raise


async def _capture_page(page):
    from playwright.async_api import TimeoutError as PlaywrightTimeout
    # Short startup grace. If auto-load was not started, request the core
    # modelmix through the app UI, not via a second model-data endpoint.
    try:
        await page.wait_for_function(BASE_TEXT_READY_JS, timeout=10000)
    except PlaywrightTimeout:
        if await page.evaluate(LOAD_NEEDED_JS):
            print('Lokale app staat stil; start Gegevens ophalen eenmalig.', flush=True)
            await page.locator('#load').click(timeout=5000)
        await page.wait_for_function(BASE_TEXT_READY_JS, timeout=105000)
    print('Lokale basisweertekst is beschikbaar.', flush=True)
    # Give the refinement a short chance, but keep the real local forecast
    # when climate/hour context or another optional app feature hangs.
    try:
        await page.wait_for_function(REFINED_TEXT_READY_JS, timeout=20000)
    except PlaywrightTimeout:
        print('Extra appverfijning nog bezig; gebruik lokale basisweertekst.', flush=True)
    # Verify again, since the app can refresh its data asynchronously.
    await page.wait_for_function(BASE_TEXT_READY_JS, timeout=3000)
    now = datetime.now(TZ)
    result = await page.evaluate(CAPTURE_TEXT_JS, {
        'firstDate': text_start_date(now), 'evening': now.hour >= 17,
    })
    print(f"Lokale weertekst: {result.get('captureStage')} · vanaf {result.get('firstForecastDate')}", flush=True)
    return result


# Optional, read-only snapshot of data the app already acquired. No
# independent daily model calculations or assumptions about included models.
APP_DETAILS_JS = r"""({firstDate})=>{
  const out={dates:[],mix:[],models:[]};
  const fin=v=>Number.isFinite(v)?v:null;
  if(typeof lastRows==='undefined'||!Array.isArray(lastRows))return out;
  const usable=lastRows.filter(r=>r.date>=firstDate).slice(0,5);
  if(!usable.length||usable[0].date!==firstDate)return out;
  out.dates=usable.map(r=>r.date);
  out.mix=usable.map(r=>({date:r.date,max:fin(r.max),min:fin(r.min),rain:fin(r.precip),used:true}));
  const keys=typeof CORE_MIX_MODELS!=='undefined'&&Array.isArray(CORE_MIX_MODELS)?CORE_MIX_MODELS:
    [...new Set(usable.flatMap(r=>Array.isArray(r.modelKeys)?r.modelKeys:[]))];
  const series=typeof lastMixData!=='undefined'&&lastMixData?lastMixData:{};
  for(const key of keys){
    const rows=Array.isArray(series[key])?series[key]:[];
    const name=typeof MODELS!=='undefined'?MODELS[key]?.name||key:key;
    const values=usable.map(r=>{
      const v=rows.find(x=>x.date===r.date);
      const used=Array.isArray(r.modelKeys)&&r.modelKeys.includes(key);
      // Only a complete future day, or a day actually included by the app.
      if(!v||(!used&&v.complete!==true))return {date:r.date,used:false,max:null,min:null,rain:null};
      return {date:r.date,used,max:fin(v.max),min:fin(v.min),rain:fin(v.precip)};
    });
    out.models.push({key,name,values,kind:'deterministisch'});
  }
  const anchors=typeof lastEnsembleTempAnchors!=='undefined'&&lastEnsembleTempAnchors?lastEnsembleTempAnchors:{};
  for(const [key,name] of [['ec_ens_p50','ECMWF ENS P50'],['gefs_p50','GEFS P50']]){
    const values=usable.map(r=>{
      const v=(Array.isArray(anchors[r.date])?anchors[r.date]:[]).find(a=>a.key===key);
      const used=!!v&&Array.isArray(r.ensembleKeys)&&r.ensembleKeys.includes(key);
      return {date:r.date,used,max:fin(v?.tx),min:fin(v?.tn),rain:null};
    });
    out.models.push({key,name,values,kind:'temperatuuranker'});
  }
  // Wind, mist en de normale maximumtemperatuur voor het weerbericht op de site.
  // De normaal is over zeven dagen gemiddeld, anders springt hij per dag.
  try{
    out.dagen=lastRows.filter(r=>r.date>=firstDate).slice(0,15).map(r=>{
      let som=0,n=0;
      if(typeof forecastNormalTx==='function')for(let k=-3;k<=3;k++){
        const v=forecastNormalTx(new Date(Date.parse(r.date+'T12:00:00Z')+k*86400000).toISOString().slice(0,10));
        if(Number.isFinite(v)){som+=v;n++}
      }
      const c=typeof narrativeContextCache!=='undefined'&&narrativeContextCache&&typeof contextDay==='function'?contextDay(narrativeContextCache,r.date):null;
      const codes=Array.isArray(r.dayCodes)?r.dayCodes.filter(Number.isFinite):[];
      return {date:r.date,max:fin(r.max),min:fin(r.min),txHoog:fin(r.txHigh),txLaag:fin(r.txLow),tnHoog:fin(r.tnHigh),tnLaag:fin(r.tnLow),normaal:n?som/n:null,wind:fin(c?.wind)??fin(r.wind),dir:fin(c?.dir)??fin(r.windDir),
        mist:typeof strictMistSignal==='function'?strictMistSignal(r.date)===true:false,
        onweer:codes.length>=6?codes.filter(v=>v>=95).length/codes.length:0};
    });
  }catch(e){out.dagen=[]}
  return out;
}"""

# The app's smart hourly source is Open-Meteo's local best-match forecast,
# not the daily weighted modelmix. Never label it as that mix.
APP_HOURLY_JS = r"""async ({dates})=>{
  const selected=dates.slice(0,2),want=new Set(selected);
  if(!want.size)return [];
  const endDate=new Date(Date.parse(selected[selected.length-1]+'T12:00:00Z')+86400000).toISOString().slice(0,10);
  const endTime=endDate+'T00:00';
  let data=typeof smartHourlyCache==='undefined'?null:smartHourlyCache;
  const valid=j=>j?.hourly?.time?.some(t=>want.has(String(t).slice(0,10)));
  // Reuse existing hour data, or one bounded call via the app's own cache
  // and rate-limit checks. A timeout only drops this optional section.
  if(!valid(data)&&typeof fetchSmartHourly==='function'){
    try{data=await Promise.race([fetchSmartHourly(),new Promise(resolve=>setTimeout(()=>resolve(null),5000))]);}
    catch(e){return [];}
  }
  if(!valid(data))return [];
  const h=data.hourly,keys=['temperature_2m','precipitation','cloud_cover','wind_speed_10m','wind_gusts_10m','wind_direction_10m'];
  return h.time.flatMap((time,i)=>{
    if(!want.has(String(time).slice(0,10))&&String(time).slice(0,16)!==endTime)return [];
    return [{time:String(time),...Object.fromEntries(keys.map(k=>[k,Number.isFinite(h[k]?.[i])?h[k][i]:null]))}];
  });
}"""

async def enrich_app_details(page, data):
    try:
        extra=await asyncio.wait_for(page.evaluate(APP_DETAILS_JS, {'firstDate':data['firstForecastDate']}),timeout=2)
        if isinstance(extra,dict) and extra.get('dates'):
            data['localDetails']=extra
            print('Lokale modelvergelijking beschikbaar.',flush=True)
    except Exception as exc:
        print(f'::warning::Modelvergelijking overgeslagen: {type(exc).__name__}',flush=True)
    try:
        dates=data.get('localDetails',{}).get('dates',[])
        if dates:
            hour=await asyncio.wait_for(page.evaluate(APP_HOURLY_JS,{'dates':dates}),timeout=6)
            if isinstance(hour,list) and hour:
                data['localDetails']['hourly']=hour
                print('Lokale dagdeelgegevens beschikbaar.',flush=True)
    except Exception as exc:
        print(f'::warning::Dagdeelgegevens overgeslagen: {type(exc).__name__}',flush=True)
    return data


async def capture(url):
    from playwright.async_api import async_playwright
    started=asyncio.get_running_loop().time()
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        try:
            page = await browser.new_page(timezone_id='Europe/Amsterdam', locale='nl-NL')
            await block_national_scan(page)
            await page.goto(url, wait_until='domcontentloaded', timeout=45000)
            data = await capture_page(page)
            # Optional details must never exhaust the outer 215 s text budget.
            budget=min(8,198-(asyncio.get_running_loop().time()-started))
            if budget>0:
                try:
                    await asyncio.wait_for(enrich_app_details(page,data),timeout=budget)
                except asyncio.TimeoutError:
                    print('::warning::Optionele details afgebroken; apptekst behouden.',flush=True)
            return data
        finally:
            await browser.close()

def render(data):
    if not data.get('title') or len(data.get('text',''))<80:
        raise ValueError('Geen volledig weerbericht')
    e=html.escape
    paragraphs=''.join('<p>'+e(x.strip())+'</p>' for x in data['text'].split('\n') if x.strip())
    return '<h2>'+e(data['title'])+'</h2><p><small>Appverwachting voor '+e(data['place'])+' | '+e(data['appStatus'])+' | '+e(data['capturedAt'])+'</small></p>'+paragraphs+''.join('<h2>'+title+'</h2><p><img src="'+BASE+filename+'" alt="'+title+'" style="max-width:100%;height:auto"></p>' for title,filename in [('Randstad - 7 dagen, Nederland, pluimen en EC46','randstad-10dagen.png')])

async def main():
    parser=argparse.ArgumentParser();parser.add_argument('--url',default=APP);parser.add_argument('--out',type=Path,default=Path('preview'));args=parser.parse_args()
    data=await capture(args.url)
    if data['place'].strip().casefold()!='houten' or data['model']!='mix':
        raise ValueError('Onverwachte plaats of model; geen export')
    data['capturedAt']=datetime.now(ZoneInfo('Europe/Amsterdam')).isoformat(timespec='minutes')
    fragment=render(data);args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'apptekst.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    (args.out/'wordpress-fragment.html').write_text(fragment,encoding='utf-8')
    (args.out/'voorbeeld.html').write_text('<!doctype html><html lang="nl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ricoweer test</title><body style="max-width:850px;margin:20px auto;padding:12px;font:17px system-ui">'+fragment+'</body></html>',encoding='utf-8')

if __name__=='__main__': asyncio.run(main())
