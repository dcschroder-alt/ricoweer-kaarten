"""Eigen weersymbolen van Ricoweer. Dezelfde tekeningen staan in de app."""
import asyncio

def _verloop(naam, *kleuren, rond=False):
    stops = ''.join(f'<stop offset="{n / (len(kleuren) - 1):.2f}" stop-color="{k}"/>' for n, k in enumerate(kleuren))
    if rond:
        return f'<radialGradient id="{naam}" cx=".38" cy=".32" r=".75">{stops}</radialGradient>'
    return f'<linearGradient id="{naam}" x1="0" y1="0" x2="0" y2="1">{stops}</linearGradient>'


# Kleurverlopen staan een keer in de pagina; elk symbool verwijst ernaar.
VERLOPEN = (_verloop('rwsZon', '#fff0a0', '#ffd03a', '#ffa91a', rond=True) + _verloop('rwsStraal', '#ffc53a', '#ff9d14') + _verloop('rwsMaan', '#fff2bd', '#f3c557', rond=True)
            + _verloop('rwsWit', '#ffffff', '#f4f9fd', '#cfdfec') + _verloop('rwsAchter', '#dfe9f2', '#adc1d1')
            + _verloop('rwsGrijs', '#eef3f8', '#c5d3df', '#93a9bb') + _verloop('rwsDonker', '#b9c7d4', '#8299ad', '#566e84')
            + _verloop('rwsDruppel', '#5cb4fb', '#1f7fe0', '#0b4fae') + _verloop('rwsFlits', '#ffe45c', '#ffb014')
            + _verloop('rwsMist', '#b9c9d6', '#8fa6b8') + _verloop('rwsIJs', '#e4f8ff', '#7cc9f2'))

_STRAAL = ''.join(f'<path d="M29.6 12.2 32 2.6l2.4 9.6a2.4 2.4 0 0 1-4.8 0Z" transform="rotate({h} 32 32)"/>' if h % 90 == 0
                  else f'<path d="M30 12.6 32 5.4l2 7.2a2 2 0 0 1-4 0Z" transform="rotate({h} 32 32)"/>' for h in range(0, 360, 45))
ZON = (f'<g fill="url(#rwsStraal)" stroke="#ff9d14" stroke-width="1" stroke-linejoin="round">{_STRAAL}</g>'
       '<circle cx="32" cy="32" r="14.6" fill="url(#rwsZon)" stroke="#f79a12" stroke-width="1.4"/>'
       '<path d="M22.8 29.2a9.8 9.8 0 0 1 6.9-6.6" stroke="#fffbe2" stroke-width="2.6" stroke-linecap="round" opacity=".9"/>')


def maanvorm(k, wassend, cx, cy, r):
    """Verlicht deel van de maan als pad; k is het verlichte deel (0-1). Wassend is rechts verlicht."""
    k = min(1, max(.05, k))
    rx, kant = r * abs(1 - 2 * k), 0 if k < .5 else 1
    a, b = (1, kant) if wassend else (0, 1 - kant)
    return f'M{cx} {cy - r}A{r} {r} 0 0 {a} {cx} {cy + r}A{rx:.2f} {r} 0 0 {b} {cx} {cy - r}Z'


def maan(k=.2, wassend=True):
    """De maan zoals hij er die nacht uitziet, met de donkere kant zacht erachter."""
    schijf = '<circle cx="30" cy="34" r="22.5" fill="#8fa1b8" fill-opacity=".3" stroke="#8a9bb0" stroke-width="1.1"/>'
    vlek = '<g fill="#d9a63a" fill-opacity=".3"><circle cx="24" cy="27" r="4.2"/><circle cx="36" cy="38" r="5"/><circle cx="25" cy="44" r="2.6"/></g>' if k > .85 else ''
    licht = f'<path d="{maanvorm(k, wassend, 30, 34, 22.5)}" fill="url(#rwsMaan)" stroke="#d9a63a" stroke-width="1.4" stroke-linejoin="round"/>' if k >= .03 else ''
    return schijf + licht + vlek + STER


def sterren():
    """Heldere lucht terwijl de maan niet op is."""
    return ''.join(f'<g transform="translate({x} {y}) scale({s}) translate(-54 -11)">{STER}</g>' for x, y, s in ((22, 24, 2.1), (42, 38, 1.5), (18, 46, 1.1))) + STER


STER = '<path d="m54 5 1.6 4.4L60 11l-4.4 1.6L54 17l-1.6-4.4L48 11l4.4-1.6Z" fill="#ffd966" stroke="#d9a63a" stroke-width=".8" stroke-linejoin="round"/>'
VORM = 'M16.5 47a11.6 11.6 0 0 1-2-23 17 17 0 0 1 32.6-3.6A13.5 13.5 0 0 1 48.5 47Z'


