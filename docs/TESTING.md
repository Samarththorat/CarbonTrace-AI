# Testing

## Backend

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
```

MongoDB persistence tests are skipped unless `MONGODB_URI` points to a loopback MongoDB and `MONGODB_DB` contains `test`. If enabling them, use a disposable local test database only. Never point tests at a production or shared database.

## Device agent

```powershell
cd device-agent
py -m unittest discover -s tests -v
```

## Frontend

```powershell
cd frontend
npm ci
npm run lint
npm run build
npm test
npx playwright install chromium
$env:CARBONTRACE_E2E_PYTHON = "..\backend\.venv\Scripts\python.exe"
npm run test:e2e
```

Playwright E2E starts `backend/tests/e2e_memory_app.py` and a dedicated Vite server. It uses synthetic CSV/XLSX inputs, a disposable in-memory database, and separate ports. It covers registration/login, protected-route/session behavior, imports, analytics, insights, recommendations, assistant provider-disabled behavior, reports, responsive navigation, theme persistence, invalid files, empty files, and a network failure. It does not exercise MongoDB persistence, real cloud/Gemini providers, or production reverse proxies.

## Phase 4 run record

The current verified run is documented in [PHASE4_COMPLETION_REPORT.md](../PHASE4_COMPLETION_REPORT.md). It records command results and separates browser verification from persistence/provider checks that were unavailable.
