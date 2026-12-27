"""A question that doesn't say it is about the calendar: "when is football?" may as well be about a match on television, and
"when is Christmas?" about a holiday. So no skill should take it by its form alone: it is answered through OpenVoiceOS'
common query, together with every other skill, and only when the calendar has it.

Each language's ``asked.json`` holds the forms, those that do name the calendar ("when is … in the calendar") and small words
that name nothing ("the", "next"). ``shared.voc`` holds how the forms begin and keeps ``next.intent`` away from them: Padatious
takes "when is …" for "when do we have …" now and then. Where common query doesn't take such a question in a language,
``asked.json`` is empty, there is no ``shared.voc``, and the form is in ``next.intent``.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Optional

LOCALE = Path(__file__).resolve().parent / "locale"


def words(lang: str) -> dict:
    code = (lang or "").split("-")[0].lower()
    for name in [lang, *sorted(p.name for p in LOCALE.iterdir() if p.name.split("-")[0].lower() == code)]:
        f = LOCALE / (name or "-") / "asked.json"
        if f.is_file():
            return json.loads(f.read_text(encoding="utf-8"))
    return {}


def _norm(text: str) -> str:
    """Small letters without accents: what is heard as "cuando es futbol" is "¿Cuándo es fútbol?" too."""
    text = "".join(c for c in unicodedata.normalize("NFD", (text or "").casefold().replace("’", "'")) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[?!.,;:¿¡]+(?=\s|$)|(?<!\w)[¿¡]", " ", text).split())


def what(phrase: str, forms: dict) -> tuple[list[str], bool]:
    """(the words asked about, whether the calendar is named): (["emils", "fodbold"], False) of "hvornår er Emils fodbold?".
    ([], False) when it isn't such a question."""
    said, small = _norm(phrase), {_norm(w) for w in forms.get("small") or []}
    known = [(form, key == "named") for key in ("asked", "named") for form in forms.get(key) or []]
    for form, named in sorted(known, key=lambda f: len(f[0]), reverse=True):      # "when is the next …" before "when is …"
        before, _, after = _norm(form).partition("{what}")
        if said.startswith(before) and said.endswith(after) and len(said) > len(before) + len(after):
            found = re.findall(r"\w+", said[len(before):len(said) - len(after)])
            found = [w for w in found if len(w) > 1 and w not in small]
            return found, named and bool(found)
    return [], False


def heard(phrase: str, look_for: list[str]) -> str:
    """The words as they were said, to say them back: "gåtur", not "gatur"."""
    return " ".join(w for w in re.findall(r"\w+", phrase) if _norm(w) in look_for)


def _same(a: str, b: str) -> bool:
    """"tandlægen" and "tandlæge", "emils" and "emil"; not "jul" and "juli"."""
    return a == b or min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a))


def surest(look_for: list[str], events: list[dict]) -> tuple[Optional[dict], float]:
    """(the first event that is what was asked for, how sure it is). Every word must be there: in the title, or else in whose
    it is and which calendar it is in ("Emil's football", "the bins")."""
    best, sure = None, 0.0
    for ev in events if look_for else ():
        title, around = (re.findall(r"\w+", _norm(" ".join(str(ev.get(k) or "") for k in keys)))
                         for keys in (("title",), ("title", "person", "calendar_title")))
        if not all(any(_same(w, h) for h in around) for w in look_for):
            continue
        named = all(any(_same(w, h) for h in title) for w in look_for)
        now = 0.95 if named and len(title) == len(look_for) else 0.9 if named else 0.8
        if now > sure:                      # events come in time order: the first of the best wins
            best, sure = ev, now
    return best, sure
