"""Durable, bounded queue for telemetry submissions."""

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any


class TelemetryQueue:
    def __init__(self, path: str | os.PathLike[str], max_records: int = 1000) -> None:
        if max_records < 1:
            raise ValueError("max_records must be at least one")
        self.path = Path(path)
        self.max_records = max_records
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._connect().close()
        try:
            os.chmod(self.path, 0o600)
        except (AttributeError, OSError):
            pass

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.path), timeout=30)
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS telemetry_queue (
                record_id TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        return connection

    def _record_id(self, payload: dict[str, Any]) -> str:
        timestamp = str(payload.get("timestamp") or "")
        device_id = str(payload.get("device_id") or "")
        return f"{device_id}|{timestamp}"

    def size(self) -> int:
        with self._lock:
            connection = self._connect()
            try:
                row = connection.execute("SELECT COUNT(*) FROM telemetry_queue").fetchone()
                return int(row[0])
            finally:
                connection.close()

    def enqueue(self, payload: dict[str, Any]) -> bool:
        record_id = self._record_id(payload)
        if not payload.get("device_id") or not payload.get("timestamp"):
            raise ValueError("Queued telemetry requires device_id and timestamp")
        with self._lock:
            connection = self._connect()
            try:
                existing = connection.execute(
                    "SELECT 1 FROM telemetry_queue WHERE record_id = ?", (record_id,)
                ).fetchone()
                if existing:
                    return False
                count = connection.execute("SELECT COUNT(*) FROM telemetry_queue").fetchone()[0]
                if count >= self.max_records:
                    connection.execute(
                        "DELETE FROM telemetry_queue WHERE record_id = "
                        "(SELECT record_id FROM telemetry_queue ORDER BY created_at ASC LIMIT 1)"
                    )
                connection.execute(
                    "INSERT INTO telemetry_queue(record_id,payload,created_at,attempts) "
                    "VALUES(?,?,?,0)",
                    (
                        record_id,
                        json.dumps(payload, separators=(",", ":")),
                        str(payload["timestamp"]),
                    ),
                )
                connection.commit()
            finally:
                connection.close()
        try:
            os.chmod(self.path, 0o600)
        except (AttributeError, OSError):
            pass
        return True

    def pending(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            connection = self._connect()
            try:
                rows = connection.execute(
                    "SELECT record_id,payload,attempts FROM telemetry_queue "
                    "ORDER BY created_at ASC LIMIT ?",
                    (limit,),
                ).fetchall()
            finally:
                connection.close()
        return [
            {"record_id": record_id, "payload": json.loads(payload), "attempts": attempts}
            for record_id, payload, attempts in rows
        ]

    def mark_attempt(self, record_id: str) -> None:
        with self._lock:
            connection = self._connect()
            try:
                connection.execute(
                    "UPDATE telemetry_queue SET attempts=attempts+1 WHERE record_id=?",
                    (record_id,),
                )
                connection.commit()
            finally:
                connection.close()

    def acknowledge(self, record_id: str) -> None:
        with self._lock:
            connection = self._connect()
            try:
                connection.execute(
                    "DELETE FROM telemetry_queue WHERE record_id=?", (record_id,)
                )
                connection.commit()
            finally:
                connection.close()
