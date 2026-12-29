"""Eigen weersymbolen van Ricoweer. Dezelfde tekeningen staan in de app."""
import asyncio

ZON = '<g stroke="#f39a0c" stroke-width="3.6" stroke-linecap="round"><path d="M32 5v6M32 53v6M5 32h6M53 32h6M12.9 12.9l4.3 4.3M46.8 46.8l4.3 4.3M12.9 51.1l4.3-4.3M46.8 17.2l4.3-4.3"/></g><circle cx="32" cy="32" r="14.5" fill="#ffcb2e" stroke="#f39a0c" stroke-width="2.4"/><path d="M24 29a9 9 0 0 1 7-6.5" fill="none" stroke="#fff3c4" stroke-width="2.8" stroke-linecap="round"/>'
MAAN = '<path d="M38 8A25 25 0 1 0 57 41 21 21 0 0 1 38 8Z" fill="#ffe08a" stroke="#c9962f" stroke-width="2.4" stroke-linejoin="round"/><circle cx="26" cy="36" r="3" fill="#efc965"/><circle cx="35" cy="46" r="2.2" fill="#efc965"/>'
VORM = 'M17 47a12 12 0 0 1-1.6-23.9A17 17 0 0 1 48 20.6 13.4 13.4 0 0 1 48.5 47Z'


def _wolk(vul='#f7fafd', rand='#7b95a9', licht='#ffffff'):
    return (f'<path d="{VORM}" fill="{vul}" stroke="{rand}" stroke-width="2.4" stroke-linejoin="round"/>'
            f'<path d="M19.5 24.5a12.4 12.4 0 0 1 9.5-8.6" fill="none" stroke="{licht}" stroke-width="2.8" stroke-linecap="round"/>')


def _zet(inhoud, x, y, s):
    return f'<g transform="translate({x} {y}) scale({s})">{inhoud}</g>'


def _druppel(x, y, l=8, k='#1d7fd6', d=3.8):
    return f'<path d="M{x} {y}l{-l * .38:.1f} {l}" stroke="{k}" stroke-width="{d}" stroke-linecap="round"/>'


def _vlok(x, y, r=5):
    a, b = r * .866, r * .5
    return (f'<path d="M{x} {y - r}v{2 * r}M{x - a:.1f} {y - b:.1f}l{2 * a:.1f} {2 * b:.1f}M{x - a:.1f} {y + b:.1f}l{2 * a:.1f} {-2 * b:.1f}" '
            f'stroke="#3f9be6" stroke-width="2.3" stroke-linecap="round"/>')


GRIJS = _wolk('#c9d5df', '#6b8598', '#e8eff4')
DONKER = _wolk('#9fb1c0', '#546f84', '#c9d5df')
WIT = _wolk()
FLITS = '<path d="M35 35.5 25.5 49h7L29 61.5 41.5 46h-7.4l4.4-10.5Z" fill="#ffc21a" stroke="#d98500" stroke-width="1.8" stroke-linejoin="round"/>'


def _lucht(h):
    """h is de zon of de maan."""
    return {
        'licht': _zet(h, 0, 0, .86) + _zet(WIT, 23, 25, .62),
        'half': _zet(h, -1, -1, .74) + _zet(WIT, 11, 14, .82),
        'veel': _zet(h, 1, 0, .58) + _zet(WIT, 4, 10, .95),
        'buien': _zet(h, 0, -1, .62) + _zet(GRIJS, 9, 5, .84) + _druppel(27, 49) + _druppel(40, 49),
        'sneeuwbui': _zet(h, 0, -1, .62) + _zet(WIT, 9, 5, .84) + _vlok(26, 54) + _vlok(42, 54),
    }


HOOG = lambda wolk: _zet(wolk, 1, -5, .97)
BASIS = {
    'bewolkt': _zet(GRIJS, 22, 2, .62) + _zet(WIT, 0, 9, .95),
    'regen': HOOG(GRIJS) + _druppel(21, 46) + _druppel(34, 46) + _druppel(47, 46),
    'hevig': HOOG(DONKER) + ''.join(_druppel(x, y, 9, '#1f7fd8', 4) for x, y in ((18, 45), (29, 49), (40, 45), (51, 49))),
    'nattesneeuw': HOOG(GRIJS) + _vlok(20, 51) + _druppel(35, 46) + _vlok(47, 51),
    'sneeuw': HOOG(WIT) + _vlok(18, 50, 5) + _vlok(32, 56, 5) + _vlok(46, 50, 5),
    'ijzel': HOOG(GRIJS) + _druppel(21, 45, 7) + _druppel(34, 45, 7) + _druppel(47, 45, 7) + '<path d="M11 59h42" stroke="#7fc6ee" stroke-width="4.4" stroke-linecap="round"/><path d="M17 58.4h10M36 58.4h8" stroke="#eaf8ff" stroke-width="1.6" stroke-linecap="round"/>',
    'onweer': HOOG(DONKER) + FLITS + _druppel(18, 46, 8) + _druppel(50, 46, 8),
    'mist': _zet(WIT, 5, -4, .84) + '<path d="M9 42h38M17 50h38M11 58h32" stroke="#8ba1b2" stroke-width="4.2" stroke-linecap="round"/>',
}
SVG = {'zon': ZON, **_lucht(ZON), **BASIS}
SVG_NACHT = {'zon': MAAN, **_lucht(MAAN)}
NAAM = {'zon': 'Zonnig', 'licht': 'Vrij zonnig', 'half': 'Zon en wolken', 'veel': 'Veel bewolking', 'bewolkt': 'Bewolkt', 'buien': 'Buien en zon',
        'regen': 'Regen', 'hevig': 'Veel regen', 'nattesneeuw': 'Natte sneeuw', 'sneeuwbui': 'Sneeuwbuien', 'sneeuw': 'Sneeuw', 'ijzel': 'IJzel',
        'onweer': 'Onweer', 'mist': 'Mist'}
EMOJI = {'zon': '☀️', 'licht': '🌤️', 'half': '⛅', 'veel': '🌥️', 'bewolkt': '☁️', 'buien': '🌦️', 'regen': '🌧️', 'hevig': '🌧️', 'nattesneeuw': '🌨️',
         'sneeuwbui': '🌨️', 'sneeuw': '🌨️', 'ijzel': '🌧️', 'onweer': '⛈️', 'mist': '🌫️'}


def svg(code, nacht=False, maat=64):
    inhoud = (SVG_NACHT.get(code) if nacht else None) or SVG[code]
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="{maat}" height="{maat}" fill="none">{inhoud}</svg>'


async def maak_symbolen(uit, executable_path=None, maat=144):
    """Tekent elk symbool als doorzichtige PNG. Geeft {code: bestandsnaam}."""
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
        finally:
            await b.close()
    return klaar


if __name__ == '__main__':
    import sys
    from pathlib import Path
    print(asyncio.run(maak_symbolen(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else None)))
