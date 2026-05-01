import asyncio
import hashlib
import hmac
import json
import os
import time
import uuid
from enum import Enum
from typing import Any, Optional
from urllib.parse import parse_qsl, urlparse

import httpx
import yt_dlp
from bs4 import BeautifulSoup
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import AsyncOpenAI
from pydantic import BaseModel, HttpUrl
from readability import Document

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "*")

app = FastAPI(title="Smart Content Filter API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN] if FRONTEND_ORIGIN != "*" else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

llm = AsyncOpenAI(api_key=OPENAI_API_KEY)

# MVP in-memory stores. Replace with PostgreSQL/Supabase repositories in production.
TASKS: dict[str, dict[str, Any]] = {}
USERS: dict[int, dict[str, Any]] = {}
CREDITS: dict[int, int] = {}


class TaskStatus(str, Enum):
    queued = "queued"
    extracting = "extracting"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class CreateTaskRequest(BaseModel):
    url: HttpUrl


class CreateTaskResponse(BaseModel):
    task_id: str
    status: TaskStatus
    credit_balance: int


class TaskResultResponse(BaseModel):
    task_id: str
    status: TaskStatus
    source_url: str
    title: Optional[str] = None
    result: Optional[dict[str, Any]] = None
    error_message: Optional[str] = None


def validate_telegram_init_data(init_data: str) -> dict[str, Any]:
    """Validate Telegram WebApp initData sent by the frontend."""
    if not BOT_TOKEN:
        raise HTTPException(status_code=500, detail="TELEGRAM_BOT_TOKEN is not configured")

    if not init_data:
        # Local development convenience only. Never enable this in production.
        if os.getenv("ALLOW_DEV_AUTH") == "true":
            return {"id": 1, "username": "dev", "first_name": "Dev"}
        raise HTTPException(status_code=401, detail="Missing Telegram initData")

    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        raise HTTPException(status_code=401, detail="Missing initData hash")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(
        key=b"WebAppData",
        msg=BOT_TOKEN.encode(),
        digestmod=hashlib.sha256,
    ).digest()
    calculated_hash = hmac.new(
        key=secret_key,
        msg=data_check_string.encode(),
        digestmod=hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        raise HTTPException(status_code=401, detail="Invalid Telegram initData")

    auth_date = int(parsed.get("auth_date", "0"))
    if time.time() - auth_date > 86400:
        raise HTTPException(status_code=401, detail="Expired Telegram initData")

    user_raw = parsed.get("user")
    if not user_raw:
        raise HTTPException(status_code=401, detail="Telegram user missing")

    return json.loads(user_raw)


def get_current_user(x_telegram_init_data: str = Header(default="", alias="X-Telegram-Init-Data")) -> dict[str, Any]:
    tg_user = validate_telegram_init_data(x_telegram_init_data)
    telegram_id = int(tg_user["id"])

    if telegram_id not in USERS:
        USERS[telegram_id] = {
            "id": str(uuid.uuid4()),
            "telegram_id": telegram_id,
            "username": tg_user.get("username"),
            "first_name": tg_user.get("first_name"),
            "last_name": tg_user.get("last_name"),
            "language_code": tg_user.get("language_code"),
        }
        CREDITS[telegram_id] = 5

    return USERS[telegram_id]


def detect_source_type(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if "youtube.com" in host or "youtu.be" in host:
        return "youtube"
    return "article"


def extract_youtube_text_sync(url: str) -> tuple[str, str]:
    options = {
        "skip_download": True,
        "quiet": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": ["en", "en-US"],
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)

    title = info.get("title") or "Untitled YouTube content"
    description = info.get("description") or ""
    subtitles = info.get("subtitles") or {}
    automatic = info.get("automatic_captions") or {}
    caption_pool = subtitles or automatic

    transcript_chunks = []
    for lang in ["en", "en-US"]:
        tracks = caption_pool.get(lang)
        if not tracks:
            continue
        track = next((t for t in tracks if t.get("ext") in ["vtt", "srv3", "json3"]), tracks[0])
        transcript_url = track.get("url")
        if transcript_url:
            transcript_chunks.append(f"Transcript track available: {transcript_url}")
            break

    text = "\n\n".join(transcript_chunks) if transcript_chunks else description
    if not text.strip():
        raise ValueError("No transcript or description available for this video")
    return title, text[:30000]


async def extract_article_text(url: str) -> tuple[str, str]:
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        response = await client.get(url, headers={"User-Agent": "SmartContentFilter/1.0"})
        response.raise_for_status()

    html = response.text
    doc = Document(html)
    title = doc.short_title() or "Untitled article"
    soup = BeautifulSoup(doc.summary(), "html.parser")
    text = soup.get_text("\n", strip=True)
    if len(text) < 300:
        text = BeautifulSoup(html, "html.parser").get_text("\n", strip=True)
    return title, text[:30000]


async def extract_content(url: str) -> tuple[str, str, str]:
    source_type = detect_source_type(url)
    if source_type == "youtube":
        title, text = await asyncio.to_thread(extract_youtube_text_sync, url)
    else:
        title, text = await extract_article_text(url)
    return source_type, title, text


DOPAMINE_SYSTEM_PROMPT = """
You are Smart Content Filter, an expert learning designer for Gen Z and Millennials.
Transform boring long-form content into dopamine-rich, practical learning assets.

Output strict JSON with this schema:
{
  "fast_summary": "A punchy audio-style script, 500-900 words, energetic but not cringe.",
  "action_cards": [{"title":"Short hook","why_it_matters":"1-2 sentences","action":"Specific next step","tool_or_link":"Optional tool/link","difficulty":"easy|medium|hard"}],
  "quiz": [{"question":"Question text","options":["A","B","C","D"],"correct_index":0,"explanation":"Why this is correct"}],
  "tags": ["tag1", "tag2"],
  "estimated_read_time_seconds": 120
}

Rules: optimize for useful action; prefer frameworks, checklists, mental models, tools, warnings, and examples; keep tone premium and modern; do not fake links; generate 5-8 action cards and 5 quiz questions.
"""


async def process_with_llm(title: str, source_type: str, text: str) -> dict[str, Any]:
    completion = await llm.chat.completions.create(
        model=OPENAI_MODEL,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": DOPAMINE_SYSTEM_PROMPT},
            {"role": "user", "content": f"Source type: {source_type}\nTitle: {title}\n\nContent:\n{text}"},
        ],
        temperature=0.8,
    )
    return json.loads(completion.choices[0].message.content or "{}")


async def run_task(task_id: str, telegram_id: int):
    task = TASKS[task_id]
    try:
        task["status"] = TaskStatus.extracting
        source_type, title, text = await extract_content(task["source_url"])
        task.update({"status": TaskStatus.processing, "source_type": source_type, "title": title, "original_text": text})
        task["result"] = await process_with_llm(title, source_type, text)
        task["status"] = TaskStatus.completed
        task["finished_at"] = time.time()
    except Exception as exc:
        CREDITS[telegram_id] = CREDITS.get(telegram_id, 0) + task.get("credit_cost", 1)
        task["status"] = TaskStatus.failed
        task["error_message"] = str(exc)
        task["finished_at"] = time.time()


@app.post("/api/tasks", response_model=CreateTaskResponse)
async def create_task(payload: CreateTaskRequest, background_tasks: BackgroundTasks, user: dict[str, Any] = Depends(get_current_user)):
    telegram_id = int(user["telegram_id"])
    credit_cost = 1
    if CREDITS.get(telegram_id, 0) < credit_cost:
        raise HTTPException(status_code=402, detail="Not enough credits")
    CREDITS[telegram_id] -= credit_cost
    task_id = str(uuid.uuid4())
    TASKS[task_id] = {
        "id": task_id,
        "user_id": user["id"],
        "telegram_id": telegram_id,
        "source_url": str(payload.url),
        "source_type": detect_source_type(str(payload.url)),
        "status": TaskStatus.queued,
        "credit_cost": credit_cost,
        "created_at": time.time(),
    }
    background_tasks.add_task(run_task, task_id, telegram_id)
    return CreateTaskResponse(task_id=task_id, status=TaskStatus.queued, credit_balance=CREDITS[telegram_id])


@app.get("/api/tasks/{task_id}", response_model=TaskResultResponse)
async def get_task(task_id: str, user: dict[str, Any] = Depends(get_current_user)):
    task = TASKS.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task["user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Forbidden")
    return TaskResultResponse(task_id=task_id, status=task["status"], source_url=task["source_url"], title=task.get("title"), result=task.get("result"), error_message=task.get("error_message"))


@app.get("/api/me")
async def me(user: dict[str, Any] = Depends(get_current_user)):
    telegram_id = int(user["telegram_id"])
    return {"user": user, "credits": CREDITS.get(telegram_id, 0)}


@app.get("/health")
async def health():
    return {"ok": True}
