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

# Eigen rustige ondergrond (omtrek en provincies, Natural Earth, publiek domein).
LAND = Path(__file__).with_name('landkaart.json')
# Vaste plaatsen, verdeeld over het land; dx/dy schuift het label als het anders botst.
PLAATSEN = [['Terschelling', -10, -4], ['Leeuwarden', 16, 15], ['Groningen', 12, 2], ['Den Helder', 2, 6], ['Emmen', -4, 0],
            ['Emmeloord', 6, 2], ['Apeldoorn', 2, -2], ['Amsterdam', -2, 0], ['Enschede', -6, 2], ['Houten', 4, 2], ['Rotterdam', -4, 4], ['Nijmegen', 2, 2],
            ['Vlissingen', 12, -2], ['Breda', 4, 6], ['Eindhoven', 0, 0], ['Venlo', 4, 10], ['Maastricht', 2, -6]]

# Extra kaart: alleen als er echt iets te zien is (op minstens drie plaatsen).
EXTRA = {'rain': 10, 'gust': 75, 'wind': 39}
EXTRA_NAAM = {'rain': 'neerslag', 'gust': 'windstoten', 'wind': 'wind'}


def extra_lagen(pack, dagen):
    """[(laag, dag)]: de natste en de winderigste van de getoonde dagen, als die boven de grens komen."""
    def derde(d, veld):
        v = sorted((float(p[veld]) for p in d.get('pts') or [] if isinstance(p.get(veld), (int, float))), reverse=True)
        return v[2] if len(v) >= 15 else 0
    rij = [d for d in pack.get('days') or [] if d.get('date') in dagen]
    uit = []
    for groep in (('rain',), ('gust', 'wind')):
        for laag in groep:
            top = max(rij, key=lambda d: derde(d, laag), default=None)
            if top and derde(top, laag) >= EXTRA[laag]:
                uit.append((laag, top['date']))
                break
    return uit


