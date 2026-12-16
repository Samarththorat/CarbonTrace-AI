import hashlib
import zipfile
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.api.dependencies import get_current_user
from app.api.storage import collection_for_api
from app.config import settings
from app.database.users import StorageUnavailableError
from app.schemas.imports import ConfirmRequest, PreviewRequest, ValidateRequest
from app.services.import_processor import detect_mapping, get_sheet_names, read_sheet, standardize_dataframe
from xlrd.biffh import XLRDError


router = APIRouter(prefix="/uploads", tags=["Data import"])
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def validate_file_signature(filename: str, content: bytes) -> None:
    suffix = "." + filename.rsplit(".", 1)[-1].lower()
    if suffix == ".csv":
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=422, detail="CSV must be UTF-8 encoded.") from exc
        return
    if suffix in {".xlsx"}:
        if not content.startswith(b"PK\x03\x04") and not content.startswith(b"PK\x05\x06"):
            raise HTTPException(status_code=422, detail="The XLSX file signature is invalid.")
        return
    if suffix == ".xls":
        if not content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            raise HTTPException(status_code=422, detail="The XLS file signature is invalid.")


async def collection(name: str):
    return await collection_for_api(name)


async def load_upload(upload_id: str, organization_id: str) -> dict[str, Any]:
    uploads = await collection("uploaded_files")
    try:
        upload = await uploads.find_one({"_id": upload_id, "organization_id": organization_id})
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Upload storage is unavailable.") from exc
    if upload is None:
        raise HTTPException(status_code=404, detail="Upload not found.")
    return upload


def public_upload(upload: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in upload.items() if key != "content"}


def decode_frame(upload: dict[str, Any], sheet_name: str | None) -> pd.DataFrame:
    try:
        frame = read_sheet(
            upload["filename"],
            upload["content"],
            sheet_name,
            settings.max_import_rows,
        )
    except (
        ValueError, KeyError, ImportError, OSError, UnicodeDecodeError,
        zipfile.BadZipFile, XLRDError, pd.errors.ParserError,
    ) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if len(frame) > settings.max_import_rows:
        raise HTTPException(
            status_code=413,
            detail=f"Import exceeds the {settings.max_import_rows} row limit.",
        )
    return frame


async def existing_record_ids(organization_id: str, record_ids: list[str]) -> set[str]:
    if not record_ids:
        return set()
    records = await collection("energy_records")
    existing: set[str] = set()
    try:
        for offset in range(0, len(record_ids), 500):
            cursor = records.find(
                {
                    "organization_id": organization_id,
                    "record_id": {"$in": record_ids[offset:offset + 500]},
                }
            )
            matches = await cursor.to_list(length=500)
            existing.update(record["record_id"] for record in matches)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Energy records are unavailable.") from exc
    return existing


async def validated_rows(
    upload: dict[str, Any],
    organization_id: str,
    sheet_name: str | None,
    mapping: dict[str, str] | None,
    measurement_type_default: str,
) -> tuple[dict[str, Any], dict[str, str], set[str]]:
    frame = decode_frame(upload, sheet_name)
    resolved_mapping = mapping or detect_mapping([str(column) for column in frame.columns])
    result = standardize_dataframe(
        frame,
        resolved_mapping,
        organization_id,
        upload["_id"],
        measurement_type_default,
    )
    existing = await existing_record_ids(
        organization_id,
        [record["record_id"] for record in result["records"]],
    )
    result["existing_duplicate_count"] = len(existing)
    result["duplicate_count"] += len(existing)
    result["importable_count"] = len(result["records"]) - len(existing)
    result["valid_count"] = len(result["records"])
    result["quality_score"] = round(
        100 * result["valid_count"] / result["row_count"], 1
    ) if result["row_count"] else 0
    result["mapping"] = resolved_mapping
    result["sheet_name"] = sheet_name or (upload.get("sheet_names") or ["CSV"])[0]
    return result, resolved_mapping, existing


@router.post("", status_code=201)
async def upload_file(
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
):
    filename = (file.filename or "").strip()
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Upload a CSV, XLSX, or XLS file.")
    content = await file.read(settings.max_upload_size_bytes + 1)
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {settings.max_upload_size_bytes // (1024 * 1024)} MB limit.",
        )
    validate_file_signature(filename, content)
    upload_id = str(uuid4())
    try:
        sheets = get_sheet_names(filename, content)
    except (
        ValueError, ImportError, OSError, UnicodeDecodeError,
        zipfile.BadZipFile, XLRDError, pd.errors.ParserError,
    ) as exc:
        raise HTTPException(status_code=422, detail="The spreadsheet could not be opened.") from exc
    if not sheets:
        raise HTTPException(status_code=422, detail="The workbook has no worksheets.")

    record = {
        "_id": upload_id,
        "organization_id": user["organization_id"],
        "uploaded_by": str(user["_id"]),
        "filename": filename,
        "extension": suffix,
        "size_bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "sheet_names": sheets,
        "status": "staged",
        "content": content,
        "created_at": datetime.now(timezone.utc),
    }
    uploads = await collection("uploaded_files")
    try:
        await uploads.insert_one(record)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Upload could not be stored.") from exc
    return {
        "upload_id": upload_id,
        "filename": filename,
        "size_bytes": len(content),
        "sheet_names": sheets,
        "status": "staged",
    }


@router.get("")
async def list_uploads(user: dict = Depends(get_current_user)):
    uploads = await collection("uploaded_files")
    try:
        cursor = uploads.find({"organization_id": user["organization_id"]}).sort("created_at", -1).limit(100)
        results = await cursor.to_list(length=100)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Upload storage is unavailable.") from exc
    return {"uploads": [public_upload(upload) for upload in results]}


