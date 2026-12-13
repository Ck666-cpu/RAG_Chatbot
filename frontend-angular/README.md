# KL Property Assistant — Angular frontend

Angular 19 (standalone components, signals) frontend for the CRAG backend.

## Develop
```bash
npm install
npm start          # http://localhost:4200, proxies /api to the backend on :8000
```
Run the backend separately (`uvicorn app.main:app --port 8000` in `backend/`).

## Build
```bash
npm run build      # output: dist/frontend-angular/browser
```

The app always calls the API at `/api` (same origin):
- **docker-compose**: the edge nginx proxies `/api/` to the backend.
- **single-process mode** (`backend/app/serve.py`): FastAPI serves both the API (`/api`) and these static files.
- **dev server**: `proxy.conf.json`.

## Structure
- `src/app/core` – API client (incl. SSE streaming with stop), auth, guards, interceptor, models
- `src/app/shared` – sanitised Markdown pipe, SVG chart, icons, toasts
- `src/app/features` – login, shell, chat (+ document summary panel), documents, users, metrics, logs
