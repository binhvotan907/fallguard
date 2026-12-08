from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..models import ModelVersion, RetrainJob, User
from ..services import retrain as svc
from .deps import require_admin, require_staff

router = APIRouter(prefix="/api/retrain", tags=["retrain"])


class ConfigIn(BaseModel):
    auto_enabled: bool | None = None
    min_feedback: int | None = None


class PromoteIn(BaseModel):
    force: bool = False


def _out(db: Session, j: RetrainJob, log: bool = False) -> dict:
    cand = db.get(ModelVersion, j.candidate_version_id) if j.candidate_version_id else None
    base = db.get(ModelVersion, j.base_version_id) if j.base_version_id else None
    d = {"id": j.id, "status": j.status, "created_at": j.created_at, "started_at": j.started_at, "finished_at": j.finished_at,
         "n_feedback": j.n_feedback, "external_ref": j.external_ref, "created_by_id": j.created_by_id,
         "base_version": {"id": base.id, "version": base.version, "experiment": base.experiment} if base else None,
         "candidate_version": {"id": cand.id, "version": cand.version, "stage": cand.stage} if cand else None,
         "gate": (j.report or {}).get("gate"), "export": (j.report or {}).get("export"), "policy": (j.report or {}).get("policy", "all"),
         "trigger": (j.report or {}).get("trigger"),
         "mlflow": (j.report or {}).get("mlflow")}
    if log:
        d["log"] = j.log or ""
        d["report"] = j.report or {}
    return d


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(require_staff)):
    """Số phản hồi đã có (Đúng / Nhầm / Bỏ sót) dùng được cho tái huấn luyện."""
    return svc.summary(db)


@router.get("/config")
def get_config(_: User = Depends(require_staff)):
    return svc.get_config()


@router.put("/config")
def set_config(body: ConfigIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Bật / tắt tự động tái huấn luyện, ngưỡng số phản hồi mới, chế độ nhanh - có hiệu lực ngay."""
    try:
        cfg = svc.set_config(db, admin, body.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(422, str(e))
    svc.check_after_feedback()           # vừa hạ ngưỡng / bật tự động mà đã đủ → xử lý ngay
    return cfg


@router.get("/jobs")
def list_jobs(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db), _: User = Depends(require_staff)):
    return [_out(db, j) for j in db.scalars(select(RetrainJob).order_by(RetrainJob.id.desc()).limit(limit))]


@router.get("/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db), _: User = Depends(require_staff)):
    j = db.get(RetrainJob, job_id)
    if j is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy job")
    return _out(db, j, log=True)


@router.post("/jobs", status_code=201)
def start(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Xuất mọi phản hồi → Kaggle → kernel kltn-10-retrain. Quản trị viên bấm thì chạy bất kể đủ ngưỡng hay chưa.
    Chạy nền; theo dõi qua GET /jobs/{id} hoặc sự kiện retrain.updated."""
    try:
        j = svc.start_job(db, admin)
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    return _out(db, j)


@router.post("/jobs/{job_id}/promote")
def promote(job_id: int, body: PromoteIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    j = db.get(RetrainJob, job_id)
    if j is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy job")
    try:
        svc.promote(db, j, admin, force=body.force)
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    return _out(db, j)


@router.get("/export.zip")
def export(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """Tải bộ dữ liệu phản hồi (clip keypoint + feedback_labels.csv) để huấn luyện thủ công."""
    import shutil
    import tempfile
    from pathlib import Path
    tmp = Path(tempfile.mkdtemp(prefix="fg_fb_"))
    svc.export_feedback(db, tmp / "feedback")
    z = shutil.make_archive(str(tmp / "fallguard_feedback"), "zip", tmp / "feedback")
    return FileResponse(z, media_type="application/zip", filename="fallguard_feedback.zip")
