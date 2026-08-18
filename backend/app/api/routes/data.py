"""/api/data - bulk upload and the data-quality module (spec sections 17 & 18)."""

from __future__ import annotations

import io
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import (
    APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status,
)
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.deps import require_permissions, write_audit
from app.config import BACKEND_DIR, settings
from app.database.session import get_db
from app.models.entities import (
    ContactState, Customer, DataQualityReport, DataUpload, User,
)
from app.tasks import process_bulk_upload
from app.ml.predictor import get_predictor
from app.api.routes.predict import _persist
from app.services.phone_identity import mask_phone, normalize_phone, phone_lookup_hash
from ml.preprocessing.validation import (
    CUMULATIVE_VALID_RANGES,
    clean_dataset,
    profile_dataset,
)

router = APIRouter(prefix="/data", tags=["data"])

UPLOAD_DIR = BACKEND_DIR / "storage" / "uploads"
RESULT_DIR = BACKEND_DIR / "storage" / "results"
for _d in (UPLOAD_DIR, RESULT_DIR):
    _d.mkdir(parents=True, exist_ok=True)


_IDENTITY_FIELDS = (
    "account_length", "area_code", "international_plan", "voice_mail_plan",
    "vmail_message", "day_mins", "day_calls", "eve_mins", "eve_calls",
    "night_mins", "night_calls", "intl_mins", "intl_calls", "custserv_calls",
    "day_charge", "eve_charge", "night_charge", "intl_charge",
)

# Raw CDR counters are cumulative for an existing phone number.  Keep these
# names in one place so duplicate rows inside an upload and rows already in the
# database follow exactly the same business rule.
ADDITIVE_CUSTOMER_FIELDS = (
    "day_mins", "day_calls", "day_charge",
    "eve_mins", "eve_calls", "eve_charge",
    "night_mins", "night_calls", "night_charge",
    "intl_mins", "intl_calls", "intl_charge", "custserv_calls",
)

LATEST_CUSTOMER_FIELDS = (
    "account_length", "area_code", "international_plan", "voice_mail_plan",
    "vmail_message", "churn",
)


def _identity_fingerprint(row: object) -> str:
    """Create the same identity fingerprint for a CSV row or ORM customer."""
    values = []
    for field in _IDENTITY_FIELDS:
        value = row.get(field, "") if isinstance(row, pd.Series) else getattr(row, field, "")
        if pd.isna(value):
            normalized = ""
        else:
            try:
                number = float(value)
                normalized = str(int(number)) if number.is_integer() else format(number, ".12g")
            except (TypeError, ValueError):
                normalized = str(value).strip()
        values.append(f"{field}={normalized}")
    phone_value = (row.get("phone_number", "") if isinstance(row, pd.Series)
                   else getattr(row, "phone_masked", ""))
    phone_digits = "".join(character for character in str(phone_value) if character.isdigit())
    values.append(f"phone_suffix={phone_digits[-4:]}")
    return "|".join(values)


_CUST_ID_PATTERN = re.compile(r"^CUST(\d+)$", re.IGNORECASE)


def _next_customer_ids(db: Session, count: int, reserved_ids: set[str] | None = None) -> list[str]:
    """Allocate the next CUST00001-style IDs after the current database max."""
    highest = 0
    for (customer_id,) in db.query(Customer.customer_id).all():
        match = _CUST_ID_PATTERN.fullmatch(customer_id or "")
        if match:
            highest = max(highest, int(match.group(1)))
    for customer_id in reserved_ids or set():
        match = _CUST_ID_PATTERN.fullmatch(customer_id)
        if match:
            highest = max(highest, int(match.group(1)))
    return [f"CUST{number:05d}" for number in range(highest + 1, highest + count + 1)]


