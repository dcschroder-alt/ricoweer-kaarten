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


# Only the private export browser is affected. Reuse the app's validated
# daily rows, headline generator and refined weather text, rather than
# editing words like "Vandaag" or shifting the browser clock.
CAPTURE_TEXT_JS = r"""({firstDate, evening}) => {
  const title = document.querySelector('#weatherHeadline');
  const body = document.querySelector('#weatherText');
  const status = document.querySelector('#weatherTextUpdated');
  const place = document.querySelector('#place').value;
  const model = document.querySelector('#model').value;
  const read = () => ({title:title.textContent.trim(),text:body.textContent.trim(),
    place,model,appStatus:status.textContent.trim(),firstForecastDate:firstDate});
  if (typeof forecastStartDate !== 'function' ||
      typeof lastRows === 'undefined' || !Array.isArray(lastRows) ||
      typeof forecastHorizon !== 'function') {
    throw Error('Startdatum van de apptekst niet verifieerbaar');
  }
  const rows = lastRows.filter(r => r.date >= firstDate).slice(0,forecastHorizon());
  if (!rows.length || rows[0].date !== firstDate || !Number.isFinite(rows[0].max)) {
    throw Error('Actuele startdag ontbreekt in de lokale modelmix: '+firstDate);
  }
  // In the morning retain exactly the original rendered app text if it
  // is already written for the intended start date.
  if (!evening && forecastStartDate() === firstDate) return read();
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
    firstForecastDate:firstDate};
}"""

async def capture(url):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        try:
            page = await browser.new_page(timezone_id='Europe/Amsterdam', locale='nl-NL')
            await page.goto(url, wait_until='domcontentloaded', timeout=60000)
            await page.wait_for_function('''() => {
              const u=document.querySelector('#weatherTextUpdated');
              const b=document.querySelector('#weatherText');
              return u && /dagen.*bijgewerkt/.test(u.textContent) && b && b.textContent.trim().length>80;
            }''', timeout=240000)
            now = datetime.now(TZ)
            first_date = text_start_date(now)
            return await page.evaluate(CAPTURE_TEXT_JS, {
                'firstDate': first_date, 'evening': now.hour >= 17,
            })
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
