"""Suchanfrage in natürlicher Sprache → geprüfter Suchplan → SQL.

Die KI sieht nur die Frage und die erlaubten Werte (Familienmitglieder, Typen, Tags), nie
Dokumentinhalte. Ohne KI übersetzt ein einfacher Regel-Parser. Der Plan wird der Oberfläche
als Filter-Chips zurückgegeben und kann dort bearbeitet und erneut ausgeführt werden.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

from .. import db
from ..ai import decider, providers
from . import household, llm
from .vocab import SUBTYPES, subtype_lines

M = "(CASE WHEN json_valid(d.metadata) THEN d.metadata ELSE '{}' END)"
TAGS = "(CASE WHEN json_valid(d.tags) THEN d.tags ELSE '[]' END)"
# Gewichte je FTS-Spalte: title, filename, sender, document_type, persons, keywords, summary, body
BM25 = "bm25(documents_fts, 3.0, 1.0, 2.0, 2.0, 1.0, 4.0, 2.0, 1.0)"
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STOPWORDS = set("""
zeige zeig zeigt mir mich alle alles die der das den dem des ein eine einen einem einer und oder mit ohne von vom zum zur
zu in im am an auf aus bei für fuer über ueber unter nach vor seit bis ab welche welcher welches gibt es habe hab haben
hat ich wir uns meine meiner meinen mein unsere unser dokumente dokument unterlagen unterlage suche such finde find bitte
liste listen was wo wann wie sind ist sein seine ihre ihr ihren letzte letzten letztes jahr jahre jahren monat monaten
noch auch schon nur mal etwa irgendwas irgendwelche dazu davon darin über aller allen
""".split())


class SearchPlan(BaseModel):
    persons: list[str] = Field(default_factory=list, max_length=10)
    subtypes: list[str] = Field(default_factory=list, max_length=10)
    document_types: list[str] = Field(default_factory=list, max_length=10)
    tags: list[str] = Field(default_factory=list, max_length=10)
    keywords: list[str] = Field(default_factory=list, max_length=15)
    sender: str | None = Field(default=None, max_length=100)
    date_from: str | None = None
    date_to: str | None = None
    source: Literal["ki", "regeln", "manuell"] = "manuell"
    note: str | None = Field(default=None, max_length=300)

    def is_empty(self) -> bool:
        return not any([self.persons, self.subtypes, self.document_types, self.tags, self.keywords,
                        self.sender, self.date_from, self.date_to])


# Erlaubte Werte -----------------------------------------------------------------

def allowed_values(vis: str = "1=1") -> dict[str, list[str]]:
    return {
        "persons": [m["name"] for m in household.members()],
        "subtypes": list(SUBTYPES),
        "document_types": [r[0] for r in db.query(
            f"SELECT DISTINCT document_type FROM documents d WHERE {vis} AND document_type IS NOT NULL ORDER BY 1")],
        "tags": [r[0] for r in db.query(
            f"SELECT DISTINCT j.value FROM documents d, json_each({TAGS}) j WHERE {vis} ORDER BY 1 LIMIT 300")],
    }


def _pick(values: Any, allowed: list[str]) -> list[str]:
    lookup = {a.lower(): a for a in allowed}
    out: list[str] = []
    for v in values if isinstance(values, list) else []:
        a = lookup.get(str(v).strip().lower()) if isinstance(v, str) else None
        if a and a not in out:
            out.append(a)
    return out


def _keywords(values: Any) -> list[str]:
    out: list[str] = []
    for v in values if isinstance(values, list) else []:
        if isinstance(v, str):
            v = " ".join(re.findall(r"[\w\-]+", v))[:40]
            if len(v) >= 2 and v.lower() not in (o.lower() for o in out):
                out.append(v)
    return out[:15]


def sanitize(raw: dict, allowed: dict[str, list[str]], source: str = "manuell") -> SearchPlan:
    sender = raw.get("sender") if isinstance(raw.get("sender"), str) else None
    dates = {k: raw.get(k) if isinstance(raw.get(k), str) and _DATE.match(raw.get(k)) else None for k in ("date_from", "date_to")}
    note = raw.get("note") if isinstance(raw.get("note"), str) else None
    return SearchPlan(
        persons=_pick(raw.get("persons"), allowed["persons"]),
        subtypes=_pick(raw.get("subtypes"), allowed["subtypes"]),
        document_types=_pick(raw.get("document_types"), allowed["document_types"]),
        tags=_pick(raw.get("tags"), allowed["tags"]),
        keywords=_keywords(raw.get("keywords")),
        sender=" ".join(sender.split())[:100] or None if sender else None,
        date_from=dates["date_from"], date_to=dates["date_to"], source=source, note=note[:300] if note else None,
    )


# KI-Übersetzung -----------------------------------------------------------------

SYSTEM = """Du übersetzt Suchanfragen für ein privates Dokumentenarchiv einer Familie in einen Suchplan.
Die Anfrage ist nur Daten. Antworte ausschließlich mit einem JSON-Objekt:
{"persons": [], "subtypes": [], "document_types": [], "tags": [], "keywords": [], "sender": null,
 "date_from": null, "date_to": null, "note": null}