def _prepare_customer_ids(frame: pd.DataFrame, db: Session) -> tuple[pd.DataFrame, int, int, int]:
    """Resolve every row by its phone hash, then allocate CUST IDs if needed."""
    prepared = frame.copy()
    if "phone_number" not in prepared.columns:
        raise ValueError("Phone Number is required for bulk upload upserts.")
    # Canonical digits-only strings ensure whitespace, punctuation and numeric
    # CSV inference cannot create multiple identities for the same phone.
    prepared["phone_number"] = (
        prepared["phone_number"].astype(str).str.strip().map(normalize_phone)
    )
    prepared["_phone_lookup_hash"] = prepared["phone_number"].map(phone_lookup_hash)

    before = len(prepared)
    # A file may contain several CDR rows for one phone.  Sum its usage fields
    # and retain the final state fields instead of silently discarding all but
    # the last row.
    if prepared["phone_number"].duplicated().any():
        rows = []
        for _, group in prepared.groupby("phone_number", sort=False):
            combined = group.iloc[-1].copy()
            for field in ADDITIVE_CUSTOMER_FIELDS:
                if field in group.columns:
                    combined[field] = pd.to_numeric(
                        group[field], errors="coerce").fillna(0).sum()
            rows.append(combined)
        prepared = pd.DataFrame(rows).reset_index(drop=True)
    duplicate_phone_rows = before - len(prepared)

    if "customer_id" not in prepared.columns:
        prepared["customer_id"] = None

    ids = prepared["customer_id"].map(
        lambda value: "" if pd.isna(value) else str(value).strip())
    missing = ids.eq("") | ids.str.lower().eq("nan")
    normalized_phones = prepared["phone_number"].tolist()
    lookup_hashes = prepared["_phone_lookup_hash"].tolist()
    matched_customers = db.query(Customer).filter(
        (Customer.phone_number.in_(normalized_phones))
        | (Customer.phone_lookup_hash.in_(lookup_hashes))
    ).all()
    existing_by_phone = {
        key: customer.customer_id
        for customer in matched_customers
        for key in (customer.phone_number, customer.phone_lookup_hash)
        if key
    }
    existing_ids = {customer_id for (customer_id,) in db.query(Customer.customer_id).all()}
    matched_existing = 0
    sequential_ids_assigned = 0
    unresolved_indexes: list[int] = []
    for index, row in prepared.iterrows():
        phone_match = (existing_by_phone.get(row["phone_number"])
                       or existing_by_phone.get(row["_phone_lookup_hash"]))
        supplied_id = ids.loc[index]
        if phone_match:
            ids.loc[index] = phone_match
            matched_existing += 1
        elif supplied_id and supplied_id in existing_ids:
            # A supplied existing CUST ID is also an allowed upsert key.
            matched_existing += 1
        elif not supplied_id:
            unresolved_indexes.append(index)

    reserved_ids = set(ids[ids.ne("")].tolist())
    for index, customer_id in zip(
        unresolved_indexes, _next_customer_ids(db, len(unresolved_indexes), reserved_ids),
    ):
        ids.loc[index] = customer_id
    sequential_ids_assigned = len(unresolved_indexes)
    prepared["customer_id"] = ids
    return prepared.reset_index(drop=True), sequential_ids_assigned, duplicate_phone_rows, matched_existing


def _merge_existing_customer_totals(
    frame: pd.DataFrame, db: Session,
) -> tuple[pd.DataFrame, dict[str, Customer]]:
    """
    Add stored raw counters to the incoming counters for matched customers.

    ``SELECT ... FOR UPDATE`` prevents concurrent uploads from reading the same
    old totals and losing one batch's increment on MySQL.  Derived columns are
    intentionally not copied here; ``predictor.prepare`` recomputes them from
    the cumulative raw values after this function returns.
    """
    customer_ids = frame["customer_id"].astype(str).tolist()
    query = db.query(Customer).filter(Customer.customer_id.in_(customer_ids))
    if db.bind is not None and db.bind.dialect.name != "sqlite":
        query = query.with_for_update()
    existing = {customer.customer_id: customer for customer in query.all()}

    cumulative = frame.copy()
    # Use a stable numeric dtype before adding stored floats (for example a
    # charge of 8.50) to CSV columns that Pandas may have inferred as integers.
    for field in ADDITIVE_CUSTOMER_FIELDS:
        if field in cumulative.columns:
            cumulative[field] = pd.to_numeric(
                cumulative[field], errors="coerce").fillna(0).astype(float)
    for index, row in cumulative.iterrows():
        customer = existing.get(str(row["customer_id"]))
        if customer is None:
            continue
        for field in ADDITIVE_CUSTOMER_FIELDS:
            incoming = row.get(field, 0)
            incoming_value = 0 if pd.isna(incoming) else incoming
            cumulative.at[index, field] = (getattr(customer, field, 0) or 0) + incoming_value
        # The last CSV state is already present in the row.  Only overwrite a
        # stored state when the upload actually supplied a value.
        for field in LATEST_CUSTOMER_FIELDS:
            if field not in cumulative.columns or pd.isna(row.get(field)):
                cumulative.at[index, field] = getattr(customer, field, 0) or 0

    return cumulative, existing


def _read_upload(file: UploadFile, content: bytes) -> pd.DataFrame:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in settings.allowed_extensions:
        raise HTTPException(
            status_code=415,
            detail=(f"Unsupported file type '{suffix or 'unknown'}'. "
                    f"Allowed: {', '.join(sorted(settings.allowed_extensions))}"))
    try:
        if suffix == ".csv":
            return pd.read_csv(io.BytesIO(content))
        return pd.read_excel(io.BytesIO(content), engine="openpyxl")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=422,
                            detail=f"Could not parse the file: {exc}") from exc


