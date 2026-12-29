"""The calendar by voice: what are we doing, put it in, when is it, cancel it.

"What are we doing today / this weekend?", "put the dentist in the calendar
on Tuesday at 10", "when is Emil's football?", "cancel the dentist". One
answer from every calendar - yours, the family's lent by the house, a
school's address, what alerts holds. The calendars themselves are
ovos-PHAL-plugin-calendar's (``ovos.calendar.*``); this skill only speaks.
What rings - alarms, timers, reminders - stays ovos-skill-alerts'.

It is also the source for rules said to ovos-skill-when that hang on the
calendar - "the evening before the bins are collected, tell me", "an hour
before Emil's football, remind him to pack his bag" (source.py) - and stays
quiet when a plan said for every day finds an empty day.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

import ovos_date_parser as dp
from ovos_bus_client.message import Message, dig_for_message
from ovos_workshop.decorators import common_query, intent_handler
from ovos_workshop.skills import OVOSSkill

from . import asked, source
from .when import best_match, by_day, day_start, moment_said, span_said

TIMEOUT = 5
#: other skills are waiting to answer too, and common query waits a second for each (seconds)
QUICK = 0.8
LOOK_AHEAD_DAYS = 366


class CalendarSkill(OVOSSkill):

    def initialize(self):
        # a source for rules said to ovos-skill-when
        self.watched: dict[str, dict] = {}
        for msg_type, handler in (("trigger.parse", self.handle_when_trigger),
                                  ("watch", self.handle_when_watch),
                                  ("unwatch", self.handle_when_unwatch),
                                  ("prepare", self.handle_when_prepare),
                                  ("sources.describe", self.handle_when_describe)):
            self.add_event("ovos.when." + msg_type, handler)
        self.add_event("ovos.calendar.changed", self.handle_calendar_changed)
        self.bus.emit(Message("ovos.when.source.ready", {"source": source.SOURCE}))

    # ---- the contract -----------------------------------------------------------------
    def _ask(self, message: Message, msg_type: str, data: dict) -> Optional[dict]:
        """A request on the contract; None when there is no calendar here (said already)."""
        reply = self.bus.wait_for_response(message.forward(msg_type, data), msg_type + ".response", TIMEOUT)
        if reply is None:
            self.speak_dialog("no_calendar_here")
            return None
        return reply.data

    def _events(self, message: Message, start: datetime, end: datetime) -> Optional[list]:
        got = self._ask(message, "ovos.calendar.events.get", {"start": start.isoformat(), "end": end.isoformat()})
        if got is None:
            return None
        if got.get("ok") is False:
            self.speak_dialog("calendar_trouble")
            return None
        return got.get("events", [])

    # ---- saying times -------------------------------------------------------------------
    def _now(self) -> datetime:
        return dp.now_local()

    def _lang(self, message: Message) -> str:
        return message.data.get("lang") or self.lang

    def _render(self, name: str, data: Optional[dict] = None) -> str:
        return self.resources.render_dialog(name, data or {})

    def _day(self, d: date, message: Message) -> str:
        """ "today", "tomorrow", "Saturday", "Saturday 12 December" """
        today = self._now().date()
        if d == today:
            return self._render("today")
        if d == today + timedelta(days=1):
            return self._render("tomorrow")
        lang = self._lang(message)
        at = datetime.combine(d, datetime.min.time())
        weekday = dp.nice_weekday(at, lang=lang)
        if 0 < (d - today).days < 7:
            return weekday
        return f"{weekday} {dp.nice_day(at, lang=lang)}"

    def _time(self, when: datetime, message: Message) -> str:
        fmt = (self.config_core or {}).get("time_format", "half")
        return dp.nice_time(when.astimezone(self._now().tzinfo), lang=self._lang(message),
                            use_24hour=fmt == "full", use_ampm=False)

    def _one(self, ev: dict, message: Message) -> str:
        if ev.get("all_day"):
            return self._render("event_all_day", {"title": ev["title"]})
        return self._render("event_at", {"title": ev["title"],
                                         "time": self._time(datetime.fromisoformat(ev["start"]), message)})

    def _and(self) -> str:
        return (self.voc_list("and") or ["and"])[0]

    def _join(self, parts: list[str]) -> str:
        if len(parts) < 2:
            return "".join(parts)
        return ", ".join(parts[:-1]) + f" {self._and()} " + parts[-1]

    # ---- intents ---------------------------------------------------------------------
    @intent_handler("agenda.intent")
    def handle_agenda(self, message: Message):
        now = self._now()
        span = span_said(message.data.get("utterance", ""), self._lang(message), now)
        start, end = span or (day_start(now), day_start(now) + timedelta(days=1))
        events = self._events(message, start, end)
        if events is None:
            return
        if not events:
            if ((message.context or {}).get("ovos_when") or {}).get("quiet_if_empty"):
                return          # a plan for every day: nothing to say on an empty one
            if end - start <= timedelta(days=1):
                return self.speak_dialog("nothing_day", {"day": self._day(start.date(), message)})
            return self.speak_dialog("nothing_span")
        for d, todays in by_day(events):
            self.speak_dialog("day_events", {"day": self._day(d, message),
                                             "events": self._join([self._one(e, message) for e in todays])})

    @intent_handler("add.intent")
    def handle_add(self, message: Message):
        title = (message.data.get("what") or "").strip()
        if not title:
            return self.speak_dialog("what_to_add")
        now = self._now()
        said_when = message.data.get("when") or message.data.get("utterance", "")
        found = moment_said(said_when, self._lang(message), now)
        if found is None:
            answer = self.get_response("when_q")
            found = moment_said(answer or "", self._lang(message), now) if answer else None
            if found is None:
                return self.speak_dialog("no_time")
        when, has_time = found
        event = {"title": title[:1].upper() + title[1:]}
        event["start"] = when.isoformat() if has_time else when.date().isoformat()
        got = self._ask(message, "ovos.calendar.event.add", event)
        if got is None:
            return
        if got.get("ok") is False:
            code = (got.get("error") or {}).get("code")
            return self.speak_dialog("read_only" if code == "read_only" else "calendar_trouble",
                                     {"title": event["title"]})
        ev = got["event"]
        data = {"title": ev["title"], "day": self._day(when.date(), message), "calendar": ev.get("calendar_title", "")}
        if has_time:
            data["time"] = self._time(when, message)
            self.speak_dialog("added", data)
        else:
            self.speak_dialog("added_all_day", data)

    def _upcoming(self, events: list) -> list:
        since = self._now() - timedelta(hours=1)
        return [e for e in events if e.get("all_day") or datetime.fromisoformat(e["start"]) >= since]

    def _find(self, message: Message) -> Optional[dict]:
        what = message.data.get("what") or ""
        now = self._now()
        events = self._events(message, day_start(now), day_start(now) + timedelta(days=LOOK_AHEAD_DAYS))
        if events is None:
            return None
        found = best_match(what, self._upcoming(events))
        if found is None:
            self.speak_dialog("not_found", {"what": what})
        return found

    def _when(self, ev: dict, message: Message) -> tuple[str, dict]:
        """The dialog that says when an event is, and what it needs."""
        data = {"title": ev["title"], "day": self._day(date.fromisoformat(ev["start"][:10]), message)}
        if ev.get("all_day") or "T" not in ev["start"]:
            return "next_all_day", data
        return "next_at", {**data, "time": self._time(datetime.fromisoformat(ev["start"]), message)}

    # "what time is {what}" also fits the sunset and my next alarm: those words make it another skill's.
    # "when is {what}" may be anybody's: answer_when shares it
    @intent_handler("next.intent", voc_blacklist=["alarms", "sky", "shared"])
    def handle_next(self, message: Message):
        ev = self._find(message)
        if ev is not None:
            self.speak_dialog(*self._when(ev, message))

    @common_query()
    def answer_when(self, phrase: str, lang: str):
        """"When is football?": nobody said calendar, so only when it is in there, and quickly."""
        look_for, named = asked.what(phrase, asked.words(lang))
        if not look_for or any(self.voc_match(phrase, voc, lang) for voc in ("alarms", "sky")):
            return None
        now, message = self._now(), dig_for_message() or Message("", {"lang": lang})
        events = self._events_quietly(day_start(now), day_start(now) + timedelta(days=LOOK_AHEAD_DAYS), message, QUICK)
        ev, sure = asked.surest(look_for, self._upcoming(events or []))
        if ev is not None:
            return self._render(*self._when(ev, message)), sure
        if named and events is not None:
            return self._render("not_found", {"what": asked.heard(phrase, look_for)}), 0.6
        return None

    @intent_handler("remove.intent", voc_blacklist=["alarms"])
    def handle_remove(self, message: Message):
        ev = self._find(message)
        if ev is None:
            return
        day = self._day(date.fromisoformat(ev["start"][:10]), message)
        key = "confirm_remove_series" if ev.get("recurring") else "confirm_remove"
        if self.ask_yesno(key, {"title": ev["title"], "day": day}) != "yes":
            return self.speak_dialog("kept", {"title": ev["title"]})
        got = self._ask(message, "ovos.calendar.event.remove", {"id": ev["id"]})
        if got is None:
            return
        if got.get("ok") is False:
            code = (got.get("error") or {}).get("code")
            return self.speak_dialog("read_only" if code == "read_only" else "calendar_trouble",
                                     {"title": ev["title"]})
        self.speak_dialog("removed", {"title": ev["title"]})

    # ---- a source for rules (ovos-skill-when) ----------------------------------------------
    def _events_quietly(self, start: datetime, end: datetime, message: Optional[Message] = None,
                        timeout: float = 2) -> Optional[list]:
        msg = Message("ovos.calendar.events.get", {"start": start.isoformat(), "end": end.isoformat()})
        if message is not None:
            msg = message.forward("ovos.calendar.events.get", msg.data)
        reply = self.bus.wait_for_response(msg, "ovos.calendar.events.get.response", timeout)
        if reply is None or reply.data.get("ok") is False:
            return None
        return reply.data.get("events", [])

    def handle_when_trigger(self, message: Message):
        """'the evening before the bins are collected', 'an hour before Emil's football'."""
        lang = message.data.get("lang") or self.lang
        words = source.phrases(lang)
        now = self._now()
        events = None
        for i, text in enumerate(message.data.get("candidates") or []):
            trigger = source.read(text, words, lang, now)
            if trigger is None:
                continue
            if events is None:
                events = self._events_quietly(now, now + source.AHEAD, message) or []
            if not source.matching(events, trigger["what"]):
                continue
            trigger["lang"] = lang          # the sentence is said in the language the rule was made in
            self.bus.emit(message.reply("ovos.when.trigger.parse.response", {
                "token": message.data.get("token"), "source": source.SOURCE, "index": i,
                "trigger": trigger, "describe": text}))

    def handle_when_watch(self, message: Message):
        if message.data.get("source") != source.SOURCE or not message.data.get("rule_id"):
            return
        rule_id = message.data["rule_id"]
        self.watched[rule_id] = {"trigger": dict(message.data.get("trigger") or {}),
                                 "lang": (message.data.get("trigger") or {}).get("lang") or self.lang}
        self._plan_next(rule_id)

    def handle_when_describe(self, message: Message):
        """'What can you keep an eye on?' – a few examples in the user's language."""
        examples = source.phrases(message.data.get("lang") or self.lang).get("examples") or []
        if examples:
            self.bus.emit(message.reply("ovos.when.sources.describe.response", {
                "token": message.data.get("token"), "source": source.SOURCE, "examples": examples}))

    def handle_when_unwatch(self, message: Message):
        if message.data.get("source") == source.SOURCE:
            rule_id = message.data.get("rule_id")
            self.cancel_scheduled_event(f"when-{rule_id}")
            self.watched.pop(rule_id, None)

    def handle_calendar_changed(self, message: Message):
        for rule_id in list(self.watched):
            self._plan_next(rule_id)

    def _plan_next(self, rule_id: str, after: Optional[datetime] = None):
        watch = self.watched.get(rule_id)
        if watch is None:
            return
        self.cancel_scheduled_event(f"when-{rule_id}")
        now = after or self._now()
        events = self._events_quietly(now - timedelta(days=1), now + source.AHEAD)
        if not events:
            return
        found = source.next_firing(events, watch["trigger"], now)
        if found is None:
            return
        when, about = found
        watch["about"] = about
        self.schedule_event(self._when_fire, when, data={"rule_id": rule_id, "at": when.isoformat()},
                            name=f"when-{rule_id}")

    def _when_fire(self, message: Message):
        rule_id = message.data.get("rule_id")
        watch = self.watched.get(rule_id)
        if watch is None:
            return
        about = watch.get("about") or []
        said = self._said(about, watch.get("lang") or self.lang)
        self.bus.emit(Message("ovos.when.triggered", {"rule_id": rule_id, "say": said}))
        at = datetime.fromisoformat(message.data.get("at")) if message.data.get("at") else self._now()
        self._plan_next(rule_id, after=at + timedelta(minutes=1))

    def _said(self, events: list[dict], lang: str) -> str:
        """'Tomorrow: paper and cardboard' – the events, said this skill's way."""
        if not events:
            return ""
        speaking = Message("speak", {"lang": lang})
        d = date.fromisoformat(events[0]["start"][:10])
        line = source.phrases(lang).get("said", "{day}: {events}")
        text = line.format(day=self._day(d, speaking), events=self._join([self._one(e, speaking) for e in events]))
        return text[:1].upper() + text[1:] + ("" if text.endswith(".") else ".")

    def handle_when_prepare(self, message: Message):
        """A plan said for every day ('every day at 5 pm tell me what's on
        tomorrow') is quiet on an empty day."""
        if message.data.get("skill_id") != self.skill_id:
            return
        answer = {"token": message.data.get("token")}
        kept = (message.data.get("message") or {}).get("type") or ""
        if message.data.get("kind") == "repeat" and kept.endswith("agenda.intent"):
            answer["quiet_if_empty"] = True
        self.bus.emit(message.reply("ovos.when.prepare.response", answer))
