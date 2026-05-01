# Architecture Notes

## Product loop

1. User opens Telegram Mini App.
2. User pastes YouTube/article URL.
3. Backend validates Telegram `initData`.
4. Backend charges one credit and queues task.
5. Worker extracts content and calls LLM.
6. TWA polls task status.
7. User receives Fast Summary, Action Cards, and Skill Quiz.

## MVP stack

- Frontend: React + Vite + Tailwind CSS + Telegram WebApp SDK
- Backend: FastAPI
- Extraction: `yt-dlp`, `httpx`, `readability-lxml`, BeautifulSoup
- LLM: OpenAI-compatible API
- DB: PostgreSQL/Supabase schema included

## Bottlenecks and production fixes

### Long video processing

Long videos exceed context limits and increase wait time.

Fix:
- Extract transcript asynchronously.
- Split into chunks.
- Summarize chunks with a cheaper model.
- Create final synthesis from chunk summaries.

### BackgroundTasks are not durable

FastAPI `BackgroundTasks` can lose work during process restarts.

Recommended production queue:

```txt
FastAPI API → Redis → Celery/RQ/Arq worker → PostgreSQL
```

### LLM cost

Fix:
- Cache by canonical URL/source hash.
- Add credit pricing based on content length.
- Use cheaper model for chunk summaries.
- Use stronger model for final output only.

### Telegram auth

Always validate `window.Telegram.WebApp.initData` server-side. Never trust user IDs sent directly by the frontend.
