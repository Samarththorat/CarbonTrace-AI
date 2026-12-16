from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import PyMongoError

from app.api.analytics import organization_records
from app.api.dependencies import get_current_user
from app.api.storage import collection_for_api
from app.config import settings
from app.schemas.optimization import AssistantChatRequest
from app.services.chatbot_service import (
    answer_from_organization_data,
    build_chat_context,
)
from app.services.gemini_service import (
    GeminiServiceError,
    generate_grounded_answer,
    provider_status,
)
from app.services.green_score_service import calculate_green_score


router = APIRouter(prefix="/assistant", tags=["CarbonTrace AI Assistant"])
MAX_CHAT_MESSAGES = 40


@router.get("/provider-status")
async def get_assistant_provider_status(user: dict = Depends(get_current_user)):
    return provider_status(
        settings.gemini_api_key,
        settings.gemini_data_sharing_enabled,
        settings.gemini_model,
    )


def _public_conversation(record: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.items()
        if key not in {"_id", "organization_id", "user_id"}
    }


@router.get("/conversations")
async def list_conversations(user: dict = Depends(get_current_user)):
    collection = await collection_for_api("chat_conversations")
    try:
        cursor = collection.find(
            {
                "organization_id": user["organization_id"],
                "user_id": str(user["_id"]),
            }
        ).sort("updated_at", -1).limit(100)
        records = await cursor.to_list(length=100)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Chat history is unavailable.") from exc
    return {
        "conversations": [
            {
                "conversation_id": record["conversation_id"],
                "title": record.get("title", "CarbonTrace AI Assistant"),
                "created_at": record.get("created_at"),
                "updated_at": record.get("updated_at"),
                "message_count": len(record.get("messages") or []),
            }
            for record in records
        ]
    }


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    user: dict = Depends(get_current_user),
):
    collection = await collection_for_api("chat_conversations")
    try:
        record = await collection.find_one(
            {
                "organization_id": user["organization_id"],
                "user_id": str(user["_id"]),
                "conversation_id": conversation_id,
            }
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Chat history is unavailable.") from exc
    if record is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return _public_conversation(record)


@router.post("/chat")
async def chat_with_assistant(
    payload: AssistantChatRequest,
    user: dict = Depends(get_current_user),
):
    organization_id = user["organization_id"]
    user_id = str(user["_id"])
    conversations = await collection_for_api("chat_conversations")
    conversation_id = payload.conversation_id or str(uuid4())
    query = {
        "organization_id": organization_id,
        "user_id": user_id,
        "conversation_id": conversation_id,
    }
    try:
        conversation = await conversations.find_one(query) if payload.conversation_id else None
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Chat history is unavailable.") from exc
    if payload.conversation_id and conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    existing_messages = list((conversation or {}).get("messages") or [])

    energy = await organization_records("energy_records", organization_id, None, None)
    applications = await organization_records("application_records", organization_id, None, None)
    investigations_collection = await collection_for_api("investigations")
    recommendations_collection = await collection_for_api("recommendations")
    devices_collection = await collection_for_api("devices")
    try:
        investigations = await investigations_collection.find(
            {"organization_id": organization_id}
        ).to_list(length=5000)
        recommendations = await recommendations_collection.find(
            {"organization_id": organization_id}
        ).to_list(length=5000)
        devices = await devices_collection.find(
            {"organization_id": organization_id}
        ).to_list(length=5000)
        factors = []
        if payload.region:
            factors_collection = await collection_for_api("emission_factors")
            factors = await factors_collection.find(
                {"organization_id": organization_id, "region": payload.region}
            ).to_list(length=500)
        telemetry = await organization_records(
            "device_telemetry", organization_id, None, None
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Assistant organization data is unavailable.") from exc

    score = calculate_green_score(
        energy,
        telemetry,
        devices,
        recommendations,
        factors,
        payload.region,
    )
    context = build_chat_context(
        energy,
        applications,
        investigations,
        recommendations,
        score,
        factors,
        payload.region,
    )
    local_answer = answer_from_organization_data(payload.message, context)
    if local_answer is not None:
        answer = local_answer["answer"]
        sources = local_answer["sources"]
        provider = "organization_data"
    else:
        history = [
            {"role": item.get("role", "user"), "content": item.get("content", "")}
            for item in existing_messages[-8:]
        ]
        try:
            answer = await generate_grounded_answer(
                payload.message,
                context["shareable_facts"],
                history,
                api_key=settings.gemini_api_key,
                model=settings.gemini_model,
                data_sharing_enabled=settings.gemini_data_sharing_enabled,
            )
        except GeminiServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        sources = context["sources"]
        provider = "gemini"

    now = datetime.now(timezone.utc)
    new_messages = existing_messages + [
        {
            "role": "user",
            "content": payload.message,
            "created_at": now,
        },
        {
            "role": "assistant",
            "content": answer,
            "sources": sources,
            "provider": provider,
            "created_at": now,
        },
    ]
    record = {
        **query,
        "title": (conversation or {}).get("title") or payload.message[:100],
        "messages": new_messages[-MAX_CHAT_MESSAGES:],
        "created_at": (conversation or {}).get("created_at") or now,
        "updated_at": now,
    }
    try:
        await conversations.update_one(query, {"$set": record}, upsert=True)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Chat answer could not be saved.") from exc
    return {
        "conversation_id": conversation_id,
        "answer": answer,
        "sources": sources,
        "provider": provider,
        "created_at": now,
    }
