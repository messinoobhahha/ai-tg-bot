# Smart Content Filter — Telegram Mini App MVP

A premium Telegram Mini App that turns long-form content into:

- **Fast Summary** — energetic audio-style script
- **Action Cards** — practical tools, links, and next steps
- **Skill Quiz** — gamified retention loop

## Project structure

```txt
backend/        FastAPI API + Telegram WebApp auth + LLM processing
frontend/       React + Vite + Tailwind Telegram Mini App UI
bot/            Minimal Telegram bot launcher
database/       PostgreSQL/Supabase schema
docs/           Deployment and architecture notes
```

## Quick start

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend

```bash
cd frontend
npm install
copy .env.example .env
npm run dev
```

### Bot

```bash
cd bot
pip install -r requirements.txt
copy .env.example .env
python bot.py
```

## Production recommendation

The MVP backend uses FastAPI `BackgroundTasks`. For production, replace this with Celery/RQ/Arq + Redis so long videos and heavy LLM jobs survive deploys/restarts.
