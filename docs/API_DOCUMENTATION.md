# API Documentation

Interactive OpenAPI documentation is available at `/docs` when the backend is running.

Core route groups:

- `/api/auth/*`: registration, login, current user
- `/api/uploads/*`: staged imports, preview, validation, confirmation
- `/api/agent/*`, `/api/devices/*`: device enrollment and telemetry
- `/api/analytics/*`: energy, carbon, devices, applications, trends
- `/api/investigations/*`: anomaly detection and review
- `/api/recommendations/*`: evidence-based recommendations and status
- `/api/assistant/*`: grounded assistant and provider status
- `/api/green-score/*`: internal score and history
- `/api/simulations/*`: what-if estimates
- `/api/reports/*`: PDF reports
- `/api/cloud/*`: provider status and mock/no-live resource discovery

All organization/user endpoints require a bearer JWT. Agent telemetry requires `X-Agent-Token`.
