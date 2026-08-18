"""/api/reports - manager reporting with PDF and Excel export (spec section 25)."""

from __future__ import annotations

import io
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import case, func
from sqlalchemy.orm import Session, aliased

from app.auth.deps import require_permissions, write_audit
from app.config import settings
from app.database.session import get_db
from app.ml.predictor import get_predictor
from app.models.entities import (
    ContactState, Customer, CustomerPrediction, OutreachRecord, Report, User,
)
from app.schemas.schemas import ReportRequest

router = APIRouter(prefix="/reports", tags=["reports"])

_current = CustomerPrediction.is_current.is_(True)


def _build_payload(db: Session) -> dict:
    total = db.query(func.count(Customer.id)).scalar() or 0

    agg = db.query(
        func.sum(case((CustomerPrediction.prediction_label == "Upsell", 1), else_=0)),
        func.sum(case((CustomerPrediction.priority == "High", 1), else_=0)),
        func.sum(case((CustomerPrediction.priority == "Medium", 1), else_=0)),
        func.sum(case((CustomerPrediction.priority == "Low", 1), else_=0)),
        func.avg(CustomerPrediction.upsell_probability),
        func.sum(case((CustomerPrediction.retention_status == "High Risk", 1), else_=0)),
    ).filter(_current).first() or (0, 0, 0, 0, 0, 0)

    segments = (db.query(Customer.segment, func.count())
                .group_by(Customer.segment)
                .order_by(func.count().desc()).limit(8).all())
    offers = (db.query(CustomerPrediction.recommended_offer, func.count())
              .filter(_current).group_by(CustomerPrediction.recommended_offer)
              .order_by(func.count().desc()).limit(8).all())

    outcomes = dict(db.query(OutreachRecord.outcome, func.count())
                    .group_by(OutreachRecord.outcome).all())
    contacted = int(db.query(func.count(ContactState.id))
                    .filter(ContactState.contact_count > 0).scalar() or 0)
    accepted = int(outcomes.get("Accepted", 0))

    predictor = get_predictor()
    meta = predictor.metadata if predictor.ready else {}
    upsell_test = (meta.get("metrics") or {}).get("test", {})
    churn_test = (meta.get("churn_metrics") or {}).get("test", {})

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "totals": {
            "total_customers_analysed": int(total),
            "upsell_opportunities": int(agg[0] or 0),
            "high_priority": int(agg[1] or 0),
            "medium_priority": int(agg[2] or 0),
            "low_priority": int(agg[3] or 0),
            "average_upsell_probability": round(float(agg[4] or 0), 4),
            "retention_risk": int(agg[5] or 0),
        },
        "top_segments": [{"segment": s or "Unclassified", "count": int(n)}
                         for s, n in segments],
        "top_offers": [{"offer": o or "Unassigned", "count": int(n)} for o, n in offers],
        "outreach": {
            "contacted": contacted,
            "interested": int(outcomes.get("Interested", 0)),
            "accepted": accepted,
            "rejected": int(outcomes.get("Rejected", 0)),
            "follow_up_required": int(outcomes.get("Call Back Later", 0)),
            "not_reachable": int(outcomes.get("Not Reachable", 0)),
            "conversion_rate": round(100.0 * accepted / contacted, 2) if contacted else 0.0,
        },
        "model_performance": {
            "version": meta.get("version", "n/a"),
            "algorithm": meta.get("algorithm", "LightGBM"),
            "upsell": {k: upsell_test.get(k) for k in
                       ("accuracy", "precision", "recall", "f1", "roc_auc",
                        "pr_auc", "pr_auc_baseline")},
            "retention": {k: churn_test.get(k) for k in
                          ("accuracy", "precision", "recall", "f1", "roc_auc",
                           "pr_auc", "pr_auc_baseline")},
            "note": meta.get("honesty_note", ""),
        },
    }


@router.get("/summary")
def report_summary(db: Session = Depends(get_db),
                   _: User = Depends(require_permissions("reports:view"))):
    return _build_payload(db)


