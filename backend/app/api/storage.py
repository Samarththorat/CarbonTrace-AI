from fastapi import HTTPException
from pymongo.errors import PyMongoError

from app.database import users as user_store
from app.database.users import StorageUnavailableError


async def collection_for_api(name: str):
    try:
        collection, _ = await user_store.get_collection(name)
        return collection
    except (StorageUnavailableError, PyMongoError) as exc:
        raise HTTPException(status_code=503, detail="Persistent storage is unavailable.") from exc