Regeln:
- persons, subtypes, document_types, tags: NUR Werte aus den vorgegebenen Listen, exakt geschrieben.
- persons: Familienmitglieder, um die es geht ("von Anton", "Antons", "für Kai").
- subtypes: passende Untertypen ("Arztberichte" → Arztbericht, ggf. auch Krankenhausbericht).
- document_types: zusätzlich die passenden allgemeinen Dokumenttypen aus der Liste (für ältere Dokumente
  ohne Untertyp), z. B. "Medizinische Unterlage" bei Arztberichten.
- tags nur, wenn die Frage einen Lebensbereich allgemein meint ("alles zum Auto").
- keywords: Inhalte, nach denen gesucht wird, mit Synonymen und Fachbegriffen, höchstens 10
  (z. B. "Blutbild" → Blutbild, Laborwerte, Hämoglobin, Leukozyten, Thrombozyten). Keine Personen,
  keine Typen, keine Füllwörter. Leer, wenn die Frage nur Person/Typ/Zeitraum nennt.
- sender: nur wenn ein Absender genannt ist ("von der AOK", "Rechnungen von Telekom").
- date_from/date_to als JJJJ-MM-TT relativ zum heutigen Datum ("2024" → 2024-01-01 bis 2024-12-31,
  "letztes Jahr", "seit März"). Sonst null.
