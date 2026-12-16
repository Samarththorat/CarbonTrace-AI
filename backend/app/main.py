from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pymongo.errors import PyMongoError

from app.api import assistant, agent, analytics, auth, dashboard, investigations, optimization, recommendations, uploads
from app.config import settings
from app.database import users as user_store
from app.database.users import StorageUnavailableError


app = FastAPI(title=settings.app_name, version="0.1.0")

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
    }
