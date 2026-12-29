"""When, without OpenVoiceOS: the time said in a sentence, events found by what they are called.

ovos-date-parser does the languages; this only decides what to ask the
calendar for.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import Optional

import ovos_date_parser as dp


def day_start(d) -> datetime:
    tz = d.tzinfo if isinstance(d, datetime) else None
    d = d.date() if isinstance(d, datetime) else d
    return datetime.combine(d, time(0), tzinfo=tz)


#: "this week" and "this month" in words ovos-date-parser doesn't read yet -> the same in words it does
READ_AS = {
    "sv": {"den här veckan": "denna vecka", "den här månaden": "denna månad"},
    "eu": {"aste honetan": "aste honetako", "hilabete honetan": "hilabete honetako"},
}


def span_said(text: str, lang: str, now: datetime) -> Optional[tuple[datetime, datetime]]:
    """The days a sentence asks about: "today", "this weekend", "next week", "on Saturday".

    A span that has begun is asked about from today: "this week" on a Saturday is what is left of it."""
    text = text.casefold()
    for said, read in READ_AS.get(lang[:2].lower(), {}).items():
        text = text.replace(said, read)
    try:
        found = dp.extract_timespan(text, lang=lang, anchor=now)
    except Exception:
        found = None
    if found is not None:
        span = getattr(found, "span", found)
        try:
            s, e = _aware(span.start, now), _aware(span.end, now)
            today = day_start(now)
            if s < today < e:
                s = today
            if e > s:
                return s, e
        except Exception:
            pass
    when = moment_said(text, lang, now)
    if when is None:
        return None
    start = day_start(when[0])
    return start, start + timedelta(days=1)


def moment_said(text: str, lang: str, now: datetime) -> Optional[tuple[datetime, bool]]:
    """(when, has a time of day) for "on Tuesday at 10" -> (Tuesday 10:00, True); None if no time is said."""
    try:
        found = dp.extract_datetime(text, anchorDate=now, lang=lang)
    except Exception:
        found = None
    if not found:
        return None
    when = found[0]
    if when.tzinfo is None:
        when = when.replace(tzinfo=now.tzinfo)
    return when, (when.hour, when.minute) != (0, 0)


def _aware(value, now: datetime) -> datetime:
    if hasattr(value, "to_datetime"):
        value = value.to_datetime()
    elif not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day, getattr(value, "hour", 0) or 0,
                         getattr(value, "minute", 0) or 0)
    if value.tzinfo is None:
        value = value.replace(tzinfo=now.tzinfo)
    return value


WORD = re.compile(r"\w+", re.UNICODE)


def _words(text: str) -> set[str]:
    return {w for w in WORD.findall((text or "").casefold()) if len(w) > 2}


def best_match(said: str, events: list[dict]) -> Optional[dict]:
    """The first event whose title is what was said, or shares most of its words."""
    said_words = _words(said)
    plain = " ".join((said or "").casefold().split())
    best, best_score = None, 0.0
    for ev in events:
        title = " ".join((ev.get("title") or "").casefold().split())
        if not title:
            continue
        if title == plain or (plain and (plain in title or title in plain)):
            score = 1.0
        elif said_words:
            score = len(said_words & _words(title)) / len(said_words)
        else:
            score = 0.0
        if score > best_score:              # events come in time order: the first best wins
            best, best_score = ev, score
    return best if best_score >= 0.5 else None


def by_day(events: list[dict]) -> list[tuple[date, list[dict]]]:
    """Events grouped by the day they start, in order."""
    days: dict[date, list[dict]] = {}
    for ev in events:
        start = ev["start"]
        d = date.fromisoformat(start[:10])
        days.setdefault(d, []).append(ev)
    return sorted(days.items())
