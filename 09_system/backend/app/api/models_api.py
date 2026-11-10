from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..models import AuditLog, ModelVersion, User
from ..schemas import ModelVersionOut, ModelVersionUpdate, Page
from ..services import mlflow_sync, registry
from .deps import require_admin, require_staff

router = APIRouter(prefix="/api/models", tags=["model registry"])
audit = APIRouter(prefix="/api/audit", tags=["audit"])
mlflow_api = APIRouter(prefix="/api/mlflow", tags=["mlflow"])


@mlflow_api.get("/status")
def mlflow_status(_: User = Depends(require_staff)):
    """Trạng thái kết nối MLflow và ánh xạ phiên bản FallGuard ↔ phiên bản / run trong MLflow."""
    return mlflow_sync.status()


@mlflow_api.post("/sync", status_code=202)
def mlflow_sync_now(_: User = Depends(require_admin)):
    if not mlflow_sync.enabled():
        raise HTTPException(status.HTTP_409_CONFLICT, "Chưa cấu hình MLflow (FG_MLFLOW_TRACKING_URI)")
    mlflow_sync.submit("sync")
    return {"queued": True}


@router.get("", response_model=list[ModelVersionOut])
def list_versions(db: Session = Depends(get_db), _: User = Depends(require_staff)):
    return db.scalars(select(ModelVersion).order_by(ModelVersion.version.desc())).all()


@router.get("/{version_id}", response_model=ModelVersionOut)
def get_version(version_id: int, db: Session = Depends(get_db), _: User = Depends(require_staff)):
    mv = db.get(ModelVersion, version_id)
    if mv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiên bản")
    return mv


@router.patch("/{version_id}", response_model=ModelVersionOut)
def update_version(version_id: int, body: ModelVersionUpdate, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    mv = db.get(ModelVersion, version_id)
    if mv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiên bản")
    if body.description is not None:
        mv.description = body.description
    db.commit()
    return mv


@router.post("/{version_id}/promote", response_model=ModelVersionOut)
def promote(version_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Đưa phiên bản lên production (cũng dùng để rollback về phiên bản cũ). Worker tự nạp lại mô hình."""
    mv = db.get(ModelVersion, version_id)
    if mv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiên bản")
    if mv.stage == "production":
        return mv
    prev = registry.production(db)
    registry.promote(db, mv, admin, "rollback" if prev and mv.version < prev.version else "promote")
    return mv


@audit.get("")
def list_audit(page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200), action: str | None = None,
               db: Session = Depends(get_db), _: User = Depends(require_admin)):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(AuditLog.at.desc()).offset((page - 1) * size).limit(size)).all()
    return Page(items=[{"id": r.id, "at": r.at, "action": r.action, "target": r.target, "detail": r.detail,
                        "user": {"id": r.user.id, "full_name": r.user.full_name, "email": r.user.email} if r.user else None}
                       for r in rows], total=total, page=page, size=size)
