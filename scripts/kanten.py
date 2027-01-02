"""Welke kant kan het op? De korte versie van het blok uit de app, met dezelfde berekening.

Opent de app, zet de plaats op het midden van de Randstad en leest de uitkomst uit
(rwLang.kort, vanaf app v159). Alleen de ensembleverzoeken gaan door; de rest van de
app hoeft hier niets op te halen. Mislukt het, dan geldt de vorige uitkomst (hooguit 18 uur oud).
"""
import asyncio
import math
import time
from datetime import date, datetime
from html import escape
from zoneinfo import ZoneInfo

APP = 'https://dcschroder-alt.github.io/Regioweer/index.html'
PLEK = (52.1, 4.75)
MAX_UUR = 18
WEEK = 'maandag dinsdag woensdag donderdag vrijdag zaterdag zondag'.split()
MAAND = 'januari februari maart april mei juni juli augustus september oktober november december'.split()
KLEUR = {1: ['#2b7a78'], 2: ['#c8322f', '#1f6fb2'], 3: ['#c8322f', '#2b8a5f', '#1f6fb2']}

LEES = r"""async()=>{
  const wacht=ms=>new Promise(r=>setTimeout(r,ms));let D=null;
  for(let i=0;i<50;i++){
    D=await window.rwPluim.haal();
    if(D?.lt&&D.klaar)break;
    await wacht(3000);
  }
  if(!D?.lt)return null;
  // Verschillen de modellen echt over de eerstvolgende neerslag? (vanaf app v162)
  let verschil=null;const R=window.rwModelRegen;
  if(R?.verschil)try{for(let i=0;i<8&&R.verschil()===undefined;i++){await R.haal();await wacht(1500)}verschil=R.verschil()||null}catch(e){}
  return {...window.rwLang.kort(D.lt),verschil,at:new Date(D.at).toISOString()};
}"""


def getal(v):
    return type(v) in (int, float) and math.isfinite(v)


def heel(v):
    return math.floor(v + .5)


def goed(k):
    """Alles aanwezig wat het blok nodig heeft?"""
    try:
        kanten = k['kanten']
        return (1 <= len(kanten) <= 3 and len(k['zin']) > 30 and date.fromisoformat(k['van']) < date.fromisoformat(k['tot'])
                and all(isinstance(x['naam'], str) and all(getal(x[v]) for v in ('pct', 'tx', 'tn', 'droog', 'nd', 'mm')) for x in kanten)
                and abs(sum(x['pct'] for x in kanten) - 100) < 1)
    except (KeyError, TypeError, ValueError):
        return False


async def pluim(route, einde, wacht=(0, 22, 26)):
    """Een ensembleverzoek; bij een volle limiet of storing even wachten en opnieuw (de app wacht 90 seconden)."""
    model = route.request.url.split('models=')[-1].split('&')[0]
    for poging, seconden in enumerate(wacht):
        if poging and time.monotonic() + seconden > einde:
            break   # geen tijd meer; liever zonder dit model dan helemaal niets
        await asyncio.sleep(seconden)
        try:
            antwoord = await route.fetch(timeout=28000)
            if antwoord.ok or antwoord.status == 400 or poging == len(wacht) - 1:
                if not antwoord.ok:
                    print(f'::warning::Pluim {model}: HTTP {antwoord.status}', flush=True)
                return await route.fulfill(response=antwoord)
            print(f'Pluim {model}: HTTP {antwoord.status}, poging {poging + 1}', flush=True)
        except Exception as fout:
            print(f'Pluim {model}: {type(fout).__name__}, poging {poging + 1}', flush=True)
    try:
        await route.abort()
    except Exception:
        pass   # de pagina is al dicht


async def haal(url=APP):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        try:
            context = await browser.new_context(timezone_id='Europe/Amsterdam', locale='nl-NL', service_workers='block')
            page = await context.new_page()
            einde = time.monotonic() + 110

            async def filter_(route):
                u = route.request.url
                if 'open-meteo.com' in u and '/v1/ensemble' not in u and 'hourly=precipitation,snowfall,temperature_2m' not in u:
                    await route.abort()
                elif '/v1/ensemble' in u:
                    await pluim(route, einde)
                else:
                    await route.continue_()
            await page.route('**/*', filter_)
            await page.goto(url, wait_until='domcontentloaded', timeout=45000)
            if not await page.evaluate("([a,o])=>{document.getElementById('lat').value=a;document.getElementById('lon').value=o;return typeof window.rwLang?.kort==='function'&&!!window.rwPluim}", list(PLEK)):
                raise ValueError('De app heeft nog geen korte versie (v159 nodig)')
            k = await page.evaluate(LEES)
        finally:
            await browser.close()
    if not goed(k):
        raise ValueError('Onvolledige uitkomst')
    return k


def bewaard(vorige, nu=None):
    """De uitkomst van de vorige publicatie, als die nog bruikbaar is."""
    k, nu = (vorige or {}).get('kanten'), nu or datetime.now(ZoneInfo('Europe/Amsterdam'))
    if not goed(k) or not k.get('at'):
        return None
    uren = (nu - datetime.fromisoformat(k['at'].replace('Z', '+00:00'))).total_seconds() / 3600
    return k if 0 <= uren <= MAX_UUR else None


# ---------- Opmaak ----------

def _pct(v):
    return 'minder dan 5%' if v < 2.5 else f'{min(95, max(5, 5 * heel(v / 5)))}%'


