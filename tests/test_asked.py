"""Questions that don't say calendar: answered through common query, and only when the calendar has it."""
from pathlib import Path

import pytest
from ovos_skill_calendar import asked

ROOT = Path(__file__).resolve().parents[1] / "ovos_skill_calendar/locale"
LANGS = ["ca-ES", "da-DK", "de-DE", "en-US", "es-ES", "eu-ES", "fr-FR", "gl-ES", "it-IT", "nb-NO", "nl-NL", "pt-BR", "pt-PT", "sv-SE"]
SHARED = [lang for lang in LANGS if asked.words(lang)["asked"]]
#: here common query doesn't take "when is …", so it must stay an intent
OWN = {"gl-ES": "cando é {what}", "nb-NO": "når er {what}", "pt-BR": "quando é {what}", "sv-SE": "när är {what}"}


def intents(lang):
    return (ROOT / lang / "next.intent").read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("phrase, lang, look_for", [
    ("When is football?", "en-US", ["football"]), ("when is the next football", "en-US", ["football"]), ("when is Emil's football", "en-US", ["emil", "football"]),
    ("Hvornår er Emils fodbold?", "da-DK", ["emils", "fodbold"]), ("hvornår er der fodbold igen", "da-DK", ["fodbold"]), ("c’est quand le dentiste ?", "fr-FR", ["dentiste"]),
    ("what are we doing today", "en-US", []), ("when is", "en-US", []), ("when is the next", "en-US", []), ("när är fotboll", "sv-SE", []), ("when is football", "xx-XX", []),
    ("¿Cuándo es el fútbol?", "es-ES", ["futbol"]), ("cuando es futbol", "es-ES", ["futbol"]), ("when is my football", "en-US", ["football"])])
def test_what_is_asked_about(phrase, lang, look_for):
    assert asked.what(phrase, asked.words(lang)) == (look_for, False)


def test_the_calendar_can_be_named():
    assert asked.what("when is the football in the calendar", asked.words("en-US")) == (["football"], True)
    assert asked.what("hvornår er fodbold i kalenderen?", asked.words("da-DK")) == (["fodbold"], True)
    phrase = "Hvornår er gåturen i kalenderen?"
    assert asked.heard(phrase, asked.what(phrase, asked.words("da-DK"))[0]) == "gåturen"


@pytest.mark.parametrize("look_for, title, sure", [
    (["dentist"], "Dentist", 0.95), (["football"], "Emil's football", 0.9), (["emil", "football"], "Football", 0.8), (["bins"], "Paper", 0.8), (["tandlægen"], "Tandlæge", 0.95),
    (["football", "final"], "Football", 0), (["barnaby"], "Football", 0), (["jul"], "Juli", 0), ([], "Football", 0)])
def test_how_sure(look_for, title, sure):
    events = [{"title": "Something else"}, {"title": title, "person": "Emil", "calendar_title": "The bins" if title == "Paper" else "Home"}, {"title": title}]
    found, is_sure = asked.surest(look_for, events)
    assert is_sure == sure and (found is events[1] if sure else found is None)


def test_every_language_has_the_forms_in_one_place():
    assert sorted({*SHARED, *OWN}) == LANGS
    for lang in SHARED:
        assert len(intents(lang)) >= 10 and not set(intents(lang)) & set(asked.words(lang)["asked"]), lang
        forms = asked.words(lang)
        assert all(form.count("{what}") == 1 for form in forms["asked"] + forms["named"]), lang
    for lang, form in OWN.items():
        assert form in intents(lang), lang


@pytest.mark.parametrize("lang", LANGS)
def test_common_query_takes_what_was_given_to_it(lang):
    """Common query leaves some sentences alone. One it doesn't take would get no answer at all."""
    opm = pytest.importorskip("ovos_commonqa.opm")
    service = opm.CommonQAService.__new__(opm.CommonQAService)
    for form in asked.words(lang)["asked"] + asked.words(lang)["named"]:
        assert service.is_question_like(form.replace("{what}", "emma"), lang), form
