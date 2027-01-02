#!/usr/bin/env python3
"""Publiceer twee PNG's vanuit Ricoweer's bestaande dagelijkse modelmix.

Deze exporter opent de bestaande publieke kaartpagina in een headless browser.
Er wordt GEEN nieuwe meteorologische berekening uitgevoerd en uurdata vervangt
NOOIT de dagminimum/-maximumtemperatuur. Bij ontbrekende data/kaarttegels faalt
het script voordat GitHub Pages de twee bestaande PNG's kan vervangen.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

SOURCE = os.environ.get("SOURCE_MAP_URL", "https://dcschroder-alt.github.io/Regioweer/weerkaart.html")
OUT = Path(os.environ.get("OUTPUT_DIR", "public")).resolve()
SCAN_KEY = "rico-national-scan-v75-35punten"
MIN_POINTS = 12
MAX_AGE_MS = 4 * 60 * 60 * 1000
MAX_WAIT_MS = int(os.environ.get("MAX_WAIT_MS", "110000"))
RETRY_WAIT_MS = int(os.environ.get("RETRY_WAIT_MS", "70000"))
SCAN_CACHE_PATH = Path(os.environ.get('SCAN_CACHE_PATH', '.cache/rico_national_scan.json'))

EXPORT_CSS = """
#ricoLiveShell {max-width:1060px!important; padding:12px 10px!important}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherGrid {
 display:grid!important; grid-template-columns:minmax(0,1fr)!important;
 width:100%!important; max-width:1000px!important; margin:0 auto!important; gap:20px!important;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherCard {
 position:relative!important; background:#e8f2f7!important;
 border:1px solid #cadfe9!important; border-radius:16px!important;
 box-shadow:none!important; overflow:hidden!important;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherMap {
 height:1030px!important; max-height:none!important; min-height:1030px!important; width:100%!important;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherTitle {
 display:flex!important; justify-content:space-between!important;
 padding:16px 20px!important; background:#e7f3fb!important;
 color:#064b71!important; font-size:27px!important; line-height:1.3!important;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherTitle span:last-child {display:none!important}
/* Alleen de gepubliceerde PNG's: kaartlabels leesbaar bij verkleinen in WordPress.
   De live Ricoweer-app, datamodellen en de kaartselectie veranderen niet. */
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherPin.rico82Pin {
 width:98px!important; height:98px!important; margin-left:-8px!important;
 transform:translateY(-8px); overflow:visible!important;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherPin.rico82Pin .ricoWeatherSymbol {
 display:flex!important; flex:0 0 48px!important; height:48px!important;
 line-height:48px!important; align-items:center!important; justify-content:center!important;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherPin.rico82Pin .ricoUnifiedWeatherSvg {
 width:49px!important; height:49px!important; max-width:none!important;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherPin.rico82Pin .ricoWeatherTemp {
 font-size:23px!important; line-height:1.08!important; font-weight:950!important;
 padding:4px 7px!important; border:2px solid white!important;
 border-radius:16px!important; gap:3px!important; flex-shrink:0!important;
 text-shadow:0 0 1px #153e4b22;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherPin.rico82Pin .ricoWeatherTemp .ricoSep {
 font-size:18px!important;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherPin.rico82Pin .ricoDailyWind {
 font-size:15px!important; line-height:20px!important; padding:3px 7px!important;
 margin-top:3px!important; max-width:none!important; flex-shrink:0!important;
 border-radius:12px!important;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherPin.rico82Pin .ricoDailyWind .ricoWeatherWindArrow {
 font-size:18px!important;
}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .leaflet-control-zoom {display:none!important}
#ricoLiveShell #ricoWeatherAtlas.ricoLiveAtlas .ricoWeatherMap::after {
 content:'Kaart © OpenStreetMap-bijdragers'; position:absolute; bottom:5px; right:6px;
 z-index:10000; padding:3px 6px; color:#24435d; background:#ffffffdd;
 font:11px/1.2 system-ui,Arial,sans-serif; border-radius:4px; pointer-events:none;
}
"""

VALIDATED_JS = """({cacheKey, dates, maxAge, minPts}) => {
 const raw = localStorage.getItem(cacheKey);
 let pack;
 try { pack = JSON.parse(raw || 'null'); } catch(e) { return false; }
 if (!pack || !Array.isArray(pack.days)) return false;
 const age = Date.now() - Number(pack.savedAt || 0);
 if (age < 0 || age > maxAge || !Array.isArray(pack.models) || pack.models.length < 2) return false;
 const chosen = pack.days.filter(d => dates.includes(d.date));
 if (chosen.length !== 2 || chosen[0].date !== dates[0] || chosen[1].date !== dates[1]) return false;
 if (!chosen.every(d => (d.pts || []).filter(p => Number.isFinite(p.tx) && Number.isFinite(p.tn) &&
           Number.isFinite(p.point?.lat) && Number.isFinite(p.point?.lon)).length >= minPts)) return false;
 const cards = [...document.querySelectorAll('#ricoLiveShell #ricoWeatherAtlas .ricoWeatherGrid > .ricoWeatherCard')];
 return cards.length === 2 && cards.every(c => c.querySelectorAll('.ricoWeatherPin').length >= 8);
}"""

WIDGET_VALIDATED_JS = """({cacheKey, date, maxAge, minPts}) => {
 let pack;
 try {pack=JSON.parse(localStorage.getItem(cacheKey)||'null')} catch(e){return false}
 if(!pack||!Array.isArray(pack.models)||pack.models.length<2||!Array.isArray(pack.days))return false;
 if(Date.now()-Number(pack.savedAt||0)>maxAge)return false;
 const hm=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Amsterdam',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date());
 const [hour,minute]=hm.split(':').map(Number);
 const start=new Date(Date.parse(date+'T12:00:00Z')+(hour>=17?0:-86400000)).toISOString().slice(0,10);
 const day=pack.days.find(x=>x.date===start);
 if(!day||day.pts.filter(p=>Number.isFinite(p.tx)&&Number.isFinite(p.tn)).length<minPts)return false;
 const card=document.querySelector('#ricoLiveShell #ricoWeatherAtlas .ricoWeatherGrid > .ricoWeatherCard:first-child');
 const rows=[...document.querySelectorAll('#ricoWidgetFacts .rico5DayRow')];
 const dates=Array.from({length:10},(_,i)=>new Date(Date.parse(start+'T12:00:00Z')+i*86400000).toISOString().slice(0,10));
 return !!card&&card.querySelectorAll('.ricoWeatherPin').length>=7 &&
        rows.length===10 && rows.every((r,i)=>r.dataset.date===dates[i]) &&
        !!document.querySelector('#ricoWidgetFacts .rico5DaySummary') &&
        document.querySelector('.ricoWidgetMode')!==null;
}"""

DEBUG_JS = """key => {
 let pack; try {pack=JSON.parse(localStorage.getItem(key)||'null')}catch(e){}
 return {
  scanStatus:document.getElementById('nationalScanStatus')?.textContent?.slice(0,400),
  liveStatus:document.getElementById('ricoLiveStatus')?.textContent?.slice(0,400),
  savedAt:pack?.savedAt, models:pack?.models,
  days:pack?.days?.slice(0,5).map(x=>({date:x.date,count:x.pts?.filter(p=>Number.isFinite(p.tx)).length})),
  visibleCards:document.querySelectorAll('#ricoLiveShell #ricoWeatherAtlas .ricoWeatherCard').length,
  visiblePins:[...document.querySelectorAll('#ricoLiveShell #ricoWeatherAtlas .ricoWeatherCard')].map(x=>x.querySelectorAll('.ricoWeatherPin').length),
  widgetRows:[...document.querySelectorAll('#ricoWidgetFacts .rico5DayRow')].map(x=>x.dataset.date),
  widgetFacts:document.getElementById('ricoWidgetFacts')?.textContent?.slice(0,180)
 }
}"""

QUALITY_JS = """el => {
 const map = el.querySelector('.ricoWeatherMap');
 const loaded = [...(map?.querySelectorAll('img.leaflet-tile-loaded') || [])].filter(x=>x.complete && x.naturalWidth>0);
 const rect = map?.getBoundingClientRect();
 return {tiles: loaded.length, pins:map?.querySelectorAll('.ricoWeatherPin').length||0,
         width:Math.round(rect?.width||0),height:Math.round(rect?.height||0)};
}"""


def prior_ec46_snapshot() -> dict | None:
    """Only prior *published* EC46 source timestamp; never compare two fetches of same run."""
    from urllib.request import Request, urlopen
    from urllib.parse import urljoin
    base=os.environ.get('PUBLISHED_PAGES_URL',
        'https://dcschroder-alt.github.io/ricoweer-kaarten/').rstrip('/')+'/'
    try:
        with urlopen(Request(urljoin(base,'ec46-snapshot.json'),
                   headers={'User-Agent':'Ricoweer-EC46-compare/1.0'}),timeout=8) as r:
            raw=r.read(25000)
        pack=json.loads(raw)
        if not isinstance(pack,dict) or not isinstance(pack.get('weeks'),list):return None
        return pack
    except Exception as exc:
        print('Nog geen vorige EC46-snapshot beschikbaar:',str(exc)[:120],flush=True)
        return None


def read_scan_cache(expected_dates: list[str]) -> dict | None:
    """GitHub Actions cache is private to the repo job, never published as a Pages PNG."""
    try:
        if not SCAN_CACHE_PATH.is_file():return None
        if SCAN_CACHE_PATH.stat().st_size>12*1024*1024:return None
        pack=json.loads(SCAN_CACHE_PATH.read_text(encoding='utf-8'))
        ts=int(pack.get('savedAt') or 0)
        age=datetime.now().timestamp()*1000-ts
        if age<0 or age>MAX_AGE_MS:return None
        if len(pack.get('models',[]))<2:return None
        days={day.get('date'):day for day in pack.get('days',[]) if isinstance(day,dict)}
        for d in expected_dates:
            pts=days.get(d,{}).get('pts',[])
            if sum(1 for pt in pts if isinstance(pt,dict) and
                   isinstance(pt.get('tx'),(int,float)) and
                   isinstance(pt.get('tn'),(int,float)) and
                   isinstance(pt.get('point'),dict) and
                   isinstance(pt['point'].get('lat'),(int,float)) and
                   isinstance(pt['point'].get('lon'),(int,float)))<MIN_POINTS:return None
        print(f'Geldige scan uit workflow-cache gevonden ({age/60000:.0f} minuten oud).',flush=True)
        return pack
    except (OSError,ValueError,TypeError,AttributeError) as exc:
        print('Scan-cache niet bruikbaar:',str(exc)[:180],flush=True)
        return None


def write_scan_cache(pack: dict) -> None:
    if not pack or not isinstance(pack.get('days'),list):return
    try:
        SCAN_CACHE_PATH.parent.mkdir(parents=True,exist_ok=True)
        tmp=SCAN_CACHE_PATH.with_suffix('.tmp')
        tmp.write_text(json.dumps(pack,separators=(',',':')),encoding='utf-8')
        tmp.replace(SCAN_CACHE_PATH)
        print('Gevalideerde scan bewaard voor een volgende GitHub-run.',flush=True)
    except OSError as exc:
        print('Scan-cache niet opgeslagen (export gaat door):',exc,flush=True)


async def make_images() -> None:
    if not SOURCE.startswith("https://") and os.environ.get("ALLOW_HTTP_FOR_TEST") != "1":
        raise RuntimeError("De bronkaart moet via HTTPS beschikbaar zijn.")
    nl_today = datetime.now(ZoneInfo("Europe/Amsterdam")).date()
    expected = [(nl_today + timedelta(days=i)).isoformat() for i in (1, 2)]
    cached_scan = read_scan_cache(expected)
    print(f"Dagen voor WordPress: morgen {expected[0]}, overmorgen {expected[1]}", flush=True)
    previous_ec46 = prior_ec46_snapshot()
    errors = []
    throttled_urls = set()
    print("API-beleid: geen oude modelscan als nieuw; HTTP 429 wordt afzonderlijk gemeld.", flush=True)

    async with async_playwright() as playwright:
        browser_opts = {"headless": True, "args": ["--no-sandbox"]}
        if os.environ.get("BROWSER_EXECUTABLE"):
            browser_opts["executable_path"] = os.environ["BROWSER_EXECUTABLE"]
        browser = await playwright.chromium.launch(**browser_opts)
        try:
            context = await browser.new_context(
                viewport={"width": 1140, "height": 1400}, device_scale_factor=2,
                locale="nl-NL", timezone_id="Europe/Amsterdam", service_workers="block",
            )
            if cached_scan:
                # Seed the origin's localStorage before Ricoweer's source JS starts.
                # Page logic decides whether to use the stored scan; exporter validates again.
                from urllib.parse import urlparse
                origin = f"{urlparse(SOURCE).scheme}://{urlparse(SOURCE).netloc}"
                payload = json.dumps(cached_scan,separators=(',',':'))
                await context.add_init_script(script=(
                    "(()=>{try{if(location.origin!=="+json.dumps(origin)+")return;"
                    "localStorage.setItem("+json.dumps(SCAN_KEY)+","+json.dumps(payload)+");"
                    "}catch(e){}})();"))
            page = await context.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)) if len(errors) < 15 else None)
            page.on("requestfailed", lambda req: errors.append(f"Aanvraag mislukt: {req.url[:180]} ({req.failure})") if len(errors) < 15 else None)
            def track_response(res):
                if res.status == 429:
                    throttled_urls.add(res.url.split('?')[0])
                if res.status >= 400 and len(errors) < 15:
                    errors.append(f"HTTP {res.status}: {res.url[:180]}")
            page.on("response", track_response)
            page.set_default_timeout(25000)
            from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse
            u = urlparse(SOURCE)
            q = dict(parse_qsl(u.query))
            q["publicatie"] = str(int(datetime.now().timestamp() * 1000))
            url = urlunparse(u._replace(query=urlencode(q)))
            response = await page.goto(url, wait_until="domcontentloaded", timeout=55000)
            if not response or not response.ok:
                code = response.status if response else "geen reactie"
                raise RuntimeError(f"De publieke bronkaart is niet bereikbaar: HTTP {code}. Controleer weerkaart.html.")

            await page.add_style_tag(content=EXPORT_CSS)
            # Een scan kan tijdelijk vastlopen terwijl de pagina wel laadt.
            # Probeer dan eenmaal opnieuw in dezelfde browsersessie. De inhoudelijke
            # controles blijven ongewijzigd: nooit oude of incomplete kaarten publiceren.
            for attempt in range(2):
                try:
                    await page.wait_for_function(
                        VALIDATED_JS,
                        arg={"cacheKey": SCAN_KEY, "dates": expected, "maxAge": MAX_AGE_MS, "minPts": MIN_POINTS},
                        timeout=MAX_WAIT_MS if attempt == 0 else RETRY_WAIT_MS, polling=1500,
                    )
                    print(f"Landelijke scan compleet (poging {attempt + 1}).", flush=True)
                    break
                except PlaywrightTimeoutError as exc:
                    debug = await page.evaluate(DEBUG_JS, SCAN_KEY)
                    print(f"Landelijke scan niet compleet na poging {attempt + 1}:", json.dumps(debug, ensure_ascii=False), flush=True)
                    print("Browser- en netwerkfouten:", errors[-15:], flush=True)
                    if throttled_urls:
                        raise RuntimeError("Open-Meteo heeft aanvragen beperkt (HTTP 429). "
                                           "Nieuwe modelscan gestopt om extra verzoeken te vermijden; "
                                           "vorige GitHub Pages-publicatie blijft staan. Bronnen: " +
                                           ", ".join(sorted(throttled_urls))) from exc
                    if attempt == 1:
                        raise RuntimeError("Geen twee complete, actuele dagkaarten na twee pogingen; bestaande publicatie blijft behouden.") from exc
                    print("Herstart bronpagina voor een nieuwe modelscan...", flush=True)
                    await page.reload(wait_until="domcontentloaded", timeout=55000)
                    await page.add_style_tag(content=EXPORT_CSS)

            info = await page.evaluate(
                "key => {const p=JSON.parse(localStorage.getItem(key));return {savedAt:p.savedAt,models:p.models,dates:p.days.map(x=>x.date)};}",
                SCAN_KEY,
            )
            print("Gecontroleerde landelijke modelmix:", json.dumps(info, ensure_ascii=False), flush=True)
            validated_pack = await page.evaluate("key=>JSON.parse(localStorage.getItem(key)||'null')",SCAN_KEY)
            if validated_pack and cached_scan and validated_pack.get('savedAt') == cached_scan.get('savedAt'):
                print('Publicatie gebruikt gevalideerde cachedagscan; oorspronkelijke scantijd blijft zichtbaar.',flush=True)
            write_scan_cache(validated_pack)
            # We vergroten bij de PNG-export ook de labels, omdat WordPress
            # de 1000px brede kaart op mobiele schermen verkleint. CSS geldt
            # alleen op deze headless exportpagina, niet in Ricoweer zelf.
            # De openbare kaartpagina heeft standaard TWEE kaarten naast elkaar.
            # Op een headless browser van 1140 px worden die elk ~511 px breed.
            # Zet uitsluitend voor de PNG-export de kaartpanelen ONDER elkaar;
            # zo blijft de hoge-resolutiekaart breed genoeg zonder controles te verlagen.
            layout = await page.evaluate("""() => {
                const shell = document.querySelector('#ricoLiveShell');
                const atlas = shell?.querySelector('#ricoWeatherAtlas');
                const grid = atlas?.querySelector('.ricoWeatherGrid');
                if (!shell || !atlas || !grid) return {error:'Live kaartlayout ontbreekt'};
                const important = (el, key, value) => el.style.setProperty(key, value, 'important');
                important(shell, 'width', '1060px');
                important(shell, 'max-width', '1060px');
                important(atlas, 'width', '100%');
                important(grid, 'display', 'grid');
                important(grid, 'grid-template-columns', 'minmax(0, 1fr)');
                important(grid, 'width', '100%');
                important(grid, 'max-width', '1000px');
                important(grid, 'margin-left', 'auto');
                important(grid, 'margin-right', 'auto');
                for (const card of grid.querySelectorAll(':scope > .ricoWeatherCard')) {
                    important(card, 'width', '100%');
                    important(card, 'min-width', '0');
                    const map = card.querySelector('.ricoWeatherMap');
                    if (map) {
                        important(map, 'width', '100%');
                        important(map, 'height', '1030px');
                        important(map, 'min-height', '1030px');
                        important(map, 'max-height', 'none');
                    }
                }
                return {
                    gridWidth: Math.round(grid.getBoundingClientRect().width),
                    cardWidths: [...grid.querySelectorAll(':scope > .ricoWeatherCard')].map(c => Math.round(c.getBoundingClientRect().width)),
                    layout: getComputedStyle(grid).gridTemplateColumns
                };
            }""")
            print("Export-layout:", layout, flush=True)
            if layout.get('error') or min(layout.get('cardWidths', [0])) < 700:
                raise RuntimeError('Export-layout kon niet breed genoeg worden gemaakt: ' + str(layout))
            await page.evaluate("""() => {
                window.dispatchEvent(new Event('resize'));
                for(const el of document.querySelectorAll('#ricoLiveShell .ricoWeatherMap'))
                    window.dispatchEvent(new CustomEvent('rico:daily-map-visible',{detail:{element:el}}));
            }""")
            await page.wait_for_timeout(2600)

            cards = page.locator("#ricoLiveShell #ricoWeatherAtlas .ricoWeatherGrid > .ricoWeatherCard")
            if await cards.count() != 2:
                raise RuntimeError("Niet precies twee kaartpanelen gevonden.")
            # Schrijf naar een tijdelijke map. Na alle controles wordt er pas gedeployed.
            OUT.mkdir(parents=True, exist_ok=True)
            for i, filename in enumerate(("morgen.png", "overmorgen.png")):
                card = cards.nth(i)
                await card.scroll_into_view_if_needed()
                await page.wait_for_timeout(1800)
                quality = await card.evaluate(QUALITY_JS)
                print(f"{filename}: {quality}", flush=True)
                if (quality["tiles"] < 8 or quality["pins"] < 8 or
                    quality["width"] < 700 or quality["height"] < 700):
                    raise RuntimeError(f"Kaart {filename} is onvolledig: {quality}; publicatie gestopt.")
                destination = OUT / filename
                await card.screenshot(path=str(destination), type="png", animations="disabled", timeout=50000)
                if destination.stat().st_size < 65000:
                    raise RuntimeError(f"PNG {filename} lijkt leeg.")
                print(f"PNG gemaakt: {destination.name} ({destination.stat().st_size} bytes)", flush=True)
            # Extra WordPress-zijbalkkaart met vijfdaagse Randstadverwachting. Daggegevens komen uit exact dezelfde
            # landelijke modelmix; geen dagmaxima uit uurverwachtingen afleiden.
            # Ook dit bestand pas publiceerbaar maken na inhoudelijke/visuele controle.
            from urllib.parse import urlparse, urlunparse
            source_parts=urlparse(SOURCE)
            if not source_parts.path.endswith('/weerkaart.html'):
                raise RuntimeError('SOURCE_MAP_URL moet eindigen op /weerkaart.html')
            widget_source=urlunparse(source_parts._replace(
                path=source_parts.path[:-len('weerkaart.html')]+'widgetkaart.html',
                query=f'publicatie={int(datetime.now().timestamp()*1000)}'))
            # De widget gebruikt dezelfde gevalideerde, actuele dagscan als de landkaarten.
            # Daarmee voorkom je een tweede API-scan en verschillen rond 17:00 uur.
            if not validated_pack or validated_pack.get('savedAt') is None:
                raise RuntimeError('Geen gevalideerde landelijke dagscan voor de Randstad-widget.')
            await context.add_init_script(script=(
                "(()=>{try{if(location.origin!=="+json.dumps(f"{source_parts.scheme}://{source_parts.netloc}")+ ")return;"
                "localStorage.setItem("+json.dumps(SCAN_KEY)+","+
                json.dumps(json.dumps(validated_pack, separators=(',',':')))+");"
                "}catch(e){}})();"))
            widget_page=await context.new_page()
            widget_page.on('pageerror', lambda e: errors.append('Widget JS: '+str(e)) if len(errors)<20 else None)
            widget_response=await widget_page.goto(widget_source, wait_until='domcontentloaded',timeout=55000)
            if not widget_response or not widget_response.ok:
                raise RuntimeError(f'Compacte bronpagina widgetkaart.html niet bereikbaar ({widget_response.status if widget_response else "geen reactie"}).')
            for attempt in range(2):
                try:
                    await widget_page.wait_for_function(WIDGET_VALIDATED_JS,
                        arg={'cacheKey':SCAN_KEY,'date':expected[0],'maxAge':MAX_AGE_MS,'minPts':MIN_POINTS},
                        timeout=MAX_WAIT_MS if attempt == 0 else RETRY_WAIT_MS,polling=1300)
                    print(f"Randstad-widget compleet (poging {attempt + 1}).", flush=True)
                    break
                except PlaywrightTimeoutError as exc:
                    debug=await widget_page.evaluate(DEBUG_JS,SCAN_KEY)
                    print(f'Widgetdiagnose poging {attempt + 1}:',json.dumps(debug,ensure_ascii=False),flush=True)
                    if attempt == 1:
                        raise RuntimeError('Widgetpagina heeft na twee pogingen onvoldoende actuele dagmodelmix of kaartpunten.') from exc
                    print('Herstart widgetpagina voor nieuwe modelscan...',flush=True)
                    await widget_page.reload(wait_until='domcontentloaded',timeout=55000)
            widget=widget_page.locator('#ricoLiveShell')
            await widget.scroll_into_view_if_needed()
            await widget_page.wait_for_timeout(1600)
            quality=await widget.locator('.ricoWeatherCard:first-child').evaluate(QUALITY_JS)
            facts=await widget_page.locator('#ricoWidgetFacts .rico5DayRow').count()
            size=await widget.evaluate('el=>({w:Math.round(el.getBoundingClientRect().width),h:Math.round(el.getBoundingClientRect().height)})')
            print('WordPress-zijbalkkaart:',quality,'facts:',facts,'grootte:',size,flush=True)
            if quality['tiles']<7 or quality['pins']<7 or quality['width']<430 or quality['height']<560 or facts!=10 or size['w']<450:
                raise RuntimeError('De widget is onvolledig; huidige gepubliceerde afbeeldingen blijven behouden.')
            widget_destination=OUT/'widget.png'
            await widget.screenshot(path=str(widget_destination),type='png',animations='disabled',timeout=50000)
            if widget_destination.stat().st_size<45000:
                raise RuntimeError('Vijfdaagse Randstad-widget PNG lijkt leeg; publicatie gestopt.')
            print(f'Widget gemaakt: {widget_destination.name} ({widget_destination.stat().st_size} bytes)',flush=True)
            # Extra compacte tiendaagse zonder de grote landkaart. Deze versie past
            # in de smalle WordPress-widgetbalk. Exact dezelfde regionale dagmix.
            forecast=widget_page.locator('#ricoWidgetFacts')
            if await forecast.locator('.rico5DayRow').count()!=10:
                raise RuntimeError('Randstad 10-daagse onvolledig: publicatie gestopt.')
            forecast_size=await forecast.evaluate('el=>({w:Math.round(el.getBoundingClientRect().width),h:Math.round(el.getBoundingClientRect().height)})')
            if forecast_size['w']<400 or forecast_size['h']<250:
                raise RuntimeError('Randstad overzicht te klein; publicatie gestopt: '+str(forecast_size))
            # WordPress: zelfstandig Randstad-weerbericht BOVEN de tien dagregels.
            # De tekst wordt uitsluitend uit de reeds gecontroleerde regionale
            # dagrijen samengesteld: geen nieuwe API-calls of uurlijkse maxima.
            # V10.4: periodeanalyse met gevalideerde omslagmomenten en natuurlijkere tekst.
            narrative = await forecast.evaluate(r"""el => {
  const nodes=[...el.querySelectorAll('.rico5DayRow')].slice(0,7);
  if(nodes.length!==7)throw Error('Zeven Randstaddagen ontbreken');
  const rows=nodes.map(node=>{
    const v=k=>node.dataset[k], n=k=>v(k)==null||v(k)===''?null:Number(v(k));
    return {date:v('date'),type:String(v('type')||'').toLowerCase(),max:n('max'),min:n('min'),rain:n('rain'),sun:n('sun')};
  });
  if(rows.some(r=>!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(r.date)||!Number.isFinite(r.max)))throw Error('Ongeldige Randstaddag in weertekst');
  const day=r=>new Intl.DateTimeFormat('nl-NL',{weekday:'long',timeZone:'UTC'}).format(new Date(r.date+'T12:00:00Z'));
  const cap=x=>x.charAt(0).toUpperCase()+x.slice(1);
  const max=r=>Math.round(r.max), mm=r=>Math.round(r.rain||0);
  const wet=r=>Number.isFinite(r.rain)?r.rain>=3:/regenachtig|regen/.test(r.type);
  const showers=r=>Number.isFinite(r.rain)?r.rain>=.5:/bui/.test(r.type);
  const sunny=r=>Number.isFinite(r.sun)?r.sun>=4:/zon/.test(r.type);
  const cloud=r=>/bewolk|grijs/.test(r.type);
  const description=r=>wet(r)?'regenachtig':showers(r)?'kans op buien':sunny(r)?'geregeld zon':cloud(r)?'veel bewolking':'overwegend droog';
  const dateNL=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Amsterdam',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  const first=rows[0],second=rows[1],later=rows.slice(2);
  const a=cap(day(first)),b=day(second);
  const phrase=r=>description(r)==='kans op buien'?'kunnen buien vallen':'is het '+description(r);
  const firstLine=`${a} ${phrase(first)} en wordt het maximaal ${max(first)} graden. ${cap(b)} ${phrase(second)} bij ongeveer ${max(second)} graden.`;
  const heavy=rows.map((r,i)=>({r,i})).filter(x=>wet(x.r));
  const firstWet=heavy.find(x=>x.i>=2), lastWet=heavy.filter(x=>x.i>=2).at(-1);
  const rainLine=firstWet?(`Vanaf ${day(firstWet.r)} wordt het ${description(firstWet.r)}.`+
    (firstWet.r.rain>=5?` Er kan dan circa ${mm(firstWet.r)} mm regen vallen.`:'')+
    (lastWet&&lastWet.i>firstWet.i?` Ook ${day(lastWet.r)} wijzen de dagmodellen op regen.`:'')):
    (later.filter(showers).length>=2?'Verderop zijn er enkele dagen met kans op buien.':
     later.filter(sunny).length>=2?'Ook daarna is er geregeld ruimte voor de zon.':'Ook daarna overheersen de droge momenten, afgewisseld met bewolking.');
  const earlyTemp=(max(first)+max(second))/2;
  const endTemp=(max(rows[5])+max(rows[6]))/2;
  const trend=endTemp-earlyTemp>=2?'De temperatuur loopt in de loop van de week op.':
    endTemp-earlyTemp<=-2?'Later in de week wordt het duidelijk kouder.':'De temperatuur verandert in de loop van de week niet sterk.';
  const last=rows.slice(4), futureFrost=rows.slice(1).filter(r=>r.date>dateNL&&Number.isFinite(r.min)&&r.min<0);
  const frost=futureFrost.length>=2?' In enkele nachten verder vooruit wijzen de dagmodellen op lichte vorst; dit blijft onzeker.':
    futureFrost.length===1?' In een latere nacht is plaatselijk lichte vorst mogelijk, maar dat is nog onzeker.':'';
  const lastMax=last.map(max);const low=Math.min(...lastMax),high=Math.max(...lastMax);
  const range=low===high?`${low} graden`:`${low} tot ${high} graden`;
  const laterLine=`${trend} In de laatste drie dagen van deze zevendaagse verwachting liggen de maxima tussen ${low} en ${high} graden.`.replace(`tussen ${low} en ${high} graden`,range===`${low} graden`?`rond ${low} graden`:`tussen ${low} en ${high} graden`)+frost+' De verwachting voor deze termijn is nog onzeker.';
  const texts=[firstLine,rainLine,laterLine];
  if(texts.some(x=>/undefined|NaN|null|op tussen|\.\./i.test(x)))throw Error('Tekstcontrole mislukt');
  const words=texts.join(' ').trim().split(/\s+/).length;
  if(words<30||words>145)throw Error('Tekstlengte onjuist '+words);
  const head=heavy.some(x=>x.i>=2)?(wet(first)||wet(second)?'Randstad: perioden met regen':'Randstad: eerst droger, later regenachtig'):
    endTemp-earlyTemp<=-2?'Randstad: later kouder, met toenemende onzekerheid':
    endTemp-earlyTemp>=2?'Randstad: later zachter, verwachting blijft onzeker':'Randstad: het weer van de komende zeven dagen';
  el.querySelector('#ricoExportRandstadNarrative')?.remove();
  const box=document.createElement('section');box.id='ricoExportRandstadNarrative';
  box.style.cssText='box-sizing:border-box;margin:9px 8px 12px;padding:14px 15px;background:#e6f2fa;border:1px solid #bfdbe9;border-radius:12px;color:#17445f;font:15px/1.52 Arial,sans-serif;overflow-wrap:break-word;';
  const title=document.createElement('div');title.textContent=head;title.style.cssText='font-size:19px;line-height:1.25;font-weight:800;margin-bottom:9px;color:#07527a';box.appendChild(title);
  const scanMs=Number(el.dataset.scanSavedAt);
  if(Number.isFinite(scanMs)&&scanMs>0){const meta=document.createElement('div');
    meta.textContent='Dagverwachting: modelscan '+new Intl.DateTimeFormat('nl-NL',{timeZone:'Europe/Amsterdam',day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'}).format(new Date(scanMs))+' · pluimen hebben een eigen ophaaltijd';
    meta.style.cssText='font-size:11px;color:#416981;margin:-2px 0 10px';box.appendChild(meta);}
  for(const sentence of texts){const para=document.createElement('p');para.textContent=sentence;para.style.cssText='margin:0 0 9px';box.appendChild(para);}
  box.lastElementChild.style.marginBottom='0';
  nodes[0].parentNode.insertBefore(box,nodes[0]);
  return {title:head,text:texts.join(' '),paragraphs:texts,words,days:rows.length,scanAt:Number(el.dataset.scanSavedAt)||null,firstDate:first.date,lastDate:rows.at(-1).date};
}""")
            # EC46: verse GitHub-browser heeft meestal geen localStorage-cache.
            # Gebruik de bestaande Ricoweer-functie; die hergebruikt cache indien aanwezig.
            ec46 = await widget_page.evaluate(r"""async () => {
              const result={weeks:[],error:null,sourceAt:null};
              try {
                let pack=null;
                try {pack=JSON.parse(localStorage.getItem('rw_ec46_6week_v1026')||'null')}catch(e){}
                const valid=p=>p?.data?.weekly?.time?.length && Number.isFinite(Number(p.savedAt)) &&
                  Date.now()-Number(p.savedAt)<36*3600000 && Number(p.savedAt)<=Date.now()+60000;
                if(!valid(pack)) {
                  if(typeof lr6Fetch!=='function')throw Error('EC46-ophaalfunctie ontbreekt');
                  pack=await lr6Fetch(false);
                }
                if(!pack?.data?.weekly?.time?.length)throw Error('Geen EC46-weekgegevens');
                result.sourceAt=Number.isFinite(Number(pack.savedAt))?Number(pack.savedAt):null;
                // Neem exact de EC46-maximaspreiding uit de bestaande app over.
                // De app combineert KNMI TX-klimaat 1996-2025 met EC46-afwijking,
                // of gebruikt dagelijkse EC46-maxima als terugval.
                if(typeof lr6BuildWeeks!=='function' || typeof lr6DisplayWeeks!=='function')
                  throw Error('EC46-spreidingsfunctie ontbreekt in bronpagina');
                let climate=[];
                if(typeof loadClimateDaily==='function') {
                  try { climate=await loadClimateDaily(false) || []; } catch(e) {
                    result.climateError=String(e?.message||e);
                  }
                }
                // De laatste dag van de reeks heeft vaak nog geen waarde. De app las
                // zo'n lege dag als 0 graden; laat die dag daarom hier weg.
                const D=pack.data.daily;
                if(D?.time?.length&&Array.isArray(D.temperature_2m_max)){
                  const houd=D.time.map((_,i)=>D.temperature_2m_max[i]!==null&&D.temperature_2m_max[i]!==undefined);
                  for(const k of Object.keys(D))if(Array.isArray(D[k])&&D[k].length===houd.length)D[k]=D[k].filter((_,i)=>houd[i]);
                }
                const gem=a=>a.length?a.reduce((s,v)=>s+v,0)/a.length:null;
                // De reeks zonder nummer is één losse berekening. Voor een week ver vooruit
                // zegt dat weinig: gebruik het gemiddelde van alle berekeningen.
                for(const b of ['temperature_2m_mean','temperature_2m_max','precipitation_sum','sunshine_duration','wind_speed_10m_mean','pressure_msl_mean']){
                  const ks=Object.keys(D||{}).filter(k=>k.startsWith(b+'_member'));
                  if(ks.length>=30&&Array.isArray(D[b]))D[b]=D[b].map((v,i)=>{const a=ks.map(k=>D[k][i]).filter(Number.isFinite);return a.length>=30?gem(a):v});
                }
                const leden=Object.keys(D||{}).filter(k=>/^temperature_2m_max_member\d+$/.test(k));
                // Normaal weekmaximum (1996-2025) en de spreiding van de weekgemiddelden
                // over de 50 berekeningen, rond normaal plus de EC46-afwijking gelegd.
                const extra=x=>{
                  const uit={normal:null,spread:null,pWarm:null};
                  try{
                    const idx=(D?.time||[]).map((t,i)=>[t,i]).filter(([t])=>t>=x.start&&t<=x.end).map(v=>v[1]);
                    const md=new Set(idx.map(i=>D.time[i].slice(5)));
                    const nrm=gem((climate||[]).filter(r=>r.year>=1996&&r.year<=2025&&md.has(r.date?.slice(5))&&Number.isFinite(r.tx)).map(r=>r.tx));
                    if(Number.isFinite(nrm))uit.normal=nrm;
                    const pw=x.partialHorizon&&!x.officieel?null:pack.data.weekly?.temperature_2m_anomaly_gt0?.[x.i];
                    if(typeof pw==='number'&&Number.isFinite(pw))uit.pWarm=pw; // al in procenten
                    const m=leden.map(k=>idx.map(i=>D[k][i]).filter(Number.isFinite)).filter(a=>a.length>=5).map(gem);
                    if(m.length>=30&&Number.isFinite(nrm)&&Number.isFinite(x.tA)){
                      const mid=gem(m),s=m.map(v=>v-mid+nrm+x.tA).sort((a,b)=>a-b);
                      const q=p=>{const h=(s.length-1)*p,l=Math.floor(h);return s[l]+(h-l)*((s[l+1]??s[l])-s[l])};
                      uit.spread=[.1,.25,.5,.75,.9].map(q);
                      if(uit.pWarm===null)uit.pWarm=100*s.filter(v=>v>nrm).length/s.length;
                    }
                  }catch(e){}
                  return uit;
                };
                const all=lr6BuildWeeks(pack.data,climate);
                // Week 6: de bron levert soms ook hiervoor officiële weekcijfers. Gebruik die dan
                // in plaats van de eigen berekening uit de dagwaarden.
                for(const x of all){
                  const W=pack.data.weekly,a=W?.temperature_2m_anomaly?.[x.i];
                  if(x.partialHorizon&&W?.time?.[x.i]===x.start&&typeof a==='number'&&Number.isFinite(a)){
                    x.tA=a;x.officieel=true;x.end=new Date(Date.parse(x.start+'T12:00:00Z')+6*86400000).toISOString().slice(0,10);
                  }
                }
                const future=lr6DisplayWeeks(all).filter(x=>!x.partial);
                const wetValue=x=>{
                  const i=x.i,raw=pack.data.weekly?.precipitation_anomaly_gt0?.[i];
                  if(raw===null||raw===undefined||raw==='')return null;
                  const v=Number(raw);return Number.isFinite(v)?v:null; // bron levert al procenten
                };
                result.weeks=future.slice(1,6).map((x,i)=>({
                  week:i+2,
                  start:x.start,end:x.end,
                  anomaly:Number.isFinite(x.tA)?x.tA:null,
                  txMin:Number.isFinite(x.txMin)?x.txMin:null,
                  txMax:Number.isFinite(x.txMax)?x.txMax:null,
                  wet:wetValue(x),...extra(x)
                }));
                if(!result.weeks.length)result.error='Geen bruikbare EC46-weken 2–6';
              }catch(e){result.error=String(e?.message||e)}
              return result;
            }""")
            # Presentatie uitsluitend in de WordPress-export: geen aanpassing aan
            # bronwidget, regionale dagmix of modelvalidatie.
            presentation = await forecast.evaluate(r"""el => {
              // Verwijder de lange tussenzin dag 6–10 uit de compacte PNG.
              el.querySelectorAll('.rico5DayDivider').forEach(node => node.remove());
              const css=document.createElement('style');
              css.textContent=`
                #ricoWidgetFacts .rico5DayRainRange{display:block;color:#28637f;
                  font-size:11px;font-weight:750;line-height:1.35;margin-top:2px}
                #ricoWidgetFacts .rico5DayFeels{display:block;color:#33617b;
                  font-size:11px;font-weight:750;line-height:1.35;margin-top:2px}
                #ricoWidgetFacts #ricoExportEC46{margin:14px 9px 10px!important;
                  padding:14px!important;border-radius:14px!important;
                  background:#f0f6ff!important;border:1px solid #cbdfee!important}
                #ricoWidgetFacts .ricoEC46Week{display:grid;grid-template-columns:72px minmax(0,1fr);
                  align-items:center;gap:9px;padding:9px 1px!important;
                  border-bottom:1px solid #d8e6f4!important;color:#204b68}
                #ricoWidgetFacts .ricoEC46Week:nth-of-type(even){background:#e8f1fc88}
                #ricoWidgetFacts .ricoEC46Badge{display:inline-block;padding:5px 6px;
                  border-radius:8px;background:#d8eafb;color:#075277;font-weight:850;text-align:center}
                #ricoWidgetFacts .ricoEC46Main{display:block;font-size:13px;font-weight:750}
                #ricoWidgetFacts .ricoEC46Signal{display:flex;flex-wrap:wrap;gap:5px;
                  margin-top:5px;font-size:11px;color:#536d80}
                #ricoWidgetFacts .ricoEC46Week{grid-template-columns:74px minmax(0,1fr);
                  border:1px solid #d5e4f0!important;border-radius:11px;
                  padding:9px!important;margin:5px 0;background:#ffffffc7!important}
                #ricoWidgetFacts .ricoEC46Week:nth-of-type(even){background:#edf5ff!important}
                #ricoWidgetFacts .ricoEC46Main{font-size:13px!important}
                #ricoWidgetFacts .ricoEC46Track{height:8px;border-radius:20px;
                  margin-top:8px;background:#dce9f3;position:relative;overflow:hidden}
                #ricoWidgetFacts .ricoEC46Fill{height:100%;border-radius:20px;
                  background:linear-gradient(90deg,#248dc4,#f0b34c)}
                #ricoWidgetFacts .ricoEC46Pill{border-radius:12px;padding:2px 7px;
                  font-weight:700;background:#e5edf6;color:#315a73}
              `;
              el.appendChild(css);
              // Canadese windchillformule: T in graden Celsius, wind in km/u.
              // Regionale dagmaximum- en dagwindwaarden zijn indicatief; geen uurmix.
              const windBft=kmh=>kmh<1?0:kmh<6?1:kmh<12?2:kmh<20?3:
                kmh<29?4:kmh<39?5:kmh<50?6:kmh<62?7:kmh<75?8:kmh<89?9:
                kmh<103?10:kmh<118?11:12;
              // Kleine modelspreiding is bij beperkte modeldekking GEEN hoge zekerheid.
              // Gebruik de echte regionale modelaantallen uit de scan indien beschikbaar.
              const cacheKey='rico-national-scan-v75-35punten';
              let pack=null;try{pack=JSON.parse(localStorage.getItem(cacheKey)||'null')}catch(e){}
              let rainRanges=0, removedAgreement=0;
              const dailyRows=[...el.querySelectorAll('.rico5DayRow')];
              const median=a=>{
                const nums=a.filter(Number.isFinite).sort((x,y)=>x-y);
                return nums.length?(nums.length%2?nums[(nums.length-1)/2]:
                  (nums[nums.length/2-1]+nums[nums.length/2])/2):null;
              };
              // Alleen de zichtbare Randstad-neerslagrange afronden; berekening blijft exact.
              const mm=n=>String(Math.round(Number(n)));
              for(const row of dailyRows){
                // Modelovereenstemming is op verzoek niet meer zichtbaar.
                for(const status of row.querySelectorAll('.rico5DayConfidence')){
                  status.remove();removedAgreement++;
                }
                // Neerslagrange: min/max van beschikbare MODELmedianen voor de
                // drie Randstad-regio's. Geen ensemble-percentielen of locatierange.
                const date=row.dataset.date;
                const day=pack?.days?.find(d=>d.date===date);
                const grouped=new Map();
                for(const point of (day?.pts||[])){
                  if(!['Randstad-kust','Randstad-west','Randstad-oost'].includes(point?.point?.r))continue;
                  for(const value of (point.modelVals||[])){
                    const model=value?.model;
                    if(!model || !Number.isFinite(Number(value.rain)) || value.rain==null)continue;
                    if(!grouped.has(model))grouped.set(model,[]);
                    grouped.get(model).push(Number(value.rain));
                  }
                }
                const amounts=[...grouped.values()].map(median).filter(Number.isFinite);
                const existing=row.querySelector('.rico5DayRainRange');
                if(existing)existing.remove();
                if(amounts.length>=2){
                  const lo=Math.max(0,Math.min(...amounts));
                  const hi=Math.max(lo,Math.max(...amounts));
                  const target=row.querySelector('.rico5DayDescription');
                  if(target){
                    const line=document.createElement('small');
                    line.className='rico5DayRainRange';
                    const lowRounded=mm(lo), highRounded=mm(hi);
                    line.textContent='💧 Neerslagrange '+(lowRounded===highRounded
                      ? (hi>0 && Number(highRounded)===0 ? 'circa 0 mm' : lowRounded+' mm')
                      : lowRounded+'–'+highRounded+' mm');
                    line.title='Spreiding van de beschikbare deterministische neerslagmodellen, regionaal samengevat; niet de ensemblepluim.';
                    const windRange=target.querySelector('.rico5DayWindRange');
                    const range=target.querySelector('.rico5DayRange');
                    const anchor=windRange||range||target.querySelector('.rico5DayWind');
                    if(anchor)anchor.insertAdjacentElement('afterend',line);
                    else target.appendChild(line);
                    rainRanges++;
                  }
                }
              }
              let count=0;
              for(const row of el.querySelectorAll('.rico5DayRow')){
                const t=Number(row.dataset.max),v=Number(row.dataset.wind);
                if(!Number.isFinite(t)||!Number.isFinite(v)||t>=5||windBft(v)<3)continue;
                const chill=13.12+0.6215*t-11.37*Math.pow(v,.16)+0.3965*t*Math.pow(v,.16);
                if(!Number.isFinite(chill))continue;
                const target=row.querySelector('.rico5DayDescription');
                if(!target)continue;
                const line=document.createElement('small');
                line.className='rico5DayFeels';
                line.textContent='🌬️ Voelt als '+Math.round(chill)+'°';
                target.appendChild(line);count++;
              }
              return {feelsDays:count,agreementRemoved:removedAgreement,rainRanges,dividerRemoved:true};
            }""")
            print('WordPress dagpresentatie:',presentation,flush=True)
            print('EC46 diagnose:',json.dumps(ec46,ensure_ascii=False),flush=True)
            ec46['previous'] = previous_ec46 if previous_ec46 and (
                previous_ec46.get('sourceAt') != ec46.get('sourceAt')) else None
            ec46_display = await forecast.evaluate(r"""(el,pack) => {
              const box=document.createElement('section');box.id='ricoExportEC46';
              box.style.cssText='box-sizing:border-box;margin:12px 8px;padding:14px;background:#f0f6ff;border:1px solid #c9d8ec;border-radius:14px;color:#17445f;font:14px/1.45 Arial,sans-serif';
              const h=document.createElement('div');h.textContent='📅 EC46 · vooruitblik week 2–6';
              h.style.cssText='font-weight:850;font-size:18px;margin-bottom:5px;color:#075277';box.appendChild(h);
              const sub=document.createElement('p');sub.textContent='Langetermijntrend · temperatuurbanden per week, geen dagverwachting';
              sub.style.cssText='margin:0 0 12px;color:#536d80;font-size:11px';box.appendChild(sub);
              const lines=[];
              const validTrends=(pack.weeks||[]).filter(w=>Number.isFinite(w.anomaly));
              if(validTrends.length>=2){
                const classify=w=>w.anomaly>=.4?'zachter':w.anomaly<=-.4?'kouder':'rond normaal';
                const first=classify(validTrends[0]),last=classify(validTrends[validTrends.length-1]);
                let summary='';
                if(first==='kouder'&&last==='zachter')summary='Eerst kouder dan normaal, later een zachter signaal.';
                else if(first==='zachter'&&last==='kouder')summary='Eerst zachter dan normaal, verder vooruit een kouder signaal.';
                else if(validTrends.every(w=>w.anomaly<=-.4))summary='De komende weken overwegend een kouder signaal.';
                else if(validTrends.every(w=>w.anomaly>=.4))summary='De komende weken overwegend een zachter signaal.';
                else if(first===last&&first!=='rond normaal')summary=`Voorlopig vooral ${first} dan normaal, met wisselende sterkte.`;
                else summary='De temperatuurafwijkingen wisselen per week; de trend is niet eenduidig.';
                const brief=document.createElement('div');brief.className='ricoEC46Brief';brief.textContent=summary;
                brief.style.cssText='margin:0 0 11px;padding:9px 11px;background:#e1f0fb;border-left:4px solid #2587bd;border-radius:8px;font-size:13px;font-weight:750;color:#1a5276';
                box.appendChild(brief);
              }
              const fmt=d=>new Intl.DateTimeFormat('nl-NL',{day:'numeric',month:'long',timeZone:'UTC'}).format(new Date(d+'T12:00:00Z'));
              if(pack.weeks?.length){
                const valid=pack.weeks.filter(w=>Number.isFinite(w.txMin)&&Number.isFinite(w.txMax));
                const axisLo=valid.length?Math.floor(Math.min(...valid.map(w=>Math.min(w.txMin,w.txMax)))-2):0;
                const axisHi=valid.length?Math.ceil(Math.max(...valid.map(w=>Math.max(w.txMin,w.txMax)))+2):15;
                const span=Math.max(4,axisHi-axisLo);
                for(const w of pack.weeks){
                  const delta=Number.isFinite(w.anomaly)?w.anomaly:null;
                  const hasMax=Number.isFinite(w.txMin)&&Number.isFinite(w.txMax);
                  const low=hasMax?Math.floor(Math.min(w.txMin,w.txMax)):null;
                  const high=hasMax?Math.ceil(Math.max(w.txMin,w.txMax)):null;
                  const actual=hasMax?(low===high?`maxima rond ${low} °C`:`maxima ${low}–${high} °C`):'maxima niet beschikbaar';
                  const trend=delta===null?'':delta>=.4?'Warmer dan normaal':delta<=-.4?'Kouder dan normaal':'Rond normaal';
                  const rain=w.wet===null?'':w.wet>=58?'Natter signaal':w.wet<=42?'Droger signaal':'';
                  lines.push(`Week ${w.week} · ${fmt(w.start)}–${fmt(w.end)}: ${actual}${rain?' · '+rain.toLowerCase():''}`);
                  const row=document.createElement('div');row.className='ricoEC46Week';
                  const badge=document.createElement('span');badge.className='ricoEC46Badge';badge.textContent='Week '+w.week;
                  const right=document.createElement('div');
                  const main=document.createElement('div');main.className='ricoEC46Main';main.textContent=`${fmt(w.start)}–${fmt(w.end)} · ${actual}`;
                  const track=document.createElement('div');track.className='ricoEC46Track';
                  track.setAttribute('aria-label',hasMax?`Temperatuurband ${low} tot ${high} graden`:'Geen temperatuurband beschikbaar');
                  if(hasMax){
                    const fill=document.createElement('div');fill.className='ricoEC46Fill';
                    fill.style.marginLeft=Math.max(0,100*(low-axisLo)/span).toFixed(1)+'%';
                    fill.style.width=Math.max(2,Math.min(100,100*(high-low)/span)).toFixed(1)+'%';track.appendChild(fill);
                  }
                  const detail=document.createElement('div');detail.className='ricoEC46Signal';
                  const previous=pack.previous?.weeks?.find(p=>p.week===w.week && p.start===w.start);
                  if(previous && Number.isFinite(previous.anomaly) && Number.isFinite(delta)){
                    const diff=delta-previous.anomaly;
                    if(Math.abs(diff)>=0.5){
                      const badge=document.createElement('span');badge.className='ricoEC46Pill';
                      badge.textContent=(diff>0?'↗ Warmer':'↘ Kouder')+' dan vorige publicatie ('+
                        Math.abs(diff).toFixed(1).replace('.',',')+'° afwijkingsverschil)';
                      detail.appendChild(badge);
                    }
                  }
                  for(const message of [trend,rain].filter(Boolean)){
                    const pill=document.createElement('span');pill.className='ricoEC46Pill';pill.textContent=message;
                    detail.appendChild(pill);
                  }
                  right.append(main,track,detail);row.append(badge,right);box.appendChild(row);
                }
              }else{
                lines.push('EC46-vooruitblik tijdelijk niet beschikbaar.');
                const row=document.createElement('div');row.textContent=lines[0];row.style.cssText='padding:9px 0';box.appendChild(row);
              }
              const note=document.createElement('div');note.textContent='EC46 is een indicatieve, onzekere weektrend; de bandbreedte is geen verwachting voor elke dag.';
              note.style.cssText='font-size:11px;color:#526b83;margin-top:10px';box.appendChild(note);
              el.appendChild(box);return {lines,note:note.textContent};
            }""",ec46)
            quality_text=await forecast.evaluate("""el=>{
              const rows=[...el.querySelectorAll('.rico5DayRow')].map(n=>({
                date:n.dataset.date,type:(n.dataset.type||'').toLowerCase(),
                max:Number(n.dataset.max),min:Number(n.dataset.min),
                rain:Number(n.dataset.rain),sun:Number(n.dataset.sun),
                confidence:(n.querySelector('.rico5DayConfidence')?.textContent||'')}));
              const issues=[];
              if(rows.length!==10)issues.push('Niet precies 10 dagregels');
              for(let i=0;i<rows.length;i++){
                const r=rows[i];
                if(!Number.isFinite(r.max)||!Number.isFinite(r.min)||r.max<r.min-1)
                  issues.push(r.date+': minimum/maximum ongeldig');
                if(!Number.isFinite(r.rain)||r.rain<0||!Number.isFinite(r.sun)||r.sun<0||r.sun>24)
                  issues.push(r.date+': zon/neerslag ongeldig');
                if(/zonnig|veel zon/.test(r.type)&&r.sun<1)
                  issues.push(r.date+': zonnig terwijl minder dan 1 uur zon');
                if(/droog/.test(r.type)&&r.rain>=8)
                  issues.push(r.date+': droog versus veel regen');
                if(/zekerheid hoog/i.test(r.confidence)&&/weinig|beperkt|onvoldoende/i.test(r.confidence))
                  issues.push(r.date+': tegenstrijdige modelzekerheid');
                if(i && Date.parse(r.date+'T12:00:00Z')-Date.parse(rows[i-1].date+'T12:00:00Z')!==86400000)
                  issues.push(r.date+': geen opeenvolgende dag');
              }
              return {issues,checked:rows.length};
            }""")
            print('Redactionele dagcontrole:',quality_text,flush=True)
            if quality_text['issues']:
                raise RuntimeError('Dagwaarden en weersymbolen spreken elkaar tegen: '+
                    '; '.join(quality_text['issues']))
            print('EC46 opmaak:',json.dumps(ec46_display,ensure_ascii=False),flush=True)
            if ec46.get('weeks') and ec46.get('sourceAt'):
                (OUT/'ec46-snapshot.json').write_text(json.dumps({
                    'sourceAt':ec46['sourceAt'],'weeks':ec46['weeks']},ensure_ascii=False),encoding='utf-8')
            # Optionele, werkelijk regionale ECMWF/GEFS-pluimen. Bronstoring mag
            # de dagverwachting of de succesvolle kaartenexport nooit blokkeren.
            plume_image_url = None
            plume_png = None
            extended_days = []
            try:
                plume_info = await forecast.evaluate(r"""async (root) => {
  const rows = [...root.querySelectorAll('.rico5DayRow')];
  let dates = Array.from({length:15},(_,i)=>new Date(Date.parse(rows[0].dataset.date+'T12:00:00Z')+i*86400000).toISOString().slice(0,10));
  const sunDates = Array.from({length:15},(_,i)=>new Date(Date.parse(dates[0]+'T12:00:00Z')+i*86400000).toISOString().slice(0,10));
  const winter = [10,11,12,1,2,3].includes(Number(dates[0]?.slice(5,7)));
  // Three representatives for existing Randstad subregions, not a claim of full areal coverage.
  const places = [
    {name:'Randstad-kust',lat:51.98,lon:4.13},
    {name:'Randstad-west',lat:52.02,lon:4.71},
    {name:'Utrecht/Flevoland',lat:52.10,lon:5.18}
  ];
  // seamless: GFS tot dag 10 fijnmazig en daarna de versie die verder gaat; de gewone stopt na 10 dagen.
  const models = ['ecmwf_ifs025_ensemble','ncep_gefs_seamless'];
  const fetchedAt=Date.now();
  const baseVars = ['temperature_2m','precipitation','snowfall'];
  const vars = [...baseVars,'sunshine_duration'];
  const medianOf=a=>{
    if(!a.length)return null;
    const b=[...a].sort((x,y)=>x-y),mid=Math.floor(b.length/2);
    return b.length%2?b[mid]:(b[mid-1]+b[mid])/2;
  };
  const localSunDate=new Intl.DateTimeFormat('sv-SE',{
    timeZone:'Europe/Amsterdam',year:'numeric',month:'2-digit',day:'2-digit'
  });
  // Sunshine duration belongs to the PRECEDING hour. Match real UTC intervals
  // to the Amsterdam calendar day, including 23/25-hour clock-change days.
  const sunIntervals=Object.fromEntries(sunDates.map(date=>{
    const midnight=Date.parse(date+'T00:00:00Z'),ends=[];
    for(let hour=-4;hour<=30;hour++){
      const end=midnight+hour*3600000;
      if(localSunDate.format(new Date(end-1800000))===date)ends.push(end);
    }
    return [date,ends];
  }));
  const sunTimeIndex=site=>{
    const result=new Map();
    for(const [i,t] of (site.hourly?.time||[]).entries()){
      const end=typeof t==='number'?t*1000:
        /(?:Z|[+-]\d\d:\d\d)$/.test(String(t))?Date.parse(t):
        Number.isFinite(site.utc_offset_seconds)?Date.parse(t+'Z')-site.utc_offset_seconds*1000:NaN;
      if(Number.isFinite(end))result.set(end,i);
    }
    return result;
  };
  // NOAA seasonal solar-declination fallback; API daylight_duration is preferred.
  // https://gml.noaa.gov/grad/solcalc/solareqns.PDF (zenith includes refraction).
  const astronomicalDaylightHours=(date,latitude)=>{
    const noon=new Date(date+'T12:00:00Z');
    if(!Number.isFinite(noon.getTime())||!Number.isFinite(latitude)||Math.abs(latitude)>90)return null;
    const year=noon.getUTCFullYear(),jan1=Date.UTC(year,0,1);
    const day=Math.floor((noon.getTime()-jan1)/86400000)+1;
    const leap=year%4===0&&(year%100!==0||year%400===0);
    const gamma=2*Math.PI*(day-1)/(leap?366:365);
    const dec=.006918-.399912*Math.cos(gamma)+.070257*Math.sin(gamma)
      -.006758*Math.cos(2*gamma)+.000907*Math.sin(2*gamma)
      -.002697*Math.cos(3*gamma)+.00148*Math.sin(3*gamma);
    const lat=latitude*Math.PI/180,horizon=Math.cos(90.833*Math.PI/180);
    const centre=Math.sin(lat)*Math.sin(dec),amplitude=Math.cos(lat)*Math.cos(dec);
    if(Math.abs(amplitude)<1e-14)return centre>horizon?24:0;
    const cosine=(horizon-centre)/amplitude;
    return cosine>=1?0:cosine<=-1?24:24*Math.acos(cosine)/Math.PI;
  };
  const daylightFor=(site,date,place)=>{
    const i=site.daily?.time?.findIndex(t=>String(t).slice(0,10)===date)??-1;
    const seconds=i>=0?site.daily?.daylight_duration?.[i]:null;
    if(Number.isFinite(seconds)&&seconds>0&&seconds<=86400)return seconds/3600;
    return astronomicalDaylightHours(date,Number.isFinite(site.latitude)?site.latitude:place.lat);
  };
  const fetchModel = async (model,fields=vars,withDaylight=true) => {
    const q = new URLSearchParams({
      latitude:places.map(p=>p.lat).join(','),longitude:places.map(p=>p.lon).join(','),
      hourly:fields.join(','),models:model,timezone:'Europe/Amsterdam',
      forecast_days:'16',precipitation_unit:'mm'
    });
    if(withDaylight)q.set('daily','daylight_duration');
    const ctl = new AbortController();
    const timer = setTimeout(()=>ctl.abort(),20000);
    try {
      const response=await fetch('https://ensemble-api.open-meteo.com/v1/ensemble?'+q.toString(),
        {signal:ctl.signal,cache:'no-store'});
      if(!response.ok){
        // Only unsupported optional sunshine fields may cause a reduced retry.
        // Rate limits and general outages must not multiply requests.
        const reason=response.status===400?await response.text():'';
        const unsupported=/unsupported|not supported|not available|invalid|cannot initialize|unknown/i.test(reason);
        if(unsupported&&/sunshine_duration/i.test(reason)&&fields.includes('sunshine_duration')){
          console.warn('Zonduur niet ondersteund; bestaande pluimen blijven beschikbaar',model);
          return await fetchModel(model,baseVars,false);
        }
        if(unsupported&&/daylight_duration/i.test(reason)&&withDaylight){
          console.warn('Daglichtduur lokaal astronomisch berekend',model);
          return await fetchModel(model,fields,false);
        }
        throw new Error('HTTP '+response.status);
      }
      const body=await response.json();
      const sites=Array.isArray(body)?body:[body];
      if(sites.length!==places.length)throw new Error('onvolledige regionale respons');
      const keys=Object.keys(sites[0]?.hourly||{});
      const memberSuffixes=keys.filter(k=>/^temperature_2m_member\d+$/.test(k))
         .map(k=>k.slice('temperature_2m_'.length));
      if(memberSuffixes.length<5)throw new Error('onvoldoende ensembleleden');
      const members={};
      for(const variable of vars) {
        members[variable]=memberSuffixes.filter(s=>sites.every(site=>
          Array.isArray(site.hourly?.[variable+'_'+s])));
      }
      const data={model,days:{}};
      const sunIndices=sites.map(sunTimeIndex);
      for(const date of sunDates){
        data.days[date]={};
        const samples=sites.map(site=>(site.hourly.time||[])
          .map((t,i)=>String(t).slice(0,10)===date?i:-1).filter(i=>i>=0));
        for(const [variable,type] of [['temperature_2m','tx'],['temperature_2m','tn'],
                     ['precipitation','rain'],['snowfall','snow']]){
          const values=[];
          for(const suffix of members[variable]){
            const regional=[];
            for(let j=0;j<sites.length;j++) {
              const src=sites[j].hourly[variable+'_'+suffix];
              const nums=samples[j].map(i=>src[i]).filter(Number.isFinite);
              if(nums.length<(type==='tx'?20:12))continue;
              const v=type==='tx'?Math.max(...nums):type==='tn'?Math.min(...nums):
                 nums.reduce((a,b)=>a+b,0);
              regional.push(v);
            }
            if(regional.length<2)continue;
            regional.sort((a,b)=>a-b);
            values.push(regional[Math.floor(regional.length/2)]);
          }
          data.days[date][type]=values;
        }
        const daylight=sites.map((site,j)=>daylightFor(site,date,places[j]));
        data.days[date].daylight=medianOf(daylight.filter(Number.isFinite));
        const sun=[],sunPercent=[];
        for(const suffix of members.sunshine_duration){
          const hours=[],fractions=[];
          for(let j=0;j<sites.length;j++){
            const values=sunIntervals[date].map(end=>{
              const i=sunIndices[j].get(end);
              return i===undefined?null:sites[j].hourly['sunshine_duration_'+suffix][i];
            });
            // A missing hour is not zero sunshine. Require every interval.
            if(!values.length||!values.every(v=>Number.isFinite(v)&&v>=0&&v<=3600))continue;
            const total=values.reduce((a,b)=>a+b,0)/3600;
            hours.push(total);
            if(Number.isFinite(daylight[j])&&daylight[j]>0)
              fractions.push(Math.max(0,Math.min(100,total/daylight[j]*100)));
          }
          if(hours.length>=2)sun.push(medianOf(hours));
          if(fractions.length>=2)sunPercent.push(medianOf(fractions));
        }
        data.days[date].sun=sun;
        data.days[date].sunPercent=sunPercent;
      }
      // Verwachting per uur voor de dagdelen, de avond en de nacht. Neerslag en
      // zon horen bij het uur vóór het tijdstip. Fouten raken de pluimen niet.
      try{
        const tijden=(sites[0].hourly.time||[]).map(String),gem=a=>a.length?a.reduce((s,v)=>s+v,0)/a.length:null;
        const waarden=(v,i)=>sites.flatMap(site=>members[v].map(s=>site.hourly[v+'_'+s][i])).filter(Number.isFinite);
        data.uren={};
        for(let i=0;i<Math.min(217,tijden.length);i++){
          const t=waarden('temperature_2m',i),r=waarden('precipitation',i),z=waarden('sunshine_duration',i);
          if(t.length<10||r.length<10)continue;
          data.uren[tijden[i].slice(0,16)]={t:medianOf(t),r:gem(r),k:100*r.filter(v=>v>=.1).length/r.length,z:z.length>=10?gem(z)/3600:null};
        }
        // Rond middernacht van oud en nieuw: 23 tot 2 uur, per ensemblelid.
        const nul=tijden.findIndex(t=>/-01-01T00:00/.test(t));
        if(nul>0&&tijden.length>nul+2){
          const som=(v,site,s)=>{const a=[0,1,2].map(d=>site.hourly[v+'_'+s][nul+d]);return a.every(Number.isFinite)?a.reduce((x,y)=>x+y,0):null};
          const nat=sites.flatMap(site=>members.precipitation.map(s=>som('precipitation',site,s))).filter(Number.isFinite);
          const wit=sites.flatMap(site=>members.snowfall.map(s=>som('snowfall',site,s))).filter(Number.isFinite);
          data.nieuwjaar={tijd:tijden[nul].slice(0,16),t:waarden('temperature_2m',nul),kans:nat.length>=10?100*nat.filter(v=>v>=.3).length/nat.length:null,sneeuw:wit.length>=10?100*wit.filter(v=>v>=.05).length/wit.length:null};
        }
      }catch(err){console.warn('Uurverwachting pluim niet beschikbaar',model,String(err))}
      return data;
    }finally{clearTimeout(timer)}
  };
  // Snow depth is a *state* (metres on the ground), not the daily snowfall total.
  // Fetch separately: a model lacking snow_depth must never disable other plumes.
  const fetchSnowDepth=async model=>{
    const q=new URLSearchParams({
      latitude:places.map(p=>p.lat).join(','),longitude:places.map(p=>p.lon).join(','),
      hourly:'snow_depth',models:model,timezone:'Europe/Amsterdam',forecast_days:'16'
    });
    const ctl=new AbortController();const timer=setTimeout(()=>ctl.abort(),10000);
    try{
      const response=await fetch('https://ensemble-api.open-meteo.com/v1/ensemble?'+q.toString(),
        {signal:ctl.signal,cache:'no-store'});
      if(!response.ok)throw new Error('HTTP '+response.status);
      const body=await response.json(),sites=Array.isArray(body)?body:[body];
      if(sites.length!==places.length)throw new Error('onvolledige sneeuwdekrespons');
      const suffixes=Object.keys(sites[0].hourly||{}).filter(k=>/^snow_depth_member\d+$/.test(k))
        .map(k=>k.slice('snow_depth_'.length))
        .filter(s=>sites.every(site=>Array.isArray(site.hourly?.['snow_depth_'+s])));
      if(suffixes.length<5)throw new Error('onvoldoende sneeuwdek-ensembleleden');
      const days={};
      for(const date of dates){
        // Snapshot at 08:00 Europe/Amsterdam: a comparable morning snow cover,
        // not a sum of snowfalls or the largest depth at any arbitrary hour.
        const indices=sites.map(site=>(site.hourly.time||[]).findIndex(t=>
          String(t).startsWith(date+'T08:')));
        const values=[];
        for(const s of suffixes){
          const region=[];
          for(let j=0;j<sites.length;j++){
            if(indices[j]<0)continue;
            const v=sites[j].hourly['snow_depth_'+s][indices[j]];
            if(Number.isFinite(v)&&v>=0)region.push(v*100); // metres -> cm
          }
          if(region.length<2)continue;
          region.sort((a,b)=>a-b);
          values.push(region[Math.floor(region.length/2)]);
        }
        days[date]={snowDepth:values};
      }
      return {model,days};
    }finally{clearTimeout(timer)}
  };
  // Wind is optional and isolated from the proven temperature, sun, rain
  // and snow queries. One bounded, parallel request per ensemble model.
  const fetchWind=async(model,withGusts=true)=>{
    const fields=withGusts?['wind_speed_10m','wind_gusts_10m']:['wind_speed_10m'];
    const q=new URLSearchParams({latitude:places.map(p=>p.lat).join(','),longitude:places.map(p=>p.lon).join(','),
      hourly:fields.join(','),models:model,timezone:'Europe/Amsterdam',forecast_days:'16',wind_speed_unit:'kmh'});
    const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),15000);
    try{
      const response=await fetch('https://ensemble-api.open-meteo.com/v1/ensemble?'+q,{signal:ctl.signal,cache:'no-store'});
      if(!response.ok){
        const reason=response.status===400?await response.text():'';
        if(withGusts&&response.status===400&&/wind_gusts_10m/i.test(reason)&&/unsupported|not supported|not available|invalid|unknown/i.test(reason))
          return await fetchWind(model,false);
        throw Error('HTTP '+response.status);
      }
      const body=await response.json(),sites=Array.isArray(body)?body:[body];
      if(sites.length!==places.length)throw Error('onvolledige windrespons');
      const days=Object.fromEntries(dates.map(d=>[d,{wind:[],gust:[]}]));
      for(const field of fields){
        const dest=field==='wind_speed_10m'?'wind':'gust';
        const suffixes=Object.keys(sites[0]?.hourly||{}).filter(k=>k.startsWith(field+'_member')&&/^member\d+$/.test(k.slice(field.length+1)))
          .map(k=>k.slice(field.length+1)).filter(s=>sites.every(site=>Array.isArray(site.hourly?.[field+'_'+s])));
        for(const date of dates){
          const indices=sites.map(site=>(site.hourly?.time||[]).map((t,i)=>String(t).slice(0,10)===date?i:-1).filter(i=>i>=0));
          for(const suffix of suffixes){
            const region=[];
            for(let j=0;j<sites.length;j++){
              const ix=indices[j],src=sites[j].hourly[field+'_'+suffix];
              const vals=ix.map(i=>src[i]).filter(v=>Number.isFinite(v)&&v>=0);
              // Do not call a partial day a daily maximum.
              if(ix.length<20||vals.length<Math.ceil(.9*ix.length))continue;
              region.push(Math.max(...vals));
            }
            if(region.length>=2)days[date][dest].push(medianOf(region));
          }
        }
      }
      const uren={};let nieuwjaar=null;
      try{
        const tijden=(sites[0].hourly?.time||[]).map(String);
        const mid=(veld,i)=>{const v=sites.flatMap(site=>Object.keys(site.hourly).filter(k=>k.startsWith(veld+'_member')).map(k=>site.hourly[k][i])).filter(Number.isFinite);return v.length>=10?medianOf(v):null};
        const paar=i=>({w:mid('wind_speed_10m',i),g:fields.includes('wind_gusts_10m')?mid('wind_gusts_10m',i):null});
        for(let i=0;i<Math.min(217,tijden.length);i++)uren[tijden[i].slice(0,16)]=paar(i);
        const nul=tijden.findIndex(t=>/-01-01T00:00/.test(t));if(nul>0)nieuwjaar=paar(nul);
      }catch(err){console.warn('Uurwind pluim niet beschikbaar',model,String(err))}
      return {model,days,uren,nieuwjaar};
    }finally{clearTimeout(timer)}
  };
  // Een hapering bij de bron mag niet meteen alle pluimen kosten: na 15 seconden nog een keer.
  const nogEens=async(naam,f)=>{try{return await f()}catch(err){console.warn(naam+' hapert, tweede poging volgt',String(err));await new Promise(r=>setTimeout(r,15000));return f()}};
  const resultsPromise=Promise.all(models.map(async m=>{
    const [base,depth]=await Promise.all([
      nogEens('Pluim '+m,()=>fetchModel(m)).catch(err=>{console.warn('Randstad pluimbron niet bereikbaar',m,String(err));return null}),
      fetchSnowDepth(m).catch(err=>{console.warn('Sneeuwdekbron niet beschikbaar',m,String(err));return null})
    ]);
    if(base&&depth){for(const date of dates)base.days[date].snowDepth=depth.days[date]?.snowDepth||[];}
    return base;
  }));
  const windPromise=Promise.all(models.map(m=>nogEens('Wind '+m,()=>fetchWind(m)).catch(err=>{
    console.warn('Windpluimbron niet beschikbaar',m,String(err));return null;
  })));
  const results=await resultsPromise;
  const available=results.filter(Boolean);
  const windAvailable=(await windPromise).filter(Boolean);
  const percentage=(variable,condition,date)=>{
    const probs=available.map(m=>{
      const arr=m.days[date]?.[variable]||[];
      return arr.length>=5?100*arr.filter(condition).length/arr.length:null;
    }).filter(Number.isFinite);
    return probs.length?probs.reduce((a,b)=>a+b,0)/probs.length:null;
  };
  const quantile=(a,q)=>{if(!a.length)return null;const b=[...a].sort((x,y)=>x-y),i=(b.length-1)*q,l=Math.floor(i);return b[l]+(b[Math.min(l+1,b.length-1)]-b[l])*(i-l)};
  const tempStats=(date,field)=>{
    const stats=available.map(m=>{
      const arr=m.days[date]?.[field]||[];
      return arr.length>=5?[quantile(arr,.2),quantile(arr,.5),quantile(arr,.8)]:null;
    }).filter(Boolean);
    return stats.length?stats[0].map((_,i)=>stats.reduce((s,a)=>s+a[i],0)/stats.length):null;
  };
  const modelName=model=>model==='ecmwf_ifs025_ensemble'?'ECMWF ENS':model.startsWith('ncep_gefs')?'GFS GEFS':model;
  const sunModels=available.filter(m=>dates.some(d=>(m.days[d]?.sun||[]).length>=5));
  const sunChanceModels=available.filter(m=>dates.some(d=>(m.days[d]?.sunPercent||[]).length>=5));
  const sunThresholds=[40,60,80];
  const sunColors=['#fff0ad','#f4c442','#dc8710'];
  const daylightForDate=date=>medianOf(places.map(p=>astronomicalDaylightHours(date,p.lat)).filter(Number.isFinite));
  const displayedDaylight=date=>{
    const actual=available.map(m=>m.days[date]?.daylight).filter(Number.isFinite);
    return actual.length?actual.reduce((a,b)=>a+b,0)/actual.length:daylightForDate(date);
  };
  const shortHours=value=>{
    if(!Number.isFinite(value))return '—';
    const minutes=Math.round(value*60);
    return Math.floor(minutes/60)+'u'+String(minutes%60).padStart(2,'0');
  };
  // All plots reuse the already downloaded member series; no extra API calls.
  const charts=winter?[
    {title:'❄️ Vorst- en ijsdagkans',detail:'Vorst: minimum < 0 °C · IJsdag: maximum < 0 °C',field:'tn',test:x=>x<0,otherField:'tx',otherTest:x=>x<0,kind:'dual-chance',color:'#238bd1',otherColor:'#123d8f'},
    {title:'🌨️ Sneeuwval en sneeuwdek',detail:'Sneeuwval ≥ 0,1 cm per dag · sneeuwdek ≥ 1 cm om 08:00 uur',
      field:'snow',test:x=>x>=.1,otherField:'snowDepth',otherTest:x=>x>=1,
      kind:'dual-chance',color:'#4a9dd4',otherColor:'#153d83',
      labels:['Sneeuwval (≥ 0,1 cm)','Sneeuwdek (≥ 1 cm, 08:00)']},
    {title:'🌡️ Temperatuurpluim',detail:'Dagmaximum en nachtminimum · P20–P80 · schaal in stappen van 5 °C',kind:'temp',color:'#c95746'},
    {title:'🌧️ Neerslagverwachting',detail:'Verwachte neerslag per dag (mediaan) · mm',kind:'rain-plume',color:'#1766a5'},
    {title:'🌧️ Neerslagkans',detail:'Kans op minstens 1, 3 of 10 mm per dag · aandeel ensembleleden',kind:'rain-chance'}
  ]:[
    {title:'🌡️ Temperatuurpluim',detail:'Dagmaximum en nachtminimum · P20–P80 · schaal in stappen van 5 °C',kind:'temp',color:'#c95746'},
    {title:'🌧️ Neerslagverwachting',detail:'Verwachte neerslag per dag (mediaan) · mm',kind:'rain-plume',color:'#1766a5'},
    {title:'🌧️ Neerslagkans',detail:'Kans op minstens 1, 3 of 10 mm per dag · aandeel ensembleleden',kind:'rain-chance'},
    {title:'☀️ Warmtekans',detail:'Dagmaximum ≥ 20 °C',field:'tx',test:x=>x>=20,kind:'chance',color:'#ef943d'}
  ];
  charts.splice(charts.findIndex(c=>c.kind==='rain-chance')+1,0,
    {title:'☀️ Zonkans',detail:'Kans op minstens 40%, 60% of 80% van de daglichtduur zon · grens beweegt per dag mee',kind:'sun-chance'},
    {title:'☀️ Zonpluim',detail:'Zonuren per dag · mediaan en P20–P80-band · schaal past zich automatisch aan',kind:'sun-plume',color:'#cd8108'}
  );
  const ns='http://www.w3.org/2000/svg';
  const make=(name,attrs={},txt)=>{const node=document.createElementNS(ns,name);for(const [k,v] of Object.entries(attrs))node.setAttribute(k,String(v));if(txt!==undefined)node.textContent=txt;return node};
  // One self-contained chart per existing selectable horizon. Independent
  // source coverage per variable; no zeros or interpolated missing days.
  const windCard=(period,short)=>{
    const stats=(date,field)=>{
      const per=windAvailable.map(m=>{
        const vals=(m.days[date]?.[field]||[]).filter(Number.isFinite);
        return vals.length>=5?[quantile(vals,.2),quantile(vals,.5),quantile(vals,.8)]:null;
      }).filter(Boolean);
      return per.length?per[0].map((_,i)=>per.reduce((sum,v)=>sum+v[i],0)/per.length):null;
    };
    const values=period.map(d=>({d,wind:stats(d,'wind'),gust:stats(d,'gust')}));
    if(!values.some(v=>v.wind||v.gust))return null;
    const card=document.createElement('div');card.dataset.chartKind='wind-plume';
    card.style.cssText='background:#fff;border:1px solid #d7e7f2;border-radius:10px;padding:13px 8px;margin:0 0 12px';
    const title=document.createElement('div');title.textContent='💨 Windpluim';title.style.cssText='font-weight:800;font-size:14px;margin:0 8px 2px';card.appendChild(title);
    const detail=document.createElement('div');detail.textContent='Dagmaximum van uurlijkse windsnelheid en windstoten · km/u · regionale steekproef';
    detail.style.cssText='font-size:11px;margin:0 8px 7px;color:#637b8d';card.appendChild(detail);
    const valid=values.flatMap(v=>[...(v.wind||[]),...(v.gust||[])]).filter(Number.isFinite);
    const high=Math.max(40,20*Math.ceil(Math.max(...valid)*1.1/20)),left=54,right=495,top=24,bottom=187;
    const x=i=>left+i*(right-left)/Math.max(1,period.length-1),y=v=>bottom-v/high*(bottom-top);
    const svg=make('svg',{viewBox:'0 0 520 228',width:'100%',height:'auto',role:'img','aria-label':'Windpluim: mediaan en spreiding in km/u'});
    for(let mark=0;mark<=high;mark+=20){
      svg.appendChild(make('line',{x1:left,y1:y(mark),x2:right,y2:y(mark),stroke:'#dfe7ed','stroke-width':1}));
      svg.appendChild(make('text',{x:left-7,y:y(mark)+4,'text-anchor':'end','font-size':10,fill:'#536f83'},mark));
    }
    const series=[['wind','#135b82','#b5deef','Windsnelheid'],['gust','#9c5720','#f4cba3','Windstoten']];
    for(const [field,color,fill] of series){
      let segments=[],run=[];
      values.forEach((v,i)=>{if(v[field])run.push({i,v:v[field]});else if(run.length){segments.push(run);run=[]}});
      if(run.length)segments.push(run);
      for(const group of segments){
        const points=group.map(o=>x(o.i)+','+y(o.v[2])).concat([...group].reverse().map(o=>x(o.i)+','+y(o.v[0]))).join(' ');
        svg.appendChild(make('polygon',{points,fill,'fill-opacity':'.43'}));
        svg.appendChild(make('polyline',{points:group.map(o=>x(o.i)+','+y(o.v[1])).join(' '),fill:'none',stroke:color,'stroke-width':3,'stroke-linecap':'round','stroke-linejoin':'round'}));
        for(const o of group)svg.appendChild(make('circle',{cx:x(o.i),cy:y(o.v[1]),r:2.5,fill:color}));
      }
    }
    period.forEach((d,i)=>svg.appendChild(make('text',{x:x(i),y:210,'font-size':10,'text-anchor':'middle',fill:'#486479'},short(d))));
    const summary=document.createElement('div');summary.style.cssText='margin:4px 8px 8px;padding:6px 9px;background:#e8f3fa;border-radius:7px;color:#254b68;font-size:11px;font-weight:700';
    const peaks=[];
    for(const [field,,,label] of series){
      const peak=values.filter(v=>v[field]).sort((a,b)=>b[field][1]-a[field][1])[0];
      if(peak)peaks.push(label+' maximaal '+Math.round(peak[field][1])+' km/u '+short(peak.d));
    }
    const chances=period.map(d=>{
      const a=windAvailable.map(m=>(m.days[d]?.gust||[]).filter(Number.isFinite)).filter(v=>v.length>=5)
        .map(v=>100*v.filter(x=>x>=75).length/v.length);
      return {d,p:a.length?a.reduce((s,v)=>s+v,0)/a.length:null};
    }).filter(v=>v.p!==null).sort((a,b)=>b.p-a.p);
    if(chances.length&&chances[0].p>=5)peaks.push('Kans op windstoten ≥75 km/u maximaal '+Math.round(chances[0].p)+'% '+short(chances[0].d));
    summary.textContent=peaks.join(' · ');card.appendChild(summary);card.appendChild(svg);
    const legend=document.createElement('div');legend.style.cssText='font-size:11px;padding:2px 9px 5px;color:#34536d';
    legend.textContent='Blauw: windsnelheid · oranje: windstoten · lijnen P50, banden P20–P80. Gaten: geen gegevens.';card.appendChild(legend);
    const source=document.createElement('div');source.style.cssText='font-size:10px;padding:2px 9px 3px;color:#687b86';
    source.textContent=['wind','gust'].map(field=>(field==='wind'?'Wind':'Windstoten')+': '+(windAvailable.filter(m=>period.some(d=>(m.days[d]?.[field]||[]).length>=5)).map(m=>modelName(m.model)).join(' + ')||'niet beschikbaar')).join(' · ')+'. Beschikbare modellen tellen even zwaar; dekking kan per dag verschillen.';
    card.appendChild(source);
    return card;
  };
  const fullDates=dates.slice(); const variants={};
  // Samenvatting voor scripts/pluimen.py; dezelfde leden en berekening als hierboven.
  let plumeData=null;
  try{
    const per=fn=>Object.fromEntries(fullDates.map(d=>[d,fn(d)]));
    const windStats=field=>d=>{
      const s=windAvailable.map(m=>(m.days[d]?.[field]||[]).filter(Number.isFinite)).filter(v=>v.length>=5).map(v=>[.2,.5,.8].map(q=>quantile(v,q)));
      return s.length?s[0].map((_,i)=>s.reduce((t,a)=>t+a[i],0)/s.length):null;
    };
    const gustChance=d=>{
      const a=windAvailable.map(m=>(m.days[d]?.gust||[]).filter(Number.isFinite)).filter(v=>v.length>=5).map(v=>100*v.filter(x=>x>=75).length/v.length);
      return a.length?a.reduce((t,v)=>t+v,0)/a.length:null;
    };
    const chance=(field,test)=>per(d=>percentage(field,test,d));
    plumeData={dagen:fullDates,tx:per(d=>tempStats(d,'tx')),tn:per(d=>tempStats(d,'tn')),rain:per(d=>tempStats(d,'rain')),sun:per(d=>tempStats(d,'sun')),
      wind:per(windStats('wind')),gust:per(windStats('gust')),daglengte:per(displayedDaylight),
      kans:{r1:chance('rain',x=>x>=1),r3:chance('rain',x=>x>=3),r10:chance('rain',x=>x>=10),s40:chance('sunPercent',x=>x>=40),s60:chance('sunPercent',x=>x>=60),s80:chance('sunPercent',x=>x>=80),
        vorst:chance('tn',x=>x<0),ijs:chance('tx',x=>x<0),sneeuw:chance('snow',x=>x>=.1),dek:chance('snowDepth',x=>x>=1),t20:chance('tx',x=>x>=20),t25:chance('tx',x=>x>=25),t30:chance('tx',x=>x>=30),g75:per(gustChance)},
      ...(()=>{try{
        const gem=a=>{const v=a.filter(Number.isFinite);return v.length?Math.round(v.reduce((s,x)=>s+x,0)/v.length*100)/100:null};
        const uren={},tijden=[...new Set(available.flatMap(m=>Object.keys(m.uren||{})))].sort();
        for(const t of tijden){const a=available.map(m=>m.uren?.[t]).filter(Boolean),w=windAvailable.map(m=>m.uren?.[t]).filter(Boolean);
          uren[t]=[gem(a.map(v=>v.t)),gem(a.map(v=>v.r)),gem(a.map(v=>v.k)),gem(a.map(v=>v.z)),gem(w.map(v=>v.w)),gem(w.map(v=>v.g))]}
        const n=available.map(m=>m.nieuwjaar).filter(v=>v&&v.t.length>=10),nw=windAvailable.map(m=>m.nieuwjaar).filter(Boolean);
        return {uren,nieuwjaar:n.length?{tijd:n[0].tijd,t:[.2,.5,.8].map(q=>gem(n.map(v=>quantile(v.t,q)))),kans:gem(n.map(v=>v.kans)),sneeuw:gem(n.map(v=>v.sneeuw)),wind:gem(nw.map(v=>v.w)),stoot:gem(nw.map(v=>v.g))}:null};
      }catch(err){console.warn('Uurdata niet beschikbaar',String(err));return {}}})(),
      bronnen:available.map(m=>modelName(m.model)),opgehaald:available.length?fetchedAt:null};
  }catch(err){console.warn('Pluimdata niet beschikbaar',String(err));}
  for(const horizon of [5,6,7,10,15]){
  dates=fullDates.slice(0,horizon);
  const section=document.createElement('section'); section.id='ricoExportRandstadPlumes';
  section.style.cssText='box-sizing:border-box;margin:12px 8px;padding:12px;background:#eff7fd;border:1px solid #bcd9ed;border-radius:12px;font:13px/1.45 Arial,sans-serif;color:#173f5b';
  const heading=document.createElement('div');heading.textContent=`📈 Randstad · pluimen en kansen (${horizon} dagen)`;
  heading.style.cssText='font-weight:800;font-size:18px;margin:0 0 4px';section.appendChild(heading);
  const note=document.createElement('div');
  note.textContent=available.length?available.map(m=>modelName(m.model)).join(' + ')+
    ' · regionale mediaan · ensemble-aanvraag '+new Intl.DateTimeFormat('nl-NL',{timeZone:'Europe/Amsterdam',day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'}).format(new Date(fetchedAt)):
    'Ensemblegegevens tijdelijk niet beschikbaar; geen kansen ingevuld.';
  note.style.cssText='font-size:11px;color:#536f83;margin-bottom:10px';section.appendChild(note);
  const short=date=>new Intl.DateTimeFormat('nl-NL',{weekday:'short',day:'numeric',timeZone:'UTC'})
    .format(new Date(date+'T12:00:00Z')).replace('.','');
  for(const chart of charts){
    const card=document.createElement('div');card.style.cssText='background:#fff;border:1px solid #d7e7f2;border-radius:10px;padding:13px 8px;margin:0 0 12px';
    card.dataset.chartKind=chart.kind;
    const title=document.createElement('div');title.textContent=chart.title;title.style.cssText='font-weight:800;font-size:14px;margin:0 8px 2px';card.appendChild(title);
    const detail=document.createElement('div');detail.textContent=chart.detail;detail.style.cssText='font-size:11px;margin:0 8px 7px;color:#637b8d';card.appendChild(detail);
    const svg=make('svg',{viewBox:chart.kind==='sun-chance'?'0 0 520 245':'0 0 520 228',width:'100%',height:'auto',role:'img','aria-label':chart.title});
    const x=i=>54+i*(441/Math.max(1,dates.length-1)), top=24,bottom=187;
    let samples;
    if(chart.kind==='temp')samples=dates.map(d=>({max:tempStats(d,'tx'),min:tempStats(d,'tn')}));
    else if(chart.kind==='rain-plume')samples=dates.map(d=>tempStats(d,'rain'));
    else if(chart.kind==='rain-chance')samples=dates.map(d=>[1,3,10].map(limit=>percentage('rain',x=>x>=limit,d)));
    else if(chart.kind==='sun-chance')samples=dates.map(d=>sunThresholds.map(limit=>percentage('sunPercent',x=>x>=limit,d)));
    else if(chart.kind==='sun-plume')samples=dates.map(d=>tempStats(d,'sun'));
    else if(chart.kind==='dual-chance')samples=dates.map(d=>({
      frost:percentage(chart.field,chart.test,d),
      ice:percentage(chart.otherField,chart.otherTest,d)
    }));
    else samples=dates.map(d=>percentage(chart.field,chart.test,d));
    // Compact, verified chart takeaway. Missing members never count as zero.
    const summary=document.createElement('div');
    summary.style.cssText='margin:4px 8px 8px;padding:6px 9px;background:#e8f3fa;border-radius:7px;color:#254b68;font-size:11px;font-weight:700';
    if(chart.kind==='dual-chance'){
      const peaks=(key)=>samples.map((v,i)=>({v:v[key],i})).filter(o=>Number.isFinite(o.v)).sort((a,b)=>b.v-a.v)[0];
      const a=peaks('frost'),b=peaks('ice');
      const main=chart.otherField==='snowDepth'?'Sneeuwval':'Vorst';
      const second=chart.otherField==='snowDepth'?'Sneeuwdek':'IJsdag';
      const label=o=>Math.round(o.v)+'% '+short(dates[o.i]);
      summary.textContent=a?(main+' maximaal '+label(a)+(b&&b.v>0?' · '+second+' maximaal '+label(b):'')):
        'Geen bruikbare kansen beschikbaar';
      if(chart.otherField!=='snowDepth'&&a){
        const strong=samples.filter(v=>Number.isFinite(v.frost)&&v.frost>=70).length;
        const lowLater=samples.slice(5).filter(v=>Number.isFinite(v.frost)&&v.frost<30).length;
        if(strong>=2)summary.textContent+=' · meerdere nachten grote vorstkans';
        if(lowLater>=3)summary.textContent+=' · later afnemende vorstkans';
        if(b&&b.v<10)summary.textContent+=' · ijsdagkans klein';
      }
    }else if(chart.kind==='chance'){
      const peak=samples.map((v,i)=>({v,i})).filter(o=>Number.isFinite(o.v)).sort((a,b)=>b.v-a.v)[0];
      summary.textContent=peak?'Hoogste kans: '+Math.round(peak.v)+'% op '+short(dates[peak.i]):
        'Geen bruikbare kansen beschikbaar';
    }else if(chart.kind==='rain-chance'){
      const peak=samples.map((v,i)=>({i,v:v[0]})).filter(o=>Number.isFinite(o.v)).sort((a,b)=>b.v-a.v)[0];
      summary.textContent=peak?'Kans op ≥ 1 mm: maximaal '+Math.round(peak.v)+'% op '+short(dates[peak.i]):'Neerslagkansen niet beschikbaar';
    }else if(chart.kind==='sun-chance'){
      const peak=samples.map((v,i)=>({i,v:v[2]})).filter(o=>Number.isFinite(o.v)).sort((a,b)=>b.v-a.v)[0];
      summary.textContent=peak&&peak.v>0?'Grootste kans op een zonnige dag: '+short(dates[peak.i])+' · '+Math.round(peak.v)+'% kans op ≥ 80% zon':
        peak?'Geen van de beschikbare leden haalt 80% zon; de lichtere staven tonen de kans op minder zon.':'Zonkansen niet beschikbaar';
    }else if(chart.kind==='sun-plume'){
      const days=samples.map((v,i)=>({v,i})).filter(o=>o.v&&o.v.every(Number.isFinite));
      const peak=[...days].sort((a,b)=>b.v[1]-a.v[1])[0];
      summary.textContent=peak&&peak.v[1]>0?'Meeste zon volgens de mediaan: '+short(dates[peak.i])+' · '+shortHours(peak.v[1])+' (P20–P80: '+shortHours(peak.v[0])+'–'+shortHours(peak.v[2])+')':
        peak?'Mediaan 0 uur zon; de band laat zien of zonnigere scenario’s mogelijk blijven.':'Zonuren niet beschikbaar';
    }else if(chart.kind==='rain-plume'){
      const wet=samples.map((v,i)=>({v,i})).filter(o=>o.v&&Number.isFinite(o.v[1]));
      const peak=[...wet].sort((a,b)=>b.v[1]-a.v[1])[0];
      const formatMm=v=>(v<1?v.toFixed(1):v.toFixed(1)).replace('.',',');
      summary.textContent=peak&&peak.v[1]>=.1?
        'Natste dag volgens de mediaan: '+short(dates[peak.i])+' · '+formatMm(peak.v[1])+' mm (P20–P80: '+formatMm(peak.v[0])+'–'+formatMm(peak.v[2])+' mm)':
        wet.length?'Mediaan blijft onder 0,1 mm per dag; afzonderlijke leden kunnen wel neerslag berekenen':'Neerslaghoeveelheden niet beschikbaar';
    }else{
      const first=samples.find(v=>v.max&&v.min);
      const last=[...samples].reverse().find(v=>v.max&&v.min);
      if(first&&last){
        const diff=last.max[1]-first.max[1];
        summary.textContent=Math.abs(diff)<1.5?'Temperatuurtrend: weinig verandering':
          (diff<0?'Temperatuurtrend: later kouder':'Temperatuurtrend: later zachter');
        summary.textContent+=' · maximum '+Math.round(last.max[1])+'° · minimum '+Math.round(last.min[1])+'° aan het eind';
        const widths=samples.map(v=>v.max&&Number.isFinite(v.max[2])&&Number.isFinite(v.max[0])?v.max[2]-v.max[0]:null);
        const startWidth=widths.slice(0,3).filter(Number.isFinite);
        const endWidth=widths.slice(-3).filter(Number.isFinite);
        if(startWidth.length>=2&&endWidth.length>=2){
          const avg=a=>a.reduce((s,x)=>s+x,0)/a.length;
          if(avg(endWidth)-avg(startWidth)>=1.5)summary.textContent+=' · onzekerheid neemt later toe';
          else if(avg(startWidth)-avg(endWidth)>=1.5)summary.textContent+=' · ensembleleden liggen later dichter bij elkaar';
        }
      }else summary.textContent='Temperatuurtrend niet betrouwbaar beschikbaar';
    }
    card.appendChild(summary);
    // Bij zeer kleine sneeuwkansen is een lege grafiek weinig informatief.
    // Toon de percentages wel, maar bespaar hoogte. Ontbrekende kansen blijven
    // onbeschikbaar en worden nooit als 0% behandeld.
    const snowSamples=chart.kind==='dual-chance'&&chart.otherField==='snowDepth';
    const snowKnown=snowSamples?samples.flatMap(v=>[v.frost,v.ice]).filter(Number.isFinite):[];
    const compactSnow=snowSamples&&snowKnown.length>=dates.length&&
      Math.max(...snowKnown)<15;
    if(compactSnow){
      const note=document.createElement('div');
      note.textContent='Sneeuwkans zeer klein; de volledige grafiek verschijnt vanaf 15% kans op sneeuw of sneeuwdek.';
      note.style.cssText='font-size:11px;color:#446782;padding:5px 9px 9px';
      card.appendChild(note);
      section.appendChild(card);
      continue;
    }
    if(samples.every(v=>chart.kind==='dual-chance'?(v.frost===null&&v.ice===null):chart.kind==='temp'?!v.max&&!v.min:['rain-plume','sun-plume'].includes(chart.kind)?!v:['rain-chance','sun-chance'].includes(chart.kind)?v.every(x=>!Number.isFinite(x)):v===null)){
      const no=document.createElement('div');no.textContent='Geen bruikbare ensemblegegevens voor deze grafiek';
      no.style.cssText='color:#687f93;font-size:12px;padding:25px 10px';card.appendChild(no);
    }else{
      let low=0,high=100;
      if(chart.kind==='rain-plume'){
        // De staafhoogte volgt de mediaan, niet het veel hogere P80-scenario.
        const a=samples.filter(v=>v&&Number.isFinite(v[1])).map(v=>v[1]);
        low=0;
        const peak=Math.max(0,...a);
        const steps=[.5,1,2,5,10,20,30,50,75,100,150,200];
        high=steps.find(v=>v>=peak*1.2)||Math.ceil(peak/50)*50+50;
      }
      if(chart.kind==='temp'){
        const a=samples.flatMap(s=>[...(s.max||[]),...(s.min||[])]).filter(Number.isFinite);
        low=5*Math.floor((Math.min(...a,-5)-1)/5);
        high=5*Math.ceil((Math.max(...a,0)+1)/5);
        if(high-low<15)high=low+15;
      }
      if(chart.kind==='sun-plume'){
        const values=samples.flatMap(v=>v||[]).filter(Number.isFinite);
        // Full P20–P80 range stays inside the plot, with whole-hour ticks.
        high=Math.max(2,Math.min(24,2*Math.ceil(Math.max(0,...values)*1.12/2)));
      }
      const y=v=>bottom-(v-low)/(high-low)*(bottom-top);
      const marks=chart.kind==='temp'?
        Array.from({length:Math.round((high-low)/5)+1},(_,i)=>low+5*i):
        chart.kind==='rain-plume'?Array.from({length:5},(_,i)=>high*i/4):
        chart.kind==='sun-plume'?Array.from({length:high/(high<=6?1:2)+1},(_,i)=>i*(high<=6?1:2)):[0,25,50,75,100];
      for(const v of marks){
        const yy=y(v),zero=chart.kind==='temp'&&v===0,cold=chart.kind==='temp'&&v===-5;
        const attrs={x1:54,y1:yy,x2:499,y2:yy,
          stroke:zero?'#245779':cold?'#7798ae':'#cfdee8',
          'stroke-width':zero?2.2:cold?1.55:1};
        svg.appendChild(make('line',attrs));
        svg.appendChild(make('text',{x:47,y:yy+3.5,'font-size':11,'text-anchor':'end',
          'font-weight':(zero||cold)?800:500,
          fill:(zero||cold)?'#204c70':'#536d82'},
          chart.kind==='temp'?v+'°':chart.kind==='rain-plume'?((v<1?v.toFixed(2):v.toFixed(1)).replace(/\.?0+$/,'').replace('.',',')+' mm'):chart.kind==='sun-plume'?v+' u':v+'%'));
      }
      if(chart.kind==='dual-chance'){
        samples.forEach((v,i)=>{
          if(Number.isFinite(v.frost))svg.appendChild(make('rect',{
            x:x(i)-18,y:y(v.frost),width:15,height:Math.max(0,bottom-y(v.frost)),
            rx:2,fill:chart.color,stroke:'#fff','stroke-width':.6}));
          if(Number.isFinite(v.ice))svg.appendChild(make('rect',{
            x:x(i)+2,y:y(v.ice),width:15,height:Math.max(0,bottom-y(v.ice)),
            rx:2,fill:chart.otherColor,stroke:'#fff','stroke-width':.6}));
        });
        // Only a handful of important labels, so the paired bars remain readable.
        for(const [key,dx,color] of [['frost',-10,chart.color],['ice',10,chart.otherColor]]){
          const sorted=samples.map((v,i)=>({value:v[key],i})).filter(o=>Number.isFinite(o.value)&&o.value>=5)
            .sort((a,b)=>b.value-a.value);
          for(const peak of sorted){
            const yy=Math.max(12,y(peak.value)-5);
            svg.appendChild(make('text',{x:x(peak.i)+dx,y:yy,'text-anchor':'middle',
              'font-size':10,'font-weight':800,fill:color},Math.round(peak.value)+'%'));
          }
        }
      }else if(chart.kind==='sun-chance'){
        samples.forEach((values,i)=>{
          if(!values.every(Number.isFinite)){
            svg.appendChild(make('text',{x:x(i),y:bottom-6,'font-size':14,'text-anchor':'middle',fill:'#72828a'},'—'));
            return;
          }
          const [p40,p60,p80]=values;
          const portions=[Math.max(0,p40-p60),Math.max(0,p60-p80),p80];
          let base=0;
          portions.forEach((amount,k)=>{
            const upper=Math.min(100,base+amount);
            if(amount>0)svg.appendChild(make('rect',{x:x(i)-12,y:y(upper),width:24,
              height:Math.max(0,y(base)-y(upper)),fill:sunColors[k],stroke:'#b7892b','stroke-width':.45}));
            base=upper;
          });
          if(p40===0)svg.appendChild(make('text',{x:x(i),y:bottom-6,'font-size':10,'text-anchor':'middle',fill:'#705729'},'0%'));
        });
      }else if(chart.kind==='sun-plume'){
        let segment=[];const segments=[];
        samples.forEach((v,i)=>{
          if(v&&v.every(Number.isFinite))segment.push({v,i});
          else{
            if(segment.length){segments.push(segment);segment=[];}
            svg.appendChild(make('text',{x:x(i),y:bottom-6,'font-size':14,'text-anchor':'middle',fill:'#72828a'},'—'));
          }
        });
        if(segment.length)segments.push(segment);
        for(const group of segments){
          const points=group.map(o=>`${x(o.i)},${y(o.v[2])}`).join(' ')+' '+[...group].reverse().map(o=>`${x(o.i)},${y(o.v[0])}`).join(' ');
          if(group.length>1)svg.appendChild(make('polygon',{points,fill:'#f8d984','fill-opacity':'.65'}));
          else svg.appendChild(make('line',{x1:x(group[0].i),x2:x(group[0].i),y1:y(group[0].v[0]),y2:y(group[0].v[2]),stroke:'#e8b848','stroke-width':8}));
          svg.appendChild(make('polyline',{points:group.map(o=>`${x(o.i)},${y(o.v[1])}`).join(' '),fill:'none',stroke:'#cd8108','stroke-width':3,'stroke-linejoin':'round'}));
          for(const o of group)svg.appendChild(make('circle',{cx:x(o.i),cy:y(o.v[1]),r:3,fill:'#cd8108'}));
        }
      }else if(chart.kind==='rain-chance'){
        // Thresholds are nested probabilities, not additive risks.
        // Stack disjoint probability portions so the bar height equals P(>=1 mm).
        samples.forEach((values,i)=>{
          const [p1,p3,p10]=values;
          if(![p1,p3,p10].every(Number.isFinite))return;
          const stack=[[Math.max(0,p1-p3),'#188bd0'],[Math.max(0,p3-p10),'#174c93'],[p10,'#f4b42f']];
          let base=0;
          for(const [amount,color] of stack){
            const upper=Math.min(100,base+amount);
            svg.appendChild(make('rect',{x:x(i)-12,y:y(upper),width:24,
              height:Math.max(0,y(base)-y(upper)),fill:color,rx:amount===0?0:1}));
            base=upper;
          }
        });
      }else if(chart.kind==='chance'){
        samples.forEach((v,i)=>{if(v===null)return;
          svg.appendChild(make('rect',{x:x(i)-11,y:y(v),width:22,height:Math.max(0,bottom-y(v)),rx:3,fill:chart.color}));
        });
      }else if(chart.kind==='rain-plume'){
        // Een duidelijke staaf per dag: P50 bepaalt de hoogte.
        // P20–P80 blijft beschikbaar als tekst bij de natste dagen;
        // nulmediaan wordt nooit automatisch gelijkgesteld aan zeker droog.
        samples.forEach((v,i)=>{
          if(!v||!v.every(Number.isFinite))return;
          const median=v[1],barW=24;
          if(median>=.05){
            const h=Math.max(2,bottom-y(median));
            svg.appendChild(make('rect',{x:x(i)-barW/2,y:bottom-h,
              width:barW,height:h,rx:3,fill:'#1766a5'}));
          }
          if(median>=.5){
            svg.appendChild(make('text',{x:x(i),y:Math.max(13,y(median)-7),
              'font-size':10,'text-anchor':'middle','font-weight':800,fill:'#174a78'},
              median.toFixed(1).replace('.',',')+' mm'));
          }else if(v[2]<.05){
            svg.appendChild(make('text',{x:x(i),y:bottom-6,
              'font-size':9,'text-anchor':'middle',fill:'#617e91'},'droog'));
          }
        });
      }else{
        // Draw daily maxima and minima independently, without joining gaps.
        for(const [field,color,fill] of [['max','#c95746','#f5c9b9'],['min','#2476b7','#bddcf3']]){
          let segment=[];const segments=[];
          for(const o of samples.map((v,i)=>({i,v:v[field]}))){
            if(o.v)segment.push(o);else if(segment.length){segments.push(segment);segment=[];}
          }
          if(segment.length)segments.push(segment);
          for(const group of segments){
            const poly=group.map(o=>`${x(o.i)},${y(o.v[2])}`).join(' ')+' '+
              [...group].reverse().map(o=>`${x(o.i)},${y(o.v[0])}`).join(' ');
            svg.appendChild(make('polygon',{points:poly,fill,'fill-opacity':'.38'}));
            svg.appendChild(make('polyline',{points:group.map(o=>`${x(o.i)},${y(o.v[1])}`).join(' '),
              fill:'none',stroke:color,'stroke-width':3.25,'stroke-linecap':'round','stroke-linejoin':'round'}));
          }
        }
        const finalIndex=samples.findLastIndex(v=>v.max&&v.min);
        if(finalIndex>=0){
          const end=samples[finalIndex];
          for(const [value,color,offset] of [[end.max[1],'#b43e36',-7],[end.min[1],'#1666ab',12]]){
            if(Number.isFinite(value))svg.appendChild(make('text',{
              x:Math.min(501,x(finalIndex)+4),y:Math.max(12,Math.min(201,y(value)+offset)),
              'font-size':10,'font-weight':800,'text-anchor':'end',fill:color},Math.round(value)+'°'));
          }
        }
      }
      dates.forEach((d,i)=>svg.appendChild(make('text',{x:x(i),y:210,'font-size':10,
        'text-anchor':'middle',fill:'#486479'},short(d))));
      if(chart.kind==='sun-chance'){
        svg.appendChild(make('text',{x:3,y:229,'font-size':9,fill:'#80500d'},'80% ='));
        dates.forEach((d,i)=>svg.appendChild(make('text',{x:x(i),y:229,'font-size':9,'text-anchor':'middle',fill:'#80500d'},shortHours(displayedDaylight(d)*.8))));
      }
      card.appendChild(svg);
      if(chart.kind==='sun-chance'){
        const key=document.createElement('div');key.style.cssText='display:flex;flex-wrap:wrap;gap:12px;padding:2px 9px 5px;font-size:11px;color:#604c29';
        for(const [i,label] of ['40–<60% zon','60–<80% zon','≥ 80% zon'].entries()){
          const item=document.createElement('span');item.style.cssText='display:inline-flex;align-items:center;gap:5px';
          const swatch=document.createElement('span');swatch.style.cssText='width:11px;height:11px;border:1px solid #b7892b;border-radius:2px;background:'+sunColors[i];
          item.appendChild(swatch);item.appendChild(document.createTextNode(label));key.appendChild(item);
        }
        card.appendChild(key);
        const help=document.createElement('div');help.style.cssText='font-size:10px;padding:2px 9px 5px;color:#6b6049';
        help.textContent='Kleuren: aandeel van de daglichtduur met zon. Staafhoogte: kans op ≥ 40% zon; klassen tellen niet dubbel. Oranje: kans op ≥ 80% zon (zonnig). Onder elke datum staat de bijbehorende urengrens voor de regiosteekproef; per locatie wordt met de eigen daglichtduur gerekend.';
        card.appendChild(help);
      }
      if(chart.kind==='sun-plume'){
        const key=document.createElement('div');key.style.cssText='font-size:11px;padding:2px 9px 5px;color:#805614';
        key.textContent='Oranje lijn: mediaan (P50) · gele band: P20–P80 · ontbrekende dagen: —';card.appendChild(key);
        const help=document.createElement('div');help.style.cssText='font-size:10px;padding:2px 9px 5px;color:#6b6049';
        help.textContent='De uur-as groeit mee met de verwachting. Een mediaan van 0 uur sluit zon in andere scenario’s niet uit.';card.appendChild(help);
      }
      if(chart.kind==='rain-chance'){
        const key=document.createElement('div');
        key.style.cssText='display:flex;gap:13px;flex-wrap:wrap;padding:2px 9px 5px;font-size:11px;color:#34536d';
        for(const [label,color] of [['1–<3 mm','#188bd0'],['3–<10 mm','#174c93'],['≥ 10 mm','#f4b42f']]){
          const item=document.createElement('span');item.textContent='■ '+label;item.style.color=color;key.appendChild(item);
        }
        card.appendChild(key);
        const detail=document.createElement('div');detail.textContent='De kleuren vormen elkaar uitsluitende klassen. De totale staafhoogte is de kans op ≥ 1 mm; geen dubbeltelling.';
        detail.style.cssText='font-size:10px;padding:0 9px 5px;color:#5b7587';card.appendChild(detail);
      }
      if(chart.kind==='rain-plume'){
        const key=document.createElement('div');
        key.style.cssText='display:flex;gap:13px;flex-wrap:wrap;padding:2px 9px 5px;font-size:11px;color:#34536d';
        const med=document.createElement('span');med.textContent='■ Verwachte hoeveelheid (mediaan P50)';
        med.style.color='#1766a5';key.appendChild(med);card.appendChild(key);
        const wet=samples.map((v,i)=>({v,i})).filter(o=>o.v&&o.v.every(Number.isFinite)&&o.v[1]>=.5)
          .sort((a,b)=>b.v[1]-a.v[1]).slice(0,2);
        if(wet.length){
          const range=document.createElement('div');
          const fmt=n=>n.toFixed(1).replace('.',',');
          range.textContent='Spreiding natste dagen (P20–P80): '+wet.map(o=>
            short(dates[o.i])+' '+fmt(o.v[0])+'–'+fmt(o.v[2])+' mm').join(' · ');
          range.style.cssText='font-size:10px;padding:2px 9px 5px;color:#526f83';
          card.appendChild(range);
        }
        const help=document.createElement('div');
        help.textContent='Een mediaan van 0 mm betekent niet dat neerslag uitgesloten is; zie de neerslagkansen hieronder.';
        help.style.cssText='font-size:10px;padding:0 9px 5px;color:#526f83';card.appendChild(help);
      }
      if(chart.kind==='temp'){
        const key=document.createElement('div');key.style.cssText='display:flex;gap:14px;flex-wrap:wrap;padding:2px 9px 5px;font-size:11px;color:#34536d';
        for(const [label,color] of [['Dagmaximum','#c95746'],['Nachtminimum','#2476b7']]){
          const item=document.createElement('span');item.style.cssText='display:inline-flex;align-items:center;gap:5px';
          const swatch=document.createElement('span');swatch.style.cssText='width:13px;height:3px;background:'+color;
          item.appendChild(swatch);item.appendChild(document.createTextNode(label));key.appendChild(item);
        }
        card.appendChild(key);
      }
      if(chart.kind==='dual-chance'){
        const legend=document.createElement('div');
        legend.style.cssText='display:flex;flex-wrap:wrap;gap:12px;padding:2px 9px 5px;font-size:11px;color:#34536d';
        const labels=chart.labels||['Vorst (TN < 0 °C)','IJsdag (TX < 0 °C)'];
        for(const [label,color] of [[labels[0],chart.color],[labels[1],chart.otherColor]]){
          const item=document.createElement('span');item.style.cssText='display:inline-flex;align-items:center;gap:5px';
          const swatch=document.createElement('span');swatch.style.cssText='display:inline-block;width:11px;height:11px;border-radius:2px;background:'+color;
          item.appendChild(swatch);item.appendChild(document.createTextNode(label));legend.appendChild(item);
        }
        card.appendChild(legend);
        if(chart.otherField==='snowDepth'){
          // Show an unconditional P20-P80 snow-cover range only when the
          // snow-depth ensembles provide real, non-negative observations.
          const dated=dates.map(date=>{
            const modelRanges=available.map(m=>{
              const a=m.days[date]?.snowDepth||[];
              return a.length>=5?[quantile(a,.2),quantile(a,.8)]:null;
            }).filter(Boolean);
            return modelRanges.length?{
              date,lo:modelRanges.reduce((s,a)=>s+a[0],0)/modelRanges.length,
              hi:modelRanges.reduce((s,a)=>s+a[1],0)/modelRanges.length
            }:null;
          }).filter(Boolean);
          const peak=dated.reduce((best,d)=>!best||d.hi>best.hi?d:best,null);
          if(peak&&peak.hi>=.5){
            const detail=document.createElement('div');
            detail.style.cssText='font-size:11px;color:#496c85;padding:2px 9px 5px';
            detail.textContent='Sneeuwdek om 08:00 · grootste P20–P80-bandbreedte '+
              short(peak.date)+': '+peak.lo.toFixed(1).replace('.',',')+'–'+
              peak.hi.toFixed(1).replace('.',',')+' cm (regiosteekproef)';
            card.appendChild(detail);
          }
          if(!dated.length){
            const warning=document.createElement('div');
            warning.style.cssText='font-size:11px;color:#687f93;padding:2px 9px 5px';
            warning.textContent='Sneeuwdekgegevens niet beschikbaar; de blauwe sneeuwvalkans blijft zichtbaar.';
            card.appendChild(warning);
          }
        }
      }
    }
    if(['sun-chance','sun-plume'].includes(chart.kind)){
      const sources=chart.kind==='sun-chance'?sunChanceModels:sunModels;
      const source=document.createElement('div');source.style.cssText='font-size:10px;padding:2px 9px 3px;color:#687b86';
      source.textContent=sources.length?'Zonbron: '+sources.map(m=>modelName(m.model)).join(' + ')+' · beschikbare bronnen tellen even zwaar; dekking kan per dag verschillen.':'Geen modelbron met voldoende volledige zongegevens beschikbaar.';
      card.appendChild(source);
    }
    section.appendChild(card);
    if(chart.kind==='temp'){
      try{const wind=windCard(dates,short);if(wind)section.appendChild(wind);}
      catch(err){console.warn('Windpluim overgeslagen',String(err));}
    }
  }
  const source=document.createElement('div');
  source.style.cssText='background:#fff;border:1px solid #d5e5ee;border-radius:10px;padding:12px;color:#36566b;font-size:12px;line-height:1.5';
  const sourceHeading=document.createElement('div');sourceHeading.style.cssText='font-weight:700;font-size:14px;margin-bottom:5px';sourceHeading.textContent='Over deze verwachting';source.appendChild(sourceHeading);
  const intro=document.createElement('div');intro.textContent='De pluimen tonen de middelste verwachting en de spreiding. Modelkansen zijn aandelen ensembleleden, geen gekalibreerde kansen. Ontbrekende gegevens tellen niet mee.';source.appendChild(intro);
  const label=document.createElement('div');label.style.cssText='font-weight:700;margin:10px 0 4px';label.textContent='Beschikbare temperatuurmodellen';source.appendChild(label);
  const groups=[];
  for(const d of dates){
    const names=available.filter(m=>(m.days[d]?.tx||[]).length>=5).map(m=>modelName(m.model)).join(' + ');
    const last=groups[groups.length-1];if(last&&last.names===names){last.end=d;}else{groups.push({start:d,end:d,names});}
  }
  const fmt=d=>new Intl.DateTimeFormat('nl-NL',{day:'numeric',month:'long',timeZone:'UTC'}).format(new Date(d+'T12:00:00Z'));
  for(const g of groups){const row=document.createElement('div');row.style.cssText='display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 12px;border-top:1px solid #e4edf2;padding:5px 0';const period=document.createElement('span');period.textContent=fmt(g.start)+(g.start===g.end?'':' t/m '+fmt(g.end));const models=document.createElement('span');models.style.fontWeight='600';models.textContent=g.names||'Geen gegevens';row.append(period,models);source.appendChild(row);}
  const sourceNote=document.createElement('div');sourceNote.style.cssText='font-size:10px;color:#5b7587;margin-top:6px';sourceNote.textContent='P20/P50/P80 per model, daarna gemiddeld. Bronnen tellen even zwaar; dekking verschilt per variabele. Ophaaltijd is geen modelruntijd.';source.appendChild(sourceNote);section.appendChild(source);
  variants[horizon]=section.outerHTML;
  if(horizon===15){const risks=root.querySelector('.ricoRiskBox'); if(risks)risks.insertAdjacentElement('afterend',section); else root.appendChild(section);}
  }
  dates=fullDates;
  const extendedDays=dates.map(date=>({date,tx:tempStats(date,'tx'),tn:tempStats(date,'tn'),rain:tempStats(date,'rain'),sun:tempStats(date,'sun'),sources:available.filter(m=>(m.days[date]?.tx||[]).length>=5).map(m=>modelName(m.model))}));
  return {plumeData,extendedDays,variants,available:available.map(m=>m.model),plots:charts.map(c=>c.title),dateCount:dates.length,
    sunMembers:available.map(m=>({model:m.model,days:Object.fromEntries(sunDates.map(d=>[d,m.days[d]?.sun||[]]))})),sunshineSources:sunModels.map(m=>m.model),sunChanceSources:sunChanceModels.map(m=>m.model),
    fetchedAt:available.length?fetchedAt:null,
    scanAt:Number(root.dataset.scanSavedAt)||null};
}
""")
                extended_days=plume_info.pop('extendedDays',[])
                variants=plume_info.pop('variants',{})
                plume_data=plume_info.pop('plumeData',None)
                if plume_data:
                    (OUT/'pluimdata.json').write_text(json.dumps(plume_data,ensure_ascii=False),encoding='utf-8')
                (OUT/'pluimvarianten.json').write_text(json.dumps(variants,ensure_ascii=False),encoding='utf-8')
                sun_members=plume_info.pop('sunMembers',[])
                (OUT/'zonleden.json').write_text(json.dumps({'models':sun_members,'fetchedAt':plume_info.get('fetchedAt')},ensure_ascii=False),encoding='utf-8')
                print('Randstad-pluimen:', json.dumps(plume_info,ensure_ascii=False),flush=True)
                if plume_info.get('scanAt') and plume_info.get('fetchedAt'):
                    print('Modelscan versus ensemble-ophaalmeting (geen claim over run):',
                          {'dagscan': plume_info['scanAt'], 'ensemble_opgehaald': plume_info['fetchedAt']},flush=True)
                plume_card=forecast.locator('#ricoExportRandstadPlumes')
                plume_png=await plume_card.screenshot(type='png',animations='disabled',timeout=20000)
                if len(plume_png)>10000:
                    plume_image_url='data:image/png;base64,'+base64.b64encode(plume_png).decode('ascii')
            except Exception as exc:
                print('Randstad-pluimen tijdelijk niet beschikbaar, bestaande 10-daagse blijft publiceerbaar:',str(exc),flush=True)

            # De Randstad-ensemblepluimen vervangen het oudere blok met losse
            # modelondersteuningstegels. Dat scheelt duplicatie en nulpercentages.
            # Verwijder uitsluitend het presentatiedeel in de exportbrowser;
            # de modelscan, dagregels en data blijven ongewijzigd.
            removed_risks = await forecast.evaluate("""el => {
              let count=0;
              for (const node of el.querySelectorAll('.ricoRiskBox')) {node.remove();count++}
              return count;
            }""")
            print(f'Overbodig weerkansenblok uit WordPress-PNG verwijderd: {removed_risks}',flush=True)
            print('Randstad-weerbericht:',json.dumps(narrative,ensure_ascii=False),flush=True)
            if narrative['words'] < 25 or narrative['words'] > 145:
                raise RuntimeError('Randstad-weerbericht buiten de afgesproken lengte.')
            # Visuele vijfdaagse boven de uitgebreide Randstad-10-daagse.
            # Alleen reeds gevalideerde DAG-waarden; geen API-calls of uurmix.
            strip_info = await forecast.evaluate(r"""(root,ensembleDays) => {
              const rows=[...root.querySelectorAll('.rico5DayRow')].slice(0,10);
              if(rows.length!==10)throw Error('Geen vijf volledige Randstad-dagen voor de overzichtsstrook');
              const number=(node,key)=>{const raw=node.dataset[key];return raw==null||raw===''?null:Number(raw)};
              const symbol=(type,rain)=>{
                const t=(type||'').toLowerCase();
                if(/onweer/.test(t))return '⛈️';
                if(/sneeuw/.test(t))return '🌨️';
                if(/regenachtig|regen/.test(t)||Number.isFinite(rain)&&rain>=3)return '🌧️';
                if(/bui/.test(t)||Number.isFinite(rain)&&rain>=1)return '🌦️';
                if(/zonnig|veel zon/.test(t))return '☀️';
                if(/vrij zonnig/.test(t))return '🌤️';
                if(/zon/.test(t))return '⛅';
                if(/mist|nevel/.test(t))return '🌫️';
                return '☁️';
              };
              const header=document.createElement('section');header.id='ricoExportRandstadFiveStrip';
              header.setAttribute('aria-label','Randstad: vijf dagen in een oogopslag');
              header.style.cssText='box-sizing:border-box;margin:9px 8px 12px;padding:12px 10px 13px;border-radius:13px;border:1px solid #c3dceb;background:#f7fbff;font:13px Arial,sans-serif;color:#164b6d';
              const title=document.createElement('div');title.textContent='Randstad · 10 dagen in één oogopslag';
              title.style.cssText='font-size:15px;font-weight:850;color:#07527a;margin:0 0 9px';header.appendChild(title);
              const grid=document.createElement('div');grid.style.cssText='display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:5px';
              const data=[];
              const laterRain=(rain,date,index)=>{
                if(!Number.isFinite(rain))return '—';
                if(index<5)return rain.toLocaleString('nl-NL',{maximumFractionDigits:1})+' mm';
                const band=ensembleDays.find(x=>x.date===date&&x.sources?.length)?.rain;
                if(Array.isArray(band)&&band.length===3&&band.every(x=>Number.isFinite(x)&&x>=0)&&band[0]<=band[1]&&band[1]<=band[2]){
                  const lo=Math.floor(band[0]),hi=Math.ceil(band[2]);
                  if(hi>lo)return lo+'–'+hi+' mm';
                  if(hi===0)return '0 mm';
                  return 'ca. '+hi+' mm';
                }
                return rain===0?'0 mm':rain<1?'<1 mm':'ca. '+Math.round(rain)+' mm';
              };
              for(const row of rows){
                const date=row.dataset.date,max=number(row,'max'),min=number(row,'min'),rain=number(row,'rain');
                if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||![max,min].every(Number.isFinite))throw Error('Onvolledige dagwaarde in Randstad-strook');
                const dayName=new Intl.DateTimeFormat('nl-NL',{weekday:'short',day:'numeric',timeZone:'UTC'}).format(new Date(date+'T12:00:00Z')).replace('.','');
                const ico=symbol(row.dataset.type,rain);
                const item=document.createElement('div');
                item.style.cssText='box-sizing:border-box;text-align:center;min-width:0;padding:9px 1px 8px;border:1px solid #d6e7f3;border-radius:10px;background:#fff';
                const dateEl=document.createElement('div');dateEl.textContent=dayName; if(date.endsWith('-12-25')||date.endsWith('-12-26')||date.endsWith('-01-01')){dateEl.textContent+=' · '+(date.endsWith('-12-25')?'1e kerst':date.endsWith('-12-26')?'2e kerst':'Nieuwjaar');dateEl.style.whiteSpace='normal';}dateEl.style.cssText='font-size:11px;font-weight:800;color:#4f6b7f;white-space:normal';
                const icon=document.createElement('div');icon.textContent=ico;icon.style.cssText='font-size:25px;line-height:1.4;margin:2px 0';
                const hi=document.createElement('div');hi.textContent=`${Math.round(max)}°`;hi.style.cssText='font-size:26px;line-height:1.1;font-weight:900;color:#c33c36';
                const lo=document.createElement('div');lo.textContent=`${Math.round(min)}°`;lo.style.cssText='font-size:17px;line-height:1.35;font-weight:750;color:#1977b7';
                const bar=document.createElement('div');bar.style.cssText=`height:${Math.max(12,Math.min(65,24+max*2))}px;width:20px;margin:3px auto;border-radius:6px;background:linear-gradient(#f4b442,#008bb9)`;const wet=document.createElement('div');wet.textContent=laterRain(rain,date,data.length);wet.style.fontSize='10px';item.append(dateEl,icon,hi,bar,lo,wet);grid.appendChild(item);
                data.push({date,max,min,rain,sun:number(row,'sun'),windKmh:number(row,'wind'),confidence:row.querySelector('.rico5DayConfidence')?.textContent?.trim()||'',type:row.dataset.type||'',symbol:ico,day:dayName});
              }
              header.appendChild(grid);
              const footer=document.createElement('div');footer.textContent='Rood: maximum · blauw: minimum · vanaf dag 6: neerslagband P20–P80 of afgeronde dagmix';
              footer.style.cssText='font-size:10px;color:#54748b;margin-top:9px;line-height:1.35';header.appendChild(footer);
              const intro=root.querySelector('#ricoExportRandstadNarrative');
              if(!intro||!intro.parentNode)throw Error('Randstad-weerbericht ontbreekt vóór overzichtsstrook');
              intro.parentNode.insertBefore(header,intro); intro.remove();
              return {days:data,created:true};
            }""", extended_days)
            print('Randstad-vijfdaagse strook:', len(strip_info['days']),'dagen uit gevalideerde dagscan',flush=True)

            # PNG-captures volgen na de nationale kaart en het terugbrengen tot zeven dagregels.
            # V101.0: publiceer ook de volledige Randstad 10-daagse uit DEZELFDE
            # landelijke scan als de widget. Geen tweede ophaalronde, geen andere
            # modelrun en geen terugval op niet-regionale Houten-daggegevens.
            regional = await widget_page.evaluate("""async () => {
              if(typeof drawRandstadCardsPng!=='function')
                throw new Error('De Randstad-PNG-functie ontbreekt');
              const picture=await drawRandstadCardsPng({strict:true,returnDataUrl:true});
              const safeNumber=v=>v==null||v===''||v==='null'||v==='undefined'?null:Number(v);
              const compact=[...document.querySelectorAll('#ricoWidgetFacts .rico5DayRow')].map(el=>({
                date:el.dataset.date,max:safeNumber(el.dataset.max),min:safeNumber(el.dataset.min),
                rain:safeNumber(el.dataset.rain),sun:safeNumber(el.dataset.sun),
                wind:safeNumber(el.dataset.wind),type:el.dataset.type
              }));
              const scanAt=document.getElementById('ricoWidgetFacts')?.dataset.scanSavedAt;
              const latest=JSON.parse(localStorage.getItem('rico-national-scan-v75-35punten')||'null')?.savedAt;
              if(String(latest)!==String(scanAt))throw new Error('De modelscan veranderde tijdens de PNG-export.');
              return {picture,compact,scanAt};
            }""")
            big = regional['picture']
            compact = regional['compact']
            if len(big['rows']) != 10 or len(compact) != 10:
                raise RuntimeError('Randstadkaart en widget hebben niet het juiste aantal dagen.')
            def near(a,b):
                if a is None or b is None: return a is b
                return abs(float(a)-float(b)) < 0.000001
            for a,b in zip(big['rows'],compact):
                for field in ('date','max','min','rain','sun','wind','type'):
                    if not (near(a.get(field),b.get(field)) if field not in ('date','type') else a.get(field)==b.get(field)):
                        raise RuntimeError(f'Randstadkaart en widget verschillen op {a.get("date")} veld {field}: {a.get(field)} vs {b.get(field)}.')
            if not str(big['dataUrl']).startswith('data:image/png;base64,'):
                raise RuntimeError('De Randstad 10-daagse leverde geen geldige PNG.')
            # De gecontroleerde app-tekening blijft een synchronisatiecheck,
            # maar de uiteindelijke WordPress-PNG gebruikt de rijkere DOM-layout:
            # zeven dagen, vijfdaagse strook, later landelijke kaart en pluimen.
            # Nationale driedaagse NA de Randstad-dagregels en VOOR de pluimen. Geen nieuwe API-calls: exact dezelfde, reeds
            # gevalideerde landelijke dagscan uit lokale opslag wordt gebruikt.
            # Nationaal zijn dit *ruimtelijke* verschillen tussen scanpunten;
            # niet te verwarren met ensemble- of modelonzekerheid.
            try:
                national_url = await widget_page.evaluate(r"""({cacheKey,firstDate}) => {
                  let pack;
                  try { pack=JSON.parse(localStorage.getItem(cacheKey)||'null') } catch(e){return null}
                  if(!pack||!Array.isArray(pack.days))return null;
                  const start=new Date(firstDate+'T12:00:00Z');
                  const dates=Array.from({length:3},(_,i)=>new Date(start.getTime()+i*86400000).toISOString().slice(0,10));
                  const validDay=dates.map(date=>pack.days.find(d=>d.date===date));
                  const finite=v=>typeof v==='number'&&Number.isFinite(v);
                  if(validDay.some(d=>!d||!Array.isArray(d.pts)||d.pts.filter(p=>finite(p.tx)&&finite(p.tn)).length<12))return null;
                  const median=a=>{const b=a.filter(finite).sort((x,y)=>x-y);return b.length?b[Math.floor((b.length-1)/2)]+(b.length%2?0:(b[Math.floor(b.length/2)]-b[Math.floor((b.length-1)/2)])/2):null};
                  const avg=a=>{const b=a.filter(finite);return b.length?b.reduce((x,y)=>x+y,0)/b.length:null};
                  const bft=v=>!finite(v)?'—':v<6?1:v<12?2:v<20?3:v<29?4:v<39?5:v<50?6:v<62?7:v<75?8:9;
                  const r=n=>finite(n)?Math.round(n):'—';
                  const coastNames=new Set(['Texel','Terschelling','Den Helder','IJmuiden','Scheveningen','Vlissingen','Schiermonnikoog','Harlingen']);
                  const coast=p=>coastNames.has(p.point?.n);
                  const inEast=p=>finite(p.point?.lon)&&p.point.lon>=5.4&&!coast(p);
                  const region=(pts,fn)=>pts.filter(fn);
                  const range=a=>{const b=a.filter(finite);return b.length?`${Math.round(Math.min(...b))}–${Math.round(Math.max(...b))}°`:'—';};
                  const daylight=date=>{
                    const d=new Date(date+'T12:00:00Z');const start=new Date(Date.UTC(d.getUTCFullYear(),0,0));
                    const n=(d-start)/86400000;const dec=23.44*Math.PI/180*Math.sin(2*Math.PI*(n-81)/365);
                    const lat=52.1*Math.PI/180;
                    const h=Math.acos(Math.max(-1,Math.min(1,-Math.tan(lat)*Math.tan(dec))));
                    return h*24/Math.PI;
                  };
                  const weather=(rain,sun,date)=>{
                    if(finite(rain)&&rain>=8)return 'Regenachtig';
                    if(finite(rain)&&rain>=1)return 'Buien of regen';
                    if(!finite(sun))return finite(rain)?'Overwegend droog':'Weerbeeld beperkt';
                    const frac=sun/Math.max(1,daylight(date));
                    return frac>=.8?'Zonnig':frac>=.6?'Vrij zonnig':frac>=.4?'Zon en wolken':frac>.2?'Veel bewolking':'Geheel bewolkt';
                  };
                  // Per scanpunt opnieuw de gewogen DAG-modelmediaan bepalen.
                  // De modelgewichten volgen de centrale Ricoweer-dagmix; individuele
                  // modellen tellen maar eenmaal mee. Ensemble-P50 is hier NIET per
                  // 35 punten aanwezig en wordt daarom niet stilzwijgend verzonnen.
                  const modelWeight=(key,lead)=>{
                    const short={harmonie:3.2,icon_d2:3.3,arome:3.0,icon:2.5,arpege:2.2,ecmwf:1.65,gfs:1.3,aifs:1.3,gem:1.5};
                    const mid={icon:1.55,arpege:1.35,ecmwf:1.9,gfs:1.4,aifs:1.45,gem:1.55};
                    const long={ecmwf:1.85,gfs:1.45,aifs:1.45,arpege:1.05,icon:1.05,gem:1.55};
                    return (lead<=2?short:lead<=4?mid:long)[key]||1;
                  };
                  const weightedMedian=(a)=>{
                    const b=a.filter(x=>finite(x.v)&&finite(x.w)&&x.w>0).sort((x,y)=>x.v-y.v);
                    if(!b.length)return null;
                    const mid=b.reduce((s,x)=>s+x.w,0)/2;let sum=0;
                    for(const x of b){sum+=x.w;if(sum>=mid)return x.v}return b[b.length-1].v;
                  };
                  const modelPoint=(p,lead)=>{
                    const a=Array.isArray(p.modelVals)?p.modelVals:[];
                    const unique=new Map();
                    for(const x of a)if(x&&x.key&&!unique.has(x.key))unique.set(x.key,x);
                    const vals=[...unique.values()];
                    // Niet ongemerkt terugvallen op een ongewogen puntwaarde.
                    if(vals.length<2)return null;
                    const calc=k=>weightedMedian(vals.map(x=>({v:x[k],w:modelWeight(x.key,lead)})));
                    return {...p,tx:calc('tx'),tn:calc('tn'),rain:median(vals.map(x=>x.rain)),sun:median(vals.map(x=>x.sun)),wind:median(vals.map(x=>x.wind)),snow:median(vals.map(x=>x.snow)),modelCount:vals.length};
                  };
                  // Elk gebied krijgt één stem in de nationale mediaan. De kust,
                  // Randstad en dicht bemonsterde regio's domineren zo niet.
                  const zone=p=>{
                    const n=p.point?.n||'',r=p.point?.r||'',lat=p.point?.lat,lon=p.point?.lon;
                    if(coast(p)||r==='Randstad-kust'||['Hoek van Holland','Middelburg'].includes(n))return 'Kust';
                    if(r==='Wadden'||r==='Noord'||(finite(lat)&&lat>=52.8))return 'Noord';
                    if(r==='Zuid'||(finite(lat)&&lat<=51.65))return 'Zuid';
                    if(finite(lon)&&lon>=5.65)return 'Oost';
                    return 'Midden';
                  };
                  const zones=['Kust','Noord','Midden','Oost','Zuid'];
                  const regionalMedian=(pts,k)=>median(zones.map(z=>median(pts.filter(p=>zone(p)===z).map(p=>p[k]))));
                  const data=validDay.map((d,i)=>{
                    const lead=Number.isFinite(d.lead)?d.lead:i;
                    const pts=d.pts.map(p=>modelPoint(p,lead)).filter(p=>p&&finite(p.tx)&&finite(p.tn));
                    if(pts.length<12||zones.filter(z=>pts.some(p=>zone(p)===z)).length<4)return null;
                    const kust=region(pts,p=>zone(p)==='Kust'),oost=region(pts,p=>zone(p)==='Oost'),binnen=region(pts,p=>zone(p)!=='Kust');
                    const mx=regionalMedian(pts,'tx'),mn=regionalMedian(pts,'tn');
                    const rain=regionalMedian(pts,'rain'),sun=regionalMedian(pts,'sun'),wind=regionalMedian(pts,'wind');
                    const cMax=median(kust.map(p=>p.tx)),eMax=median(oost.map(p=>p.tx));
                    const cMin=median(kust.map(p=>p.tn)),iMin=median(binnen.map(p=>p.tn));
                    const cWind=median(kust.map(p=>p.wind)),iWind=median(binnen.map(p=>p.wind));
                    const wetK=median(kust.map(p=>p.rain)),wetE=median(oost.map(p=>p.rain));
                    const localWet=pts.filter(p=>finite(p.rain)&&p.rain>=1).length;
                    // Toon elke dag de werkelijke verschillen in vijf landsdelen,
                    // zelfs wanneer die kleiner zijn dan de signaaldrempels.
                    // De waarden zijn ruimtelijke regiomedianen, geen onzekerheidsinterval.
                    const regionValues=zones.map(z=>{
                      const regionPts=pts.filter(p=>zone(p)===z);
                      return {name:z, max:median(regionPts.map(p=>p.tx)),
                        min:median(regionPts.map(p=>p.tn)),
                        rain:median(regionPts.map(p=>p.rain)),
                        sun:median(regionPts.map(p=>p.sun)),
                        samples:regionPts.length};
                    });
                    const differences=[];
                    if(finite(cMax)&&finite(eMax)&&Math.abs(cMax-eMax)>=2)differences.push(cMax>eMax?'Kust overdag zachter':'Oosten overdag warmer');
                    if(finite(cMin)&&finite(iMin)&&cMin-iMin>=2)differences.push('Binnenland koudere nachten');
                    if(finite(cWind)&&finite(iWind)&&cWind-iWind>=8)differences.push('Kust duidelijk meer wind');
                    if(finite(wetK)&&finite(wetE)&&Math.abs(wetK-wetE)>=2)differences.push(wetK>wetE?'Meer neerslag aan de kust':'Oosten natter');
                    if(pts.some(p=>finite(p.snow)&&p.snow>=.1))differences.push('Lokaal sneeuwsignaal');
                    if(localWet>=2&&finite(rain)&&rain<1)differences.push('Regionaal kans op buien');
                    // Een korte inhoudelijke weersverwachting in plaats van
                    // terugkerende labels 'Koudste nacht' of 'Weinig verschillen'.
                    // Alleen dagelijkse modelwaarden, geen uurwaarden of verzonnen kans.
                    const coldest=regionValues.filter(z=>finite(z.min)).sort((a,b)=>a.min-b.min);
                    const warmest=regionValues.filter(z=>finite(z.max)).sort((a,b)=>b.max-a.max);
                    const hasFrost=coldest.length&&coldest[0].min<0;
                    const hasModerateFrost=coldest.length&&coldest[0].min<=-5;
                    const frostText=hasModerateFrost?'met lokaal matige vorst':hasFrost?'met lichte vorst':'zonder vorstsignaal';
                    const coastBreezy=finite(cWind)&&finite(iWind)&&cWind-iWind>=8;
                    const regionalShowers=localWet>=Math.max(2,Math.ceil(pts.length*.18));
                    const cloudy=finite(sun)&&sun/Math.max(1,daylight(d.date))<=.2;
                    let forecast;
                    if(finite(rain)&&rain>=8)forecast='Veel bewolking en perioden met regen.';
                    else if(regionalShowers||finite(rain)&&rain>=1)
                      forecast=finite(sun)&&sun/Math.max(1,daylight(d.date))>=.4
                        ?'Zon en wolken, regionaal een bui.':'Wolkenvelden met kans op buien.';
                    else if(cloudy)forecast=hasFrost?'Overwegend grijs; in de nacht kans op vorst.':'Veel bewolking, maar overwegend droog.';
                    else if(finite(sun)&&sun/Math.max(1,daylight(d.date))>=.8)
                      forecast=hasFrost?'Zonnig en droog; in de nacht lichte vorst.':'Veel zon en overwegend droog.';
                    else if(finite(sun)&&sun/Math.max(1,daylight(d.date))>=.6)
                      forecast=coastBreezy?'Vrij zonnig en droog; aan zee meer wind.':'Vrij zonnig met overwegend droog weer.';
                    else if(finite(sun))forecast=hasFrost?'Af en toe zon; in de nacht lichte vorst.':'Wolken en zon, op veel plaatsen droog.';
                    else forecast=finite(rain)?'Overwegend droog; bewolkingsbeeld onzeker.':'Weerbeeld beperkt door ontbrekende modelgegevens.';
                    // Bij kans op matige vorst de kwalificatie in zonnige dagen bijstellen.
                    if(hasModerateFrost&&forecast.includes('lichte vorst'))forecast=forecast.replace('lichte vorst','lokaal matige vorst');
                    const name=new Intl.DateTimeFormat('nl-NL',{weekday:'short',day:'numeric',month:'short',timeZone:'UTC'}).format(new Date(d.date+'T12:00:00Z')).replace('.','');
                    const count=Math.round(median(pts.map(p=>p.modelCount))||0);
                    const feels=finite(mx)&&mx<5&&finite(wind)&&wind>=12?13.12+0.6215*mx-11.37*Math.pow(wind,0.16)+0.3965*mx*Math.pow(wind,0.16):null;
                    let wx=weather(rain,sun,d.date);
                    if(localWet>=Math.max(2,Math.ceil(pts.length*.18))&&finite(rain)&&rain<1)wx='Regionaal buien';
                    return {name,feels,max:mx,min:mn,maxRange:range(pts.map(p=>p.tx)),minRange:range(pts.map(p=>p.tn)),rain,sun,wind,weather:wx,forecast,count,regionValues,date:d.date,daylightHours:daylight(d.date)};
                  });
                  if(data.some(d=>!d))return null;
                  // Zes verbeteringen in de landelijke PNG, zonder extra verzoeken:
                  // ruimtelijke verschillen, neerslagintensiteit, bijzonderheden,
                  // temperatuurtrend, subtiele regiokleuren en zonpercentage.
                  // Alle beweringen gebruiken uitsluitend de gevalideerde DAG-scan.
                  const clean=t=>String(t||'').replace(/\s+/g,' ').trim();
                  const tempBand=d=>{
                    const a=d.regionValues.filter(z=>finite(z.max)).map(z=>z.max);
                    return a.length?`${r(Math.min(...a))} tot ${r(Math.max(...a))} graden`:`${r(d.max)} graden`;
                  };
                  const dry=d=>finite(d.rain)&&d.rain<.5;
                  const sunPct=d=>finite(d.sun)&&finite(d.daylightHours)&&d.daylightHours>0
                    ?Math.max(0,Math.min(100,Math.round(100*d.sun/d.daylightHours))):null;
                  for(let i=0;i<data.length;i++){
                    const d=data[i],prev=i?data[i-1]:null;
                    const regs=d.regionValues.filter(z=>finite(z.max));
                    const minReg=d.regionValues.filter(z=>finite(z.min));
                    const maxVal=regs.length?Math.max(...regs.map(z=>z.max)):null;
                    const minVal=regs.length?Math.min(...regs.map(z=>z.max)):null;
                    const coast=regs.find(z=>z.name==='Kust');
                    const inland=regs.filter(z=>z.name!=='Kust');
                    const inlandMax=inland.length?median(inland.map(z=>z.max)):null;
                    const frost=minReg.length?Math.min(...minReg.map(z=>z.min)):null;
                    const ice=regs.some(z=>z.max<0); // TX < 0: echte ijsdagdefinitie
                    const pct=sunPct(d);
                    const rising=prev&&finite(prev.max)&&finite(d.max)?d.max-prev.max:null;
                    const wetter=prev&&finite(prev.rain)&&finite(d.rain)&&prev.rain<1&&d.rain>=1.5;
                    const regionContrast=finite(maxVal)&&finite(minVal)&&maxVal-minVal>=3;
                    let tag='',sentence='';
                    // Neerslag >6 mm is wezenlijk anders dan een kleine buienkans.
                    if(finite(d.rain)&&d.rain>=6){
                      tag='Natte dag';
                      sentence=`Regenachtig met circa ${r(d.rain)} mm neerslag`+(finite(d.wind)&&bft(d.wind)>=5?' en veel wind.':'.');
                    } else if(wetter){
                      tag='Weersomslag';
                      sentence=finite(d.rain)&&d.rain>=3
                        ?`Omslag naar regenachtig weer (circa ${r(d.rain)} mm).`
                        :'Meer bewolking en plaatselijk regen of buien.';
                    } else if(finite(d.rain)&&d.rain>=2){
                      tag='Neerslag';sentence=`Regelmatig regen of buien, circa ${r(d.rain)} mm.`;
                    } else if(regionContrast&&coast&&finite(inlandMax)&&coast.max-inlandMax>=3){
                      tag='Regionaal verschil';
                      sentence=`Aan de kust zachter (${r(coast.max)}°) dan landinwaarts (${r(inlandMax)}°).`;
                    } else if(finite(rising)&&rising>=3){
                      tag='Zachter';sentence=`Duidelijk zachter dan gisteren (+${r(rising)}°), `+(dry(d)?'overwegend droog.':'met kans op een bui.');
                    } else if(finite(rising)&&rising<=-3){
                      tag='Kouder';sentence=`Duidelijk kouder dan gisteren (${r(rising)}°), `+(dry(d)?'meestal droog.':'met kans op neerslag.');
                    } else if(ice&&dry(d)){
                      tag='Kans op ijsdag';sentence='Regionaal een maximum onder nul mogelijk; '+(pct!==null&&pct>=60?'flink wat zon.':'overwegend droog.');
                    } else if(finite(frost)&&frost<=-5&&dry(d)){
                      tag='Koude nacht';sentence='In de nacht plaatselijk matige vorst; overdag '+tempBand(d)+'.';
                    } else if(pct!==null&&pct>=80&&dry(d)){
                      tag='Veel zon';sentence='Zonnig en droog'+(finite(frost)&&frost<0?'; in de nacht lichte vorst.':'.');
                    } else if(pct!==null&&pct>=60&&dry(d)){
                      tag='Vrij zonnig';sentence='Flinke zonnige perioden en overwegend droog.';
                    } else if(pct!==null&&pct<=20&&dry(d)){
                      tag='Grijs';sentence='Veel bewolking en overwegend droog.';
                    } else if(dry(d)){
                      tag='Droog';sentence='Zon en wolken, op veel plaatsen droog.';
                    } else if(finite(d.rain)&&d.rain>=1){
                      tag='Buiig';sentence='Wolkenvelden met kans op regen of buien.';
                    } else {
                      tag='Weerbeeld';sentence=clean(d.forecast);
                    }
                    // Geen repetitieve labels als omstandigheden weinig veranderen.
                    if(i&&data[i-1].tag===tag&&['Veel zon','Vrij zonnig','Grijs','Droog'].includes(tag)){
                      tag='';sentence=tag===''&&dry(d)?(pct!==null&&pct>=60?'Opnieuw veel zon en droog.':'Ook vandaag overwegend droog met wolkenvelden.') : sentence;
                    }
                    d.tag=tag;d.forecast=clean(sentence);d.sunPercent=pct;
                  }
                  // Markeer alleen een werkelijk onderscheidende warmste/koudste
                  // dag indien nog geen meteorologisch urgenter aandachtspunt.
                  const maxList=data.map(x=>x.max).filter(finite),rainList=data.map(x=>x.rain).filter(finite);
                  const topTemp=maxList.length?Math.max(...maxList):null;
                  const lowTemp=maxList.length?Math.min(...maxList):null;
                  for(const d of data){
                    if(['Natte dag','Weersomslag','Kans op ijsdag'].includes(d.tag))continue;
                    if(finite(topTemp)&&d.max===topTemp&&data.filter(x=>finite(x.max)&&Math.abs(x.max-topTemp)<.5).length===1&&topTemp-lowTemp>=3){
                      d.tag='Warmste dag';
                      if(!/zachter|graden/i.test(d.forecast))d.forecast=`De zachtste dag, met ${tempBand(d)}; `+(dry(d)?'overwegend droog.':'kans op neerslag.');
                    } else if(finite(lowTemp)&&d.max===lowTemp&&data.filter(x=>finite(x.max)&&Math.abs(x.max-lowTemp)<.5).length===1&&topTemp-lowTemp>=3){
                      d.tag='Koudste dag';
                      if(!/kouder|graden/i.test(d.forecast))d.forecast=`De koudste dag met ${tempBand(d)}; `+(dry(d)?'meestal droog.':'kans op neerslag.');
                    }
                  }
                  const weatherIcon=(w)=>{
                    if(w==='Regenachtig')return '🌧️';
                    if(w==='Buien of regen'||w==='Regionaal buien')return '🌦️';
                    if(w==='Zonnig')return '☀️';
                    if(w==='Vrij zonnig')return '🌤️';
                    if(w==='Zon en wolken')return '⛅';
                    if(w==='Veel bewolking')return '🌥️';
                    if(w==='Geheel bewolkt')return '☁️';
                    return '🌤️';
                  };
                  const width=1000,height=949;
                  const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height;
                  const c=canvas.getContext('2d');
                  c.fillStyle='#edf7fd';c.fillRect(0,0,width,height);
                  c.fillStyle='#084b74';c.font='bold 40px Arial';c.fillText('🇳🇱 Nederland · komende 3 dagen',28,51);
                  c.fillStyle='#526e84';c.font='21px Arial';c.fillText('Landelijke modelmix · verschillen tussen 5 landsdelen',28,86);
                  const roundRect=(x,y,w,h,r,fill,stroke)=>{
                    c.beginPath();c.roundRect(x,y,w,h,r);
                    if(fill){c.fillStyle=fill;c.fill()}
                    if(stroke){c.strokeStyle=stroke;c.lineWidth=1.6;c.stroke()}
                  };
                  // Bovenaan de nationale hoofdverwachting; onder elke dag de
                  // regionale maxima/minima naast elkaar, zodat het overzicht
                  // niet een verkorte kopie van de Randstadverwachting is.
                  for(let i=0;i<3;i++){
                    const d=data[i],y=112+i*260;
                    roundRect(13,y,974,250,17,i%2?'#ffffff':'#f7fcff','#c9dfed');
                    c.strokeStyle='#d4e4ed';c.lineWidth=2;
                    c.beginPath();c.moveTo(183,y+15);c.lineTo(183,y+146);c.moveTo(822,y+15);c.lineTo(822,y+146);c.stroke();
                    c.fillStyle='#133e5e';c.font='bold 26px Arial';c.fillText(d.name,30,y+35);
                    c.fillStyle='#687f91';c.font='17px Arial';c.fillText(`max ${d.maxRange}`,30,y+84);
                    c.fillText(`min ${d.minRange}`,30,y+107);
                    c.font='49px "Noto Color Emoji","Segoe UI Emoji",sans-serif';
                    c.fillText(weatherIcon(d.weather),200,y+66);
                    c.fillStyle='#153e5d';c.font='bold 27px Arial';c.fillText(d.weather,288,y+34);
                    const sun=finite(d.sun)?`${r(d.sun)} u zon${d.sunPercent!==null?` (${d.sunPercent}%)`:''}`:'zon onbekend';
                    const rain=finite(d.rain)?`${d.rain.toFixed(1).replace('.',',')} mm`:'neerslag onbekend';
                    const wind=finite(d.wind)?`${bft(d.wind)} Bft`:'wind onbekend';
                    c.fillStyle='#426377';c.font='20px Arial';
                    c.fillText(`☀ ${sun}   ☂ ${rain}   ≋ ${wind}`,288,y+66);
                    if(finite(d.feels)){
                      c.fillStyle='#315a75';c.font='18px Arial';
                      c.fillText(`Voelt als ${r(d.feels)}°`,689,y+66);
                    }
                    // Korte weertekst op maximaal twee regels, echte tekstopmaak
                    // zonder truncatie of overlap met de regionale temperatuurvakjes.
                    const bx=288,by=y+107,maxTextW=518;
                    let start=bx;
                    if(d.tag){
                      c.font='bold 17px Arial';
                      const tagText=d.tag+' ·';
                      const tw=c.measureText(tagText).width;
                      roundRect(bx-4,by-20,tw+14,26,6,'#e6f4fc',null);
                      c.fillStyle='#145d82';c.fillText(tagText,bx+2,by);
                      start=bx+tw+16;
                    }
                    c.fillStyle='#245777';c.font='bold 18px Arial';
                    const wrapText=(t,firstWidth)=>{
                      const words=String(t||'').split(' ');const lines=[''];
                      for(const w of words){
                        let n=lines.length-1;
                        const limit=n===0?firstWidth:maxTextW;
                        const test=(lines[n]?lines[n]+' ':'')+w;
                        if(c.measureText(test).width>limit&&lines[n]){lines.push(w)}else{lines[n]=test;}
                      }
                      return lines;
                    };
                    const lines=wrapText(d.forecast,maxTextW-(start-bx));
                    c.fillText(lines[0]||'',start,by,maxTextW-(start-bx));
                    if(lines.length>1)c.fillText(lines.slice(1).join(' '),bx,by+28,maxTextW);
                    c.textAlign='right';
                    c.fillStyle='#b13939';c.font='bold 47px Arial';c.fillText(`${r(d.max)}°`,961,y+60);
                    c.fillStyle='#246c9b';c.font='bold 29px Arial';c.fillText(`${r(d.min)}°`,961,y+103);
                    c.textAlign='left';
                    // Vijf vaste regionale tegels, elk met eigen maximum en minimum.
                    // Ontbrekende landsdelen krijgen een streep, nooit een verzonnen waarde.
                    const x0=26,cellW=189,regionY=y+173;
                    for(let j=0;j<5;j++){
                      const z=d.regionValues[j],x=x0+j*cellW;
                      const bg=finite(z.max)?(z.max<3?'#dcecf9':z.max>=6?'#fff0e7':'#e9f3f9'):'#f1f5f7';
                      roundRect(x,regionY,179,65,9,bg,'#d0e2ee');
                      c.fillStyle='#315b77';c.font='bold 19px Arial';c.fillText(z.name,x+10,regionY+24);
                      c.fillStyle='#b13939';c.font='bold 29px Arial';c.fillText(finite(z.max)?`${r(z.max)}°`:'—',x+10,regionY+55);
                      c.fillStyle='#246c9b';c.fillText(finite(z.min)?`${r(z.min)}°`:'—',x+94,regionY+55);
                    }
                  }
                  c.fillStyle='#526e84';c.font='17px Arial';
                  c.fillText('Rood: dagmaximum · blauw: nachtminimum · elke regio telt even zwaar mee.',27,926);
                  return canvas.toDataURL('image/png');
                }""", {'cacheKey':SCAN_KEY,'firstDate':compact[0]['date']})
                if national_url and national_url.startswith('data:image/png;base64,'):
                    (OUT/'nederland-5dagen.png').write_bytes(base64.b64decode(national_url.split(',',1)[1],validate=True))
                    # Eerst zeven Randstaddagen, dan de nationale driedaagse;
                    # pluimen (10 dagen) en EC46 volgen pas daarna.
                    section=await forecast.evaluate(r"""async (root,{url})=>{
                      if(typeof url!=='string'||!url.startsWith('data:image/png;base64,'))throw Error('Landelijke PNG ontbreekt');
                      const img=document.createElement('img');img.src=url;
                      await img.decode();
                      if(!img.complete||img.naturalWidth<=0)throw Error('Landelijke PNG niet geladen');
                      img.alt='Nederland – komende 3 dagen';
                      img.style.cssText='display:block;width:100%;height:auto';
                      const old=root.querySelectorAll('.rico5DayRow');
                      if(old.length!==10)throw Error('Verwacht tien bron-dagregels vóór verkorting');
                      [...old].slice(5).forEach(node=>node.remove());
                      const header=[...root.querySelectorAll('*')].find(x=>x.children.length===0&&/Randstad · komende (?:5|10) dagen/.test(x.textContent||''));
                      if(header)header.textContent=header.textContent.replace(/komende (?:5|10) dagen/,'weersverwachting');
                      const national=document.createElement('section');national.id='ricoExportNationalThree';
                      national.style.cssText='box-sizing:border-box;margin:12px 8px;background:#edf7fd;border:1px solid #c6ddec;border-radius:13px;overflow:hidden';
                      national.appendChild(img);
                      root.appendChild(national);
                      const plume=root.querySelector('#ricoExportRandstadPlumes');
                      const ec46=root.querySelector('#ricoExportEC46');
                      if(plume)root.appendChild(plume);
                      if(ec46)root.appendChild(ec46);
                      const expected=[national,plume,ec46].filter(Boolean);
                      const actual=[...root.children].filter(node=>expected.includes(node));
                      if(actual.some((node,i)=>node!==expected[i]))throw Error('Volgorde Nederland/pluimen/EC46 onjuist');
                      const labels={days:[...root.querySelectorAll('.rico5DayRow')].map(x=>x.dataset.date),nationalImageReady:img.complete&&img.naturalWidth>0,order:actual.map(node=>node.id),plume:!!plume,ec46:!!ec46};
                      if(labels.days.length!==5)throw Error('Randstad toont niet precies vijf dagen');
                      if(plume&&root.lastElementChild!==plume&&!ec46)throw Error('Pluimvolgorde onjuist');
                      return labels;
                    }""",{'url':national_url})
                    print('Nieuwe indeling Randstad zeven dagen + Nederland drie dagen + pluimen + EC46:',section,flush=True)
                else:
                    print('Landelijke driedaagse niet volledig beschikbaar; Randstad-presentatie blijft publiceerbaar.',flush=True)
            except Exception as exc:
                # Een alleen visuele toevoeging mag geen succesvolle actuele
                # Randstad-publicatie alsnog blokkeren.
                print('Landelijke driedaagse overgeslagen; Randstad-presentatie blijft publiceerbaar:',str(exc)[:250],flush=True)
            # Bewaar dezelfde gecontroleerde indeling op de bestaande drie URL's.
            # Bij uitval van nationale data blijft de Randstad publiceerbaar.
            if await forecast.locator('.rico5DayRow').count()==10:
                await forecast.evaluate("""root=>{[...root.querySelectorAll('.rico5DayRow')].slice(5).forEach(n=>n.remove());const plume=root.querySelector('#ricoExportRandstadPlumes');const ec46=root.querySelector('#ricoExportEC46');if(plume)root.appendChild(plume);if(ec46)root.appendChild(ec46)}""")
            if await forecast.locator('.rico5DayRow').count()!=5:
                raise RuntimeError('Randstad-opmaak bevat niet vijf dagregels')
            layout_status=await forecast.evaluate("""root=>{
              const header=[...root.querySelectorAll('*')].find(x=>x.children.length===0&&/Randstad · komende (?:5|10) dagen/.test(x.textContent||''));
              if(header)header.textContent=header.textContent.replace(/komende (?:5|10) dagen/,'weersverwachting');
              const national=root.querySelector('#ricoExportNationalThree');
              const plume=root.querySelector('#ricoExportRandstadPlumes');
              const ec46=root.querySelector('#ricoExportEC46');
              const order=[national,plume,ec46].filter(Boolean);
              order.forEach(node=>root.appendChild(node));
              const img=national?.querySelector('img');
              if(national&&(!img?.complete||img.naturalWidth<=0))throw Error('Landelijke driedaagse bevat geen geladen PNG');
              return {randstadDays:root.querySelectorAll('.rico5DayRow').length,national:!!national,plumes:!!plume,ec46:!!ec46,order:order.map(node=>node.id)};
            }""")
            compact_file=OUT/'randstad-5dagen.png'
            await forecast.screenshot(path=str(compact_file),type='png',animations='disabled',timeout=50000)
            if compact_file.stat().st_size<12000:raise RuntimeError('Randstad-PNG leeg na nieuwe indeling')
            (OUT/'randstad-10dagen-compact.png').write_bytes(compact_file.read_bytes())
            (OUT/'randstad-10dagen.png').write_bytes(compact_file.read_bytes())
            # Extra testpublicaties; bestaande bestandsnamen blijven intact.
            assets = {}
            overview = forecast.locator('#ricoExportRandstadFiveStrip')
            await overview.evaluate("node => { const footer=node.lastElementChild; if(footer) footer.textContent='Rood: maximum · blauw: minimum · vanaf dag 6: neerslagband P20–P80 of afgeronde dagmix'; }")
            await overview.screenshot(path=str(OUT/'randstad-overzicht.png'),type='png',animations='disabled',timeout=20000)
            assets['overzicht']='randstad-overzicht.png'
            # Reuse the current run screenshot before later DOM changes.
            if plume_png and len(plume_png)>10000 and any(r.get('sources') for r in extended_days):
                (OUT/'pluimen.png').write_bytes(plume_png)
                assets['pluimen']='pluimen.png'
                print('Afzonderlijke pluimen gepubliceerd:',len(plume_png),flush=True)
            else:
                print('Geen bruikbare actuele pluimenscreenshot',flush=True)
            for key, selector, filename in [
                ('ec46', '#ricoExportEC46', 'ec46.png'),
            ]:
                loc = forecast.locator(selector)
                if await loc.count() and await loc.is_visible():
                    try:
                        data = await loc.screenshot(type='png', animations='disabled', timeout=20000)
                        if len(data) > 10000:
                            (OUT / filename).write_bytes(data)
                            assets[key] = filename
                    except Exception as exc:
                        print(f'Optionele export {key} niet beschikbaar: {exc}', flush=True)
            if layout_status.get('national') and (OUT / 'nederland-5dagen.png').exists():
                (OUT / 'nederland-3dagen.png').write_bytes((OUT / 'nederland-5dagen.png').read_bytes())
                assets['nederland'] = 'nederland-3dagen.png'
            # De samengestelde kaart blijft ongewijzigd. Maak daarnaast een
            # zelfstandige Randstad-kaart door de extra secties tijdelijk te verbergen.
            await forecast.evaluate("""root=>{for(const id of ['ricoExportNationalThree','ricoExportRandstadPlumes','ricoExportEC46']){const n=root.querySelector('#'+id);if(n){n.dataset.testOldDisplay=n.style.display;n.style.display='none'}}}""")
            try:
                data = await forecast.screenshot(type='png', animations='disabled', timeout=30000)
                if len(data)>12000:
                    (OUT/'randstad-7dagen.png').write_bytes(data)
                    assets['randstad']='randstad-7dagen.png'
            except Exception as exc:
                print(f'Optionele Randstad-export mislukt: {exc}', flush=True)
            finally:
                await forecast.evaluate("""root=>{for(const n of root.querySelectorAll('[data-test-old-display]')){n.style.display=n.dataset.testOldDisplay;delete n.dataset.testOldDisplay}}""")
            publication = {'schema':1,'publishedAt':datetime.now(ZoneInfo('Europe/Amsterdam')).isoformat(),
                           'days':strip_info['days'],'ensembleDays':extended_days,'weather':narrative,'textSource':'bestaande regionale exporttekst', 'assets':assets}
            (OUT/'weerbericht.json').write_text(json.dumps(publication,ensure_ascii=False,indent=2),encoding='utf-8')
            print('WordPress-PNG gecontroleerd:',json.dumps(layout_status,ensure_ascii=False),flush=True)
            # Een simpele startpagina is vereist voor GitHub Pages. Deze bevat
            # uitsluitend de twee publiek getoonde afbeeldingen, geen link
            # naar de Ricoweer-app, broncode, caches of model-API's.
            landing = """<!doctype html>
<html lang="nl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weerkaarten morgen en overmorgen</title>
<style>body{max-width:920px;margin:20px auto;padding:0 12px;font:16px system-ui,sans-serif;background:#f2f7fb;color:#173b56}h1{font-size:24px}img{max-width:100%;height:auto;display:block;margin:20px auto;border-radius:12px}p{color:#456478}</style>
</head><body><h1>Weerkaarten morgen en overmorgen</h1>
<p>De kaarten worden meerdere keren per dag gecontroleerd. Bij ontbrekende actuele gegevens blijft de vorige publicatie behouden.</p>
<img src="morgen.png" alt="Landelijke weersverwachting voor morgen">
<img src="overmorgen.png" alt="Landelijke weersverwachting voor overmorgen">
<h2>Randstad 5 dagen, Nederland 3 dagen, ensemblepluimen en EC46</h2><img src="randstad-10dagen.png" alt="Vijf dagen Randstad, Nederland drie dagen en vijftien dagen pluimen"><h2>Randstad · vijf dagen (compact)</h2><img src="randstad-10dagen-compact.png" alt="Vijfdaagse verwachting voor de Randstad"><h2>Morgenkaart met tiendaagse</h2><img src="widget.png" alt="Morgenkaart met Randstadverwachting">
</body></html>"""
            (OUT / 'index.html').write_text(landing, encoding='utf-8')
            print("Succes: morgen.png, overmorgen.png, widget.png, randstad-5dagen.png (10 dagen, bestaande URL), randstad-10dagen-compact.png en randstad-10dagen.png zijn gecontroleerd en gereed voor publicatie.", flush=True)
        finally:
            await browser.close()



# Een mislukte bron-API mag niet zorgen dat GitHub Pages een leeg artefact
# publiceert. Bij een mislukte nieuwe scan hergebruik de *ongewijzigde* reeds
# gepubliceerde PNG's, mits alle bestanden volledig kunnen worden gecontroleerd.
# Dit is nadrukkelijk geen nieuwe weersverwachting of EC46-update.
def restore_previous_publication() -> bool:
    from urllib.request import Request, urlopen
    from urllib.parse import urljoin
    import struct

    base = os.environ.get(
        "PUBLISHED_PAGES_URL",
        "https://dcschroder-alt.github.io/ricoweer-kaarten/",
    ).rstrip("/") + "/"
    names = (
        "morgen.png", "overmorgen.png", "widget.png",
        "randstad-5dagen.png", "randstad-10dagen-compact.png",
        "randstad-10dagen.png",
    )
    collected = {}
    for name in names:
        url = urljoin(base, name)
        try:
            req = Request(url, headers={"User-Agent": "Ricoweer-Pages-Fallback/1.0", "Cache-Control": "no-cache"})
            with urlopen(req, timeout=18) as response:
                data = response.read(12 * 1024 * 1024 + 1)
            if len(data) < 20000 or len(data) > 12 * 1024 * 1024:
                raise ValueError("PNG-grootte buiten grenzen")
            if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
                raise ValueError("Geen geldige PNG-header")
            width, height = struct.unpack(">II", data[16:24])
            if width < 350 or height < 250:
                raise ValueError(f"Onverwachte PNG-afmetingen: {width}x{height}")
            collected[name] = data
        except Exception as exc:
            print(f"Terugval niet mogelijk voor {name}: {exc}", flush=True)
            return False
    # Pas na volledige validatie bestanden opslaan. Geen gedeeltelijke set.
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in collected.items():
        (OUT / name).write_bytes(data)
    landing = """<!doctype html><html lang="nl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ricoweer - laatst beschikbare weerkaarten</title>
<style>body{max-width:920px;margin:20px auto;padding:0 12px;font:16px system-ui,sans-serif;background:#f2f7fb;color:#173b56}img{max-width:100%;height:auto;display:block;margin:16px auto}</style>
</head><body><h1>Ricoweer - laatst beschikbare weerkaarten</h1>
<p>De nieuwste brongegevens waren tijdelijk niet beschikbaar. De bestaande kaarten zijn ongewijzigd behouden; de oorspronkelijke updatevermelding in de PNG's blijft leidend.</p>
<h2>Morgen</h2><img src="morgen.png" alt="Laatst beschikbare morgenkaart">
<h2>Overmorgen</h2><img src="overmorgen.png" alt="Laatst beschikbare overmorgenkaart">
<h2>Randstad - 5 dagen</h2><img src="randstad-10dagen.png" alt="Laatst beschikbare Randstadverwachting">
<h2>Randstad compact</h2><img src="randstad-10dagen-compact.png" alt="Laatst beschikbare compacte Randstadverwachting">
<h2>Widget</h2><img src="widget.png" alt="Laatst beschikbare widget">
</body></html>"""
    (OUT / "index.html").write_text(landing, encoding="utf-8")
    print("TERUGVAL: bron-API tijdelijk niet beschikbaar; zes eerder gepubliceerde PNG's ongewijzigd hergebruikt. Geen nieuwe update of EC46-gegevens.", flush=True)
    return True


if __name__ == "__main__":
    try:
        asyncio.run(make_images())
    except Exception as error:
        print(f"Nieuwe publicatie mislukt: {error}", flush=True)
        # Geen oude PNG's opnieuw als succesvolle update publiceren.
        # GitHub Pages behoudt de bestaande deployment als deze stap faalt.
        print("PUBLICATIE MISLUKT: geen actuele PNG's gemaakt; bestaande GitHub Pages-publicatie blijft staan.", flush=True)
        raise SystemExit(1)
