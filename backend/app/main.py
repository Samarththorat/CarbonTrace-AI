from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from pymongo.errors import PyMongoError
from collections import defaultdict, deque
from ipaddress import ip_address
import time

from app.api import assistant, agent, analytics, auth, cloud, dashboard, investigations, optimization, recommendations, uploads
from app.config import settings
from app.database import users as user_store
from app.database.users import StorageUnavailableError


app = FastAPI(title=settings.app_name, version="0.1.0")


def _client_ip_for_rate_limit(request) -> str:
    peer = request.client.host if request.client else "unknown"
    try:
        peer_address = ip_address(peer)
    except ValueError:
        return peer

    trusted_networks = settings.trusted_proxy_networks
    if not any(peer_address in network for network in trusted_networks):
        return str(peer_address)

    chain = []
    for candidate in request.headers.get("x-forwarded-for", "").split(","):
        try:
            chain.append(ip_address(candidate.strip()))
        except ValueError:
            continue
    chain.append(peer_address)
    while chain and any(chain[-1] in network for network in trusted_networks):
        chain.pop()
    return str(chain[-1] if chain else peer_address)


class SensitiveEndpointRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._started = time.monotonic()

    def _limit_for(self, path: str) -> int | None:
        if path.startswith("/api/auth/login") or path.startswith("/api/auth/register"):
            return settings.rate_limit_auth_per_minute
        if path.startswith("/api/uploads"):
            return settings.rate_limit_upload_per_minute
        if path.startswith("/api/agent"):
            return settings.rate_limit_agent_per_minute
        return None

    async def dispatch(self, request, call_next):
        limit = self._limit_for(request.url.path)
        if limit is None:
            return await call_next(request)
        if request.method not in {"POST", "PATCH", "PUT", "DELETE"}:
            return await call_next(request)

        now = time.monotonic()
        client_ip = _client_ip_for_rate_limit(request)
        bucket_key = f"{client_ip}|{request.url.path}"
        bucket = self._buckets[bucket_key]
        cutoff = now - 60
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Try again in a minute."},
                headers={"Retry-After": "60"},
            )
        bucket.append(now)
        return await call_next(request)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if settings.environment.lower() != "development":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


app.add_middleware(SensitiveEndpointRateLimitMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(uploads.router, prefix="/api")
app.include_router(agent.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(investigations.router, prefix="/api")
app.include_router(recommendations.router, prefix="/api")
app.include_router(assistant.router, prefix="/api")
app.include_router(optimization.router, prefix="/api")
app.include_router(cloud.router, prefix="/api")


@app.get("/api/health")
async def health():
    try:
        _, storage_mode = await user_store.get_storage()
    except (StorageUnavailableError, PyMongoError) as exc:
        raise HTTPException(status_code=503, detail="Persistent storage is unavailable.") from exc

    return {
        "status": "ok" if storage_mode == "mongodb" else "degraded",
        "service": settings.app_name,
        "storage": storage_mode,
        "persistent": storage_mode == "mongodb",
        "database": "connected" if storage_mode == "mongodb" else "unavailable",
        "gemini": (
            "configured" if settings.gemini_api_key and settings.gemini_data_sharing_enabled
            else "not_configured"
        ),
        "cloud": "not_configured",
    }
