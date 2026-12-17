# Deployment

## Frontend API configuration

The frontend reads `VITE_API_URL` at Vite startup/build time. Development and production values are separated in `frontend/.env.development` and `frontend/.env.production`:

- Development: `/api`, proxied by Vite to `http://localhost:8000` so browser requests remain same-origin
- Production: `/api`, served through the frontend's Nginx reverse proxy

An approved build environment can override either value with an environment variable or Docker build argument. `VITE_*` values are included in the browser bundle and are not secrets. Do not pass backend credentials, `SECRET_KEY`, or provider API keys to Vite or the frontend image.

For isolated browser tests, Playwright starts a separate in-memory FastAPI app on port `18001` and Vite on port `5173`; `VITE_API_PROXY_TARGET` changes the development proxy target for that process only. The test app does not connect to MongoDB.

## Frontend build

Use Node.js 24 and the repository lockfile (`npm ci`). The Vite production build and browser tests were executed in the Phase 4 environment. Production container builds were not executed.

### GitHub Actions

The frontend CI workflow is `.github/workflows/frontend-ci.yml` and targets the GitHub Environment `frontend-build-approved`. Configure that Environment and required reviewers in repository settings if an approval gate is required. Merely naming an Environment does not create a gate when no protection rules are configured.

The workflow runs on Ubuntu 22.04, installs the existing lockfile with `npm ci`, runs lint and the production build, and verifies the generated HTML and referenced JavaScript/CSS files. It writes command output to CI logs and uploads those logs even when install, lint, or build fails. The `frontend-dist` artifact is uploaded only after the build and asset checks pass. The only frontend build variable it supplies is the public API path `/api`; no backend secrets are passed to the workflow.

### Build static assets (PowerShell)

From the repository root:

```powershell
cd .\frontend
npm ci
$env:VITE_API_URL = "/api"
npm run build
```

The production files are emitted under `frontend/dist`.

### Build the frontend container

From the repository root:

```powershell
docker build --build-arg VITE_API_URL=/api -t carbontrace-frontend:approved .\frontend
```

For the full Compose deployment, the frontend build already supplies `/api` and Nginx proxies API requests to the backend service:

```powershell
docker compose build frontend
docker compose up -d
docker compose logs -f frontend
```

Stop the stack with `docker compose down`. This preserves the named `carbontrace-mongodb` volume.

## Production environment

Set `SECRET_KEY` to a random value of at least 32 characters and set `CORS_ORIGINS` before production startup. Set backend-only provider credentials in the backend deployment environment; never put them in frontend environment files, Vite build arguments, or browser-visible configuration. MongoDB is internal to Compose and is not published to the host.

If a reverse proxy is used, configure only its stable addresses/CIDRs in `TRUSTED_PROXY_IPS`. The application ignores `X-Forwarded-For` for rate-limit identity when the direct peer is not trusted. Do not set wildcard trusted ranges; configure the proxy to overwrite forwarded headers and use TLS. Built-in rate limits are process-local and are not a substitute for an edge/WAF or distributed limiter in a multi-replica deployment.

Set `MONGODB_URI` and `MONGODB_DB` explicitly. Production startup rejects a development secret, a local default MongoDB URI, and wildcard CORS. Keep MongoDB network access restricted and credentials outside source control. The development memory fallback is volatile and must not be used for production data.
