# CarbonTrace AI

CarbonTrace AI is an enterprise sustainability intelligence platform for measuring, investigating, and optimizing energy consumption across IT infrastructure.

## Phase 1 status

- React/Vite enterprise application shell
- JWT registration and login
- Protected application routes and organization-bound API access
- Professional light/dark dashboard
- FastAPI modular backend
- MongoDB user persistence with unique email and organization indexes
- Development-only in-memory fallback, explicitly reported by health API
- Backend endpoint/authentication test coverage

The dashboard and analytics use organization-scoped API data. Missing inputs are shown as unavailable; they are not replaced with sample production metrics.

### Batch 1: import, analytics, and monitoring

The backend now includes organization-scoped CSV/XLSX/XLS staging, worksheet preview, column mapping, validation, duplicate detection, and explicit import confirmation. Uploaded rows are normalized into `energy_records`; rows with application attribution are also indexed in `application_records`. Import history and file metadata are retained in MongoDB.

Energy summaries keep measured whole-device energy, estimated whole-device energy, CPU-package energy, and unclassified energy separate. Joules are converted using 3,600,000 J/kWh. Carbon results are calculated only for measured or estimated whole-device records with a configured, effective regional emission factor; the factor source and reporting dates are retained. CPU-package energy and utilization-only data are never treated as whole-device electricity.

An independently runnable Windows monitoring agent is provided under `device-agent/`. It collects bounded system telemetry and sends it to the authenticated API using a per-device token. GPU and energy measurements depend on device and driver support; unsupported values are reported as unavailable rather than inferred. The agent does not collect keystrokes, passwords, documents, or unrelated private data.

Implemented API groups (all user routes require JWT authentication; agent telemetry uses its device token):

- `POST/GET /api/uploads`, `GET /api/uploads/{upload_id}`, `POST /api/uploads/{upload_id}/preview|validate|confirm`, `GET /api/uploads/history/list`
- `POST /api/agent/register`, `POST /api/agent/telemetry`, `GET /api/devices`, `GET /api/devices/{device_id}`, `GET /api/devices/{device_id}/telemetry`
- `GET /api/analytics/energy|carbon|devices|applications|trends`; emission factors are managed at `/api/analytics/emission-factors`

The React workspace includes import, source status, device, application, energy, and carbon screens connected to these endpoints. Cloud-provider connectors, regional factor catalogs, and department reporting integrations are not configured automatically.

MongoDB collections used by Batch 1 are `uploaded_files`, `import_history`, `energy_records`, `devices`, `device_telemetry`, `application_records`, `carbon_records`, and `emission_factors`. Records and lookups are scoped by the authenticated organization; organization identifiers supplied by clients are not used to select a tenant. Uploads are limited to 8 MiB and 100,000 rows per worksheet. Confirming an import is explicit; rows with validation errors require an explicit partial-import choice.

Monitoring telemetry is authenticated separately from user API requests. A registered device receives a one-time token; store it securely in the agent's local configuration and do not share it. The API stores only a hash of this token. The agent reports platform-dependent readings as unavailable when a supported Windows interface is not present.

The current agent does **not** implement a CPU-package or whole-device energy interface. It sends `cpu_energy_joules: null`; utilization percentages are not converted to energy. GPU utilization is also unavailable. Windows last-input idle duration, battery percentage, and AC/battery power source use documented Windows APIs and remain unavailable when the API cannot provide a reading. Process telemetry is capped and contains only executable basenames and CPU/memory utilization.

### Batch 2: investigations, recommendations, and optimization

The backend now includes organization-scoped anomaly investigations and evidence-based recommendations. Anomaly detection requires at least 20 valid observations per device/metric series. With at least 48 observations, whole-device energy and utilization baselines use the median for the same UTC hour; otherwise they use the resource median. Median/MAD robust residual screening controls the finding; Isolation Forest is confirmation-only and never creates a finding by itself. Isolation Forest uses 1% contamination and 200 estimators. Constant, missing, and very small series are handled explicitly. Findings are deduplicated by resource, metric, measurement scope, timestamp, and observed value. Acceptance criteria for a nominal synthetic dataset require no findings, one isolated spike require exactly one measured-energy finding for that observation, and multiple genuine spikes require detection without duplicate findings. Synthetic tests document behavior but do not establish production accuracy.

