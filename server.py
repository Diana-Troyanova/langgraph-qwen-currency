"""HTTP API и отдача собранного React-приложения."""

import json
from pathlib import Path
from threading import Lock
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal
from agent import answer_events, direct_action

app = FastAPI(title="Healthy Plate · помощник по рецептам")
lock = Lock()


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=6000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[Turn] = Field(default_factory=list, max_length=12)
    output_format: Literal["auto", "markdown"] = "auto"


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/catalog")
def catalog():
    from recipes import catalog as recipes_catalog
    recipes = recipes_catalog()
    return {"count": len(recipes), "recipes": [{"id": r["id"], "name": r["name"]} for r in recipes.values()]}


@app.post("/api/chat")
def chat(request: ChatRequest):
    if not request.message.strip():
        raise HTTPException(422, "Напиши вопрос.")
    # Готовые действия не обращаются к модели и не должны ждать её ответа.
    needs_model = direct_action(request.message) is None
    if needs_model and not lock.acquire(blocking=False):
        raise HTTPException(429, "Предыдущий запрос ещё обрабатывается. Подожди немного.")

    def events():
        try:
            yield json.dumps({"event": "status", "data": "Qwen выбирает инструмент…"}, ensure_ascii=False) + "\n"
            for event in answer_events(request.message, [t.model_dump() for t in request.history], request.output_format):
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception as exc:
            # Не передаём клиенту технические ответы провайдера и секреты.
            print(f"Agent error: {type(exc).__name__}", flush=True)
            yield json.dumps({"event": "error", "data": "Не удалось получить ответ. Проверь, что Ollama запущена и модель qwen3:4b-instruct скачана, затем повтори запрос."}, ensure_ascii=False) + "\n"
        finally:
            if needs_model:
                lock.release()
    return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache"})


dist = Path(__file__).parent / "frontend" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
