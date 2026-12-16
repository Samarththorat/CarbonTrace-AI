# Known Limitations

- Real Gemini provider connectivity is not verified without credentials and a successful provider response.
- AWS, Azure, and GCP live discovery is not implemented. The provider modules are architectural mocks/status interfaces.
- Docker is not installed in the current workstation environment.
- Frontend browser testing and Vite production build remain blocked by Windows Application Control pending administrator approval.
- The Green IT Score is an internal heuristic.
- Synthetic anomaly tests do not prove real-world detector accuracy.
- The agent queue is durable locally but credential storage relies on secure operating-environment configuration rather than a hardware-backed secret store.
