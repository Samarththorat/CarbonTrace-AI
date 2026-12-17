# CarbonTrace AI frontend

The frontend is a React application built with Vite. Its API base URL is selected at build/start time with `VITE_API_URL`:

- Development (`npm run dev`): `frontend/.env.development` uses `/api`, which Vite proxies to `http://localhost:8000` to keep browser requests same-origin.
- Production (`npm run build`): `frontend/.env.production` uses the same-origin `/api` path, which Nginx proxies to the backend.
- An environment variable supplied by the approved build environment takes precedence over these files.

`VITE_*` variables are embedded in the browser bundle and are public. Use them only for non-secret configuration such as an API URL. Never put signing keys, credentials, or other backend secrets in a frontend environment file or build argument. Local `.env.local` overrides are ignored by Git.

## Local development

From the repository root, start the backend separately, then run:

```powershell
cd .\frontend
npm ci
npm run dev
```

## Approved production build

Run these commands only in an administrator-approved build environment where the required Node.js/native dependencies are permitted by policy. From the repository root:

```powershell
cd .\frontend
npm ci
$env:VITE_API_URL = "/api"
npm run build
```

The generated static site is written to `frontend/dist`. To build the production Docker image from the repository root instead:

```powershell
docker build --build-arg VITE_API_URL=/api -t carbontrace-frontend:approved .\frontend
```

The image serves the SPA through Nginx, falls back to `index.html` for client-side routes, and proxies `/api/` requests to the `backend:8000` service.
