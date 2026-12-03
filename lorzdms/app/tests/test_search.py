"""Natürlichsprachige Suche: Familienmitglieder, Anreicherung, Anfrage-Übersetzung, SQL."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from lorzdms import appsettings, crypto, db
from lorzdms.ai import providers
from lorzdms.api.app import create_app
from lorzdms.pipeline import processor
from lorzdms.search import enrich, household, llm, query
from tests.conftest import drain
from tests.test_api import H1
from tests.test_organize import make_doc

MEMBERS = [
    {"name": "Anton", "aliases": ["Anton Lorenzen", "Anton Piepgras"]},
    {"name": "Bruno", "aliases": ["Bruno Lorenzen", "Bruno Piepgras"]},
    {"name": "Kai", "aliases": ["Kai Lorenzen"]},
]

LAB = ("Labormedizin Nord – Befundbericht\nPatient: Anton Piepgras, geb. 01.02.2015\n"
       "Hämoglobin 13,1 g/dl  Leukozyten 6,2 /nl  Thrombozyten 250 /nl")


def doc_with(text: str, meta: dict, document_type: str | None = "Medizinische Unterlage", title: str = "Dok") -> int:
    doc_id = make_doc(title=title, document_type=document_type, sender="Praxis")
    db.execute("INSERT OR REPLACE INTO document_text(document_id, text, pages, method) VALUES (?,?,?,?)", (doc_id, text, "[]", "embedded"))
    db.execute("UPDATE documents SET metadata=?, state='needs_review' WHERE id=?", (json.dumps(meta), doc_id))
    processor.index(processor.load(doc_id))
    return doc_id


@pytest.fixture()
def members(settings):
    appsettings.set("household_members", MEMBERS)


@pytest.fixture()
def fake_ai(monkeypatch):
    """KI-Antworten je Systemprompt; zeichnet die Benutzernachrichten auf."""
    calls: list[str] = []
    answers: dict[str, dict] = {}

    def chat_json(system, user, *, max_tokens=800, cfg=None):
        calls.append(user)
        key = "enrich" if system == enrich.SYSTEM else "query" if system == query.SYSTEM else "other"
        if isinstance(answers.get(key), Exception):
            raise answers[key]
        return answers.get(key, {}), {"model": "fake", "seconds": 0.01}

    monkeypatch.setattr(llm, "chat_json", chat_json)
    monkeypatch.setattr(llm, "config", lambda: llm.SearchAiConfig("https://ai.example", "fake", "k"))
    return answers, calls


def test_household_match_strong_and_text(members):
    strong, text = household.match({"recipient": "Herrn Anton Piepgras", "persons": ["Dr. Kai Müller"]},
                                    "Sehr geehrte Familie, Bruno Lorenzen ist angemeldet.")
    assert strong == ["Anton", "Kai"]  # Personenliste: auch der bloße Vorname zählt
    assert text == ["Bruno"]
    # Im Fließtext reicht ein Vorname nicht
    assert household.match({}, "Dr. Anton Müller, Facharzt") == ([], [])


def test_find_in_query_handles_genitive_and_old_names(members):
    assert household.find_in_query("zeige Antons Befunde") == [("Anton", "antons")]
    assert [n for n, _ in household.find_in_query("Zeugnisse von Bruno Piepgras und Kai")] == ["Bruno", "Kai"]


def test_clean_members_validates():
    assert household.clean_members([{"name": " Anton ", "aliases": ["Anton Lorenzen", "anton", ""]}]) == [
        {"name": "Anton", "aliases": ["Anton Lorenzen"]}]
    with pytest.raises(ValueError):
        household.clean_members([{"name": "Anton"}, {"name": "anton"}])
    with pytest.raises(ValueError):
        household.clean_members([{"name": "<script>"}])


def test_enrich_with_ai_stores_fields_and_indexes(members, fake_ai):
    answers, calls = fake_ai
    answers["enrich"] = {"subtype": "Laborbefund", "keywords": ["Blutbild", "Hämoglobin", "Blutbild", "12.03.2024"],
                         "summary": "Laborbefund mit kleinem Blutbild.", "persons": ["Anton", "Unbekannt"]}
    doc_id = doc_with(LAB, {"recipient": "Anton Piepgras"})
    enrich.apply(doc_id)
    meta = processor.load(doc_id)["metadata"]
    assert meta["household_persons"] == ["Anton"]
    assert meta["person"] == "Anton"
    assert meta["subtype"] == "Laborbefund"
    assert meta["keywords"] == ["Blutbild", "Hämoglobin"]  # Duplikate und reine Daten verworfen
    assert meta["search_meta"]["method"] == "ai"
    # „Blutbild“ steht nicht im Text, ist aber über die Stichworte auffindbar
    assert db.one("SELECT rowid FROM documents_fts WHERE documents_fts MATCH 'blutbild'")[0] == doc_id
    assert "Anton (auch: Anton Lorenzen, Anton Piepgras)" in calls[0]


def test_enrich_without_ai_uses_rules(members):
    doc_id = doc_with("Zeugnis für Kai Lorenzen, Klasse 4b", {})
    fields = enrich.apply(doc_id)
    assert fields["household_persons"] == ["Kai"]
    assert processor.load(doc_id)["metadata"]["search_meta"]["method"] == "rules"


def test_enrich_strict_raises_on_provider_error(members, fake_ai):
    answers, _ = fake_ai
    answers["enrich"] = providers.ProviderError("KI-Suche: HTTP 429")
    doc_id = doc_with(LAB, {})
    with pytest.raises(providers.ProviderError):
        enrich.apply(doc_id, strict=True)
    assert "search_meta" not in processor.load(doc_id)["metadata"]
    enrich.apply(doc_id)  # beim Import: weiter ohne KI, Fehler protokolliert
    assert processor.load(doc_id)["metadata"]["search_meta"]["error"] == "KI-Suche: HTTP 429"


def _setup_corpus():
    lab = doc_with(LAB, {"household_persons": ["Anton"], "subtype": "Laborbefund", "keywords": ["Blutbild"], "search_meta": {}})
    report = doc_with("Arztbrief Kinderklinik. Blutbild unauffällig.", {"household_persons": ["Anton"], "subtype": "Arztbericht",
                                                                       "search_meta": {}})
    bruno = doc_with("Arztbrief. Blutbild: Leukozyten erhöht.", {"household_persons": ["Bruno"], "subtype": "Arztbericht", "search_meta": {}})
    invoice = doc_with("Rechnung Blutbild 12,50 EUR", {"household_persons": ["Anton"], "subtype": "Arztrechnung", "search_meta": {}},
                       document_type="Rechnung")
    # Noch nicht angereichert: Zuordnung über Empfänger, Typ über den allgemeinen Dokumenttyp
    legacy = doc_with("Befund vom Kinderarzt, kleines Blutbild", {"recipient": "Anton Piepgras"})
    other = doc_with("Kfz-Versicherung", {"recipient": "Anton Lorenzen"}, document_type="Versicherungsunterlage")
    return lab, report, bruno, invoice, legacy, other


def test_plan_execution_filters_person_type_and_keywords(members):
    lab, report, bruno, invoice, legacy, other = _setup_corpus()
    plan = query.SearchPlan(persons=["Anton"], subtypes=["Arztbericht", "Laborbefund"], document_types=["Medizinische Unterlage"],
                            keywords=["Blutbild", "Hämoglobin"])
    total, rows, relaxed = query.run(plan, "1=1", 50, 0)
    assert {r["id"] for r in rows} == {lab, report, legacy}
    assert total == 3 and relaxed is None
    # Ohne Treffer: Hinweis, wie viele es ohne Stichworte wären
    total, _, relaxed = query.run(plan.model_copy(update={"keywords": ["Schilddrüse"]}), "1=1", 50, 0)
    assert total == 0 and relaxed == 3


def test_rule_parser_example(members):
    _setup_corpus()
    plan = query.interpret_rules("zeige mir Arztberichte mit Blutbild von Anton", query.allowed_values())
    assert plan.persons == ["Anton"]
    assert plan.subtypes == ["Arztbericht"]
    assert plan.document_types == ["Medizinische Unterlage"]
    assert plan.keywords == ["blutbild"]
    assert plan.source == "regeln"
    plan = query.interpret_rules("Rechnungen 2024", query.allowed_values())
    assert "Rechnung" in plan.subtypes and "Rechnung" in plan.document_types
    assert (plan.date_from, plan.date_to) == ("2024-01-01", "2024-12-31")


def test_api_search_with_ai_plan(members, fake_ai, fake):
    answers, calls = fake_ai
    lab, report, bruno, invoice, legacy, other = _setup_corpus()
    answers["query"] = {"persons": ["Anton", "Erfunden"], "subtypes": ["Arztbericht", "Laborbefund", "Quatsch"],
                        "document_types": ["Medizinische Unterlage"], "keywords": ["Blutbild", "Leukozyten"], "date_from": "letztes Jahr"}
    c = TestClient(create_app(init=False))
    c.get("/api/me", headers=H1)
    r = c.post("/api/search", headers=H1, json={"q": "zeige mir Arztberichte mit Blutbild von Anton"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["plan"]["persons"] == ["Anton"]  # erfundene Werte verworfen
    assert body["plan"]["subtypes"] == ["Arztbericht", "Laborbefund"]
    assert body["plan"]["date_from"] is None
    assert body["plan"]["source"] == "ki"
    assert {d["id"] for d in body["items"]} == {lab, report, legacy}
    assert "Anfrage: zeige mir Arztberichte" in calls[-1] and "Hämoglobin" not in calls[-1]  # keine Dokumentinhalte
    # Chips entfernen: Plan ohne Stichworte erneut ausführen
    plan = {**body["plan"], "keywords": []}
    r = c.post("/api/search", headers=H1, json={"plan": plan})
    assert {d["id"] for d in r.json()["items"]} == {lab, report, legacy}
    assert r.json()["plan"]["source"] == "manuell"


def test_api_search_falls_back_to_rules(members, fake_ai, fake):
    answers, _ = fake_ai
    answers["query"] = providers.ProviderError("KI-Suche: HTTP 500")
    lab, report, *_ = _setup_corpus()
    c = TestClient(create_app(init=False))
    c.get("/api/me", headers=H1)
    body = c.post("/api/search", headers=H1, json={"q": "Arztberichte mit Blutbild von Anton"}).json()
    assert body["plan"]["source"] == "regeln"
    assert "KI nicht erreichbar" in body["note"]
    assert report in {d["id"] for d in body["items"]}


def test_search_settings_and_enrich_jobs(settings, fake, fake_ai, monkeypatch):
    monkeypatch.setattr(providers, "check_url", lambda url: False)
    c = TestClient(create_app(init=False))
    c.get("/api/me", headers=H1)
    r = c.put("/api/search/settings", headers=H1, json={"enabled": True, "api_key": "nvapi-test", "household_members": MEMBERS})
    assert r.status_code == 200, r.text
    assert r.json()["has_own_key"] is True
    assert crypto.get_secret("search_ai_key") == "nvapi-test"
    assert [m["name"] for m in appsettings.get("household_members")] == ["Anton", "Bruno", "Kai"]
    assert c.put("/api/search/settings", headers=H1, json={"household_members": [{"name": "a;b"}]}).status_code == 400
    doc_id = doc_with(LAB, {})
    answers, _ = fake_ai
    answers["enrich"] = {"subtype": "Laborbefund", "keywords": ["Blutbild"], "summary": "x", "persons": ["Anton"]}
    r = c.post("/api/search/enrich", headers=H1, json={"limit": 10})
    assert r.json()["queued"] == 1
    assert c.post("/api/search/enrich", headers=H1, json={"limit": 10}).json()["queued"] == 0  # kein Doppel-Job
    drain()
    assert processor.load(doc_id)["metadata"]["subtype"] == "Laborbefund"
    assert c.get("/api/search/settings", headers=H1).json()["documents_enriched"] == 1


def test_llm_config_requires_external_permission(settings, monkeypatch):
    monkeypatch.setattr(providers, "check_url", lambda url: False)  # extern
    appsettings.set("search_ai", {"enabled": True})
    with pytest.raises(llm.NotConfigured):
        llm.config()
    crypto.put_secret("search_ai_key", "k")
    with pytest.raises(providers.ExternalNotAllowed):
        llm.config()
    appsettings.set("allow_external_ai", True)
    assert llm.config().model == llm.DEFAULT_MODEL


def test_rules_only_documents_stay_eligible_for_ai_backfill(members, fake_ai):
    answers, _ = fake_ai
    rules_only = doc_with("Zeugnis für Kai Lorenzen", {})
    enrich.apply(rules_only, use_ai=False)
    failed = doc_with(LAB, {})
    answers["enrich"] = providers.ProviderError("KI-Suche: HTTP 503")
    enrich.apply(failed)
    answers["enrich"] = {"subtype": "Laborbefund", "keywords": ["Blutbild"], "summary": "x", "persons": []}
    done = doc_with(LAB, {})
    enrich.apply(done)
    assert set(enrich.missing_ids(50)) == {rules_only, failed}
    assert set(enrich.missing_ids(50, only_missing=False)) == {rules_only, failed, done}


def test_generic_type_includes_specialized_subtypes(members):
    plain = doc_with("Rechnung", {"subtype": "Rechnung", "search_meta": {}}, document_type="Rechnung")
    medical = doc_with("Rechnung Arzt", {"subtype": "Arztrechnung", "search_meta": {}}, document_type="Rechnung")
    legacy = doc_with("Rechnung alt", {}, document_type="Rechnung")
    lab = doc_with(LAB, {"subtype": "Laborbefund", "search_meta": {}})
    report = doc_with("Arztbrief", {"subtype": "Arztbericht", "search_meta": {}})
    old_medical = doc_with("Befund alt", {})
    ids = lambda plan: {r["id"] for r in query.run(plan, "1=1", 50, 0)[1]}  # noqa: E731
    assert ids(query.SearchPlan(subtypes=["Rechnung"], document_types=["Rechnung"])) == {plain, medical, legacy}
    # „Arztberichte“ bleibt eng: Laborbefunde gleichen Typs nicht, unverschlagwortete schon
    assert ids(query.SearchPlan(subtypes=["Arztbericht"], document_types=["Medizinische Unterlage"])) == {report, old_medical}
    assert lab not in ids(query.SearchPlan(subtypes=["Arztbericht"], document_types=["Medizinische Unterlage"]))
