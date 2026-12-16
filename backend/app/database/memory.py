from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from pymongo.errors import DuplicateKeyError


class MemoryStore:
    def __init__(self) -> None:
        self._collections: dict[str, list[dict[str, Any]]] = {}
        self._lock = Lock()

    def collection(self, name: str) -> "MemoryCollection":
        return MemoryCollection(self, name)

    def __getitem__(self, name: str) -> "MemoryCollection":
        return self.collection(name)


class MemoryCollection:
    def __init__(self, store: MemoryStore, name: str) -> None:
        self.store = store
        self.name = name

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        with self.store._lock:
            for document in self.store._collections.setdefault(self.name, []):
                if _matches(document, query):
                    return dict(document)
        return None

    def find(self, query: dict[str, Any] | None = None) -> "MemoryCursor":
        with self.store._lock:
            documents = [
                dict(document)
                for document in self.store._collections.setdefault(self.name, [])
                if _matches(document, query or {})
            ]
        return MemoryCursor(documents)

    async def insert_one(self, document: dict[str, Any]) -> Any:
        record = dict(document)
        record.setdefault("_id", str(uuid4()))
        record.setdefault("created_at", datetime.now(timezone.utc))
        with self.store._lock:
            collection = self.store._collections.setdefault(self.name, [])
            if self._is_duplicate(collection, record):
                raise DuplicateKeyError("Duplicate key in in-memory collection.")
            collection.append(record)
        return type("Result", (), {"inserted_id": record["_id"]})()

    async def update_one(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        upsert: bool = False,
    ) -> Any:
        with self.store._lock:
            collection = self.store._collections.setdefault(self.name, [])
            record = next((item for item in collection if _matches(item, query)), None)
            if record is None:
                if not upsert:
                    return type("Result", (), {"matched_count": 0, "modified_count": 0, "upserted_id": None})()
                record = {key: value for key, value in query.items() if not key.startswith("$")}
                record["_id"] = str(uuid4())
                collection.append(record)
            for key, value in update.get("$set", {}).items():
                record[key] = value
            for key, value in update.get("$inc", {}).items():
                record[key] = record.get(key, 0) + value
            return type(
                "Result",
                (),
                {
                    "matched_count": 1,
                    "modified_count": 1,
                    "upserted_id": None,
                },
            )()

    async def delete_one(self, query: dict[str, Any]) -> Any:
        with self.store._lock:
            collection = self.store._collections.setdefault(self.name, [])
            for index, record in enumerate(collection):
                if _matches(record, query):
                    del collection[index]
                    return type("Result", (), {"deleted_count": 1})()
        return type("Result", (), {"deleted_count": 0})()

    async def count_documents(self, query: dict[str, Any]) -> int:
        with self.store._lock:
            return sum(
                1
                for document in self.store._collections.setdefault(self.name, [])
                if _matches(document, query)
            )

    def _is_duplicate(self, collection: list[dict[str, Any]], record: dict[str, Any]) -> bool:
        unique_keys = {
            "users": [("email",)],
            "devices": [("organization_id", "device_id")],
            "energy_records": [("organization_id", "record_id")],
            "device_telemetry": [("record_id",)],
            "application_records": [("organization_id", "record_id")],
            "emission_factors": [("organization_id", "region", "effective_from")],
            "investigations": [("organization_id", "fingerprint")],
            "recommendations": [("organization_id", "recommendation_key")],
            "chat_conversations": [("organization_id", "conversation_id")],
            "simulations": [("organization_id", "simulation_id")],
            "sustainability_reports": [("organization_id", "report_id")],
        }.get(self.name, [("_id",)])
        return any(
            all(item.get(key) == record.get(key) for key in fields)
            for item in collection
            for fields in unique_keys
        )


class MemoryCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents

    def sort(self, key: str, direction: int = 1) -> "MemoryCursor":
        self.documents.sort(key=lambda item: item.get(key) or "", reverse=direction < 0)
        return self

    def skip(self, count: int) -> "MemoryCursor":
        self.documents = self.documents[max(count, 0):]
        return self

    def limit(self, count: int) -> "MemoryCursor":
        if count > 0:
            self.documents = self.documents[:count]
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        return self.documents if length is None else self.documents[:length]


def _matches(document: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, expected in query.items():
        actual = document.get(key)
        if isinstance(expected, dict):
            for operator, value in expected.items():
                if operator == "$in" and actual not in value:
                    return False
                if operator == "$gte" and (actual is None or actual < value):
                    return False
                if operator == "$gt" and (actual is None or actual <= value):
                    return False
                if operator == "$lte" and (actual is None or actual > value):
                    return False
                if operator == "$lt" and (actual is None or actual >= value):
                    return False
        elif actual != expected:
            return False
    return True

memory_db = MemoryStore()