TEKEN_JS = r"""async ({pack, dag, land, plaatsen, laag = 'sky'}) => {
  if (typeof ricoRenderMap !== 'function' || typeof ricoDayIcon !== 'function') throw Error('App heeft de weerkaart niet');
  renderNationalScanData(pack.days, pack.models || [], true);
  const d = ricoMapDays().find(x => x.date === dag);
  if (!d) return {dag: '', plaatsen: 0};
  const veld = laag === 'sky' ? 'tx' : laag;
  const punten = ricoDayPts(d).filter(x => Number.isFinite(x[veld]) && Number.isFinite(x.point?.lat));
  const TREDE = {rain: [[0, '#f4f7f9'], [1, '#d3e6fb'], [5, '#8fc0f5'], [15, '#3f7fdc'], [30, '#6a3fc0']],
    wind: [[0, '#eef6f0'], [20, '#bfe6cd'], [39, '#f6dc78'], [62, '#f7a64a'], [89, '#dc4b3e']],
    gust: [[30, '#eef6f0'], [50, '#bfe6cd'], [75, '#f6dc78'], [100, '#f7a64a'], [120, '#dc4b3e']]}[laag];
  const kleur = v => {
    if (!TREDE) return ricoMapColor(v);
    v = Math.max(TREDE[0][0], Math.min(TREDE.at(-1)[0], v));
    const i = Math.max(1, TREDE.findIndex(t => v <= t[0])), a = TREDE[i - 1], b = TREDE[i], q = (v - a[0]) / (b[0] - a[0]), h = (k, n) => parseInt(k.slice(1 + 2 * n, 3 + 2 * n), 16);
    return `rgb(${[0, 1, 2].map(n => Math.round(h(a[1], n) + (h(b[1], n) - h(a[1], n)) * q)).join()})`;
  };
  const B = 440, H = 560, merc = l => Math.log(Math.tan(Math.PI / 4 + l * Math.PI / 360)) * 180 / Math.PI;
  const S = 106.5, X0 = 3.27, Y0 = merc(53.72), xy = (lon, lat) => [(lon - X0) * S, (Y0 - merc(lat)) * S + 26];
  const pad = ringen => ringen.map(r => 'M' + r.map(p => xy(p[0], p[1]).map(v => v.toFixed(1)).join(' ')).join('L') + 'Z').join('');
  // Zachte kleur per vlakje: afstandsgewogen gemiddelde van alle scanpunten.
  const c = document.createElement('canvas'), f = 4; c.width = B / f; c.height = H / f; const g = c.getContext('2d');
  const pp = punten.map(x => [...xy(x.point.lon, x.point.lat), x[veld]]);
  for (let y = 0; y < c.height; y++) for (let x = 0; x < c.width; x++) {
    let t = 0, w = 0; for (const q of pp) { const a = 1 / (((q[0] - x * f) ** 2 + (q[1] - y * f) ** 2) + 500) ** 1.5; t += a * q[2]; w += a; }
    g.fillStyle = kleur(t / w); g.fillRect(x, y, 1, 1);
  }
  const nl = pad(land.nl);
  document.getElementById('rmEigen')?.remove();
  const el = document.createElement('div'); el.id = 'rmEigen';
  el.style.cssText = `position:fixed;left:0;top:0;width:${B}px;height:${H}px;z-index:2147483000;overflow:hidden;background:#dcebf3;font-family:Liberation Sans,Arial,sans-serif`;
  el.innerHTML = `<svg viewBox="0 0 ${B} ${H}" width="${B}" height="${H}" style="position:absolute;inset:0"><defs><clipPath id="rmeK"><path d="${nl}" clip-rule="evenodd"/></clipPath><filter id="rmeS" x="-10%" y="-10%" width="120%" height="120%"><feDropShadow dx="0" dy="2" stdDeviation="3.5" flood-color="#1c3f57" flood-opacity=".28"/></filter></defs>
   <path d="${pad(land.buren)}" fill="#ece9e1" stroke="#d6d1c5" stroke-width="1"/>
   <path d="${nl}" fill="#fff" fill-rule="evenodd" filter="url(#rmeS)"/>
   <g clip-path="url(#rmeK)"><image href="${c.toDataURL()}" width="${B}" height="${H}" preserveAspectRatio="none" opacity=".62"/></g>
   ${Object.values(land.provincies).map(r => `<path d="${pad(r)}" fill="none" stroke="#fff" stroke-width="1.3" stroke-opacity=".85" stroke-linejoin="round"/>`).join('')}
   <path d="${nl}" fill="none" stroke="#5f7f92" stroke-width="1.1" stroke-linejoin="round"/></svg>`;
  const rand = '0 0 3px #fff,0 0 3px #fff,0 0 4px #fff,0 0 5px #fff';
  const beeld = t => (typeof rwSym === 'function' && rwSym(t)) || t;
  let n = 0;
  for (const [naam, dx, dy] of plaatsen) {
    const x = punten.find(q => q.point.n === naam); if (!x) continue; n++;
    const [px, py] = xy(x.point.lon, x.point.lat), m = document.createElement('div'); m.className = 'rmePlek';
    m.style.cssText = `position:absolute;left:${px + dx}px;top:${py + dy}px;transform:translate(-50%,-50%);text-align:center;color:#12324a;text-shadow:${rand};white-space:nowrap;line-height:1`;
    const rij = laag === 'sky' ? `<i style="font-style:normal;font-size:27px">${beeld(ricoDayIcon(x.rain, x.sun, dag, x.point.lat, x.point.lon, x.tx >= 6.5 ? 0 : x.tx >= 3 && x.rain >= .3 ? Math.min(x.snow, .49) : x.snow))}</i><b style="font-size:22px;font-weight:800">${Math.round(x.tx)}°</b>`
      : `${laag !== 'rain' && Number.isFinite(x.dir) ? `<svg width="19" height="19" viewBox="-10 -10 20 20" style="transform:rotate(${x.dir + 180}deg)"><path d="M0 -9L6.5 8L0 4.5L-6.5 8Z" fill="#1d4f78" stroke="#fff" stroke-width="1.4" paint-order="stroke"/></svg>` : ''}<b style="font-size:23px;font-weight:800">${laag === 'wind' ? ricoWindBft(x.wind) : x[veld] < .5 ? '0' : Math.round(x[veld])}</b>`;
    m.innerHTML = `<div style="display:flex;align-items:center;justify-content:center;gap:2px">${rij}</div><div style="font-size:14px;font-weight:600;margin-top:1px;color:#2c4a5e">${ricoEsc(naam)}</div>`;
    el.append(m);
  }
  const datum = new Date(dag + 'T12:00:00').toLocaleDateString('nl-NL', {weekday: 'long', day: 'numeric', month: 'long'});
  const kop = document.createElement('div'); kop.style.cssText = 'position:absolute;left:16px;top:12px;color:#12324a;font:800 20px/1.2 Liberation Sans,Arial,sans-serif';
  kop.append(datum.charAt(0).toUpperCase() + datum.slice(1));
  const sub = document.createElement('div'); sub.textContent = {sky: 'Weerbeeld en maximum', rain: 'Neerslag in millimeters', wind: 'Hoogste windkracht', gust: 'Zwaarste windstoten in km per uur'}[laag]; sub.style.cssText = 'font:600 14px/1.5 Liberation Sans,Arial,sans-serif;color:#46606f'; kop.append(sub);
  el.append(kop); document.body.append(el);
  await new Promise(r => setTimeout(r, 700));
  return {dag, plaatsen: n};
}"""


