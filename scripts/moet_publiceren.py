"""Bepaal of er een publicatie nodig is.

GitHub slaat geplande runs vaak over of start ze veel later. Daarom kijkt de
workflow (ook via uurklok.yml) een paar keer per uur of het laatste publicatiemoment al is verwerkt. Is dat
niet zo (overgeslagen, vertraagd of mislukt), dan volgt alsnog een publicatie.
"""
import json
import os
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Europe/Amsterdam')
MOMENTEN = (1, *range(5, 24))  # Nederlandse uren: elk uur, behalve midden in de nacht
MINUUT = 7
MANIFEST = 'https://dcschroder-alt.github.io/ricoweer-kaarten/weerbericht.json'


def laatste_moment(nu):
    nu = nu.astimezone(TZ)
    kandidaten = [
        datetime(dag.year, dag.month, dag.day, uur, MINUUT, tzinfo=TZ)
        for dag in (nu.date(), nu.date() - timedelta(days=1)) for uur in MOMENTEN
    ]
    return max(k for k in kandidaten if k <= nu)


def nodig(nu, gepubliceerd):
    return gepubliceerd is None or gepubliceerd < laatste_moment(nu)


def lees_publicatie():
    try:
        verzoek = urllib.request.Request(
            MANIFEST + '?controle=' + os.environ.get('GITHUB_RUN_ID', '0'),
            headers={'Cache-Control': 'no-cache', 'User-Agent': 'Ricoweer-controle/1.0'})
        with urllib.request.urlopen(verzoek, timeout=20) as antwoord:
            return datetime.fromisoformat(json.load(antwoord)['publishedAt'])
    except Exception as fout:
        print(f'Vorige publicatie niet leesbaar ({type(fout).__name__}); publiceer voor de zekerheid.')
        return None


def main():
    nu = datetime.now(TZ)
    if os.environ.get('GITHUB_EVENT_NAME') != 'schedule' and os.environ.get('AUTOMATISCH') != 'true':
        uitkomst = True
        print('Handmatig gestart: altijd publiceren.')
    else:
        vorige = lees_publicatie()
        uitkomst = nodig(nu, vorige)
        print(f'Laatste publicatiemoment: {laatste_moment(nu):%d-%m %H:%M}')
        print(f'Vorige publicatie: {vorige.astimezone(TZ):%d-%m %H:%M}' if vorige else 'Vorige publicatie: onbekend')
        print('Publiceren' if uitkomst else 'Al bijgewerkt; niets te doen')
    doel = os.environ.get('GITHUB_OUTPUT')
    if doel:
        with open(doel, 'a', encoding='utf-8') as bestand:
            bestand.write(f"nodig={'true' if uitkomst else 'false'}\n")


if __name__ == '__main__':
    main()