def _dag(d, week=False):
    d = date.fromisoformat(d)
    return (WEEK[d.weekday()] + ' ' if week else '') + f'{d.day} {MAAND[d.month - 1]}'


def _graden(q):
    return f'rond {heel(q[1])}°' if heel(q[0]) == heel(q[2]) else f'{heel(q[0])} tot {heel(q[2])}°'


def blok(manifest, plaatje, klein, zacht, rand, inkt):
    k = manifest.get('kanten')
    vandaag = datetime.fromisoformat(manifest['publishedAt']).date().isoformat()
    if not goed(k) or k['tot'] <= vandaag:
        return ''
    K = k['kanten']
    orde = sorted(range(len(K)), key=lambda i: -K[i]['tx'])
    kleur = {i: KLEUR[len(K)][n] for n, i in enumerate(orde)}
    fijn = f'font-size:13px;line-height:1.5;color:{zacht}'
    cellen = ''
    for i, x in enumerate(K):
        droog, mm, vorst = heel(x['droog'] * x['nd']), x['mm'], heel(x.get('vorst') or 0)
        regels = [f'overdag rond {heel(x["tx"])}°', f"'s nachts {heel(x['tn'])}°",
                  'bijna elke dag neerslag' if droog == 0 else f'{droog} van {x["nd"]} dagen droog',
                  'bijna geen neerslag' if mm < 2 else f'± {heel(mm) if mm < 10 else 5 * heel(mm / 5)} mm']
        if vorst:
            regels.append(f'{vorst} {"vorstnacht" if vorst == 1 else "vorstnachten"}')
        if getal(x.get('uren')):
            regels.append('weinig zon' if x['uren'] < .75 else f'± {heel(x["uren"])} uur zon per dag')
        cellen += (f'<td style="width:{100 // len(K)}%;padding:10px 8px;text-align:center;vertical-align:top;background:#ffffff;border:1px solid {rand};border-top:5px solid {kleur[i]};border-radius:8px;color:{inkt};font-size:13px;line-height:1.45">'
                   f'{plaatje(x.get("code"), x.get("icoon") or "")}'
                   + (f'<strong style="font-size:24px;line-height:1.3;color:{kleur[i]}">{x["pct"]}%</strong><br>' if len(K) > 1 else '')
                   + f'<strong style="font-size:15px;line-height:1.3">{escape(x["naam"])}</strong><br><span style="{fijn}">{"<br>".join(escape(r) for r in regels)}</span></td>')
    tabel = lambda c: f'<figure class="wp-block-table"><table style="width:100%;border-collapse:separate;border-spacing:4px;border:0"><tbody><tr>{c}</tr></tbody></table></figure>'
    uit = f'<h2>Welke kant kan het op?</h2><p>{escape(k["zin"])}</p>' + tabel(cellen)
    m = k.get('mooi')
    if isinstance(m, dict) and getal(m.get('kans')):
        rond = f' De meeste kans is er rond {_dag(m["rond"], True)}.' if m.get('rond') and m['rond'] >= vandaag and m['kans'] >= 5 else ''
        uit += (f'<p style="background:#ffffff;border:1px solid {rand};border-left:4px solid #d98200;border-radius:8px;padding:10px 12px;font-size:16px;line-height:1.55;color:{inkt}">'
                f'☀️ <strong>Kans op {escape(m["naam"][0].lower() + m["naam"][1:])}: {_pct(m["kans"])}.</strong> Dat is {escape(m["uitleg"])}.{rond}</p>')
    W = next((w for w in k.get('weekend') or [] if len(w) == 2 and w[0].get('d', '') > vandaag), [])
    if len(W) == 2 and date.fromisoformat(W[0]['d']).weekday() == 5:
        uit += '<h3>Het weekend</h3>' + tabel(''.join(
            f'<td style="width:50%;padding:8px;text-align:center;vertical-align:top;background:#ffffff;border:1px solid {rand};border-radius:8px;color:{inkt};font-size:13px;line-height:1.45"><strong style="font-size:15px">{_dag(x["d"], True)}</strong><br>'
            f'<span style="{fijn}">overdag {_graden(x["tx"])}<br>{_pct(x["droog"])} kans op droog' + (f'<br>{_pct(x["zon"])} kans op droog én zonnig' if getal(x.get('zon')) and x['zon'] <= x['droog'] + 2 else '') + '</span></td>' for x in W))
    return uit + klein(f'Gemiddeld van {_dag(k["van"])} tot en met {_dag(k["tot"])}, uit {int(k.get("aantal") or 0)} berekeningen van {escape(", ".join(k.get("bronnen") or []))}. Het percentage is het deel van de berekeningen, geen zekerheid.')


def verschil(manifest):
    """Zin als de modellen sterk verschillen over de eerstvolgende neerslag; alleen uit een verse berekening."""
    k = manifest.get('kanten') or {}
    v, nu = k.get('verschil'), datetime.fromisoformat(manifest['publishedAt'])
    if not isinstance(v, dict) or not isinstance(v.get('zin'), str) or not 40 < len(v['zin']) < 500 or not k.get('at'):
        return ''
    oud = (nu - datetime.fromisoformat(k['at'].replace('Z', '+00:00'))).total_seconds() / 3600
    begin = datetime.fromisoformat(v['begin'])
    return v['zin'] if oud <= 4 and begin > nu.astimezone(ZoneInfo('Europe/Amsterdam')).replace(tzinfo=None) else ''
