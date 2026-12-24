"""Maak PNG's van de Weerkaart Nederland uit de app, met de zojuist gevalideerde scan.

Er gaan geen verzoeken naar Open-Meteo: de scan wordt uit het bestand van deze
run in een aparte browser gezet. Mislukt dit, dan blijven de bestaande kaarten staan.
"""
import asyncio
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

APP = os.environ.get('RICO_APP_URL', 'https://dcschroder-alt.github.io/Regioweer/index.html')
SCAN = Path(os.environ.get('SCAN_CACHE_PATH', '.cache/rico_national_scan.json'))
SCAN_KEY = 'rico-national-scan-v75-35punten'

TEKEN_JS = r"""async ({pack, dag}) => {
  if (typeof ricoRenderMap !== 'function' || typeof ricoFitMap !== 'function') throw Error('App heeft de nieuwe weerkaart nog niet');
  renderNationalScanData(pack.days, pack.models || [], true);
  document.getElementById('ricomapType').value = 'sky';
  document.getElementById('ricomapDay').value = dag;
  await ricoRenderMap();
  for (let d = document.getElementById('ricoMapSection')?.closest('details'); d; d = d.parentElement?.closest('details')) d.open = true;
  const el = document.getElementById('ricomapCanvas');
  el.style.cssText += ';width:440px!important;height:590px!important;max-height:none!important;border-radius:0!important';
  ricoLeafletMap.zoomControl?.remove();
  // Op een telefoon wordt de afbeelding verkleind; daarom grotere cijfers en symbolen.
  if (!document.getElementById('rmExportStijl')) { const st = document.createElement('style'); st.id = 'rmExportStijl';
    st.textContent = '#ricomapCanvas .rmVal{font-size:18px!important;height:32px!important;padding:0 6px!important}#ricomapCanvas .rmVal i{font-size:19px!important}'; document.head.appendChild(st); }
  await new Promise(r => setTimeout(r, 300));
  ricoFitMap(); ricoLeafletMap.panBy([0, -26], {animate: false}); ricoDrawMapMarkers();
  let kop = document.getElementById('rmExportKop');
  if (!kop) { kop = document.createElement('div'); kop.id = 'rmExportKop'; el.appendChild(kop); }
  kop.style.cssText = 'position:absolute;left:10px;top:10px;z-index:900;background:#ffffffeb;color:#12324a;border-radius:10px;padding:7px 11px;font:800 17px/1.25 system-ui,sans-serif;box-shadow:0 1px 6px #0b2a4233';
  const datum = new Date(dag + 'T12:00:00').toLocaleDateString('nl-NL', {weekday: 'long', day: 'numeric', month: 'long'});
  kop.innerHTML = '';
  kop.append(datum.charAt(0).toUpperCase() + datum.slice(1));
  const sub = document.createElement('div'); sub.textContent = 'Weerbeeld en maximumtemperatuur';
  sub.style.cssText = 'font:600 12px/1.3 system-ui,sans-serif;color:#46606f'; kop.append(sub);
  const eind = Date.now() + 9000;
  const tegels = () => [...el.querySelectorAll('.leaflet-tile')];
  while (Date.now() < eind && (!tegels().length || tegels().some(t => !t.complete))) await new Promise(r => setTimeout(r, 200));
  await new Promise(r => setTimeout(r, 500));
  return {dag: ricoMapDate, plaatsen: el.querySelectorAll('.rmPin').length, ondergrond: tegels().filter(t => t.naturalWidth > 1).length};
}"""


async def teken(context, uit, dagen, pack, app=APP):
    async def stop(route):
        await route.abort()
    await context.route(lambda url: 'open-meteo.com' in url or 'knmi.nl' in url or 'weerstatistieken' in url or 'jina.ai' in url, stop)
    waarde = json.dumps(json.dumps(pack, separators=(',', ':')))
    await context.add_init_script(script=f'try{{localStorage.setItem({json.dumps(SCAN_KEY)},{waarde})}}catch(e){{}}')
    page = await context.new_page()
    await page.goto(app, wait_until='domcontentloaded', timeout=30000)
    await page.wait_for_timeout(2500)
    klaar = {}
    for naam, dag in dagen.items():
        info = await page.evaluate(TEKEN_JS, {'pack': pack, 'dag': dag})
        if info['dag'] != dag or info['plaatsen'] < 12 or info['ondergrond'] < 4:
            raise ValueError(f'Weerkaart onvolledig: {info}')
        doel = uit / f'kaart-{naam}.png'
        await page.locator('#ricomapCanvas').screenshot(path=str(doel), type='png', animations='disabled', timeout=8000)
        if doel.stat().st_size < 40000:
            doel.unlink()
            raise ValueError('Weerkaart-PNG lijkt leeg')
        klaar[f'kaart_{naam}'] = doel.name
        print(f'Weerkaart {naam} ({dag}): {info["plaatsen"]} plaatsen', flush=True)
    return klaar


async def maak(uit, manifest):
    from playwright.async_api import async_playwright
    pack = json.loads(SCAN.read_text(encoding='utf-8'))
    vandaag = datetime.now(ZoneInfo('Europe/Amsterdam')).date()
    dagen = {'morgen': (vandaag + timedelta(days=1)).isoformat(), 'overmorgen': (vandaag + timedelta(days=2)).isoformat()}
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        try:
            context = await browser.new_context(viewport={'width': 1100, 'height': 1100}, device_scale_factor=3, locale='nl-NL',
                                                timezone_id='Europe/Amsterdam', service_workers='block')
            klaar = await teken(context, uit, dagen, pack)
        finally:
            await browser.close()
    return {**manifest, 'assets': {**manifest.get('assets', {}), **klaar}, 'kaartDagen': list(dagen.values())}
