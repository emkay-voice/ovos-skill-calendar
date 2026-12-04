"""The calendar by voice: what are we doing, put it in, when is it, cancel it.

"What are we doing today / this weekend?", "put the dentist in the calendar
on Tuesday at 10", "when is Emil's football?", "cancel the dentist". One
answer from every calendar - yours, the family's lent by the house, a
school's address, what alerts holds. The calendars themselves are
ovos-PHAL-plugin-calendar's (``ovos.calendar.*``); this skill only speaks.
What rings - alarms, timers, reminders - stays ovos-skill-alerts'.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

import ovos_date_parser as dp
from ovos_bus_client.message import Message
from ovos_workshop.decorators import intent_handler
from ovos_workshop.skills import OVOSSkill

from .when import best_match, by_day, day_start, moment_said, span_said

TIMEOUT = 5
LOOK_AHEAD_DAYS = 366


class CalendarSkill(OVOSSkill):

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

    def _find(self, message: Message) -> Optional[dict]:
        what = message.data.get("what") or ""
        now = self._now()
        events = self._events(message, day_start(now), day_start(now) + timedelta(days=LOOK_AHEAD_DAYS))
        if events is None:
            return None
        upcoming = [e for e in events if e.get("all_day") or datetime.fromisoformat(e["start"]) >= now - timedelta(hours=1)]
        found = best_match(what, upcoming)
        if found is None:
            self.speak_dialog("not_found", {"what": what})
        return found

    @intent_handler("next.intent")
    def handle_next(self, message: Message):
        ev = self._find(message)
        if ev is None:
            return
        start = datetime.fromisoformat(ev["start"]) if "T" in ev["start"] else None
        day = self._day(date.fromisoformat(ev["start"][:10]), message)
        if ev.get("all_day") or start is None:
            return self.speak_dialog("next_all_day", {"title": ev["title"], "day": day})
        self.speak_dialog("next_at", {"title": ev["title"], "day": day, "time": self._time(start, message)})

    @intent_handler("remove.intent")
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