@router.post("/generate")
def generate_report(payload: ReportRequest, request: Request,
                    db: Session = Depends(get_db),
                    user: User = Depends(require_permissions("reports:generate"))):
    data = _build_payload(db)
    report = Report(
        title=payload.title, report_type=payload.report_type,
        period_start=payload.period_start, period_end=payload.period_end,
        payload=data, generated_by=user.id)
    db.add(report)
    db.flush()
    write_audit(db, user, "generate_report", "report", str(report.id),
                {"type": payload.report_type},
                ip=request.client.host if request.client else "", commit=False)
    db.commit()
    return {"report_id": report.id, "title": report.title,
            "created_at": report.created_at, "payload": data}


@router.get("")
def list_reports(db: Session = Depends(get_db),
                 _: User = Depends(require_permissions("reports:view"))):
    rows = (db.query(Report, User).outerjoin(User, User.id == Report.generated_by)
            .order_by(Report.created_at.desc()).limit(50).all())
    return {"reports": [
        {"id": r.id, "title": r.title, "report_type": r.report_type,
         "created_at": r.created_at,
         "generated_by": u.full_name if u else "System",
         "high_priority": (r.payload or {}).get("totals", {}).get("high_priority", 0)}
        for r, u in rows]}


@router.get("/{report_id}/download")
def download_report(report_id: int, format: str = "pdf",
                    db: Session = Depends(get_db),
                    _: User = Depends(require_permissions("reports:view"))):
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")

    fmt = format.lower()
    if fmt == "excel":
        return _excel_response(report, db)
    if fmt == "pdf":
        return _pdf_response(report)
    raise HTTPException(status_code=422, detail="Format must be 'pdf' or 'excel'.")


