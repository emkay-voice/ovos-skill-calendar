"""Writes each language's when_source.json – "the evening before …", "an hour
before …", "when … starts" – for rules said to ovos-skill-when (source.py).

    python tools/when_texts.py

English and Danish are the source; the rest are machine translated (see
emkay-voice/design's languages guide). The trigger part comes without its
"when" word ("when the dentist starts" arrives as "the dentist starts").
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "ovos_skill_calendar" / "locale"
EVENING, DAY, MORNING = {"days": -1, "time": "19:00"}, {"days": -1, "time": "18:00"}, {"days": -1, "time": "07:00"}


def t(before, evening, day, morning, starts, stop, said="{day}: {events}"):
    offsets = {}
    for words, spec in ((evening, EVENING), (day, DAY), (morning, MORNING)):
        for w in words:
            offsets[w] = spec
    return {"before": before, "offsets": offsets, "starts": starts, "stop": stop, "said": said}


TEXTS = {
    "en-US": t(["before"], ["the evening", "the night"], ["the day"], ["the morning"],
               ["{what} starts", "{what} begins"],
               ["the", "is", "are", "collected", "picked", "has", "have", "our", "my", "there", "his", "her"]),
    "da-DK": t(["før", "inden"], ["aftenen"], ["dagen"], ["morgenen"],
               ["{what} starter", "{what} begynder"],
               ["hentes", "bliver", "har", "der", "skal", "vores", "min", "mit", "hans", "hendes", "til"]),
    "sv-SE": t(["före", "innan"], ["kvällen"], ["dagen"], ["morgonen"], ["{what} börjar", "{what} startar"],
               ["hämtas", "har", "det", "ska", "vår", "min", "mitt", "hans", "hennes"]),
    "nb-NO": t(["før", "innen"], ["kvelden"], ["dagen"], ["morgenen"], ["{what} starter", "{what} begynner"],
               ["hentes", "har", "det", "skal", "vår", "min", "mitt", "hans", "hennes"]),
    "de-DE": t(["vor", "bevor"], ["am abend"], ["am tag"], ["am morgen"], ["{what} beginnt", "{what} anfängt"],
               ["der", "die", "das", "abgeholt", "wird", "hat", "unser", "mein", "sein", "ihr"]),
    "nl-NL": t(["voor", "voordat"], ["de avond"], ["de dag"], ["de ochtend"], ["{what} begint", "{what} start"],
               ["de", "het", "opgehaald", "wordt", "heeft", "ons", "mijn", "zijn", "haar"]),
    "fr-FR": t(["avant"], ["la veille au soir", "le soir"], ["la veille", "le jour"], ["le matin"],
               ["{what} commence", "{what} débute"],
               ["le", "la", "les", "est", "sont", "ramassé", "ramassées", "collecte", "notre", "mon", "son", "sa"]),
    "es-ES": t(["antes de", "antes del"], ["la noche", "la tarde"], ["el día"], ["la mañana"],
               ["{what} empieza", "{what} comienza"],
               ["el", "la", "los", "las", "recogen", "recoge", "nuestro", "mi", "su"]),
    "it-IT": t(["prima di", "prima del", "prima della"], ["la sera"], ["il giorno"], ["la mattina"],
               ["{what} inizia", "{what} comincia"],
               ["il", "la", "le", "raccolta", "ritirano", "nostro", "mio", "suo"]),
    "pt-PT": t(["antes de", "antes do", "antes da"], ["a noite", "a véspera"], ["o dia"], ["a manhã"],
               ["{what} começa"], ["o", "a", "os", "as", "recolha", "recolhem", "nosso", "meu", "seu"]),
    "pt-BR": t(["antes de", "antes do", "antes da"], ["a noite", "a véspera"], ["o dia"], ["a manhã"],
               ["{what} começa"], ["o", "a", "os", "as", "coleta", "recolhem", "nosso", "meu", "seu"]),
    "ca-ES": t(["abans de", "abans del"], ["el vespre", "la nit"], ["el dia"], ["el matí"],
               ["{what} comença"], ["el", "la", "els", "les", "recullen", "recollida", "nostre", "meu", "seu"]),
    "gl-ES": t(["antes de", "antes do", "antes da"], ["a noite", "a véspera"], ["o día"], ["a mañá"],
               ["{what} comeza"], ["o", "a", "os", "as", "recollida", "recollen", "noso", "meu", "seu"]),
    "eu-ES": t(["aurretik", "baino lehen"], ["aurreko arratsaldean"], ["aurreko egunean"], ["goizean"],
               ["{what} hasten denean"], ["da", "dira", "gure", "nire", "bere"]),
}

if __name__ == "__main__":
    for lang, texts in TEXTS.items():
        folder = ROOT / lang
        (folder / "when_source.json").write_text(json.dumps(texts, ensure_ascii=False, indent=1) + "\n",
                                                 encoding="utf-8")
        print(lang)
