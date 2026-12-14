"""The calendar as a source for rules said to ovos-skill-when – the skill and
the calendar plugin on one fake bus, as in test_skill.py (Friday 4 December
2026, 19:00 in Copenhagen)."""
import json
import sys
from datetime import datetime
from pathlib import Path

from ovos_bus_client.message import Message

sys.path.insert(0, str(Path(__file__).parent))
from test_skill import CPH, LANGS, NOW, PACKAGE, talk  # noqa: E402,F401  (fixture)
from ovos_skill_calendar import source  # noqa: E402


def answers(bus, msg_type):
    got = []
    bus.on(msg_type, lambda m: got.append((Message.deserialize(m) if isinstance(m, str) else m).data))
    return got


def ask(bus, msg_type, data):
    return bus.wait_for_response(Message(msg_type, data), msg_type + ".response", 2).data


def bins_and_football(talk):
    bins = ask(talk.bus, "ovos.calendar.calendar.add", {"title": "Bins"})["calendar"]["id"]
    ask(talk.bus, "ovos.calendar.event.add", {"calendar": bins, "title": "Paper and cardboard", "start": "2026-12-07"})
    ask(talk.bus, "ovos.calendar.event.add", {"calendar": bins, "title": "Plastic", "start": "2026-12-07"})
    ask(talk.bus, "ovos.calendar.event.add", {"calendar": bins, "title": "Garden waste", "start": "2026-12-14"})
    ask(talk.bus, "ovos.calendar.event.add", {"title": "Emil's football", "start": "2026-12-05T10:00:00+01:00",
                                              "end": "2026-12-05T11:30:00+01:00", "person": "Emil"})
    ask(talk.bus, "ovos.calendar.event.add", {"title": "Emil's dentist", "start": "2026-12-05T08:00:00+01:00",
                                              "person": "Emil"})


def test_every_language_has_the_words():
    for lang in LANGS:
        words = json.loads((PACKAGE / "locale" / lang / "when_source.json").read_text(encoding="utf-8"))
        assert words["before"] and words["offsets"] and words["starts"] and "{events}" in words["said"], lang


def test_reading_the_trigger():
    en = source.phrases("en-US")
    got = source.read("the evening before the bins are collected", en, "en-US", NOW)
    assert got["offset"] == {"days": -1, "time": "19:00"} and got["what"] == ["bins"]
    got = source.read("the day before the bins are collected at 5 pm", en, "en-US", NOW)
    assert got["offset"] == {"days": -1, "time": "17:00"}
    got = source.read("an hour before emil's football", en, "en-US", NOW)
    assert got["offset"] == {"minutes": -60} and "football" in got["what"]
    assert source.read("wash your hands", en, "en-US", NOW) is None
    da = source.phrases("da-DK")
    assert source.read("aftenen før affaldet hentes", da, "da-DK", NOW)["what"] == ["affaldet"]


def test_the_bins_the_evening_before(talk, monkeypatch):
    bins_and_football(talk)
    skill = talk.skill
    got = answers(talk.bus, "ovos.when.trigger.parse.response")
    talk.bus.emit(Message("ovos.when.trigger.parse", {"token": "t", "lang": "en-US", "candidates": [
        "the evening", "the evening before the bins are collected", "the evening before the moon is full"]}))
    assert [a["index"] for a in got] == [1]
    timers = {}
    monkeypatch.setattr(skill, "schedule_event", lambda h, when, data=None, name=None, **k:
                        timers.__setitem__(name, (when, h, data)))
    talk.bus.emit(Message("ovos.when.watch", {"rule_id": "r1", "source": "calendar", "trigger": got[0]["trigger"]}))
    when, handler, data = timers["when-r1"]
    assert when == datetime(2026, 12, 6, 19, 0, tzinfo=CPH)
    fired = answers(talk.bus, "ovos.when.triggered")
    monkeypatch.setattr(skill, "_now", lambda: when)
    handler(Message("scheduled", data))
    assert fired[0]["rule_id"] == "r1"
    assert fired[0]["say"].startswith("Tomorrow") and "Paper and cardboard" in fired[0]["say"] \
        and "Plastic" in fired[0]["say"]
    assert timers["when-r1"][0] == datetime(2026, 12, 13, 19, 0, tzinfo=CPH)     # the next one


def test_an_hour_before_his_football_not_his_dentist(talk, monkeypatch):
    bins_and_football(talk)
    trigger = source.read("an hour before emil's football", source.phrases("en-US"), "en-US", NOW)
    events = talk.skill._events_quietly(NOW, NOW + source.AHEAD)
    when, about = source.next_firing(events, trigger, NOW)
    assert when == datetime(2026, 12, 5, 9, 0, tzinfo=CPH) and [e["title"] for e in about] == ["Emil's football"]


def test_an_empty_day_is_quiet_for_a_plan(talk):
    msg = Message("intent", {"utterance": "what are we doing today", "lang": "en-US"},
                  {"ovos_when": {"plan": "p", "quiet_if_empty": True}})
    spoken = answers(talk.bus, "speak")
    talk.skill.handle_agenda(msg)
    assert spoken == []
    assert talk("handle_agenda", "what are we doing today")[0] == ["nothing_day"]


def test_a_daily_plan_is_prepared_quiet(talk):
    got = answers(talk.bus, "ovos.when.prepare.response")
    talk.bus.emit(Message("ovos.when.prepare", {
        "token": "p", "skill_id": "ovos-skill-calendar.emkay-voice", "kind": "repeat",
        "message": {"type": "ovos-skill-calendar.emkay-voice:agenda.intent", "data": {}}}))
    assert got == [{"token": "p", "quiet_if_empty": True}]


def test_the_calendar_introduces_itself(talk):
    got = []
    talk.bus.on("ovos.when.sources.describe.response", lambda m: got.append(m.data))
    talk.bus.emit(Message("ovos.when.sources.describe", {"token": "d", "lang": "da-DK"}))
    assert got and got[-1]["source"] == source.SOURCE and got[-1]["examples"][0] == "aftenen før skraldet hentes"
