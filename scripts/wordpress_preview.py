"""Read-only Ricoweer app capture and WordPress HTML preview. No publishing."""
import argparse
import asyncio
import html
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

APP = 'https://dcschroder-alt.github.io/Regioweer/index.html'
BASE = 'https://dcschroder-alt.github.io/ricoweer-kaarten/'

async def capture(url):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        try:
            page = await browser.new_page(timezone_id='Europe/Amsterdam', locale='nl-NL')
            # The app starts in power-saving mode: opening it does not fetch forecasts.
            page.on('pageerror', lambda error: print(f'App JS: {error}', flush=True))
            await page.add_init_script("""() => {
              localStorage.setItem('regioweer-place', JSON.stringify({name:'Houten',lat:52.019260,lon:5.172830,info:'Houten'}));
            }""")
            await page.goto(url, wait_until='domcontentloaded', timeout=30000)
            await page.wait_for_function("() => typeof document.querySelector('#load')?.onclick === 'function'", timeout=15000)
            await page.evaluate("""() => {
              document.querySelector('#place').value='Houten';
              document.querySelector('#model').value='mix';
              document.querySelector('#run').value='auto';
              document.querySelector('#load').click();
            }""")
            print('Ricoweer: modelmix expliciet gestart voor Houten', flush=True)
            try:
                await page.wait_for_function('''() => {
              const u=document.querySelector('#weatherTextUpdated');
              const b=document.querySelector('#weatherText');
              return u && /dagen.*bijgewerkt/.test(u.textContent) && b && b.textContent.trim().length>80;
            }''', timeout=200000)
            except Exception:
                print('Appstatus:', await page.evaluate("() => Object.fromEntries(['status','placeInfo','weatherTextUpdated','weatherHeadline'].map(id=>[id,document.getElementById(id)?.textContent]))"), flush=True)
                raise
            return await page.evaluate('''() => ({title:document.querySelector('#weatherHeadline').textContent.trim(),text:document.querySelector('#weatherText').textContent.trim(),place:document.querySelector('#place').value,model:document.querySelector('#model').value,appStatus:document.querySelector('#weatherTextUpdated').textContent.trim()})''')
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