def _wolk(vul='rwsWit', rand='#8fabc0', glans='#ffffff', schaduw='#a9c0d2'):
    return (f'<path d="{VORM}" fill="url(#{vul})" stroke="{rand}" stroke-width="1.7" stroke-linejoin="round"/>'
            f'<path d="M35.5 24.5a12.6 12.6 0 0 1 11.4-4" stroke="{schaduw}" stroke-width="1.7" stroke-linecap="round" opacity=".75"/>'
            f'<path d="M18.8 23.6a12.8 12.8 0 0 1 9.4-8.5" stroke="{glans}" stroke-width="2.6" stroke-linecap="round" opacity=".95"/>')


def _zet(inhoud, x, y, s):
    return f'<g transform="translate({x} {y}) scale({s})">{inhoud}</g>'


def _druppel(x, y, s=1.0):
    """Druppel met de punt op (x, y), iets schuin in de wind."""
    return (f'<g transform="translate({x} {y}) rotate(18) scale({s})"><path d="M0 0C2.1 3.6 4 5.9 4 8.5a4 4 0 0 1-8 0C-4 5.9-2.1 3.6 0 0Z" fill="url(#rwsDruppel)" stroke="#0b4fae" stroke-width=".8"/>'
            '<path d="M-1.9 8.4c0 1 .5 1.7 1.3 2.1" stroke="#e3f5ff" stroke-width="1.1" stroke-linecap="round"/></g>')


def _vlok(x, y, r=11, draai=0):
    """Groot sneeuwkristal: zes armen met zijtakken, in ijsblauw. Bewust heel anders dan een druppel."""
    arm = f'M0 0V{-r}M{-r * .3:.1f} {-r * .9:.1f}L0 {-r * .58:.1f}L{r * .3:.1f} {-r * .9:.1f}'
    armen = ''.join(f'<path d="{arm}" transform="rotate({h + draai})"/>' for h in range(0, 360, 60))
    return (f'<g transform="translate({x} {y})" stroke-linecap="round" stroke-linejoin="round"><g stroke="#ffffff" stroke-width="{r * .5:.1f}">{armen}</g>'
            f'<g stroke="#11a3cf" stroke-width="{r * .235:.2f}">{armen}</g></g>')


def _bol(x, y, r=2.6):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="#ffffff" stroke="#11a3cf" stroke-width="1.5"/>'


WIT = _wolk()
ACHTER = _wolk('rwsAchter', '#8ba5b9', '#f4f8fb', '#8ba5b9')
GRIJS = _wolk('rwsGrijs', '#7690a4', '#ffffff', '#7f98ab')
DONKER = _wolk('rwsDonker', '#4a6277', '#d9e3ec', '#4f677c')
FLITS = '<path d="M36.5 33 24.5 48.4h7.3L27.6 62 42 45.2h-7.7L40 33Z" fill="url(#rwsFlits)" stroke="#e08a00" stroke-width="1.3" stroke-linejoin="round"/>'


def _lucht(h):
    """h is de zon of de maan."""
    bui = _zet(h, 0, -1, .64) + _zet(GRIJS, 10, 4, .82)
    return {
        'licht': _zet(h, 0, 0, .88) + _zet(WIT, 24, 26, .6),
        'half': _zet(h, -1, -1, .76) + _zet(WIT, 11, 14, .82),
        'veel': _zet(h, 1, 0, .6) + _zet(WIT, 4, 10, .95),
        'buitje': bui + _druppel(37, 44, 1.35),
        'buien': bui + _druppel(25, 43.5, 1.15) + _druppel(38, 47.5, 1.15) + _druppel(51, 43.5, 1.15),
        'sneeuwbui': _zet(h, 0, -1, .64) + _zet(WIT, 10, 4, .82) + _vlok(36, 49, 11.5) + _bol(19, 47) + _bol(54, 48),
    }


HOOG = lambda wolk: _zet(wolk, 1, -7, .97)
BASIS = {
    'bewolkt': _zet(ACHTER, 22, 1, .64) + _zet(WIT, 0, 9, .95),
    'lichteregen': HOOG(GRIJS) + _druppel(26, 42, 1.25) + _druppel(43, 46.5, 1.25),
    'regen': HOOG(GRIJS) + _druppel(18, 42, 1.25) + _druppel(34, 46.5, 1.25) + _druppel(50, 42, 1.25),
    'hevig': HOOG(DONKER) + ''.join(_druppel(x, y, m) for x, y, m in ((14, 42, 1.05), (25, 47.5, 1.2), (37, 42, 1.05), (47, 47.5, 1.2), (57, 42, 1.0))),
    'nattesneeuw': HOOG(GRIJS) + _vlok(20, 49, 11.5) + _druppel(46, 40, 1.65),
    'sneeuw': _zet(WIT, 3, -8, .9) + _vlok(17, 46, 10.5) + _vlok(45, 47.5, 12.5) + _bol(30, 58.5),
    'ijzel': HOOG(GRIJS) + _druppel(20, 41, .9) + _druppel(33, 41, .9) + _druppel(46, 41, .9)
             + '<path d="M7 56.5h50a2.6 2.6 0 0 1 0 5.2H7a2.6 2.6 0 0 1 0-5.2Z" fill="url(#rwsIJs)" stroke="#4fa9dc" stroke-width="1.1"/><path d="M13 58.4h11M34 58.4h7" stroke="#ffffff" stroke-width="1.4" stroke-linecap="round"/>',
    'onweer': HOOG(DONKER) + _druppel(16, 43, 1) + _druppel(52, 43, 1) + FLITS,
    'mist': _zet(WIT, 5, -5, .86) + '<g fill="url(#rwsMist)"><rect x="5" y="39" width="42" height="4.6" rx="2.3"/><rect x="15" y="47" width="44" height="4.6" rx="2.3"/><rect x="8" y="55" width="36" height="4.6" rx="2.3"/></g>',
}
SVG = {'zon': ZON, **_lucht(ZON), **BASIS}