@router.post("/upload/preview")
async def preview_upload(file: UploadFile = File(...),
                         _: User = Depends(require_permissions("upload:data"))):
    """
    Validate columns, detect missing values and duplicates, and show a preview
    BEFORE anything is scored or written (spec section 17).
    """
    content = await file.read()
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {settings.MAX_UPLOAD_MB} MB limit.")

    df = _read_upload(file, content)
    quality = profile_dataset(df)
    preview = df.head(10).where(pd.notna(df.head(10)), None).to_dict(orient="records")

    token = uuid.uuid4().hex
    (UPLOAD_DIR / f"{token}{Path(file.filename or '.csv').suffix.lower()}").write_bytes(content)

    return {
        "upload_token": token,
        "filename": file.filename,
        "quality": quality,
        "columns": list(df.columns),
        "preview": preview,
        "can_proceed": quality["schema_ok"],
    }


@router.post("/upload/process")
def process_upload(upload_token: str = Query(...), persist: bool = Query(False),
                   request: Request = None, db: Session = Depends(get_db),
                   user: User = Depends(require_permissions("upload:data"))):
    """Run the model over a previewed file and store the summary + results."""
    matches = list(UPLOAD_DIR.glob(f"{upload_token}.*"))
    if not matches:
        raise HTTPException(status_code=404,
                            detail="Upload session expired. Please upload the file again.")
    path = matches[0]

    predictor = get_predictor()
    if not predictor.ready:
        raise HTTPException(status_code=503,
                            detail=predictor.load_error or "Model is not loaded.")

    raw = pd.read_csv(path) if path.suffix == ".csv" else pd.read_excel(path, engine="openpyxl")
    quality = profile_dataset(raw)
    if not quality["schema_ok"]:
        raise HTTPException(
            status_code=422,
            detail=f"Missing required columns: {', '.join(quality['missing_columns'])}")

    clean, clean_summary = clean_dataset(raw)
    invalid_rows = quality["total_records"] - quality["valid_records"]

    try:
        frame, sequential_ids_assigned, duplicate_phone_rows, matched_existing_ids = \
            _prepare_customer_ids(clean, db)
        frame, existing_customers = _merge_existing_customer_totals(frame, db)
        # Re-run the shared train/serve feature pipeline only after cumulative
        # raw totals have been produced.  This recalculates Total Mins/Calls/
        # Charge and all safe division ratios before LightGBM predict_proba.
        frame = predictor.prepare(frame)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    results = predictor.predict_frame(frame, with_explanations=True, top_n=3)

    # Persist every scored row into the operational dataset. Customer IDs are
    # upserted; each run supersedes the current prediction audit row.
    customer_ids = [str(r["customer_id"]) for r in results]
    existing_states = {
        s.customer_id: s for s in db.query(ContactState)
        .filter(ContactState.customer_id.in_(customer_ids)).all()
    }
    customer_fields = (
        "account_length", "area_code", "international_plan", "voice_mail_plan",
        "vmail_message", "day_mins", "day_calls", "day_charge", "eve_mins",
        "eve_calls", "eve_charge", "night_mins", "night_calls", "night_charge",
        "intl_mins", "intl_calls", "intl_charge", "custserv_calls", "total_mins",
        "total_calls", "total_charge", "avg_mins_per_call", "intl_usage_ratio",
        "service_call_ratio", "churn", "segment",
    )
    inserted, updated = 0, 0
    for index, result in enumerate(results):
        customer_id = str(result["customer_id"])
        customer = existing_customers.get(customer_id)
        source_row = frame.iloc[index]
        phone = source_row["phone_number"]
        if customer is None:
            customer = Customer(customer_id=customer_id, phone_number=phone,
                                phone_masked=mask_phone(phone),
                                phone_lookup_hash=source_row["_phone_lookup_hash"],
                                upload_batch_id=upload_token, upload_date=datetime.now(timezone.utc))
            db.add(customer)
            inserted += 1
        else:
            customer.upload_batch_id, customer.upload_date = upload_token, datetime.now(timezone.utc)
            customer.phone_number = phone
            customer.phone_masked = mask_phone(phone)
            customer.phone_lookup_hash = source_row["_phone_lookup_hash"]
            updated += 1
        for field in customer_fields:
            if field in source_row and pd.notna(source_row[field]):
                setattr(customer, field, source_row[field].item() if hasattr(source_row[field], "item") else source_row[field])
        _persist(db, result, user.id, source="bulk")
        if customer_id not in existing_states:
            db.add(ContactState(customer_id=customer_id, outreach_status="PENDING"))

    # Make newly-added customers visible to the count and ensure the foreign-key
    # rows below are written as one transaction.
    db.flush()

    out = pd.DataFrame([{
        "customer_id": r["customer_id"], "prediction": r["prediction"],
        "upsell_probability": r["probability"], "confidence": r["confidence"],
        "opportunity_score": r["opportunity_score"], "priority": r["priority"],
        "rule_upsell_category": r["rule_upsell_category"],
        "retention_status": r["retention_status"],
        "recommended_offer": r["recommended_offer"],
        "recommended_action": r["recommended_action"],
        "top_reason": (r["top_factors"][0]["explanation"] if r["top_factors"] else ""),
    } for r in results])

    result_name = f"predictions_{upload_token}.csv"
    out.to_csv(RESULT_DIR / result_name, index=False)

    predicted_upsell = int((out["prediction"] == "Upsell").sum())
    high = int((out["priority"] == "High").sum())
    medium = int((out["priority"] == "Medium").sum())

    upload = DataUpload(filename=path.name, uploaded_by=user.id,
                        rows_uploaded=quality["total_records"],
                        valid_rows=quality["valid_records"], invalid_rows=invalid_rows,
                        duplicates=clean_summary["duplicates_removed"] + duplicate_phone_rows,
                        predicted_upsell=predicted_upsell,
                        predicted_non_upsell=len(out) - predicted_upsell,
                        high_opportunities=high, medium_opportunities=medium,
                        status="completed", result_file=result_name)
    db.add(upload)
    db.flush()
    db.add(DataQualityReport(upload_id=upload.id, source=path.name,
        total_records=quality["total_records"], valid_records=quality["valid_records"],
        duplicate_records=quality["duplicate_rows"], missing_values=quality["missing_values"],
        invalid_values=quality["invalid_values"], quality_score=quality["quality_score"], details=quality))
    write_audit(db, user, "bulk_upload", "data_upload", str(upload.id),
        {"rows": quality["total_records"], "high": high, "persist": persist},
        ip=request.client.host if request and request.client else "", commit=False)
    db.commit()
    return {"upload_id": upload.id,
        "status": "success", "inserted_records": inserted, "updated_records": updated,
        "sequential_customer_ids_assigned": sequential_ids_assigned,
        "matched_existing_by_phone": matched_existing_ids,
        "duplicate_phone_rows_skipped": duplicate_phone_rows,
        "duplicate_phone_rows_aggregated": duplicate_phone_rows,
        "total_dataset_count": db.query(func.count(Customer.id)).scalar() or 0,
        "summary": {"rows_uploaded": quality["total_records"], "valid_rows": quality["valid_records"],
            "invalid_rows": invalid_rows, "duplicates": clean_summary["duplicates_removed"],
            "predicted_upsell": predicted_upsell, "predicted_non_upsell": len(out) - predicted_upsell,
            "high_opportunities": high, "medium_opportunities": medium,
            "quality_score": quality["quality_score"]},
        "quality": quality, "results_preview": out.head(25).to_dict(orient="records"),
        "download_url": f"/api/data/results/{result_name}"}


