"""The calendar as a source for rules said to ovos-skill-when.

    "the evening before the bins are collected, tell me"
    "an hour before Emil's football, remind him to pack his bag"
    "the day before the bins are collected at 5 pm, say it"
    "when the dentist starts …"

ovos-skill-when knows no calendars; this reads "<before> <what>" (or "when
<what> starts"), finds *what* among the coming events – in a title, a
person, or a calendar's title ("the bins" -> the bin calendar) – works out
the next time from the real events, and sends ``ovos.when.triggered`` with a
sentence to say ("Tomorrow: paper and cardboard"). It follows the calendar,
so the reminder moves when the collection does.

Each language's ``when_source.json`` holds the words:

    {"before": ["before"],
     "offsets": {"the evening": {"days": -1, "time": "19:00"}, …},  fixed ones
     "starts": ["when {what} starts", …],
     "stop": ["the", "is", "are", …],                                 not looked for
     "said": "{day}: {events}"}

An offset not in the list is a duration ("an hour", "30 minutes"), read by
ovos-date-parser.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Optional

SOURCE = "calendar"
LOCALE = Path(__file__).resolve().parent / "locale"
#: how far ahead events are looked for
AHEAD = timedelta(days=62)
WORD = re.compile(r"\w+", re.UNICODE)


def phrases(lang: str) -> dict:
    code = (lang or "en-US").split("-")[0].lower()
    names = [lang] + sorted(p.name for p in LOCALE.iterdir() if p.name.split("-")[0].lower() == code) + ["en-US"]
    for name in names:
        f = LOCALE / name / "when_source.json"
        if f.is_file():
            return json.loads(f.read_text(encoding="utf-8"))
    return {}


def _norm(text: str) -> str:
    return " ".join((text or "").lower().replace(",", " ").split())


def read(text: str, words: dict, lang: str, now: datetime) -> Optional[dict]:
    """{"what": [words], "offset": {...}, "what_text": str} for "<offset> <before> <what> [at <time>]"
    or "when <what> starts"; None when it isn't one."""
    t = _norm(text)
    for line in words.get("starts", []):
        parts = [re.escape(w) if w != "{what}" else r"(?P<what>.+)" for w in line.lower().split()]
        m = re.match("^" + r"\s+".join(parts) + "$", t)
        if m:
            return _what(m.group("what"), {"minutes": 0}, words, lang, now)
    found = None
    for phrase in sorted((w.lower() for w in words.get("before", [])), key=len, reverse=True):
        m = re.search(rf"\s{re.escape(phrase)}\s", f" {t} ")
        if m:
            found = m
            break
    if found is None:
        return None
    offset_text, rest = t[:found.start()].strip(), t[found.end() - 1:].strip()
    if not offset_text or not rest:
        return None
    fixed = {_norm(k): v for k, v in words.get("offsets", {}).items()}
    if offset_text in fixed:
        offset = dict(fixed[offset_text])
    else:
        minutes = _duration_minutes(offset_text, lang)
        if not minutes:
            return None
        offset = {"minutes": -minutes}
    return _what(rest, offset, words, lang, now)


def _duration_minutes(text: str, lang: str) -> Optional[int]:
    try:
        from ovos_date_parser import extract_duration
        found = extract_duration(text, lang=lang.split("-")[0])
    except Exception:
        found = None
    if not found or not found[0]:
        return None
    left = _norm(found[1] or "")
    if left and len(left.split()) > 1:
        return None
    return int(found[0].total_seconds() // 60)


def _what(rest: str, offset: dict, words: dict, lang: str, now: datetime) -> Optional[dict]:
    """What to look for, and a clock time said with it ("… at 5 pm")."""
    what_text = rest
    if "days" in offset:
        try:
            from ovos_date_parser import extract_datetime
            found = extract_datetime(rest, lang.split("-")[0], now.replace(tzinfo=None))
        except Exception:
            found = None
        if found and found[0] and (found[0].hour, found[0].minute) != (0, 0):
            offset["time"] = found[0].strftime("%H:%M")
            what_text = found[1] or rest
    stop = {w.lower() for w in words.get("stop", [])}
    look_for = [w for w in WORD.findall(what_text.lower()) if len(w) > 2 and w not in stop]
    if not look_for:
        return None
    return {"what": look_for, "offset": offset, "what_text": what_text.strip()}


def _close(a: str, b: str) -> bool:
    """'affaldet' ~ 'affaldskalender', 'emils' ~ 'emil'."""
    if len(a) < 4 or len(b) < 4:
        return a == b
    n = min(5, len(a), len(b))
    return a[:n] == b[:n]


def score(event: dict, look_for: list[str]) -> int:
    have = WORD.findall(" ".join(str(event.get(k) or "") for k in ("title", "calendar_title", "person")).lower())
    return sum(1 for w in look_for if any(_close(w, h) for h in have))


def matching(events: list[dict], look_for: list[str]) -> list[dict]:
    """The events that fit best ("Emil's football": his football, not all of Emil's things)."""
    scored = [(score(e, look_for), e) for e in events]
    best = max((s for s, _ in scored), default=0)
    return [e for s, e in scored if s == best and s > 0]


def start_of(event: dict, zone) -> datetime:
    start = event["start"]
    if "T" not in start:
        return datetime.combine(date.fromisoformat(start), time(0), tzinfo=zone)
    when = datetime.fromisoformat(start)
    return when if when.tzinfo else when.replace(tzinfo=zone)


def fire_time(event: dict, offset: dict, zone) -> datetime:
    start = start_of(event, zone)
    if "days" in offset:
        h, m = (int(x) for x in offset.get("time", "19:00").split(":"))
        day = start.date() + timedelta(days=offset["days"])
        return datetime.combine(day, time(h, m), tzinfo=zone)
    return start + timedelta(minutes=offset.get("minutes", 0))


def next_firing(events: list[dict], trigger: dict, now: datetime) -> Optional[tuple[datetime, list[dict]]]:
    """(when, the events it is about) – the soonest time after now; events that
    fire at the same moment (two bins the same day) go together."""
    zone = now.tzinfo
    times = {}
    for ev in matching(events, trigger["what"]):
        when = fire_time(ev, trigger["offset"], zone)
        if when > now:
            times.setdefault(when, []).append(ev)
    if not times:
        return None
    when = min(times)
    return when, times[when]
