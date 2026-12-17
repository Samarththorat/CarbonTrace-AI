# CarbonTrace AI System Architecture

CarbonTrace AI uses a React/Vite single-page frontend, FastAPI backend, MongoDB, and a separate Windows-capable Python agent.

- Frontend: authenticated routes call organization-scoped backend APIs.
- Backend: JWT user authentication, organization-scoped MongoDB collections, staged import/validation/confirmation, analytics, agent, assistant, report, and optimization services.
- MongoDB: authoritative durable storage. Development can explicitly fall back to volatile memory.
- Device agent: samples CPU, memory, supported Windows idle/power metrics, bounded process basenames, and queues telemetry durably in SQLite.
- Gemini: optional external provider; server-side key, opt-in sharing, aggregate facts plus bounded conversation history.
- Cloud: AWS/Azure/GCP provider interface only; live SDK discovery is not configured.

No external provider is trusted to supply real energy measurements automatically.

## Data flow and trust boundaries

User API requests authenticate with JWTs. Organization identifiers are taken from the authenticated user rather than request parameters; analytics, imports, recommendations, conversations, and reports are queried within that organization. Agent telemetry has a separate per-device token. The frontend calls existing APIs and does not calculate authoritative totals from presentation-only data.

Imports are staged, previewed, mapped, and validated before explicit confirmation. Validation and confirmation responses supply the displayed counts; zero imported records do not produce an analysis-ready success state. Energy calculations keep measured whole-device, estimated whole-device, CPU-package, and unclassified values separate. Carbon calculations require an explicit region and an effective factor.

The Phase 4 browser test app replaces persistent storage with in-memory storage and uses isolated test ports. It is an end-to-end UI/API integration environment, not a production or MongoDB persistence environment.

Rate-limit client identification uses the direct peer address unless that peer belongs to a configured `TRUSTED_PROXY_IPS` network. Forwarded client headers are not trusted from arbitrary peers.
