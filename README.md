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

> The dashboard is explicitly labeled as demo data. It must be replaced with imported or monitored data before use for reporting.

### Batch 1: import, analytics, and monitoring

The backend now includes organization-scoped CSV/XLSX/XLS staging, worksheet preview, column mapping, validation, duplicate detection, and explicit import confirmation. Uploaded rows are normalized into `energy_records`; rows with application attribution are also indexed in `application_records`. Import history and file metadata are retained in MongoDB.

Energy summaries keep measured whole-device energy, estimated whole-device energy, CPU-package energy, and unclassified energy separate. Joules are converted using 3,600,000 J/kWh. Carbon results are calculated only for measured or estimated whole-device records with a configured, effective regional emission factor; the factor source and reporting dates are retained. CPU-package energy and utilization-only data are never treated as whole-device electricity.

An independently runnable Windows monitoring agent is provided under `device-agent/`. It collects bounded system telemetry and sends it to the authenticated API using a per-device token. GPU and energy measurements depend on device and driver support; unsupported values are reported as unavailable rather than inferred. The agent does not collect keystrokes, passwords, documents, or unrelated private data.

Implemented API groups (all user routes require JWT authentication; agent telemetry uses its device token):

- `POST/GET /api/uploads`, `GET /api/uploads/{upload_id}`, `POST /api/uploads/{upload_id}/preview|validate|confirm`, `GET /api/uploads/history/list`
- `POST /api/agent/register`, `POST /api/agent/telemetry`, `GET /api/devices`, `GET /api/devices/{device_id}`, `GET /api/devices/{device_id}/telemetry`
- `GET /api/analytics/energy|carbon|devices|applications|trends`; emission factors are managed at `/api/analytics/emission-factors`

The React workspace includes import, source status, device, application, energy, and carbon screens connected to these endpoints. The existing top-level dashboard remains explicitly labeled demo data; it is not presented as imported company measurements. Cloud-provider connectors, regional factor catalogs, and department reporting integrations are not configured automatically.

MongoDB collections used by Batch 1 are `uploaded_files`, `import_history`, `energy_records`, `devices`, `device_telemetry`, `application_records`, `carbon_records`, and `emission_factors`. Records and lookups are scoped by the authenticated organization; organization identifiers supplied by clients are not used to select a tenant. Uploads are limited to 8 MiB and 100,000 rows per worksheet. Confirming an import is explicit; rows with validation errors require an explicit partial-import choice.

Monitoring telemetry is authenticated separately from user API requests. A registered device receives a one-time token; store it securely in the agent's local configuration and do not share it. The API stores only a hash of this token. The agent reports platform-dependent readings as unavailable when a supported Windows interface is not present.

The current agent does **not** implement a CPU-package or whole-device energy interface. It sends `cpu_energy_joules: null`; utilization percentages are not converted to energy. GPU utilization is also unavailable. Windows last-input idle duration, battery percentage, and AC/battery power source use documented Windows APIs and remain unavailable when the API cannot provide a reading. Process telemetry is capped and contains only executable basenames and CPU/memory utilization.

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

### Windows Application Control requirement for the frontend

The frontend's Vite 5.4.19 build tool depends on Rollup 4.71.1 and its Windows x64 native module, `@rollup/rollup-win32-x64-msvc` (4.71.1). On this workstation, Windows Application Control has blocked loading `rollup.win32-x64-msvc.node` from `frontend\node_modules`. Vite cannot start until the organization's administrator approves this specific dependency/binary under its policy. Do not disable or bypass Application Control. The backend can be used and tested independently while approval is pending.

Once an administrator has approved the dependency under organizational policy, verify the frontend from a project terminal with `cd .\frontend`, `npm install`, and `npm run dev`. No Vite startup/build attempt was used to validate the current frontend changes because the native dependency remains blocked.

## Device agent

The agent is a separate Python program. Run it on Windows after the backend is reachable:

```powershell
cd .\device-agent
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

For enrollment, set `API_BASE_URL` to `http://127.0.0.1:8000` for local development (HTTPS is required for non-local hosts), set `ENROLLMENT_JWT` to an authorized CarbonTrace JWT, then run `python -m carbontrace_agent.main`. Copy the one-time `DEVICE_ID` and `AGENT_TOKEN` output to a secure local secret store, remove `ENROLLMENT_JWT`, and configure those two values for monitoring. Run the same command again to start periodic collection. `INTERVAL_SECONDS`, `MAX_PROCESSES`, `MAX_RETRIES`, `RETRY_BASE_SECONDS`, and `RETRY_MAX_SECONDS` control sampling and bounded retry behavior. See [device-agent/README.md](./device-agent/README.md) for all settings and tests.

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
- `GEMINI_API_KEY`: optional AI provider key for later phases

## Tests

```powershell
cd .\backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Dashboard API access requires a valid bearer token. Register or log in through `/api/auth/register` or `/api/auth/login` and provide the returned access token.

For accurate backend diagnostics in VS Code, select `backend\.venv\Scripts\python.exe` as the Python interpreter. The current workspace-selected interpreter is separate and does not include the backend's `xlrd` dependency.
#   C a r b o n T r a c e - A I  
 