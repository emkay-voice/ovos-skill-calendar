"""Sentences that fit an open slot here but are another skill's: a word in alarms.voc, sky.voc says so."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "ovos_skill_calendar/locale"
#: Emkay's languages (emkay-voice/design's languages.json) have every text. Other
#: languages come one file at a time from OVOS Localize, so they may be partial.
LANGS = ["ca-ES", "da-DK", "de-DE", "en-US", "es-ES", "eu-ES", "fr-FR", "gl-ES", "it-IT", "nb-NO", "nl-NL",
         "pt-BR", "pt-PT", "sv-SE"]
#: the intent -> the word lists that rule it out, as its handler's voc_blacklist says
RULED_OUT = {'next': ['alarms', 'sky', 'shared'], 'remove': ['alarms']}
#: what Emkay's routing test found here and shouldn't
OTHERS = {
    "next": {
        "da-DK": ['hvornår er der fuldmåne', 'hvornår er solopgang i aarhus', 'hvornår er solnedgang i dag'],
        "en-US": ['what time is it in africa right now'],
        "it-IT": ['quando è la prossima pioggia a genova', "a che ora è l'alba a roma"],
        "nl-NL": ['hoe laat is het nu eigenlijk', 'hoe laat is de zonsondergang vandaag'],
        "fr-FR": ['quand est-ce que la pluie va revenir', "à quelle heure est le coucher du soleil aujourd'hui"],
        "de-DE": ['wann ist heute sonnenuntergang'],
        "es-ES": ['cuándo es la próxima lluvia en santiago', 'a qué hora es la puesta de sol hoy'],
        "pt-PT": ['a que horas é que o despertador vai tocar a seguir', 'quando é que vai chover outra vez', 'a que horas é o pôr do sol hoje'],
        "pt-BR": ['quando é o meu próximo alarme', 'que dia é hoje no calendário', 'que horas é o nascer do sol em fortaleza'],
    },
    "remove": {
        "en-US": ['cancel all of my alarms please', 'cancel the alarm i set for six thirty'],
        "it-IT": ["annulla l'allarme"],
        "ca-ES": ["cancel·la l'alarma de les set"],
        "fr-FR": ['annule mon alarme de demain matin', 'supprime ma liste de courses'],
        "es-ES": ['cancela la alarma de las siete'],
        "eu-ES": ['ezeztatu biharko alarma'],
        "gl-ES": ['cancela a alarma das sete'],
        "sv-SE": ['ställ in väckarklockan så att den spelar ett inspelat meddelande'],
    },
}


def lines(lang, name):
    if name == "shared.voc" and not (ROOT / lang / name).exists():      # common query doesn't take "when is …" there: see asked.py
        return []
    return [x.strip() for x in (ROOT / lang / name).read_text(encoding="utf-8").splitlines() if x.strip()]


def ruled_out(lang, intent, said):
    """As Padatious reads an intent's blacklist: whole words."""
    return any(re.search(rf"\b{re.escape(w.lower())}\b", said.lower())
               for voc in RULED_OUT[intent] for w in lines(lang, voc + ".voc"))


@pytest.mark.parametrize("intent,lang,said", [(i, l, s) for i, by_lang in OTHERS.items() for l, ss in by_lang.items() for s in ss])
def test_another_skills_sentence_is_left_alone(intent, lang, said):
    assert ruled_out(lang, intent, said)


@pytest.mark.parametrize("lang", LANGS)
def test_our_own_sentences_are_not_ruled_out(lang):
    for intent in RULED_OUT:
        for line in lines(lang, intent + ".intent"):
            assert not ruled_out(lang, intent, line), line
