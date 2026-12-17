# Security

- JWT bearer tokens use server-side `SECRET_KEY`; invalid and expired tokens are rejected.
- Passwords use bcrypt; organization IDs come from authenticated user records, not client payloads.
- CORS is allowlist-based.
- Sensitive auth/upload/agent routes have in-memory per-client rate limits. These are per process, not distributed across multiple workers or replicas.
- Forwarded client IP headers are ignored unless the direct peer matches an explicitly configured `TRUSTED_PROXY_IPS` IP/CIDR. Do not trust all addresses; configure the actual proxy addresses and ensure the proxy overwrites forwarded headers.
- Uploads are size-limited and validate extension and common file signatures.
- Pydantic models reject unknown fields for monitored device payloads.
- API responses avoid raw internal exception details.
- Security headers include content sniffing, frame, referrer, permissions, and production HSTS controls.
- Gemini and cloud credentials belong in server environment variables, never React.
- Development MongoDB fallback is volatile and is disabled outside development.
- Report and other user records are organization-scoped; the Phase 4 browser test app uses in-memory storage and is not evidence of MongoDB authorization or persistence behavior.
- Agent enrollment hides its one-time token by default. Display requires the explicit `--show-agent-token` option and an interactive stdout; redirected output is rejected. Never opt in from CI or a session that records terminal output.

Remaining risks require deployment verification: rate limiting across replicas, secret rotation, TLS termination, MongoDB authentication and network policy, CSP tuning, provider data-protection review, and live MongoDB isolation/persistence testing. Gemini sharing is disabled by default; enabling it sends the current user question, bounded conversation history, and aggregate organization facts to Google.
