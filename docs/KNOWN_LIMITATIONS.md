# Known Limitations

- Real Gemini provider connectivity is not verified without credentials and a successful provider response.
- AWS, Azure, and GCP live discovery is not implemented. The provider modules are architectural mocks/status interfaces.
- Docker/container deployment was not exercised in Phase 4.
- The Playwright workflow uses in-memory storage; MongoDB persistence tests were skipped because a safe local test server was not configured. Production MongoDB persistence and tenant isolation were not live-tested.
- Real Gemini and cloud provider calls were not configured or exercised.
- Browser tests cover the implemented test workflows, not every route, browser engine, screen-reader, or production proxy configuration.
- The Green IT Score is an internal heuristic.
- Synthetic anomaly tests do not prove real-world detector accuracy.
- The agent queue is durable locally but credential storage relies on secure operating-environment configuration rather than a hardware-backed secret store.
