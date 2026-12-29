"""Checks that run without OpenVoiceOS running: `pytest`.

The skill talks to ovos-PHAL-plugin-calendar; here both are on one fake bus,
at a fixed "now" (Friday 4 December 2026, 19:00 in Copenhagen).
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from ovos_bus_client.message import Message
from ovos_utils.fakebus import FakeBus

ROOT = Path(__file__).parent.parent
PACKAGE = ROOT / "ovos_skill_calendar"
sys.path.insert(0, str(ROOT))
import ovos_skill_calendar as pkg  # noqa: E402
from ovos_skill_calendar.when import best_match, moment_said, span_said  # noqa: E402

SKILL_ID = "ovos-skill-calendar.emkay-voice"
#: Emkay's languages (emkay-voice/design's languages.json) have every text. Other
#: languages come one file at a time from OVOS Localize, so they may be partial.
LANGS = ["ca-ES", "da-DK", "de-DE", "en-US", "es-ES", "eu-ES", "fr-FR", "gl-ES", "it-IT", "nb-NO", "nl-NL",
         "pt-BR", "pt-PT", "sv-SE"]
CPH = ZoneInfo("Europe/Copenhagen")
NOW = datetime(2026, 12, 4, 19, 0, tzinfo=CPH)


# ---- when -----------------------------------------------------------------------------

@pytest.mark.parametrize("said,lang,days", [
    ("what are we doing today", "en-US", ("2026-12-04", "2026-12-05")),
    ("what are we doing this weekend", "en-US", ("2026-12-05", "2026-12-07")),
    ("hvad skal vi i morgen", "da-DK", ("2026-12-05", "2026-12-06")),
    ("hvad skal vi i næste uge", "da-DK", ("2026-12-07", "2026-12-14")),
    ("was machen wir am wochenende", "de-DE", ("2026-12-05", "2026-12-07")),
    ("what are we doing on monday", "en-US", ("2026-12-07", "2026-12-08")),
    # what has begun is asked about from today
    ("what is in the calendar this week", "en-US", ("2026-12-04", "2026-12-06")),
    ("hvad står der i kalenderen i denne uge", "da-DK", ("2026-12-04", "2026-12-07")),
    ("hvad står der i kalenderen i denne måned", "da-DK", ("2026-12-04", "2027-01-01")),
    ("vad står det i kalendern den här veckan", "sv-SE", ("2026-12-04", "2026-12-07")),
    ("zer dago egutegian aste honetan", "eu-ES", ("2026-12-04", "2026-12-07")),
    ("zer dago egutegian hilabete honetan", "eu-ES", ("2026-12-04", "2027-01-01")),
])
def test_the_days_asked_about(said, lang, days):
    s, e = span_said(said, lang, NOW)
    assert (s.date().isoformat(), e.date().isoformat()) == days


def test_a_moment_said():
    when, has_time = moment_said("on tuesday at 10", "en-US", NOW)
    assert when.isoformat()[:16] == "2026-12-08T10:00" and has_time
    when, has_time = moment_said("på lørdag", "da-DK", NOW)
    assert when.date().isoformat() == "2026-12-05" and not has_time
    assert moment_said("whenever", "en-US", NOW) is None


def test_found_by_what_it_is_called():
    events = [{"title": "Tandlæge"}, {"title": "Emils fodbold"}, {"title": "Hent Sonia fra sport"}]
    assert best_match("fodbold", events)["title"] == "Emils fodbold"
    assert best_match("sonia fra sport", events)["title"] == "Hent Sonia fra sport"
    assert best_match("tandlægen", events) is None or best_match("tandlægen", events)["title"] == "Tandlæge"
    assert best_match("svømning", events) is None


# ---- languages ---------------------------------------------------------------------------

def test_every_language_has_the_same_files():
    first = sorted(f.name for f in (PACKAGE / "locale" / LANGS[0]).iterdir())
    for lang in LANGS[1:]:
        # these four keep "when is …" themselves, so they have nothing to share: see asked.py
        here = [f for f in first if f != "shared.voc" or lang not in ("gl-ES", "nb-NO", "pt-BR", "sv-SE")]
        assert sorted(f.name for f in (PACKAGE / "locale" / lang).iterdir()) == here, lang


def test_golden_utterances_are_for_this_skill():
    for f in (ROOT / "test" / "end2end").glob("golden_utterances_*.jsonl"):
        for line in f.read_text().splitlines():
            if line.strip():
                assert json.loads(line)["skill_id"] == SKILL_ID, f.name


# ---- the skill with the calendar ---------------------------------------------------------

@pytest.fixture
def talk(tmp_path, monkeypatch):
    from ovos_phal_plugin_calendar import CalendarPlugin, times
    times.set_zone(CPH)
    bus = FakeBus()
    cal = CalendarPlugin(bus=bus, config={"data_dir": str(tmp_path), "lang": "en-us", "poll": 3600})
    spoken = []
    bus.on("speak", lambda m: spoken.append((Message.deserialize(m) if isinstance(m, str) else m).data))
    skill = pkg.CalendarSkill(bus=bus, skill_id=SKILL_ID)
    monkeypatch.setattr(skill, "_now", lambda: NOW)
    answers = {"yesno": "yes"}
    monkeypatch.setattr(skill, "ask_yesno", lambda *a, **k: answers["yesno"])

    def say(handler, utterance="", **data):
        spoken.clear()
        getattr(skill, handler)(Message("intent", dict(data, utterance=utterance, lang="en-US")))
        return [s["meta"]["dialog"] for s in spoken], [s["utterance"] for s in spoken]
    say.bus, say.answers, say.skill = bus, answers, skill
    yield say
    skill.shutdown()
    cal.shutdown()


def test_put_in_and_asked_about(talk):
    dialogs, said = talk("handle_add", "put dentist in the calendar on tuesday at 10",
                         what="dentist", when="on tuesday at 10")
    assert dialogs == ["added"] and "Dentist" in said[0] and "ten" in said[0].lower()
    talk("handle_add", "put football in the calendar tomorrow", what="football", when="tomorrow")
    dialogs, said = talk("handle_agenda", "what are we doing tomorrow")
    assert dialogs == ["day_events"] and "Football" in said[0] and "tomorrow" in said[0]
    dialogs, said = talk("handle_agenda", "what is happening next week")
    assert dialogs == ["day_events"] and "Dentist" in said[0] and "Tuesday" in said[0]
    assert talk("handle_agenda", "what are we doing today")[0] == ["nothing_day"]
    dialogs, said = talk("handle_next", "when is the dentist", what="the dentist")
    assert dialogs == ["next_at"] and "Tuesday" in said[0]


def test_asked_without_saying_calendar(talk):
    """Through common query, as the pipeline asks: an answer when it is in the calendar, else none."""
    def ask(phrase):
        got = []
        def heard(m):
            got.append((Message.deserialize(m) if isinstance(m, str) else m).data)
        talk.bus.on("question:query.response", heard)
        talk.bus.emit(Message("question:query", {"phrase": phrase, "lang": "en-US"}, {"lang": "en-US"}))
        talk.bus.remove("question:query.response", heard)
        assert got[0]["searching"]
        return got[-1]
    talk("handle_add", "put dentist in the calendar on tuesday at 10", what="dentist", when="on tuesday at 10")
    talk("handle_add", "put football in the calendar tomorrow", what="football", when="tomorrow")
    dentist = ask("when is the dentist")
    assert dentist["conf"] == 0.95 and "Tuesday" in dentist["answer"] and "ten" in dentist["answer"].lower()
    assert "tomorrow" in ask("When is football?")["answer"]
    missing = ask("when is the swimming in the calendar")
    assert missing["conf"] == 0.6 and "swimming" in missing["answer"]
    for others in ("when is barnaby", "when is the football final", "when is the sunset", "who is football"):
        assert ask(others)["searching"] is False, others


def test_cancelled_only_when_said_yes(talk):
    talk("handle_add", "put dentist in the calendar on tuesday at 10", what="dentist", when="on tuesday at 10")
    talk.answers["yesno"] = "no"
    assert talk("handle_remove", "cancel the dentist", what="the dentist")[0] == ["kept"]
    talk.answers["yesno"] = "yes"
    assert talk("handle_remove", "cancel the dentist", what="the dentist")[0] == ["removed"]
    assert talk("handle_next", "when is the dentist", what="the dentist")[0] == ["not_found"]


def test_a_day_without_a_time_is_all_day(talk):
    dialogs, said = talk("handle_add", "put grandma's birthday in the calendar on saturday",
                         what="grandma's birthday", when="on saturday")
    assert dialogs == ["added_all_day"]
    got = talk.bus.wait_for_response(Message("ovos.calendar.events.get", {"start": "2026-12-05", "end": "2026-12-06"}),
                                     "ovos.calendar.events.get.response", 2).data["events"]
    assert got[0]["all_day"] and got[0]["start"] == "2026-12-05"


def test_without_a_calendar_it_says_so():
    bus = FakeBus()
    spoken = []
    bus.on("speak", lambda m: spoken.append((Message.deserialize(m) if isinstance(m, str) else m).data))
    skill = pkg.CalendarSkill(bus=bus, skill_id=SKILL_ID)
    pkg.TIMEOUT = 0.2
    try:
        skill.handle_agenda(Message("intent", {"lang": "en-US", "utterance": "what are we doing today"}))
        assert spoken[-1]["meta"]["dialog"] == "no_calendar_here"
    finally:
        pkg.TIMEOUT = 5
        skill.shutdown()


# ---- what is the clock's ------------------------------------------------------------------

@pytest.mark.parametrize("lang,clock,ours", [
    ("en-US", ["what time is it", "what day is it", "what day is today", "what time is it in paris"],
     ["what time is the dentist", "what day is football", "what time is italian class"]),
    ("da-DK", ["hvad tid er det", "hvilken dag er det", "hvilken dag er det i dag"], ["hvad tid er tandlægen", "hvilken dag er fodbold"]),
    ("nb-NO", ["hva tid er det", "hvilken dag er det"], ["hva tid er tannlegen"]),
    ("sv-SE", ["vilken tid är det", "vilken dag är det"], ["vilken tid är fotbollen"]),
    ("nl-NL", ["hoe laat is het", "welke dag is het"], ["hoe laat is voetbal"]),
])
def test_what_time_is_it_is_not_for_the_calendar(lang, clock, ours):
    """next.intent says "what time is {what}": without next.blacklist it took "what time is it" from the clock."""
    padatious = pytest.importorskip("ovos_padatious")
    lines = {k: (PACKAGE / "locale" / lang / f"next.{k}").read_text().splitlines() for k in ("intent", "blacklist")}
    box = padatious.IntentContainer(None)
    box.add_intent("next", lines["intent"], blacklisted_words=lines["blacklist"])
    box.train()
    for said in clock:
        assert not [m for m in box.calc_intents(said) if m.conf > 0], said
    for said in ours:
        assert box.calc_intent(said).conf > 0.9, said


# ---- the weekdays --------------------------------------------------------------------------

@pytest.mark.parametrize("lang", LANGS)
def test_every_golden_sentence_is_understood(lang):
    """All of the skill's intents trained together. Only a few weekdays were in the sentences once, and the rest
    weren't understood."""
    padatious = pytest.importorskip("ovos_padatious")
    box = padatious.IntentContainer(None)
    for f in (PACKAGE / "locale" / lang).glob("*.intent"):
        words = f.with_suffix(".blacklist")
        box.add_intent(f.name, f.read_text().splitlines(),
                       blacklisted_words=words.read_text().splitlines() if words.exists() else [])
    box.train()
    for line in (ROOT / "test" / "end2end" / f"golden_utterances_{lang}.jsonl").read_text().splitlines():
        want = json.loads(line)
        got = box.calc_intent(want["utterance"])
        assert (got.name, got.conf > 0.9) == (want["intent_label"], True), (want["utterance"], got)
