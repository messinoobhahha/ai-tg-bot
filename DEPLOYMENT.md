# Deployment Guide

## Backend

Deploy `backend/` to Render, Railway, Fly.io, Hetzner, ECS, or Cloud Run.

Required environment variables:

```env
TELEGRAM_BOT_TOKEN=123456:ABC
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4.1-mini
DATABASE_URL=postgresql+asyncpg://user:password@host:5432/db
FRONTEND_ORIGIN=https://your-frontend-domain.com
ALLOW_DEV_AUTH=false
```

Start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Frontend

Deploy `frontend/` to Vercel, Netlify, or Cloudflare Pages.

```env
VITE_API_BASE=https://your-backend-domain.com
```

Build command:

```bash
npm run build
```

Output directory:

```txt
dist
```

## BotFather

1. Open `@BotFather`.
2. Create a bot with `/newbot`.
3. Copy the token into backend and bot env files.
4. Configure commands:

```txt
start - Open Smart Content Filter
credits - Check credits
help - How it works
```

5. Configure menu button:

```txt
/mybots → Select bot → Bot Settings → Menu Button → Configure menu button
```

Set URL to your deployed frontend:

```txt
https://your-frontend-domain.com
```

Telegram Mini Apps require HTTPS in production.
