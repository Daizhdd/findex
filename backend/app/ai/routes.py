from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from . import providers
from .service import Assistant


class Selection(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)


class Confirmation(BaseModel):
    token: str


class Decision(BaseModel):
    entry_id: int | None = None
    name: str | None = None
    accept: bool


def router(ai: Assistant):
    api = APIRouter(prefix="/api/ai")
    api.get("/settings")(ai.settings)
    api.get("/history")(ai.history)

    @api.put("/settings")
    async def save(request: Request):
        # A validation error must never echo the submitted key.
        try:
            body = await request.json()
            profile = providers.Profile.model_validate(body["profile"])
            key = body.get("key")
            if key is not None and not isinstance(key, str):
                raise ValueError
            await run_in_threadpool(ai.save, profile, key)
        except (KeyError, ValueError, OSError, TypeError, ValidationError):
            raise HTTPException(400, "请检查地址、模型、预算和密钥。远程服务须使用 HTTPS，Ollama 仅限本机。") from None
        return await run_in_threadpool(ai.settings)

    @api.post("/models")
    def models():
        p = ai.profile()
        try:
            return {"models": providers.models(p, providers.get_key(ai.directory, p))}
        except providers.ModelError as exc:
            if exc.status in (404, 405):
                raise HTTPException(400, "设置已保存。此服务未提供模型列表，可手动填写模型名称。") from None
            raise HTTPException(400, str(exc)) from None
        except (OSError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from None

    @api.post("/preview")
    def preview(selection: Selection):
        return ai.preview(selection.ids)

    @api.post("/batches")
    def start(confirmation: Confirmation):
        try:
            return ai.start(confirmation.token)
        except (OSError, ValueError):
            raise HTTPException(400, "无法读取凭据，请重新配置密钥") from None

    @api.get("/batches/{batch}")
    def detail(batch: int):
        return ai.detail(batch)

    @api.get("/batches/{batch}/events")
    async def events(batch: int, request: Request):
        initial = await run_in_threadpool(ai.detail, batch)

        async def stream():
            previous = None
            state = initial
            while not await request.is_disconnected():
                signature = (state["status"], state["spent"], sum(i["status"] == "pending" for i in state["items"]))
                if signature != previous:
                    yield f"data: {json.dumps(state, ensure_ascii=False)}\n\n"
                    previous = signature
                if state["status"] != "running":
                    break
                await asyncio.sleep(0.7)
                state = await run_in_threadpool(ai.detail, batch)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    @api.post("/batches/{batch}/cancel")
    def cancel(batch: int):
        with ai.lock:
            if ai.detail(batch)["status"] == "running":
                ai.cancelled.set()
        return {"ok": True}

    @api.post("/batches/{batch}/decision")
    def decide(batch: int, body: Decision):
        return ai.decide(batch, body.entry_id, body.name, body.accept)

    @api.post("/batches/{batch}/rollback")
    def rollback(batch: int):
        return ai.rollback(batch)

    return api
