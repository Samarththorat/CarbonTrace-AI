# Deployment

## Frontend API configuration

The frontend reads `VITE_API_URL` at Vite startup/build time. Development and production values are separated in `frontend/.env.development` and `frontend/.env.production`:

- Development: `http://localhost:8000/api`
- Production: `/api`, served through the frontend's Nginx reverse proxy

An approved build environment can override either value with an environment variable or Docker build argument. `VITE_*` values are included in the browser bundle and are not secrets. Do not pass backend credentials, `SECRET_KEY`, or provider API keys to Vite or the frontend image.

## Administrator-approved frontend build

Do not run a frontend build on a workstation where Windows Application Control blocks the required native dependency. Do not disable/bypass the policy or replace native binaries. Use an administrator-approved CI/build environment with Node.js 20 and the repository's locked npm dependencies.

### GitHub Actions approval

The frontend CI workflow is `.github/workflows/frontend-ci.yml` and targets the GitHub Environment `frontend-build-approved`. Before enabling it, an administrator must create/configure that Environment in repository settings and add required reviewers (and ensure the selected runner and official GitHub Actions are permitted by organizational policy). Merely naming an Environment in the workflow does not create an approval gate when no protection rules are configured.

The workflow runs on Ubuntu 22.04, installs the existing lockfile with `npm ci`, runs lint and the production build, and verifies the generated HTML and referenced JavaScript/CSS files. It writes command output to CI logs and uploads those logs even when install, lint, or build fails. The `frontend-dist` artifact is uploaded only after the build and asset checks pass. The only frontend build variable it supplies is the public API path `/api`; no backend secrets are passed to the workflow.

### Build static assets (PowerShell)

From the repository root:

```powershell
cd .\frontend
npm ci
$env:VITE_API_URL = "/api"
npm run build
```

The production files are emitted under `frontend/dist`. A successful build is established only by this command completing successfully in the approved environment.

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
