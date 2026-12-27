# <img src='https://raw.githubusercontent.com/emkay-voice/ovos-skill-calendar/main/icon.png' card_color='#5C6BC0' width='50' height='50' style='vertical-align:bottom'/> Calendar

The calendar by voice, for OpenVoiceOS – one answer from every calendar you
have.

- *"What are we doing today?"* – *"…tomorrow / this weekend / on Saturday / next week?"*
- *"Put the dentist in the calendar on Tuesday at 10"* (without a time of day,
  it is all day)
- *"When do we have football?"* – or just *"When is football?"*
- *"Cancel the dentist"* (it asks first)

```
pip install ovos-skill-calendar
```

## Where the calendars are

The skill only speaks: the calendars are
[ovos-PHAL-plugin-calendar](https://github.com/emkay-voice/ovos-PHAL-plugin-calendar)'s
(`ovos.calendar.*`), which must be on the device or lent to it – yours (on all
your devices with
[ovos-calendar-plugin-sync](https://github.com/emkay-voice/ovos-calendar-plugin-sync)),
the family's lent by the house
([peers](https://github.com/emkay-voice/ovos-PHAL-plugin-peers)), calendar
addresses ([ovos-calendar-plugin-ics](https://github.com/emkay-voice/ovos-calendar-plugin-ics))
and what [ovos-skill-alerts](https://github.com/OpenVoiceOS/ovos-skill-alerts) holds.

What rings – alarms, timers, reminders – stays alerts'. Where this skill is
installed, leave out alerts' own calendar intents with
`intents.blacklisted_intents`, so a sentence has one answer (see the
calendar SPEC, part 6).

Dates and times are understood with
[ovos-date-parser](https://github.com/OpenVoiceOS/ovos-date-parser), in Emkay's
twelve languages: English, Danish, German, Dutch, French, Spanish, Italian,
Portuguese (Portugal and Brazil), Catalan, Galician and Basque.

Made for [Emkay](https://github.com/emkay-voice/emkay), meant for any
OpenVoiceOS.

## Questions it shares

"When is football?" doesn't say it is about the calendar: it could be a match on television, and "when is Christmas?" a
holiday. So the skill only takes a sentence that asks for ours, like "when do we have …" or "find … in the calendar". "When is …" it
answers through OpenVoiceOS' common query, together with every other skill, and only when the calendar has it. The forms are each
language's `asked.json`, and `shared.voc` is how they begin.

Common query doesn't take "when is …" in Swedish, Norwegian, Galician and Brazilian Portuguese yet, so there the skill still answers it
itself. The same goes for "what time is …" in most languages.

## Rules that hang on the calendar

With [ovos-skill-when](https://github.com/emkay-voice/ovos-skill-when), the calendar can start things:

```
"the evening before the bins are collected, tell me"        -> "Tomorrow: paper and cardboard and plastic."
"the day before the bins are collected at 5 pm, say it"
"an hour before Emil's football, remind him to pack his bag"
"the evening before Emil has PE, remind him of his gym clothes"
```

This skill reads that part of the sentence, finds it among the coming events – in a title, a person, or a calendar's title ("the bins" → the bin calendar) – and works out the time from the real events, so the reminder moves when the collection moves. Schedules are events too, so school weeks and shift rosters come with it. A plan said for every day (*"every day at 5 pm tell me what's on tomorrow"*) stays quiet on an empty day. The words are each language's `when_source.json`.

## Questions and ideas

Ask, share an idea or show what you made in [Smart home](https://github.com/orgs/emkay-voice/discussions/categories/smart-home) in Emkay's discussions – reading needs no account. Something that doesn't work goes in this repo's [issues](https://github.com/emkay-voice/ovos-skill-calendar/issues).

## License

Apache-2.0. Made by [emkay-voice](https://github.com/emkay-voice), maintained
by Andreas Lorensen.
