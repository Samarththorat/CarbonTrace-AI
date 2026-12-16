from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.api.dependencies import get_current_user
from app.database import users as user_store
from app.database.users import StorageUnavailableError
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.utils.security import create_access_token, hash_password, verify_password


router = APIRouter(prefix="/auth", tags=["Authentication"])


def public_user(user: dict) -> dict:
    return {
        "id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
        "organization": user["organization"],
        "role": user.get("role", "admin"),
    }


def storage_error() -> HTTPException:
    return HTTPException(status_code=503, detail="User storage is unavailable.")


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest):
    try:
        collection, _ = await user_store.get_storage()
        organization_id = str(uuid4())
        user = {
            "_id": str(uuid4()),
            "name": payload.name.strip(),
            "email": str(payload.email).lower(),
            "organization": payload.organization.strip(),
            "organization_id": organization_id,
            "role": "admin",
            "password_hash": hash_password(payload.password),
        }
        existing = await collection.find_one({"email": user["email"]})
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        await collection.insert_one(user)
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from exc
    except (StorageUnavailableError, PyMongoError) as exc:
        raise storage_error() from exc

    return {
        "access_token": create_access_token(user["_id"], organization_id),
        "token_type": "bearer",
        "user": public_user(user),
    }


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest):
    try:
        collection, _ = await user_store.get_storage()
        user = await collection.find_one({"email": str(payload.email).lower()})
    except (StorageUnavailableError, PyMongoError) as exc:
        raise storage_error() from exc

    password_hash = user.get("password_hash") if user else None
    if not isinstance(password_hash, str) or not verify_password(payload.password, password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    organization_id = user.get("organization_id")
    if not isinstance(organization_id, str):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    return {
        "access_token": create_access_token(str(user["_id"]), organization_id),
        "token_type": "bearer",
        "user": public_user(user),
    }


@router.get("/me", response_model=UserResponse)
async def me(user: dict = Depends(get_current_user)):
    return public_user(user)
