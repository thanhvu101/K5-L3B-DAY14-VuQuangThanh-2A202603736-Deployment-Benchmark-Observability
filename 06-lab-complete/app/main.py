"""
Production AI Agent — Part 6 Final Project
"""
import asyncio
import json
import logging
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from app.auth import verify_api_key
from app.config import settings
from app.cost_guard import check_budget, record_cost
from app.rate_limiter import check_rate_limit
from app.redis_client import redis_healthy
from utils.mock_llm import ask as llm_ask


class JsonFormatter(logging.Formatter):
    """Format mỗi dòng log thành một JSON object hợp lệ."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "lvl": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        return json.dumps(payload, ensure_ascii=False)


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
logger = logging.getLogger("agent")
logger.setLevel(logging.INFO)
logger.handlers = [handler]
logger.propagate = False

START_TIME = time.time()
_is_ready = False
_in_flight = 0


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _is_ready
    _is_ready = True
    logger.info(json.dumps({
        "event": "startup",
        "environment": settings.environment,
        "port": settings.port,
    }))
    yield
    _is_ready = False
    logger.info(json.dumps({"event": "shutdown_start", "in_flight": _in_flight}))
    deadline = time.time() + 8.0
    while _in_flight > 0 and time.time() < deadline:
        await asyncio.sleep(0.1)
    logger.info(json.dumps({"event": "shutdown_complete"}))


app = FastAPI(title="Production AI Agent", lifespan=lifespan)


@app.middleware("http")
async def track_requests(request: Request, call_next):
    global _in_flight
    _in_flight += 1
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        _in_flight -= 1
        ms = round((time.perf_counter() - start) * 1000, 1)
        logger.info(json.dumps({
            "event": "http_request",
            "method": request.method,
            "path": request.url.path,
            "status": status,
            "ms": ms,
        }))


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    user_id: str | None = None


@app.get("/health")
def health():
    """Liveness probe — luôn trả 200 khi process còn chạy."""
    return {
        "status": "ok",
        "uptime_seconds": round(time.time() - START_TIME, 1),
        "environment": settings.environment,
    }


@app.get("/ready")
def ready():
    """Readiness probe — 200 khi sẵn sàng và Redis kết nối được, 503 khi không."""
    if not _is_ready or not redis_healthy():
        raise HTTPException(status_code=503, detail="Agent not ready or Redis unavailable")
    return {"ready": True, "redis": True}


@app.post("/ask")
def ask(body: AskRequest, api_key: str = Depends(verify_api_key)):
    check_rate_limit(api_key)
    check_budget()
    answer = llm_ask(body.question)
    in_tokens = max(1, len(body.question.split()) * 2)
    out_tokens = max(1, len(answer.split()) * 2)
    cost = record_cost(in_tokens, out_tokens)
    logger.info(json.dumps({
        "event": "ask_complete",
        "user_id": body.user_id,
        "cost_usd": cost,
    }))
    return {"question": body.question, "answer": answer, "cost_usd": cost}