# De begintijd van de neerslag, met dezelfde berekening en zin als onder de weerkaart in de app.
REGEN_JS = r"""async dagen => {
  await ricoHaalRegentijd();
  if (!ricoRegenData) return {};
  const uit = {}, oud = [ricoMapDate, ricoMapType, ricoMapPoints], el = document.getElementById('rmRegen');
  try { for (const dag of dagen) {
    const d = ricoMapDays().find(x => x.date === dag); if (!d) continue;
    ricoMapDate = dag; ricoMapType = 'sky'; ricoMapPoints = ricoDayPts(d); ricoRegenZin();
    if (!el.hidden && el.textContent) uit[dag] = el.textContent;
  } } finally { [ricoMapDate, ricoMapType, ricoMapPoints] = oud; }
  return uit;
}"""


async def teken(context, uit, dagen, pack, app=APP):
    async def stop(route):
        # Alleen het kleine verzoek voor de regentijden mag door.
        if 'api.open-meteo.com/v1/forecast' in route.request.url and 'hourly=precipitation&' in route.request.url and 'forecast_days=6' in route.request.url:
            await route.fallback()
        else:
            await route.abort()
    await context.route(lambda url: 'open-meteo.com' in url or 'knmi.nl' in url or 'weerstatistieken' in url or 'jina.ai' in url, stop)
    waarde = json.dumps(json.dumps(pack, separators=(',', ':')))
    await context.add_init_script(script=f'try{{localStorage.setItem({json.dumps(SCAN_KEY)},{waarde})}}catch(e){{}}')
    page = await context.new_page()
    await page.goto(app, wait_until='domcontentloaded', timeout=30000)
    await page.wait_for_timeout(2500)
    klaar = {}
    land = json.loads(LAND.read_text(encoding='utf-8'))
    for naam, dag in dagen.items():
        info = await page.evaluate(TEKEN_JS, {'pack': pack, 'dag': dag, 'land': land, 'plaatsen': PLAATSEN})
        if info['dag'] != dag or info['plaatsen'] < 12:
            raise ValueError(f'Weerkaart onvolledig: {info}')
        doel = uit / f'kaart-{naam}.png'
        await page.locator('#rmEigen').screenshot(path=str(doel), type='png', animations='disabled', timeout=8000)
        if doel.stat().st_size < 40000:
            doel.unlink()
            raise ValueError('Weerkaart-PNG lijkt leeg')
        klaar[f'kaart_{naam}'] = doel.name
        print(f'Weerkaart {naam} ({dag}): {info["plaatsen"]} plaatsen', flush=True)
    # Korte verwachting voor het hele land; mag de kaarten nooit tegenhouden.
    klaar['land'] = []
    try:
        from landweer import maak as landtekst
        try:
            regen = await asyncio.wait_for(page.evaluate(REGEN_JS, list(dagen.values())), timeout=14)
        except Exception as fout:
            regen = {}
            print(f'Regentijden niet beschikbaar: {type(fout).__name__}', flush=True)
        klaar['land'] = landtekst(pack, list(dagen.values()), regen)
        for x in klaar['land']:
            print(f'Nederland {x["dag"]}: {x["tekst"]}', flush=True)
    except Exception as fout:
        print(f'::warning::Landelijke tekst overgeslagen: {type(fout).__name__}: {fout}', flush=True)
    # De extra kaart mag de gewone kaarten nooit tegenhouden.
    klaar['extra'] = []
    for laag, dag in extra_lagen(pack, set(dagen.values())):
        try:
            info = await page.evaluate(TEKEN_JS, {'pack': pack, 'dag': dag, 'land': land, 'plaatsen': PLAATSEN, 'laag': laag})
            if info['dag'] != dag or info['plaatsen'] < 12:
                raise ValueError(f'onvolledig: {info}')
            doel = uit / f'kaart-{EXTRA_NAAM[laag]}.png'
            await page.locator('#rmEigen').screenshot(path=str(doel), type='png', animations='disabled', timeout=8000)
            klaar['extra'].append({'laag': laag, 'dag': dag, 'bestand': doel.name})
            print(f'Extra kaart {EXTRA_NAAM[laag]} ({dag}): {info["plaatsen"]} plaatsen', flush=True)
        except Exception as fout:
            print(f'::warning::Extra kaart {laag} overgeslagen: {type(fout).__name__}: {fout}', flush=True)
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
    extra, land = klaar.pop('extra', []), klaar.pop('land', [])
    return {**manifest, 'kaartExtra': extra, 'landweer': land, 'assets': {**manifest.get('assets', {}), **klaar}, 'kaartDagen': list(dagen.values())}
