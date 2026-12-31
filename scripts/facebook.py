"""Deelplaatje voor Facebook (1216 x 638) en de deelpagina die ernaar verwijst.

Facebook toont bij een link het plaatje van de pagina. Daarom is er een klein
paginaatje, delen.html, met dit plaatje; wie erop tikt komt op de site.
"""
import json
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import quote

from cijfers import gelijk, heel, symboolcode, valid
from dagbeeld import ROOD, teken, verzamel, vlokuren
from pluimen import INKT
from symbolen import SVG, VERLOPEN

BASIS = 'https://dcschroder-alt.github.io/ricoweer-kaarten/'
SITE = 'https://regioweer.wordpress.com/'
B, H, KOP = 760, 399, 46


def deellink(manifest):
    """Adres van het Facebookvenster. Het tijdstip zorgt dat Facebook het nieuwste plaatje ophaalt."""
    t = datetime.fromisoformat(manifest['publishedAt']).strftime('%Y%m%d%H%M')
    return 'https://www.facebook.com/sharer/sharer.php?u=' + quote(f'{BASIS}delen.html?v={t}', safe='')


def tekening(manifest):
    m = gelijk(manifest)
    # Vandaag is al bijna voorbij en heeft in de app een eigen plaatje: begin bij morgen.
    vandaag, rij = datetime.fromisoformat(manifest['publishedAt']).date(), None
    for n in (192, 168, 144, 120):
        rij = verzamel(manifest, n)
        if rij:
            rij = [x for x in rij if x[0].date() > vandaag][:169]
            break
    if not rij or len(rij) < 97:
        raise ValueError('Uurgegevens onvolledig')
    n = len(rij) - 1
    dagen, kans = {r['d']: r for r in valid(m.get('days', []))}, (manifest.get('kansen') or {}).get('sneeuw') or {}
    kol, uit = B / (n // 24), []
    for k in range(n // 24):
        d = rij[24 * k][0].date()
        r, x = dagen[d], (k + .5) * kol
        code = symboolcode(r, d, kans.get(d.isoformat()))
        uit.append(f'<svg x="{x - 28:.1f}" y="{KOP + 31}" width="56" height="56" viewBox="0 0 64 64" fill="none">{SVG[code]}</svg>'
                   f'<text x="{x:.1f}" y="{KOP + 109}" text-anchor="middle" font-weight="700" font-size="23" fill="{ROOD}">{heel(r["max"])}°'
                   f'<tspan dx="8" font-size="18" fill="#126b9e">{heel(r["min"])}°</tspan></text>')
    return (f'<svg width="{B}" height="{H}" viewBox="0 0 {B} {H}"><defs>{VERLOPEN}<linearGradient id="fk" x1="0" x2="1"><stop offset="0" stop-color="#12305c"/><stop offset="1" stop-color="#1f6596"/></linearGradient></defs>'
            f'<rect width="{B}" height="{H}" fill="#ffffff"/><rect width="{B}" height="{KOP}" fill="url(#fk)"/>'
            f'<text x="16" y="31" font-size="23" font-weight="700" fill="#ffffff">Het weer in de Randstad</text>'
            f'<text x="{B - 16}" y="30" font-size="19" fill="#e3eefa" text-anchor="end">regioweer.wordpress.com</text>'
            f'<g transform="translate(0 {KOP})">{teken(rij, vlokken=vlokuren(manifest, rij), breed=B, tussen=86)}</g>{"".join(uit)}</svg>')


def deelpagina(manifest, tekst=''):
    t = datetime.fromisoformat(manifest['publishedAt']).strftime('%Y%m%d%H%M')
    titel, tekst = 'Het weer met Rico: de komende zeven dagen', tekst or 'De weersverwachting voor de Randstad.'
    meta = ''.join(f'<meta property="{k}" content="{escape(v, quote=True)}">' for k, v in (
        ('og:type', 'website'), ('og:site_name', 'Het weer met Rico'), ('og:title', titel), ('og:description', tekst), ('og:locale', 'nl_NL'),
        ('og:image', f'{BASIS}facebook.jpg?v={t}'), ('og:image:width', '1216'), ('og:image:height', '638'), ('og:image:type', 'image/jpeg'),
        ('og:image:alt', 'Per dag het weersymbool, de temperatuur en de kans op neerslag')))
    return (f'<!doctype html><html lang="nl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(titel)}</title>'
            f'<meta name="description" content="{escape(tekst, quote=True)}"><meta name="robots" content="noindex">{meta}<meta name="twitter:card" content="summary_large_image">'
            f'<script>location.replace({json.dumps(SITE)})</script></head>'
            f'<body style="font:18px/1.6 sans-serif;margin:24px;background:#eee9e1;color:#333"><p><a href="{SITE}">Naar Het weer met Rico</a></p></body></html>')


async def maak_facebook(uit, manifest, tekst='', executable_path=None):
    from playwright.async_api import async_playwright
    pagina = ('<!doctype html><meta charset="utf-8"><style>body{margin:0}svg{display:block;font-family:"Liberation Sans",Arial,Helvetica,sans-serif}</style>' + tekening(manifest))
    async with async_playwright() as p:
        browser = await p.chromium.launch(**({'executable_path': executable_path} if executable_path else {}))
        try:
            page = await browser.new_page(viewport={'width': B, 'height': H}, device_scale_factor=1.6, java_script_enabled=False)
            await page.set_content(pagina, wait_until='load', timeout=6000)
            beeld = await page.screenshot(type='jpeg', quality=90, animations='disabled', timeout=8000)
        finally:
            await browser.close()
    if len(beeld) < 20000:
        raise ValueError('Deelplaatje lijkt leeg')
    (Path(uit) / 'facebook.jpg').write_bytes(beeld)
    (Path(uit) / 'delen.html').write_text(deelpagina(manifest, tekst), encoding='utf-8')
    print(f'Facebookplaatje: {len(beeld)} bytes', flush=True)
    return {**manifest, 'assets': {**manifest.get('assets', {}), 'facebook': 'facebook.jpg'}}