def _excel_response(report: Report, db: Session) -> StreamingResponse:
    import pandas as pd
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    data = report.payload or {}
    assigned_user = aliased(User)
    current_prediction = aliased(CustomerPrediction)
    latest_prediction = (db.query(
        CustomerPrediction.customer_id.label("customer_id"),
        func.max(CustomerPrediction.id).label("prediction_id"),
    ).filter(_current).group_by(CustomerPrediction.customer_id).subquery())
    customer_rows = (db.query(
        Customer.customer_id.label("Customer ID"),
        Customer.phone_masked.label("Phone (masked)"),
        Customer.segment.label("Segment"),
        Customer.area_code.label("Area Code"),
        Customer.account_length.label("Account Length"),
        Customer.international_plan.label("International Plan"),
        Customer.voice_mail_plan.label("Voice Mail Plan"),
        Customer.total_mins.label("Total Minutes"),
        Customer.total_calls.label("Total Calls"),
        Customer.total_charge.label("Total Charge"),
        Customer.custserv_calls.label("Service Calls"),
        current_prediction.prediction_label.label("Prediction"),
        current_prediction.upsell_probability.label("Upsell Probability"),
        current_prediction.confidence.label("Confidence"),
        current_prediction.opportunity_score.label("Opportunity Score"),
        current_prediction.priority.label("Priority"),
        current_prediction.churn_probability.label("Churn Probability"),
        current_prediction.retention_status.label("Retention Status"),
        current_prediction.recommended_offer.label("Recommended Offer"),
        current_prediction.recommended_action.label("Recommended Action"),
        current_prediction.recommendation_reason.label("Recommendation Reason"),
        current_prediction.model_version.label("Model Version"),
        assigned_user.full_name.label("Assigned To"),
        ContactState.outreach_status.label("Outreach Status"),
        ContactState.contact_count.label("Contact Count"),
        ContactState.last_contact_date.label("Last Contact Date"),
        ContactState.last_contact_result.label("Last Contact Result"),
        ContactState.next_allowed_contact_date.label("Next Allowed Contact"),
    ).join(latest_prediction, latest_prediction.c.customer_id == Customer.customer_id)
     .join(current_prediction, current_prediction.id == latest_prediction.c.prediction_id)
     .outerjoin(assigned_user, assigned_user.id == Customer.assigned_to)
     .outerjoin(ContactState, ContactState.customer_id == Customer.customer_id)
     .order_by(current_prediction.opportunity_score.desc()).all())

    employee = aliased(User)
    outreach_query = (db.query(
        OutreachRecord.id.label("Outreach ID"),
        OutreachRecord.customer_id.label("Customer ID"),
        Customer.segment.label("Segment"),
        employee.full_name.label("Employee"),
        employee.username.label("Employee Username"),
        OutreachRecord.status.label("Status"),
        OutreachRecord.outcome.label("Outcome"),
        OutreachRecord.channel.label("Channel"),
        OutreachRecord.offer_presented.label("Offer Presented"),
        OutreachRecord.notes.label("Notes"),
        OutreachRecord.contacted_at.label("Contacted At"),
        OutreachRecord.created_at.label("Recorded At"),
    ).join(Customer, Customer.customer_id == OutreachRecord.customer_id)
     .outerjoin(employee, employee.id == OutreachRecord.employee_id))
    if report.period_start:
        outreach_query = outreach_query.filter(
            func.date(OutreachRecord.created_at) >= report.period_start)
    if report.period_end:
        outreach_query = outreach_query.filter(
            func.date(OutreachRecord.created_at) <= report.period_end)
    outreach_rows = outreach_query.order_by(OutreachRecord.created_at.desc()).all()

    customers_df = pd.DataFrame([dict(row._mapping) for row in customer_rows])
    outreach_df = pd.DataFrame([dict(row._mapping) for row in outreach_rows])
    metadata_df = pd.DataFrame([
        {"Field": "Report ID", "Value": report.id},
        {"Field": "Title", "Value": report.title},
        {"Field": "Report Type", "Value": report.report_type},
        {"Field": "Report Generated", "Value": str(report.created_at)},
        {"Field": "Excel Exported", "Value": datetime.now(timezone.utc).isoformat()},
        {"Field": "Period Start", "Value": str(report.period_start or "All time")},
        {"Field": "Period End", "Value": str(report.period_end or "All time")},
        {"Field": "Customer Detail Basis", "Value": "Current predictions at export time"},
        {"Field": "Customer Rows", "Value": len(customer_rows)},
        {"Field": "Outreach Rows", "Value": len(outreach_rows)},
    ])

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        metadata_df.to_excel(writer, sheet_name="Report Info", index=False)
        pd.DataFrame([data.get("totals", {})]).T.reset_index().rename(
            columns={"index": "Metric", 0: "Value"}
        ).to_excel(writer, sheet_name="Summary", index=False)
        pd.DataFrame(data.get("top_segments", [])).to_excel(
            writer, sheet_name="Segments", index=False)
        pd.DataFrame(data.get("top_offers", [])).to_excel(
            writer, sheet_name="Offers", index=False)
        pd.DataFrame([data.get("outreach", {})]).T.reset_index().rename(
            columns={"index": "Metric", 0: "Value"}
        ).to_excel(writer, sheet_name="Outreach", index=False)
        perf = data.get("model_performance", {})
        pd.DataFrame([
            {"target": "upsell", **(perf.get("upsell") or {})},
            {"target": "retention", **(perf.get("retention") or {})},
        ]).to_excel(writer, sheet_name="Model", index=False)
        customers_df.to_excel(writer, sheet_name="Customer Opportunities", index=False)
        outreach_df.to_excel(writer, sheet_name="Outreach History", index=False)

        header_fill = PatternFill("solid", fgColor="1E293B")
        for worksheet in writer.book.worksheets:
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions
            for cell in worksheet[1]:
                cell.fill = header_fill
                cell.font = Font(color="FFFFFF", bold=True)
            for column_cells in worksheet.columns:
                letter = get_column_letter(column_cells[0].column)
                longest = max((len(str(cell.value or "")) for cell in column_cells), default=0)
                worksheet.column_dimensions[letter].width = min(max(longest + 2, 12), 45)

        customer_sheet = writer.book["Customer Opportunities"]
        customer_headers = {cell.value: cell.column for cell in customer_sheet[1]}
        for name in ("Upsell Probability", "Churn Probability"):
            column = customer_headers.get(name)
            if column:
                for cells in customer_sheet.iter_cols(min_col=column, max_col=column,
                                                       min_row=2):
                    for cell in cells:
                        cell.number_format = "0.00%"
        for name in ("Last Contact Date", "Next Allowed Contact"):
            column = customer_headers.get(name)
            if column:
                for cells in customer_sheet.iter_cols(min_col=column, max_col=column,
                                                       min_row=2):
                    for cell in cells:
                        cell.number_format = "yyyy-mm-dd hh:mm"
    buffer.seek(0)
    filename = f"report_{report.id}.xlsx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _pdf_response(report: Report) -> StreamingResponse:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
    )

    data = report.payload or {}
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=report.title,
                            leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm)
    styles = getSampleStyleSheet()
    story = [Paragraph(report.title, styles["Title"]),
             Paragraph(f"Generated {report.created_at:%d %b %Y %H:%M} UTC",
                       styles["Normal"]),
             Spacer(1, 8 * mm)]

    def table(title: str, rows: list[list], widths=None):
        story.append(Paragraph(title, styles["Heading2"]))
        t = Table(rows, colWidths=widths, hAlign="LEFT")
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#f8fafc")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(t)
        story.append(Spacer(1, 6 * mm))

    totals = data.get("totals", {})
    table("Portfolio summary",
          [["Metric", "Value"]] +
          [[k.replace("_", " ").title(), f"{v:,}" if isinstance(v, int) else v]
           for k, v in totals.items()],
          widths=[95 * mm, 60 * mm])

    if data.get("top_segments"):
        table("Top customer segments",
              [["Segment", "Customers"]] +
              [[r["segment"], f"{r['count']:,}"] for r in data["top_segments"]],
              widths=[95 * mm, 60 * mm])

    if data.get("top_offers"):
        table("Recommended offers",
              [["Offer", "Customers"]] +
              [[r["offer"], f"{r['count']:,}"] for r in data["top_offers"]],
              widths=[95 * mm, 60 * mm])

    outreach = data.get("outreach", {})
    table("Outreach performance",
          [["Metric", "Value"]] +
          [[k.replace("_", " ").title(), v] for k, v in outreach.items()],
          widths=[95 * mm, 60 * mm])

    perf = data.get("model_performance", {})
    rows = [["Metric", "Upsell model", "Retention model"]]
    for key in ("accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc"):
        rows.append([key.replace("_", " ").upper(),
                     perf.get("upsell", {}).get(key, "-"),
                     perf.get("retention", {}).get(key, "-")])
    table(f"Model performance ({perf.get('algorithm', 'LightGBM')} "
          f"v{perf.get('version', 'n/a')})", rows,
          widths=[55 * mm, 50 * mm, 50 * mm])

    if perf.get("note"):
        story.append(Paragraph("<b>Interpretation note</b>", styles["Heading3"]))
        story.append(Paragraph(perf["note"], styles["BodyText"]))

    doc.build(story)
    buffer.seek(0)
    return StreamingResponse(
        buffer, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="report_{report.id}.pdf"'})


@router.get("/schedule/config")
def schedule_config(_: User = Depends(require_permissions("reports:generate"))):
    """
    Automatic delivery configuration (spec section 25).
    Credentials are never returned - only whether a provider is configured.
    """
    provider = settings.EMAIL_PROVIDER.lower()
    configured = {
        "smtp": bool(settings.SMTP_HOST and settings.SMTP_USER),
        "sendgrid": bool(settings.SENDGRID_API_KEY),
        "resend": bool(settings.RESEND_API_KEY),
    }
    return {
        "provider": provider,
        "configured": configured.get(provider, False),
        "schedule_cron": settings.REPORT_SCHEDULE_CRON,
        "schedule_human": "Every Monday at 9:00 AM",
        "sender": settings.REPORT_SENDER_EMAIL,
        "supported_providers": ["smtp", "sendgrid", "resend", "outlook"],
        "note": ("Set EMAIL_PROVIDER and the matching credentials in backend/.env "
                 "to enable automatic delivery. Credentials are read server-side "
                 "only and are never exposed to the frontend."),
    }