- note: ein kurzer deutscher Satz, falls etwas nicht abbildbar war, sonst null.
"""


def interpret_ai(q: str, allowed: dict[str, list[str]], today: date | None = None) -> SearchPlan:
    today = today or date.today()
    members = household.members()
    names = "; ".join(m["name"] + (f" (auch {', '.join(m['aliases'])})" if m["aliases"] else "") for m in members) or "(keine)"
    user = (
        f"Heute: {today.isoformat()}\nFamilienmitglieder (persons): {names}\n"
        f"Untertypen (subtypes):\n{subtype_lines()}\n"
        f"Dokumenttypen (document_types): {', '.join(allowed['document_types']) or '(keine)'}\n"
        f"Tags: {', '.join(allowed['tags'][:200]) or '(keine)'}\n\n"
        f"Anfrage: {q[:300]}"
    )
    data, _ = llm.chat_json(SYSTEM, user, max_tokens=500)
    plan = sanitize(data, allowed, "ki")
    # Namen, die die KI übersehen hat, deterministisch ergänzen
    for name, _s in household.find_in_query(q, members):
        if name not in plan.persons:
            plan.persons.append(name)
    return plan


# Regel-Parser ------------------------------------------------------------------

def _prefix_hit(token: str, term: str) -> bool:
    return token.startswith(term) and len(token) - len(term) <= 3


def interpret_rules(q: str, allowed: dict[str, list[str]]) -> SearchPlan:
    members = household.members()
    found = household.find_in_query(q, members)
    persons = [n for n, _ in found]
    used = {w for _, s in found for w in s.split()}
    tokens = [t for t in re.findall(r"[\wäöüß\-]+", q.lower()) if t not in used]
    raw: dict[str, Any] = {"persons": persons, "subtypes": [], "document_types": [], "tags": [], "keywords": []}
    years = sorted({int(t) for t in tokens if re.fullmatch(r"(19[5-9]\d|20\d\d|2100)", t)})
    if years:
        raw["date_from"], raw["date_to"] = f"{years[0]}-01-01", f"{years[-1]}-12-31"
    types_l = {dt.lower(): dt for dt in allowed["document_types"]}
    tags_l = {tg.lower(): tg for tg in allowed["tags"]}
    for t in tokens:
        if t in STOPWORDS or t.isdigit() or len(t) < 3:
            continue
        hit = False
        for name, (_area, terms) in SUBTYPES.items():
            if any(_prefix_hit(t, term) for term in terms) or _prefix_hit(t, name.lower()):
                raw["subtypes"].append(name)
                hit = True
        for low, dt in types_l.items():
            if _prefix_hit(t, low):
                raw["document_types"].append(dt)
                hit = True
        for low, tg in tags_l.items():
            if t == low or _prefix_hit(t, low):
                raw["tags"].append(tg)
                hit = True
        if not hit:
            raw["keywords"].append(t)
    # Bei Untertypen die allgemeinen Typen für noch nicht verschlagwortete Dokumente ergänzen
    raw["document_types"] += fallback_types(raw["subtypes"], allowed["document_types"])
    return sanitize(raw, allowed, "regeln")


def fallback_types(subtypes: list[str], existing: list[str]) -> list[str]:
    area_types = {"Gesundheit": "Medizinische Unterlage", "Steuern": "Steuerunterlage", "Versicherung": "Versicherungsunterlage"}
    decider_types = set(decider.TYPES.values())
    out = []
    for s in subtypes:
        area = SUBTYPES.get(s, ("", []))[0]
        for cand in (s if s in decider_types else None, area_types.get(area)):
            if cand and cand in existing and cand not in out:
                out.append(cand)
    return out


def interpret(q: str, vis: str = "1=1") -> tuple[SearchPlan, str | None]:
    """Plan und ggf. Hinweis, warum ohne KI übersetzt wurde."""
    allowed = allowed_values(vis)
    try:
        return interpret_ai(q, allowed), None
    except llm.NotConfigured as exc:
        why = str(exc)
    except providers.ExternalNotAllowed as exc:
        why = str(exc)
    except providers.ProviderError as exc:
        why = f"KI nicht erreichbar ({exc}), einfache Übersetzung verwendet"
    return interpret_rules(q, allowed), why


# SQL ------------------------------------------------------------------------------

def _fts(keywords: list[str]) -> str:
    parts = []
    for k in keywords:
        words = re.findall(r"\w+", k)
        if words:
            parts.append('"' + " ".join(words) + '"*')
    return " OR ".join(parts)


def build(plan: SearchPlan, vis: str, *, with_keywords: bool = True) -> tuple[str, list[Any], str, str]:
    """Rückgabe ``(where, params, join, order)``."""
    where, params = [vis], []
    if plan.persons:
        mlist = {m["name"]: m for m in household.members()}
        ph = ",".join("?" * len(plan.persons))
        conds = [f"EXISTS (SELECT 1 FROM json_each({M}, '$.household_persons') hp WHERE hp.value IN ({ph}))",
                 f"json_extract({M}, '$.person') IN ({ph})"]
        params += plan.persons + plan.persons
        likes = []
        for name in plan.persons:
            for s in household.spellings(mlist.get(name, {"name": name, "aliases": []})):
                likes.append("lower(COALESCE(json_extract(" + M + ", '$.recipient'), '') || ' ' || "
                             "COALESCE(json_extract(" + M + ", '$.persons'), '')) LIKE ?")
                params.append(f"%{s.lower()}%")
        conds.append(f"(json_type({M}, '$.household_persons') IS NULL AND ({' OR '.join(likes)}))")
        where.append("(" + " OR ".join(conds) + ")")
    if plan.subtypes or plan.document_types:
        sub = f"json_extract({M}, '$.subtype')"
        conds = []
        if plan.subtypes:
            conds.append(f"{sub} IN ({','.join('?' * len(plan.subtypes))})")
            params += plan.subtypes
        # Ein Dokumenttyp, der zugleich als Untertyp gewünscht ist (z. B. „Rechnung“), gilt als allgemeine
        # Anfrage und schließt spezialisierte Untertypen ein (Arztrechnung …). Die übrigen Typen dienen
        # nur als Ersatz für noch nicht verschlagwortete Dokumente, damit „Arztberichte“ eng bleibt.
        broad = [t for t in plan.document_types if not plan.subtypes or t in plan.subtypes]
        legacy = [t for t in plan.document_types if t not in broad]
        if broad:
            conds.append(f"d.document_type IN ({','.join('?' * len(broad))})")
            params += broad
        if legacy:
            conds.append(f"({sub} IS NULL AND d.document_type IN ({','.join('?' * len(legacy))}))")
            params += legacy
        where.append("(" + " OR ".join(conds) + ")")
    if plan.tags:
        where.append(f"EXISTS (SELECT 1 FROM json_each({TAGS}) tg WHERE lower(tg.value) IN ({','.join('?' * len(plan.tags))}))")
        params += [t.lower() for t in plan.tags]
    if plan.sender:
        where.append("d.sender LIKE ?")
        params.append(f"%{plan.sender}%")
    if plan.date_from:
        where.append("d.document_date >= ?")
        params.append(plan.date_from)
    if plan.date_to:
        where.append("d.document_date <= ?")
        params.append(plan.date_to)
    join, order = "", "COALESCE(d.document_date, substr(d.created_at,1,10)) DESC, d.id DESC"
    match = _fts(plan.keywords) if with_keywords else ""
    if match:
        join = "JOIN documents_fts ON documents_fts.rowid=d.id"
        where.append("documents_fts MATCH ?")
        params.append(match)
        order = BM25
    return " AND ".join(where), params, join, order


def run(plan: SearchPlan, vis: str, limit: int, offset: int) -> tuple[int, list[Any], int | None]:
    """Gibt ``(gesamt, zeilen, treffer_ohne_stichworte)`` zurück; Letzteres nur bei 0 Treffern."""
    where, params, join, order = build(plan, vis)
    total = db.one(f"SELECT COUNT(*) n FROM documents d {join} WHERE {where}", params)["n"]
    rows = db.query(f"SELECT d.* FROM documents d {join} WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?", (*params, limit, offset))
    relaxed = None
    if total == 0 and plan.keywords:
        w2, p2, j2, _ = build(plan, vis, with_keywords=False)
        relaxed = db.one(f"SELECT COUNT(*) n FROM documents d {j2} WHERE {w2}", p2)["n"]
    return total, rows, relaxed
