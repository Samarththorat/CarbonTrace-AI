from typing import Any

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.errors import PyMongoError

from app.database import users as user_store
from app.database.users import StorageUnavailableError
from app.utils.security import decode_access_token


bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Not authenticated.")

    try:
        claims = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token.") from exc

    subject = claims.get("sub")
    organization_id = claims.get("org")
    if not isinstance(subject, str) or not isinstance(organization_id, str):
        raise HTTPException(status_code=401, detail="Invalid token claims.")

    try:
        collection, _ = await user_store.get_storage()
        user = await collection.find_one({"_id": subject})
    except (StorageUnavailableError, PyMongoError) as exc:
        raise HTTPException(status_code=503, detail="User storage is unavailable.") from exc

    if not user or str(user.get("organization_id")) != organization_id:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    return user
