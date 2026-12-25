"""
Drawing view endpoints: the plan as an image and where each finding sits on it.
"""
from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.org import get_current_org_id
from app.core.security import get_current_user
from app.grounding import dxf_view
from app.models import AnalysisRun, File as FileModel, Finding, Project, Submission, User
from app.grounding import dwg_convert
from app.services.drawing_view import DrawingViews, can_draw, pick_drawings, pins_for

router = APIRouter()


def _org(current_user: User, db: Session) -> UUID:
    if not current_user.org_memberships:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User must belong to an organization")
    return get_current_org_id(current_user, db)


@router.get("")
def get_drawing(
    submission_id: UUID,
    file_id: Optional[UUID] = None,
    analysis_run_id: Optional[UUID] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    The drawings of a submission that can be shown, and for one of them the
    pins of an analysis run (the latest when none is named).

    A pin is {"finding_id", "points": [[u, v], ...], "more"}; u and v are
    fractions of the image from its top left corner.
    """
    org_id = _org(current_user, db)
    submission = db.query(Submission).join(Project).filter(
        Submission.id == submission_id, Project.org_id == org_id,
        Submission.is_deleted == False).first()  # noqa: E712
    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")

    files = db.query(FileModel).filter(
        FileModel.submission_id == submission_id, FileModel.org_id == org_id,
        FileModel.is_deleted == False,  # noqa: E712
    ).order_by(FileModel.created_at).all()
    drawings = pick_drawings(files)
    result: Dict[str, Any] = {
        "drawings": [{"file_id": str(f.id), "name": f.filename} for f in drawings],
        "file_id": None, "aspect": None, "pins": [], "reason": None,
    }
    if not drawings:
        if not files:
            result["reason"] = "No drawing has been uploaded."
        elif any(dwg_convert.is_dwg(f.filename) for f in files):
            result["reason"] = ("DWG drawings cannot be shown on this server: the DWG converter is not installed. "
                                "Upload the plan as DXF to see findings on it.")
        else:
            result["reason"] = "Only DXF and DWG drawings can be shown."
        return result

    chosen = next((f for f in drawings if f.id == file_id), drawings[0])
    meta = DrawingViews().meta(chosen)
    if meta is None:
        result["reason"] = "This drawing could not be drawn."
        return result
    result.update({"file_id": str(chosen.id), "aspect": meta["aspect"], "measured": meta.get("measured")})

    runs = db.query(AnalysisRun).filter(AnalysisRun.submission_id == submission_id)
    run = (runs.filter(AnalysisRun.id == analysis_run_id).first() if analysis_run_id
           else runs.order_by(AnalysisRun.created_at.desc()).first())
    if run is not None:
        findings = db.query(Finding).filter(Finding.analysis_run_id == run.id).order_by(Finding.created_at).all()
        known = [dxf_view.drawing_name(f.filename) for f in files]
        result["pins"] = pins_for(findings, chosen.filename, known, meta["index"])
    return result


@router.get("/{file_id}/image")
def get_drawing_image(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """The plan as an SVG image."""
    org_id = _org(current_user, db)
    file = db.query(FileModel).filter(
        FileModel.id == file_id, FileModel.org_id == org_id,
        FileModel.is_deleted == False,  # noqa: E712
    ).first()
    if not file or not can_draw(file.filename):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drawing not found")
    data = DrawingViews().image(file)
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This drawing could not be drawn")
    return Response(content=data, media_type="image/svg+xml",
                    headers={"Content-Encoding": "gzip", "Cache-Control": "private, max-age=3600"})
