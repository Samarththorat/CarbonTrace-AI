# Security

- JWT bearer tokens use server-side `SECRET_KEY`; invalid and expired tokens are rejected.
- Passwords use bcrypt; organization IDs come from authenticated user records, not client payloads.
- CORS is allowlist-based.
- Sensitive auth/upload/agent routes have in-memory per-client rate limits.
- Uploads are size-limited and validate extension and common file signatures.
- Pydantic models reject unknown fields for monitored device payloads.
- API responses avoid raw internal exception details.
- Security headers include content sniffing, frame, referrer, permissions, and production HSTS controls.
- Gemini and cloud credentials belong in server environment variables, never React.
- Development MongoDB fallback is volatile and is disabled outside development.

Remaining risks require external deployment review: distributed rate limiting, secret rotation, TLS termination, MongoDB authentication and network policy, CSP tuning, provider DLP review, and administrator-approved browser execution.
