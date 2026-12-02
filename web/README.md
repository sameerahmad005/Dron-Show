<!--
  Drone Show
  Copyright (c) 2026 Sameer Ahmad Ansari.
  Developed by Sameer Ahmad.
  GitHub: https://github.com/sameerahmad005
  All rights reserved.
-->
# Drone Show: web app

Next.js 16 (App Router), TypeScript and Tailwind CSS 4. This is the front end for Drone Show:

- **Home** (`/`) shows a live-rendered hero (the real preview engine, no video file).
- **Create** (`/create`) is a six-step wizard: photo upload, animation settings, formations, sound, preview, then render and download.
- **About** (`/about`) holds ownership and copyright.

The browser preview (`src/lib/engine/`) is a TypeScript port of the Python engine's timeline, formations, transition matching, fireworks and camera. It draws with Canvas2D and caps the preview at 4,000 drones. The final MP4 is always rendered by the Python engine on the render service (`../server`).

## Run locally

```powershell
cd web
npm install
copy .env.example .env.local
npm run dev
```

Open http://localhost:3000. Without `NEXT_PUBLIC_RENDER_API_URL`, the app runs in preview-only mode: you can design and preview the show, but rendering and sound previews are disabled and the UI says so.

To render videos, start the Python service from the repository root in a second terminal:

```powershell
pip install -r requirements-dev.txt
python -m uvicorn droneshow_server.app:app --app-dir server --port 8000
```

## Environment

| Variable | Where | Purpose |
|---|---|---|
| `NEXT_PUBLIC_RENDER_API_URL` | Vercel / `.env.local` | Public URL of the render service, e.g. `https://render.example.com` |

No secret is used by the front end. The browser uploads straight to the render service, so photos never pass through Vercel functions.

## Deploy to Vercel

1. Import the repository in Vercel and set **Root Directory** to `web`. The framework preset (Next.js) is detected automatically.
2. Add `NEXT_PUBLIC_RENDER_API_URL` for Production and Preview.
3. On the render service, set `DRONESHOW_CORS_ORIGINS` to your Vercel domain(s), comma-separated.

All pages are static, so the site uses no Vercel Function time.

## Checks

```powershell
npm run lint
npx tsc --noEmit
npm run build
```