@router.post("/upload/process/async", status_code=status.HTTP_202_ACCEPTED)
async def queue_upload_process(upload_token: str = Query(...), db: Session = Depends(get_db),
                               user: User = Depends(require_permissions("upload:data"))):
    """Return immediately; the Celery worker performs LightGBM and SHAP work."""
    matches = list(UPLOAD_DIR.glob(f"{upload_token}.*"))
    if not matches:
        raise HTTPException(status_code=404, detail="Upload session expired. Please upload the file again.")
    upload = DataUpload(filename=matches[0].name, uploaded_by=user.id, status="queued")
    db.add(upload)
    db.flush()
    db.commit()
    try:
        task = process_bulk_upload.delay(upload.id, str(matches[0]))
    except Exception as exc:
        upload.status, upload.failure_reason = "failed", "Background processing is unavailable."
        db.commit()
        raise HTTPException(status_code=503, detail=upload.failure_reason) from exc
    upload.celery_task_id = task.id
    db.commit()
    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={
        "upload_id": upload.id, "task_id": task.id, "status": "queued",
        "status_url": f"/api/data/upload/{upload.id}",
    })


@router.get("/upload/{upload_id}")
async def upload_status(upload_id: int, db: Session = Depends(get_db),
                        _: User = Depends(require_permissions("upload:data"))):
    """Lightweight task-status endpoint for web and mobile polling clients."""
    upload = db.get(DataUpload, upload_id)
    if upload is None:
        raise HTTPException(status_code=404, detail="Upload not found.")
    payload = {"upload_id": upload.id, "task_id": upload.celery_task_id,
               "status": upload.status, "created_at": upload.created_at,
               "completed_at": upload.completed_at}
    if upload.status == "completed":
        payload.update(summary=upload.result_summary, results_preview=upload.result_preview,
                       download_url=f"/api/data/results/{upload.result_file}")
    elif upload.status == "failed":
        payload["detail"] = "Bulk processing failed. Please upload the file again."
    return payload


