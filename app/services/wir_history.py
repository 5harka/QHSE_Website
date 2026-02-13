import json
from datetime import datetime
from sqlalchemy.orm import Session
from app.models.wir import WIRRequest
from app.models.wir_photo import WIRPhoto
from app.models.wir_review import WIRReview
from app.models.wir_revision_history import WIRRevisionHistory

def _wir_to_snapshot_dict(db: Session, wir: WIRRequest) -> dict:
    # photos (URLs + names)
    photos = (
        db.query(WIRPhoto)
        .filter(WIRPhoto.wir_id == wir.wir_id)
        .order_by(WIRPhoto.id.asc())
        .all()
    )

    # latest review (for approval fields)
    last_review = (
        db.query(WIRReview)
        .filter(WIRReview.wir_id == wir.wir_id)
        .order_by(WIRReview.id.desc())
        .first()
    )

    return {
        "wir_id": wir.wir_id,
        "revision_no": wir.revision_no,
        "status": wir.status,
        "is_closed": wir.is_closed,
        "elapsed_days": wir.elapsed_days,
        "last_action_at": wir.last_action_at.isoformat() if wir.last_action_at else None,
        "closed_at": wir.closed_at.isoformat() if wir.closed_at else None,

        "mir_ser_no": wir.mir_ser_no,
        "date_submitted": wir.date_submitted.isoformat() if wir.date_submitted else None,
        "cluster": wir.cluster,
        "project_name": wir.project_name,
        "consultant": wir.consultant,
        "contractor_name": wir.contractor_name,

        "attachments": {
            "location": wir.attachment_location,
            "checklist": wir.attachment_checklist,
            "surveyor": wir.attachment_surveyor,
            "shop_drawing": wir.attachment_shop_drawing,
            "test_reports": wir.attachment_test_reports,
            "others": wir.attachment_others,
        },

        "discipline": {
            "civil": wir.discipline_civil,
            "architectural": wir.discipline_architectural,
            "mechanical": wir.discipline_mechanical,
            "electrical": wir.discipline_electrical,
            "others": wir.discipline_others,
        },

        "technical": {
            "method_statement_no": wir.method_statement_no,
            "itp_no": wir.itp_no,
            "description_of_works": wir.description_of_works,
            "works_quantity": wir.works_quantity,
        },

        "photos": [
            {"id": p.id, "file_name": p.file_name, "file_path": p.file_path, "uploaded_at": getattr(p, "uploaded_at", None).isoformat() if getattr(p, "uploaded_at", None) else None}
            for p in photos
        ],

        "latest_review": None if not last_review else {
            "id": last_review.id,
            "supervising_approval": getattr(last_review, "supervising_approval", None),
            "approval_comment": getattr(last_review, "approval_comment", None),
            "supervising_comments": getattr(last_review, "supervising_comments", None),
            "reviewed_by": getattr(last_review, "reviewed_by", None),
        },
    }

def record_wir_history(
    db: Session,
    wir: WIRRequest,
    actor_user_id: int | None,
    actor_role: str,
    action_type: str,
    status_after: str | None = None,
    approval_comment: str | None = None,
) -> None:
    snap = _wir_to_snapshot_dict(db, wir)
    row = WIRRevisionHistory(
        wir_id=wir.wir_id,
        revision_no=int(wir.revision_no or 0),
        actor_user_id=actor_user_id,
        actor_role=(actor_role or "").upper(),
        action_type=action_type,
        status_after=status_after,
        approval_comment=approval_comment,
        snapshot_json=json.dumps(snap, ensure_ascii=False),
        created_at=datetime.utcnow(),
    )
    db.add(row)