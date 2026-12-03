"""Familienmitglieder (Bezugspersonen) und deren Erkennung in Dokumenten.

Ein Mitglied hat einen Anzeigenamen und beliebig viele Schreibweisen (z. B. mit aktuellem
und früherem Nachnamen). Zuordnung:

- *stark*: Empfänger oder genannte Personen enthalten eine Schreibweise (auch nur den Vornamen);
- *Text*: eine mehrteilige Schreibweise (Vor- und Nachname) steht wörtlich im Dokumenttext.
  Ein bloßer Vorname im Fließtext reicht nicht (z. B. „Dr. Anton Müller“).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from .. import appsettings

MAX_MEMBERS = 30
MAX_ALIASES = 10


def _norm(s: str) -> str:
    s = str(s).lower().replace("ß", "ss")
    s = s.translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"}))
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", s))


def clean_members(raw: Any) -> list[dict]:
    """Validiert die Einstellung ``household_members``. Wirft ``ValueError`` bei Fehlern."""
    if not isinstance(raw, list):
        raise ValueError("Familienmitglieder müssen eine Liste sein")
    out: list[dict] = []
    seen: set[str] = set()
    for m in raw[:MAX_MEMBERS + 1]:
        if not isinstance(m, dict):
            raise ValueError("Ungültiger Eintrag")
        name = " ".join(str(m.get("name") or "").split())
        if not name:
            continue
        if not (1 <= len(name) <= 60) or not re.fullmatch(r"[\w .'\-]+", name):
            raise ValueError(f"Ungültiger Name: {name!r}")
        if name.lower() in seen:
            raise ValueError(f"Name doppelt: {name}")
        seen.add(name.lower())
        aliases: list[str] = []
        for a in m.get("aliases") or []:
            a = " ".join(str(a).split())
            if a and len(a) <= 80 and re.fullmatch(r"[\w .'\-]+", a) and a.lower() != name.lower() and a not in aliases:
                aliases.append(a)
        out.append({"name": name, "aliases": aliases[:MAX_ALIASES]})
    if len(out) > MAX_MEMBERS:
        raise ValueError(f"Höchstens {MAX_MEMBERS} Familienmitglieder")
    return out


def members() -> list[dict]:
    try:
        return clean_members(appsettings.get("household_members") or [])
    except ValueError:
        return []


def spellings(member: dict) -> list[str]:
    return [member["name"], *member.get("aliases", [])]


def _contains(haystack: str, needle: str) -> bool:
    n = _norm(needle)
    return bool(n) and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", haystack) is not None


def match(meta: dict, text: str = "", mlist: list[dict] | None = None) -> tuple[list[str], list[str]]:
    """Gibt ``(stark, text)`` zurück: Namen aus Empfänger/Personen bzw. aus dem Dokumenttext."""
    mlist = members() if mlist is None else mlist
    fields = [meta.get("recipient") or "", *(meta.get("persons") or [])]
    strong_hay = " | ".join(_norm(f) for f in fields if isinstance(f, str))
    text_hay = _norm(text[:6000]) if text else ""
    strong: list[str] = []
    in_text: list[str] = []
    for m in mlist:
        names = spellings(m)
        if strong_hay and any(_contains(strong_hay, s) for s in names):
            strong.append(m["name"])
        elif text_hay and any(len(_norm(s).split()) >= 2 and _contains(text_hay, s) for s in names):
            in_text.append(m["name"])
    return strong, in_text


def find_in_query(q: str, mlist: list[dict] | None = None) -> list[tuple[str, str]]:
    """Familienmitglieder in einer Suchanfrage: Liste ``(name, gefundene Schreibweise)``.
    Erkennt auch den Genitiv („Antons Befunde“)."""
    mlist = members() if mlist is None else mlist
    hay = _norm(q)
    found = []
    for m in mlist:
        candidates = sorted({_norm(x) for x in spellings(m)} | {_norm(m["name"]).split()[0]}, key=len, reverse=True)
        for c in candidates:
            hit = re.search(rf"(?<!\w){re.escape(c)}s?(?!\w)", hay) if c else None
            if hit:
                found.append((m["name"], hit.group(0)))
                break
    return found
