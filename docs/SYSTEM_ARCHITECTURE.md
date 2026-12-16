# CarbonTrace AI System Architecture

CarbonTrace AI uses a React/Vite single-page frontend, FastAPI backend, MongoDB, and a separate Windows-capable Python agent.

- Frontend: authenticated routes call organization-scoped backend APIs.
- Backend: JWT user authentication, organization-scoped MongoDB collections, import/analytics/agent/optimization services.
- MongoDB: authoritative durable storage. Development can explicitly fall back to volatile memory.
- Device agent: samples CPU, memory, supported Windows idle/power metrics, bounded process basenames, and queues telemetry durably in SQLite.
- Gemini: optional external provider; server-side key, opt-in sharing, aggregate facts plus bounded conversation history.
- Cloud: AWS/Azure/GCP provider interface only; live SDK discovery is not configured.

No external provider is trusted to supply real energy measurements automatically.
