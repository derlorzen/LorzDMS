"""REST-API für die natürlichsprachige Suche und ihre Einstellungen."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import Body, Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from .. import appsettings, crypto, db, jobqueue
from ..ai import providers
from ..search import enrich, household, llm, query
from ..search.vocab import SUBTYPES
from .deps import User, require, visible_clause


class SearchBody(BaseModel):
    q: str | None = Field(default=None, max_length=300)
    plan: dict | None = None
    limit: int = Field(default=60, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class SearchSettingsBody(BaseModel):
    enabled: bool = False
    base_url: str = Field(default=llm.DEFAULT_BASE_URL, max_length=300)
    model: str = Field(default=llm.DEFAULT_MODEL, max_length=200)
    api_key: str | None = Field(default=None, max_length=500)
    delete_key: bool = False
    household_members: list[dict] = Field(default_factory=list, max_length=40)


class EnrichBody(BaseModel):
    limit: int = Field(default=25, ge=1, le=5000)
    only_missing: bool = True
    use_ai: bool = True


def status() -> dict:
    s = appsettings.get("search_ai") or {}
    try:
        llm.config()
        ai, why = True, None
    except providers.ProviderError as exc:
        ai, why = False, str(exc)
    row = db.one(
        "SELECT COUNT(*) n, SUM(CASE WHEN json_valid(metadata) AND json_extract(metadata, '$.search_meta.method') = 'ai' "
        "AND json_extract(metadata, '$.search_meta.error') IS NULL THEN 1 ELSE 0 END) e "
        "FROM documents d JOIN document_text t ON t.document_id=d.id")
    open_jobs = db.one("SELECT COUNT(*) n FROM jobs WHERE kind='enrich_document' AND state IN ('queued','running')")["n"]
    return {
        "enabled": bool(s.get("enabled")), "base_url": s.get("base_url") or llm.DEFAULT_BASE_URL,
        "model": s.get("model") or llm.DEFAULT_MODEL, "has_own_key": bool(crypto.get_secret("search_ai_key")),
        "ai_available": ai, "ai_reason": why, "household_members": household.members(),
        "documents_with_text": row["n"] or 0, "documents_enriched": row["e"] or 0, "enrich_jobs_open": open_jobs,
    }


def register(app: FastAPI, doc_out: Callable[[Any], dict]) -> None:
    viewer, admin = require("viewer"), require("admin")

    @app.post("/api/search")
    def search(body: SearchBody, user: User = Depends(viewer)):
        vis = visible_clause(user)
        note = None
        if body.plan is not None:
            plan = query.sanitize(body.plan, query.allowed_values(vis), "manuell")
        elif body.q and body.q.strip():
            plan, note = query.interpret(body.q.strip(), vis)
        else:
            raise HTTPException(400, "Bitte eine Frage eingeben")
        if plan.is_empty():
            return {"plan": plan.model_dump(), "note": note or "Die Frage enthält keine Suchkriterien", "total": 0, "items": [], "relaxed_total": None}
        total, rows, relaxed = query.run(plan, vis, body.limit, body.offset)
        return {"plan": plan.model_dump(), "note": note, "total": total, "items": [doc_out(r) for r in rows], "relaxed_total": relaxed}

    @app.get("/api/search/vocabulary")
    def vocabulary(user: User = Depends(viewer)):
        vals = query.allowed_values(visible_clause(user))
        return {**vals, "subtype_areas": {k: v[0] for k, v in SUBTYPES.items()}}

    @app.get("/api/search/settings")
    def get_search_settings(user: User = Depends(admin)):
        return status()

    @app.put("/api/search/settings")
    def put_search_settings(body: SearchSettingsBody, user: User = Depends(admin)):
        try:
            members = household.clean_members(body.household_members)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        base = body.base_url.strip().rstrip("/") or llm.DEFAULT_BASE_URL
        try:
            providers.check_url(base)
        except providers.ProviderError as exc:
            raise HTTPException(400, str(exc)) from exc
        if body.delete_key:
            crypto.delete_secret("search_ai_key")
        elif body.api_key and body.api_key.strip():
            crypto.put_secret("search_ai_key", body.api_key.strip())
        appsettings.set("household_members", members)
        appsettings.set("search_ai", {"enabled": body.enabled, "base_url": base, "model": body.model.strip() or llm.DEFAULT_MODEL})
        db.audit("search.settings", user.id, None, enabled=body.enabled, members=len(members), model=body.model)
        return status()

    @app.post("/api/search/test")
    def test_search_ai(user: User = Depends(admin)):
        try:
            data, info = llm.chat_json('Antworte nur mit JSON: {"ok": true}', "Test", max_tokens=20)
        except providers.ProviderError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"ok": bool(data.get("ok")), **info}

    @app.post("/api/search/enrich")
    def enqueue_enrich(body: EnrichBody = Body(default_factory=EnrichBody), user: User = Depends(admin)):
        ids = enrich.missing_ids(body.limit, only_missing=body.only_missing)
        n = 0
        for doc_id in ids:
            if jobqueue.enqueue("enrich_document", {"document_id": doc_id, "use_ai": body.use_ai}, priority=300,
                                dedupe_key=f"enrich:{doc_id}", max_attempts=4) is not None:
                n += 1
        db.audit("search.enrich", user.id, None, queued=n, only_missing=body.only_missing, use_ai=body.use_ai)
        return {"queued": n, **status()}