Recommendation savings are only quantified for an eligible measured whole-device anomaly. Potential energy savings are `max(observed kWh - robust baseline kWh, 0)` for that observation; carbon potential uses `kWh × emission factor (gCO2e/kWh) ÷ 1000` only when exactly one eligible factor is supplied. These are upper-bound potential estimates, not measured or guaranteed savings. Estimated whole-device, CPU-package, utilization-only, application ranking, and idle telemetry recommendations retain null savings and explain why.

Optimization APIs include:

- `POST /api/investigations/detect`, `GET /api/investigations`, and review/summary endpoints
- `POST /api/recommendations/generate`, `GET /api/recommendations`, and status/summary endpoints
- `POST /api/assistant/chat`, `GET /api/assistant/conversations`, and `GET /api/assistant/conversations/{conversation_id}`
- `GET /api/green-score`, `POST /api/green-score/snapshots`, and `GET /api/green-score/history`
- `POST /api/simulations`, `GET /api/simulations`, and `GET /api/simulations/{simulation_id}`
- `POST /api/reports`, `GET /api/reports`, and `GET /api/reports/{report_id}/download`

Gemini is optional and disabled by default. To enable it, an administrator must configure `GEMINI_API_KEY` and explicitly set `GEMINI_DATA_SHARING_ENABLED=true` after organizational approval. Enabling sharing sends the current question, the relevant recent conversation history (server-limited), and aggregate organization facts to Google Gemini. It does not intentionally send organization names, device identifiers, or raw telemetry, but users must not enter passwords or unrelated confidential text. Deterministic questions are answered locally from the organization's records without an external provider. Chat messages and history are persisted by organization and user in MongoDB; the development memory fallback is volatile and loses them on restart.

Real Gemini configuration: set `GEMINI_API_KEY`, `GEMINI_MODEL`, and `GEMINI_DATA_SHARING_ENABLED=true` in the backend environment only. Restart the backend, authenticate with a test organization, ask a question that the deterministic answer service does not handle, and verify that Gemini returns a grounded response. Provider key, quota, timeout, network, and response behavior are verified only when a successful provider request is recorded; this repository does not include a real provider credential or successful live request.

The Green IT Score is an internal weighted heuristic, not an externally certified sustainability standard. It uses available components only and renormalizes weights: energy efficiency 30%, carbon efficiency 25%, utilization telemetry coverage 20%, energy-record completeness 15%, and recommendation completion 10%. An overall score requires a two-period measured whole-device energy trend plus at least one other component. Trend components use `clamp(50 + 50 × (previous intensity - current intensity) / previous intensity, 0, 100)` for measured kWh per device or measured kgCO2e per device. Utilization coverage is the percentage of telemetry with both CPU and memory values, and it measures visibility rather than efficiency. The score formula, component explanations, missing-data status, and reporting region are returned by the API. Data limited by workload normalization or operating hours is not hidden. Simulations are stored, clearly labelled what-if estimates and exclude CPU-package and unclassified energy. PDF report snapshots are stored in MongoDB and can be downloaded again. Carbon is calculated only when an explicit region and an effective configured factor are available; measured and estimated energy are reported separately.

### Batch 3: production hardening

The frontend uses protected/lazy-loaded routes, 401 token-session recovery, theme persistence, loading/error/empty states, and backend API configuration through `VITE_API_URL`.

The backend adds security response headers, per-client sensitive-route rate limits, upload signature validation, and production configuration guards. Development MongoDB fallback remains explicit and is not used outside development.

The device agent now uses a bounded SQLite telemetry queue (`QUEUE_PATH`, `QUEUE_MAX_RECORDS`). Records remain queued until acknowledged by the API, are deduplicated by device and timestamp, survive agent restarts, and use bounded exponential backoff. Credentials are not written to the queue.

Gemini exposes a protected provider-status endpoint and remains disabled unless sharing is explicitly enabled with a server-side key. AWS, Azure, and GCP provider modules provide connection status and resource interfaces without live SDK discovery or fabricated measurements.

### Phase 4: end-to-end verification and hardening

The legacy dashboard endpoint now derives its values from authenticated organization records and returns unavailable values when the required calculation inputs are missing. Trusted reverse proxies must be explicitly listed in `TRUSTED_PROXY_IPS`; untrusted forwarded headers do not determine the rate-limit client address. Mongo persistence tests only run against an explicitly configured local database whose name contains `test`.

The Playwright workflow uses a separate in-memory backend and synthetic CSV/XLSX data. It exercises registration/login, protected routes, imports and duplicate handling, analytics, insights, recommendations, grounded assistant responses, PDF downloads, responsive navigation, themes, and error states. It does not write to MongoDB or verify production Mongo persistence. See [docs/TESTING.md](./docs/TESTING.md) and [PHASE4_COMPLETION_REPORT.md](./PHASE4_COMPLETION_REPORT.md) for commands, evidence, and limitations.