@router.get("/{upload_id}")
async def get_upload(upload_id: str, user: dict = Depends(get_current_user)):
    return public_upload(await load_upload(upload_id, user["organization_id"]))


@router.post("/{upload_id}/preview")
async def preview_upload(
    upload_id: str,
    payload: PreviewRequest,
    user: dict = Depends(get_current_user),
):
    upload = await load_upload(upload_id, user["organization_id"])
    frame = decode_frame(upload, payload.sheet_name)
    preview_frame = frame.head(payload.limit).astype(object).where(pd.notna(frame.head(payload.limit)), None)
    preview_rows = [
        {
            str(key): value.isoformat() if hasattr(value, "isoformat") else value
            for key, value in row.items()
        }
        for row in preview_frame.to_dict(orient="records")
    ]
    return {
        "upload_id": upload_id,
        "sheet_names": upload["sheet_names"],
        "sheet_name": payload.sheet_name or upload["sheet_names"][0],
        "columns": [str(column) for column in frame.columns],
        "detected_mapping": detect_mapping([str(column) for column in frame.columns]),
        "row_count": len(frame),
        "preview": preview_rows,
    }


@router.post("/{upload_id}/validate")
async def validate_upload(
    upload_id: str,
    payload: ValidateRequest,
    user: dict = Depends(get_current_user),
):
    upload = await load_upload(upload_id, user["organization_id"])
    try:
        result, mapping, _ = await validated_rows(
            upload,
            user["organization_id"],
            payload.sheet_name,
            payload.mapping,
            payload.measurement_type_default,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    validation = {
        key: value
        for key, value in result.items()
        if key != "records"
    }
    uploads = await collection("uploaded_files")
    try:
        await uploads.update_one(
            {"_id": upload_id, "organization_id": user["organization_id"]},
            {
                "$set": {
                    "status": "validated",
                    "validation": validation,
                    "mapping": mapping,
                    "selected_sheet": result["sheet_name"],
                    "measurement_type_default": payload.measurement_type_default,
                }
            },
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Validation results could not be stored.") from exc
    return validation


@router.post("/{upload_id}/confirm")
async def confirm_upload(
    upload_id: str,
    payload: ConfirmRequest,
    user: dict = Depends(get_current_user),
):
    organization_id = user["organization_id"]
    upload = await load_upload(upload_id, organization_id)
    histories = await collection("import_history")
    if upload.get("status") == "confirmed":
        try:
            history = await histories.find_one(
                {"organization_id": organization_id, "upload_id": upload_id}
            )
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Import history is unavailable.") from exc
        return (
            {key: value for key, value in history.items() if key != "_id"}
            if history
            else {"upload_id": upload_id, "status": "confirmed"}
        )
    if upload.get("status") != "validated":
        raise HTTPException(status_code=409, detail="Validate this upload before confirming it.")

    uploads = await collection("uploaded_files")
    try:
        claim = await uploads.update_one(
            {"_id": upload_id, "organization_id": organization_id, "status": "validated"},
            {"$set": {"status": "processing"}},
        )
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Upload could not be claimed for import.") from exc
    if claim.matched_count != 1:
        raise HTTPException(status_code=409, detail="This upload is already being confirmed.")

    try:
        try:
            validation, _, existing = await validated_rows(
                upload,
                organization_id,
                upload.get("selected_sheet"),
                upload.get("mapping"),
                upload.get("measurement_type_default", "unclassified"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if validation["error_count"] and not payload.allow_partial:
            await uploads.update_one(
                {"_id": upload_id, "organization_id": organization_id},
                {"$set": {"status": "validated"}},
            )
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Validation contains invalid rows. Confirm with allow_partial=true to import valid rows only.",
                    "validation": {key: value for key, value in validation.items() if key != "records"},
                },
            )

        records = [
            record for record in validation["records"]
            if record["record_id"] not in existing
        ]
        energies = await collection("energy_records")
        applications = await collection("application_records")
        inserted = 0
        duplicate_races = 0
        for record in records:
            try:
                await energies.insert_one(record)
                inserted += 1
            except DuplicateKeyError:
                duplicate_races += 1
            if record.get("application_name"):
                try:
                    await applications.insert_one(record)
                except DuplicateKeyError:
                    pass

        summary = {
            "upload_id": upload_id,
            "organization_id": organization_id,
            "filename": upload["filename"],
            "status": "confirmed",
            "imported_count": inserted,
            "invalid_count": validation["error_count"],
            "duplicate_count": validation["duplicate_count"] + duplicate_races,
            "measurement_types": sorted({record["measurement_type"] for record in records}),
            "created_at": datetime.now(timezone.utc),
        }
        await histories.update_one(
            {"organization_id": organization_id, "upload_id": upload_id},
            {"$set": summary},
            upsert=True,
        )
        await uploads.update_one(
            {"_id": upload_id, "organization_id": organization_id},
            {"$set": {"status": "confirmed", "import_summary": summary}},
        )
        return summary
    except HTTPException:
        raise
    except (StorageUnavailableError, PyMongoError) as exc:
        await uploads.update_one(
            {"_id": upload_id, "organization_id": organization_id},
            {"$set": {"status": "validated"}},
        )
        raise HTTPException(status_code=503, detail="Import could not be persisted.") from exc


@router.get("/history/list")
async def list_import_history(user: dict = Depends(get_current_user)):
    histories = await collection("import_history")
    try:
        cursor = histories.find({"organization_id": user["organization_id"]}).sort("created_at", -1).limit(100)
        records = await cursor.to_list(length=100)
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="Import history is unavailable.") from exc
    return {
        "imports": [
            {key: value for key, value in record.items() if key != "_id"}
            for record in records
        ]
    }
