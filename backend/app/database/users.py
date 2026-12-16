import logging
from typing import Any

from pymongo.errors import PyMongoError

from app.config import settings
from app.database.memory import memory_db
from app.database.mongo import client, db


logger = logging.getLogger(__name__)
_last_storage_mode: str | None = None
_mongo_indexes_ready = False

INDEXES = {
    "users": [([("email", 1)], {"unique": True}), ([("organization_id", 1)], {})],
    "uploaded_files": [([("organization_id", 1), ("created_at", -1)], {})],
    "import_history": [
        ([("organization_id", 1), ("created_at", -1)], {}),
        ([("organization_id", 1), ("upload_id", 1)], {"unique": True}),
    ],
    "energy_records": [
        ([("organization_id", 1), ("timestamp", 1)], {}),
        ([("organization_id", 1), ("device_id", 1), ("timestamp", 1)], {}),
        ([("organization_id", 1), ("record_id", 1)], {"unique": True}),
    ],
    "devices": [
        ([("organization_id", 1), ("device_id", 1)], {"unique": True}),
        ([("organization_id", 1), ("last_seen_at", -1)], {}),
    ],
    "device_telemetry": [
        ([("organization_id", 1), ("device_id", 1), ("timestamp", -1)], {}),
        ([("record_id", 1)], {"unique": True}),
    ],
    "application_records": [
        ([("organization_id", 1), ("application_name", 1), ("timestamp", -1)], {}),
        ([("organization_id", 1), ("record_id", 1)], {"unique": True}),
    ],
    "carbon_records": [([("organization_id", 1), ("timestamp", -1)], {})],
    "emission_factors": [
        ([("organization_id", 1), ("region", 1), ("effective_from", 1)], {"unique": True}),
    ],
    "investigations": [
        ([("organization_id", 1), ("detected_at", -1)], {}),
        ([("organization_id", 1), ("fingerprint", 1)], {"unique": True}),
        ([("organization_id", 1), ("resource_id", 1), ("severity", 1)], {}),
    ],
    "recommendations": [
        ([("organization_id", 1), ("created_at", -1)], {}),
        ([("organization_id", 1), ("recommendation_key", 1)], {"unique": True}),
        ([("organization_id", 1), ("status", 1), ("priority", 1)], {}),
    ],
    "chat_conversations": [
        ([("organization_id", 1), ("user_id", 1), ("updated_at", -1)], {}),
        ([("organization_id", 1), ("conversation_id", 1)], {"unique": True}),
    ],
    "simulations": [
        ([("organization_id", 1), ("created_at", -1)], {}),
        ([("organization_id", 1), ("simulation_id", 1)], {"unique": True}),
    ],
    "green_score_history": [([("organization_id", 1), ("created_at", -1)], {})],
    "sustainability_reports": [
        ([("organization_id", 1), ("created_at", -1)], {}),
        ([("organization_id", 1), ("report_id", 1)], {"unique": True}),
    ],
}


class StorageUnavailableError(Exception):
    """Raised when durable storage is unavailable outside development."""


async def get_database() -> tuple[Any, str]:
    global _last_storage_mode, _mongo_indexes_ready

    try:
        await client.admin.command("ping")
    except PyMongoError as exc:
        if settings.environment.lower() != "development":
            logger.error("MongoDB is unavailable; refusing volatile fallback outside development.")
            raise StorageUnavailableError from exc

        if _last_storage_mode != "memory":
            logger.warning(
                "MongoDB is unavailable; using process-local volatile memory in development. "
                "Data will be lost on restart and is not copied to MongoDB."
            )
        _last_storage_mode = "memory"
        return memory_db, "memory"

    if not _mongo_indexes_ready:
        for collection_name, indexes in INDEXES.items():
            collection = db[collection_name]
            for keys, options in indexes:
                await collection.create_index(keys, **options)
        _mongo_indexes_ready = True

    if _last_storage_mode != "mongodb":
        logger.info("MongoDB is available; using persistent user storage.")
    _last_storage_mode = "mongodb"
    return db, "mongodb"


async def get_storage() -> tuple[Any, str]:
    database, mode = await get_database()
    return database["users"], mode


async def get_collection(name: str) -> tuple[Any, str]:
    database, mode = await get_database()
    return database[name], mode