Production Docker artifacts are provided:

- `backend/Dockerfile`
- `frontend/Dockerfile`
- `docker-compose.yml`
- `.dockerignore`
- `backend/.env.production.example`
- `frontend/nginx.conf`

Docker builds and live cloud/Gemini provider calls were not performed during Phase 4. Browser workflows were run against the isolated in-memory test app; live production behavior remains subject to deployment verification.

## Run locally on Windows

Open a PowerShell terminal at the project root.

```powershell
cd .\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The backend runs at `http://127.0.0.1:8000`; API documentation is at `http://127.0.0.1:8000/docs`.

Open a **second** PowerShell terminal at the project root for the frontend:

```powershell
cd .\frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Device agent

The agent is a separate Python program. Run it on Windows after the backend is reachable:

```powershell
cd .\device-agent
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

For enrollment, set `API_BASE_URL` to `http://127.0.0.1:8000` for local development (HTTPS is required for non-local hosts), set `ENROLLMENT_JWT` to an authorized CarbonTrace JWT, then run `python -m carbontrace_agent.main`. The agent prints the device ID but hides its token by default. To display the token, use `--show-agent-token` in a private interactive terminal only; the CLI refuses when stdout is redirected. Store it in an operating-system secret store, remove `ENROLLMENT_JWT`, and configure the device credentials for monitoring. See [device-agent/README.md](./device-agent/README.md) for enrollment steps and settings.

Run the agent unit tests with `python -m unittest discover -s tests -v` from `device-agent`. Temporary outages are retried with bounded exponential backoff; telemetry samples are not queued indefinitely and can be missed if an outage exceeds the retry window. Collection failures are logged and the next sampling interval continues.

## MongoDB

The backend expects MongoDB at `MONGODB_URI` and database name `MONGODB_DB`. When MongoDB is available, users are stored persistently, with unique email and organization indexes. Verify the active mode at `/api/health`.

Only when `ENVIRONMENT=development`, an unavailable MongoDB causes authentication to use process-local in-memory storage. The health endpoint reports `"status": "degraded"`, `"storage": "memory"`, and `"persistent": false`; startup logs warn that memory data is lost when the process exits and is not copied into MongoDB later. In other environments there is no memory fallback and storage-dependent APIs return HTTP 503. Set `ENVIRONMENT=production` and a strong `SECRET_KEY` (at least 32 characters) for deployments.

## Environment variables

- `SECRET_KEY`: strong random value used to sign JWTs
- `ENVIRONMENT`: `development` enables the explicitly volatile fallback; other values require persistent MongoDB
- `MONGODB_URI`: MongoDB connection URI
- `MONGODB_DB`: database name
- `CORS_ORIGINS`: comma-separated frontend origins
- `TRUSTED_PROXY_IPS`: optional comma-separated IP addresses/CIDR ranges of trusted reverse proxies; do not use `0.0.0.0/0` or `::/0`
- `RATE_LIMIT_AUTH_PER_MINUTE`, `RATE_LIMIT_UPLOAD_PER_MINUTE`, `RATE_LIMIT_AGENT_PER_MINUTE`: per-process rate limits
- `GEMINI_API_KEY`: optional Gemini key; never put this value in frontend configuration
- `GEMINI_MODEL`: Gemini model identifier (default `gemini-2.5-flash`)
- `GEMINI_DATA_SHARING_ENABLED`: must be explicitly set to `true` to permit Gemini requests; defaults to `false`

## Tests

```powershell
cd .\backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

```powershell
cd .\frontend
npm ci
npm run lint
npm run build
npm test
npx playwright install chromium
$env:CARBONTRACE_E2E_PYTHON = "..\backend\.venv\Scripts\python.exe"
npm run test:e2e
```

The browser suite uses a disposable in-memory backend and does not verify MongoDB persistence. For its exact setup and the local-test-database safety guard, see [docs/TESTING.md](./docs/TESTING.md).

Dashboard API access requires a valid bearer token. Register or log in through `/api/auth/register` or `/api/auth/login` and provide the returned access token.

For accurate backend diagnostics in VS Code, select `backend\.venv\Scripts\python.exe` as the Python interpreter. The current workspace-selected interpreter is separate and does not include the backend's `xlrd` dependency.
#   C a r b o n T r a c e - A I  
 