def nachtset(k=.2, wassend=True):
    return {'zon': maan(k, wassend), **_lucht(maan(k, wassend))}


def sterrenset():
    return {'zon': sterren(), **_lucht(sterren())}


SVG_NACHT = nachtset()
NAAM = {'zon': 'Zonnig', 'licht': 'Vrij zonnig', 'half': 'Zon en wolken', 'veel': 'Veel bewolking', 'bewolkt': 'Bewolkt', 'buitje': 'Een enkele bui', 'buien': 'Buien en zon', 'lichteregen': 'Lichte regen',
        'regen': 'Regen', 'hevig': 'Veel regen', 'nattesneeuw': 'Natte sneeuw', 'sneeuwbui': 'Winterse buien', 'sneeuw': 'Sneeuw', 'ijzel': 'IJzel',
        'onweer': 'Onweer', 'mist': 'Mist'}
EMOJI = {'zon': '☀️', 'licht': '🌤️', 'half': '⛅', 'veel': '🌥️', 'bewolkt': '☁️', 'buitje': '🌦️', 'buien': '🌦️', 'lichteregen': '🌧️', 'regen': '🌧️', 'hevig': '🌧️', 'nattesneeuw': '🌨️',
         'sneeuwbui': '🌨️', 'sneeuw': '🌨️', 'ijzel': '🌧️', 'onweer': '⛈️', 'mist': '🌫️'}


def nachtsvg(code, d):
    """Inhoud van het symbool voor de nacht na dag d, met de maan van die nacht."""
    from nacht import maanfase, middernacht
    return nachtset(*maanfase(middernacht(d))).get(code) or SVG[code]


def svg(code, nacht=False, maat=64, inhoud=None):
    inhoud = inhoud or (SVG_NACHT.get(code) if nacht else None) or SVG[code]
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="{maat}" height="{maat}" fill="none"><defs>{VERLOPEN}</defs>{inhoud}</svg>'


async def maak_symbolen(uit, executable_path=None, maat=144, nachten=()):
    """Tekent elk symbool als doorzichtige PNG. Geeft {code: bestandsnaam}.

    Bij elke dag in nachten hoort ook een set met de maan van die nacht: 'nacht-half@2026-12-31'.
    """
    from nacht import maanfase, middernacht
    from playwright.async_api import async_playwright
    klaar = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(**({'executable_path': executable_path, 'args': ['--no-sandbox']} if executable_path else {}))
        try:
            q = await b.new_page(viewport={'width': maat, 'height': maat})
            for code in SVG:
                await q.set_content(f'<body style="margin:0;background:transparent">{svg(code, maat=maat).replace("<svg", "<svg style=display:block", 1)}</body>')
                await q.screenshot(path=str(uit / f'symbool-{code}.png'), omit_background=True)
                klaar[code] = f'symbool-{code}.png'
            for code, inhoud in sterrenset().items() if nachten else ():
                naam = f'symbool-nacht-{code}-ster-v2.png'
                await q.set_content(f'<body style="margin:0;background:transparent">{svg(code, maat=maat, inhoud=inhoud).replace("<svg", "<svg style=display:block", 1)}</body>')
                await q.screenshot(path=str(uit / naam), omit_background=True)
                klaar[f'nacht-{code}@ster'] = naam
            for d in nachten:
                k, wassend = maanfase(middernacht(d))
                # De maanvorm staat in de naam, zodat een oude versie in de browser nooit blijft hangen.
                vorm = f'{"w" if wassend else "a"}{round(100 * k)}'
                for code, inhoud in nachtset(k, wassend).items():
                    naam = f'symbool-nacht-{code}-{vorm}-v2.png'
                    if not (uit / naam).exists():
                        await q.set_content(f'<body style="margin:0;background:transparent">{svg(code, maat=maat, inhoud=inhoud).replace("<svg", "<svg style=display:block", 1)}</body>')
                        await q.screenshot(path=str(uit / naam), omit_background=True)
                    klaar[f'nacht-{code}@{d.isoformat()}'] = naam
        finally:
            await b.close()
    return klaar


if __name__ == '__main__':
    import sys
    from pathlib import Path
    print(asyncio.run(maak_symbolen(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else None)))
