"""Read-only Ricoweer app capture and WordPress HTML preview. No publishing."""
import argparse
import asyncio
import html
import json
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
    captureStage:stage});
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
    firstForecastDate:firstDate,captureStage:stage};
}"""

async def capture_page(page):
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


async def capture(url):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        try:
            page = await browser.new_page(timezone_id='Europe/Amsterdam', locale='nl-NL')
            await page.goto(url, wait_until='domcontentloaded', timeout=45000)
            return await capture_page(page)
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