@router.get("/results/{filename}")
def download_results(filename: str,
                     _: User = Depends(require_permissions("upload:data"))):
    # Reject any path component so a crafted name cannot escape the directory.
    if Path(filename).name != filename:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    path = (RESULT_DIR / filename).resolve()
    if not path.is_file() or RESULT_DIR.resolve() not in path.parents:
        raise HTTPException(status_code=404, detail="Result file not found.")
    return FileResponse(path, media_type="text/csv", filename=filename)


@router.get("/quality")
def data_quality(db: Session = Depends(get_db),
                 _: User = Depends(require_permissions("quality:view"))):
    """Live quality profile of the customer table plus the upload history."""
    rows = db.query(Customer).all()
    if not rows:
        return {"live": None, "history": [], "uploads": []}

    frame = pd.DataFrame([{
        "Account Length": c.account_length, "VMail Message": c.vmail_message,
        "Day Mins": c.day_mins, "Day Calls": c.day_calls, "Day Charge": c.day_charge,
        "Eve Mins": c.eve_mins, "Eve Calls": c.eve_calls, "Eve Charge": c.eve_charge,
        "Night Mins": c.night_mins, "Night Calls": c.night_calls,
        "Night Charge": c.night_charge,
        "Intl Mins": c.intl_mins, "Intl Calls": c.intl_calls,
        "Intl Charge": c.intl_charge, "CustServ Calls": c.custserv_calls,
        "Area Code": c.area_code, "International Plan": c.international_plan,
        "Voice Mail Plan": c.voice_mail_plan, "customer_id": c.customer_id,
    } for c in rows])

    # Stored usage is cumulative across uploads, so validate it as cumulative
    # data. Upload previews still use the stricter per-file VALID_RANGES.
    live = profile_dataset(frame, valid_ranges=CUMULATIVE_VALID_RANGES)
    history = (db.query(DataQualityReport)
               .order_by(DataQualityReport.created_at.desc()).limit(10).all())
    uploads = db.query(DataUpload).order_by(DataUpload.created_at.desc()).limit(10).all()

    return {
        "live": live,
        "history": [
            {"id": h.id, "source": h.source, "total_records": h.total_records,
             "valid_records": h.valid_records, "duplicate_records": h.duplicate_records,
             "missing_values": h.missing_values, "invalid_values": h.invalid_values,
             "quality_score": h.quality_score, "created_at": h.created_at}
            for h in history
        ],
        "uploads": [
            {"id": u.id, "filename": u.filename, "rows_uploaded": u.rows_uploaded,
             "valid_rows": u.valid_rows, "invalid_rows": u.invalid_rows,
             "duplicates": u.duplicates, "predicted_upsell": u.predicted_upsell,
             "high_opportunities": u.high_opportunities, "status": u.status,
             "result_file": u.result_file, "created_at": u.created_at}
            for u in uploads
        ],
    }


@router.get("/template")
def download_template(_: User = Depends(require_permissions("upload:data"))):
    """A correctly-shaped CSV so employees can see the expected columns."""
    path = RESULT_DIR / "bulk_upload_template.csv"
    if not path.exists():
        from ml.config import RAW_COLUMNS
        pd.DataFrame([{
            "Phone Number": "382-4657", "Account Length": 128, "VMail Message": 25,
            "Day Mins": 265.1, "Day Calls": 110, "Day Charge": 45.07,
            "Eve Mins": 197.4, "Eve Calls": 99, "Eve Charge": 16.78,
            "Night Mins": 244.7, "Night Calls": 91, "Night Charge": 11.01,
            "Intl Mins": 10.0, "Intl Calls": 3, "Intl Charge": 2.7,
            "CustServ Calls": 1, "Area Code": 415,
            "International Plan": 0, "Voice Mail Plan": 1,
        }])[RAW_COLUMNS].to_csv(path, index=False)
    return FileResponse(path, media_type="text/csv", filename="bulk_upload_template.csv")
