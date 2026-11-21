"""Pipeline tái huấn luyện (MLOps): phản hồi người dùng → dataset Kaggle → kernel kltn-10-retrain → cổng chất lượng → staging.

Các bước của một job (RetrainJob.status):
  pending → exporting (xuất clip + nhãn phản hồi, gói mô hình đang chạy) → uploading (dataset Kaggle)
  → running (kernel kltn-10 trên CPU Kaggle: CV 5 fold + final + test ngoài trên phần giữ riêng)
  → passed / rejected (cổng chất lượng) | failed;  passed (hoặc admin chấp nhận) → promoted (triển khai)

Cổng chất lượng (so với mô hình đang chạy, cùng dữ liệu đánh giá):
  - VAL PR-AUC (MCFD + Le2i, grouped CV) không giảm quá `retrain_gate_val_drop`
  - test ngoài giữ riêng, xác nhận tư thế 1,5 s: tỉ lệ phát hiện ngã không giảm quá `retrain_gate_recall_drop`
    và số video sinh hoạt bị báo nhầm không tăng
"""
import csv
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import SYSTEM_DIR, get_settings
from ..core.db import SessionLocal, utcnow, vnnow
from ..models import Alert, AuditLog, ModelVersion, RetrainJob, User
from . import drift, registry
from .realtime import hub

log = logging.getLogger("fallguard.retrain")
_lock = threading.Lock()
ACTIVE = ("pending", "exporting", "uploading", "running")
DUP_WINDOW_S = 4.0   # mô phỏng 07/11: báo lặp cùng cú ngã cách 0,2-3,3 s; hai cú ngã liên tiếp khác nhau cách ≥ 6 s (trừ 1 cặp 2,9 s)


# ------------------------------------------------------------------ tiện ích
def _kaggle(args: list[str], timeout: int = 600) -> tuple[int, str]:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-m", "kaggle", *args], capture_output=True, text=True, timeout=timeout, env=env)
    out = (r.stdout or "") + (r.stderr or "")
    # bỏ cảnh báo không ảnh hưởng: phiên bản CLI cũ, quyền file kaggle.json (gắn chỉ đọc vào Docker)
    return r.returncode, "\n".join(l for l in out.splitlines() if "outdated" not in l and "API key is readable" not in l)


def _workdir(job_id: int) -> Path:
    d = get_settings().retrain_workdir / f"job_{job_id:04d}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _append_log(db: Session, job: RetrainJob, msg: str):
    line = f"[{vnnow():%H:%M:%S}] {msg}"   # giờ Việt Nam, khớp với mốc thời gian hiển thị trên web
    log.info("retrain job %s: %s", job.id, msg)
    job.log = ((job.log or "") + line + "\n")[-20000:]
    db.commit()
    hub.publish("retrain.updated", {"id": job.id, "status": job.status, "message": msg})


def _set(db: Session, job: RetrainJob, status: str, msg: str | None = None):
    job.status = status
    if msg:
        _append_log(db, job, msg)
    else:
        db.commit()
        hub.publish("retrain.updated", {"id": job.id, "status": status})
    if status in ("passed", "rejected", "failed"):
        from . import ops
        ops.retrain_result(db, job, status, msg)


def feedback_query(db: Session):
    return db.scalars(select(Alert).where(Alert.verdict.is_not(None), Alert.clip_path.is_not(None)).order_by(Alert.id)).all()


def summary(db: Session) -> dict:
    rows = feedback_query(db)
    last = db.scalars(select(RetrainJob).order_by(RetrainJob.id.desc())).first()
    since = [a for a in rows if last is None or a.verdict_at is None or a.verdict_at > last.created_at]
    def count(rs):
        return {"total": len(rs), "true_fall": sum(a.verdict == "true_fall" and a.resolution != "missed" for a in rs),
                "false_alarm": sum(a.verdict == "false_alarm" for a in rs), "missed": sum(a.resolution == "missed" for a in rs)}
    no_clip = db.scalar(select(func.count(Alert.id)).where(Alert.verdict.is_not(None), Alert.clip_path.is_(None))) or 0
    s = get_settings()
    hard = count(since)["false_alarm"] + count(since)["missed"]
    from . import ops
    return {"auto": {"enabled": s.retrain_auto, "min_hard": s.retrain_auto_min_hard, "cooldown_hours": s.retrain_auto_cooldown_hours,
                     "hard_since_last": hard, "drift_trigger": s.retrain_drift_trigger, "drift_min_hard": s.retrain_drift_min_hard,
                     "drift_active": ops.open_event(db, "drift") is not None},
            "all": count(rows), "since_last_job": count(since), "without_clip": no_clip, "min_feedback": s.retrain_min_feedback,
            "enabled": s.retrain_enabled, "kernel": s.retrain_kernel, "holdout_exclude": s.retrain_holdout_exclude,
            "active_job": next((j.id for j in db.scalars(select(RetrainJob).where(RetrainJob.status.in_(ACTIVE)))), None)}


# ------------------------------------------------------------------ xuất dữ liệu
POLICIES = {
    "all": "Mọi phản hồi: té ngã thật, báo nhầm, bỏ sót",
    "hard": "Chỉ mẫu khó: báo nhầm + bỏ sót (cú ngã mô hình đã bắt đúng không thêm thông tin mới)",
}


def export_feedback(db: Session, out: Path, policy: str = "all") -> dict:
    media = get_settings().media_dir
    out.mkdir(parents=True, exist_ok=True)
    rows, stats = [], {"fall": 0, "adl": 0, "alert": 0, "missed": 0, "duplicate": 0}
    last_fall: dict[int, float] = {}
    for a in feedback_query(db):
        src = media / a.clip_path
        if not src.exists():
            continue
        if policy == "hard" and a.verdict == "true_fall" and a.resolution != "missed":
            continue
        if a.verdict == "true_fall" and a.resolution != "missed":
            # cùng một cú ngã báo lại (xử lý xong khi người vẫn nằm → worker cảnh báo lần nữa): chỉ giữ lần đầu,
            # vì mốc onset của lần sau rơi vào lúc nằm yên chứ không phải chuyển động ngã
            on = a.onset_at.timestamp()
            if on - last_fall.get(a.camera_id, -1e18) < DUP_WINDOW_S:
                stats["duplicate"] += 1
                continue
            last_fall[a.camera_id] = on
        clip = json.loads(src.read_text(encoding="utf-8"))
        onset, confirm = float(clip.get("onset_t") or 0), float(clip.get("confirm_t") or clip.get("onset_t") or 0)
        missed = a.resolution == "missed"
        label = "fall" if a.verdict == "true_fall" else "adl"
        if missed:                      # người dùng báo khoảng thời gian ngã
            f0, f1 = onset, max(confirm, onset + 0.5)
        else:                           # mốc onset = lúc mô hình bắt đầu nghi ngã → chuyển động ngã quanh đó
            f0, f1 = onset - 1.0, onset + 0.5
        name = f"clip_{a.id:06d}.json"
        shutil.copyfile(src, out / name)
        rows.append({"alert_id": a.id, "clip_file": name, "label": label, "source": "missed" if missed else "alert", "camera_id": a.camera_id,
                     "onset_t": round(onset, 3), "fall_start_t": round(f0, 3) if label == "fall" else "", "fall_end_t": round(f1, 3) if label == "fall" else ""})
        stats[label] += 1
        stats["missed" if missed else "alert"] += 1
    with open(out / "feedback_labels.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["alert_id", "clip_file", "label", "source", "camera_id", "onset_t", "fall_start_t", "fall_end_t"])
        w.writeheader()
        w.writerows(rows)
    return {"n": len(rows), "policy": policy, **stats}


def _dataset_meta(d: Path, slug: str, title: str):
    (d / "dataset-metadata.json").write_text(json.dumps({"title": title, "id": slug, "licenses": [{"name": "CC0-1.0"}]}), encoding="utf-8")


def _publish_dataset(db: Session, job: RetrainJob, d: Path, slug: str, title: str):
    _dataset_meta(d, slug, title)
    code, out = _kaggle(["datasets", "status", slug], timeout=120)
    exists = code == 0 and ("ready" in out.lower() or "pending" in out.lower())
    args = ["datasets", "version", "-p", str(d), "-m", f"FallGuard retrain job {job.id}", "-q"] if exists else ["datasets", "create", "-p", str(d), "-q"]
    code, out = _kaggle(args, timeout=900)
    if code != 0:
        raise RuntimeError(f"tải dataset {slug} lỗi: {out[-800:]}")
    for _ in range(60):                 # chờ Kaggle xử lý xong phiên bản mới
        c2, st = _kaggle(["datasets", "status", slug], timeout=120)
        if "ready" in st.lower():
            return
        time.sleep(10)
    raise RuntimeError(f"dataset {slug} chưa sẵn sàng sau 10 phút")


# ------------------------------------------------------------------ chạy job
def _pipeline(job_id: int):
    s = get_settings()
    with SessionLocal() as db:
        job = db.get(RetrainJob, job_id)
        try:
            wd = _workdir(job_id)
            _set(db, job, "exporting", "Xuất dữ liệu phản hồi (clip keypoint + nhãn)")
            policy = (job.report or {}).get("policy", "all")
            stats = export_feedback(db, wd / "feedback", policy)
            job.n_feedback = stats["n"]
            job.report = {**(job.report or {}), "export": stats}
            if (job.report or {}).get("trigger"):
                _append_log(db, job, job.report["trigger"])
            _append_log(db, job, f"Chính sách: {POLICIES.get(policy, policy)}")
            _append_log(db, job, f"Đã xuất {stats['n']} clip: {stats['fall']} té ngã thật, {stats['adl']} báo nhầm ({stats['missed']} báo bỏ sót)")
            if stats["n"] == 0:
                raise RuntimeError("không có clip phản hồi nào theo chính sách đã chọn")
            prod = registry.production(db)
            pkg = Path(prod.package_path)
            if not pkg.is_absolute():
                pkg = s.models_dir / pkg
            pd_dir = wd / "production_model"
            if pd_dir.exists():
                shutil.rmtree(pd_dir)
            pd_dir.mkdir()
            for f in pkg.iterdir():
                if f.is_file() and f.suffix in (".json", ".joblib", ".keras", ".csv"):
                    shutil.copyfile(f, pd_dir / f.name)
            job.base_version_id = prod.id
            db.commit()
            _set(db, job, "uploading", "Tải dữ liệu phản hồi và gói mô hình đang chạy lên Kaggle")
            user = s.kaggle_user
            _publish_dataset(db, job, wd / "feedback", f"{user}/{s.retrain_feedback_dataset}", "FallGuard feedback")
            _publish_dataset(db, job, pd_dir, f"{user}/{s.retrain_production_dataset}", "FallGuard production model")
            sys.path.insert(0, str(SYSTEM_DIR / "mlops" / "retrain"))
            import build_kernel  # noqa: E402
            kdir = build_kernel.build(wd / "kernel", job=str(job_id), holdout_exclude=s.retrain_holdout_exclude,
                                      kernel_id=f"{user}/{s.retrain_kernel}", feedback_dataset=f"{user}/{s.retrain_feedback_dataset}",
                                      production_dataset=f"{user}/{s.retrain_production_dataset}", gpu=s.retrain_gpu)
            code, out = _kaggle(["kernels", "push", "-p", str(kdir)], timeout=600)
            if code != 0:
                raise RuntimeError(f"đẩy kernel lỗi: {out[-800:]}")
            job.external_ref = f"{user}/{s.retrain_kernel}"
            job.started_at = utcnow()
            _set(db, job, "running", f"Đã đẩy kernel {job.external_ref} lên Kaggle ({'GPU T4' if s.retrain_gpu else 'CPU'}): CV 5 fold + final + test ngoài giữ riêng")
        except Exception as e:
            log.exception("retrain job %s lỗi", job_id)
            job.finished_at = utcnow()
            _set(db, job, "failed", f"Lỗi: {e}")


def start_job(db: Session, user: User | None, policy: str = "hard", reason: str | None = None) -> RetrainJob:
    s = get_settings()
    with _lock:
        if db.scalars(select(RetrainJob).where(RetrainJob.status.in_(ACTIVE))).first():
            raise ValueError("Đang có một job tái huấn luyện chạy")
        job = RetrainJob(status="pending", created_by_id=user.id if user else None,
                         report={"policy": policy, **({"trigger": reason} if reason else {})})
        db.add(job)
        db.add(AuditLog(user_id=user.id if user else None, action="retrain.start" if user else "retrain.auto", target="retrain",
                        detail={"reason": reason} if reason else None))
        db.commit()
        db.refresh(job)
    if not s.retrain_enabled:
        _set(db, job, "failed", "Tái huấn luyện bị tắt (FG_RETRAIN_ENABLED=false)")
        return job
    threading.Thread(target=_pipeline, args=(job.id,), daemon=True, name=f"retrain-{job.id}").start()
    return job


# ------------------------------------------------------------------ theo dõi + cổng chất lượng
def gate(report: dict) -> dict:
    s = get_settings()
    reasons, checks = [], []
    new_v, old_v = (report.get("new") or {}).get("val_pr_auc"), (report.get("old") or {}).get("val_pr_auc")
    if new_v is not None and old_v is not None:
        ok = new_v >= old_v - s.retrain_gate_val_drop
        checks.append({"name": "val_pr_auc", "old": old_v, "new": new_v, "ok": ok})
        if not ok:
            reasons.append(f"VAL PR-AUC giảm {old_v - new_v:.3f} (> {s.retrain_gate_val_drop})")
    else:
        reasons.append("Thiếu VAL PR-AUC (kernel không chạy CV) - không đủ căn cứ")
    h = report.get("holdout_confirm_1_5") or {}
    o, n = h.get("old"), h.get("new")
    if o and n:
        r_old, r_new = o["falls_detected"] / max(o["falls_total"], 1), n["falls_detected"] / max(n["falls_total"], 1)
        ok_r = r_new >= r_old - s.retrain_gate_recall_drop
        ok_f = n["adl_alarms"] <= o["adl_alarms"]
        checks.append({"name": "holdout_recall", "old": round(r_old, 4), "new": round(r_new, 4), "ok": ok_r,
                       "old_detail": f"{o['falls_detected']}/{o['falls_total']}", "new_detail": f"{n['falls_detected']}/{n['falls_total']}"})
        checks.append({"name": "holdout_false_alarms", "old": o["adl_alarms"], "new": n["adl_alarms"], "ok": ok_f,
                       "old_detail": f"{o['adl_alarms']}/{o['adl_total']}", "new_detail": f"{n['adl_alarms']}/{n['adl_total']}"})
        if not ok_r:
            reasons.append(f"Tỉ lệ phát hiện ngã trên tập giữ riêng giảm {100 * (r_old - r_new):.1f} điểm")
        if not ok_f:
            reasons.append(f"Báo nhầm trên tập giữ riêng tăng {n['adl_alarms'] - o['adl_alarms']} video")
    else:
        reasons.append("Thiếu kết quả test trên tập giữ riêng - không đủ căn cứ")
    return {"passed": not reasons, "reasons": reasons, "checks": checks}


def _finish(db: Session, job: RetrainJob):
    s = get_settings()
    wd = _workdir(job.id)
    out = wd / "output"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir()
    code, txt = _kaggle(["kernels", "output", job.external_ref, "-p", str(out), "--file-pattern", r".*(retrain_report\.json|external_demo_(summary|eval)\.csv|candidate_package/.*)$"], timeout=900)
    rep_p = next(out.rglob("retrain_report.json"), None)
    if rep_p is None:
        raise RuntimeError(f"không có retrain_report.json trong output: {txt[-500:]}")
    report = json.loads(rep_p.read_text(encoding="utf-8"))
    pkg_src = next((p.parent for p in out.rglob("deploy_config.json") if "candidate_package" in str(p)), None)
    if pkg_src is None:
        raise RuntimeError("không có candidate_package trong output")
    rel = f"candidates/retrain_job{job.id:04d}"
    dst = s.models_dir / rel
    shutil.copytree(pkg_src, dst, dirs_exist_ok=True)
    base = db.get(ModelVersion, job.base_version_id) if job.base_version_id else None
    prod_ref = drift.reference_path(base.package_path) if base else None
    if prod_ref and prod_ref.exists() and not (dst / "drift_reference.json").exists():
        shutil.copyfile(prod_ref, dst / "drift_reference.json")   # cùng miền dữ liệu huấn luyện gốc
    g = gate(report)
    info = registry.read_package(dst)
    version = (db.scalar(select(func.max(ModelVersion.version))) or 0) + 1
    hold = (report.get("holdout_confirm_1_5") or {}).get("new") or {}
    metrics = {"val_pr_auc": (report.get("new") or {}).get("val_pr_auc")}
    if hold:
        metrics.update({"holdout_fall_recall": hold["falls_detected"] / max(hold["falls_total"], 1),
                        "holdout_adl_alarm_rate": hold["adl_alarms"] / max(hold["adl_total"], 1)})
    mv = ModelVersion(version=version, package_path=rel, stage="staging", metrics={k: v for k, v in metrics.items() if v is not None},
                      description=f"Tái huấn luyện job #{job.id}: cấu hình đang chạy + {job.n_feedback} clip phản hồi", **info)
    db.add(mv)
    db.flush()
    job.candidate_version_id = mv.id
    job.report = {**(job.report or {}), "kaggle": report, "gate": g}
    job.finished_at = utcnow()
    _set(db, job, "passed" if g["passed"] else "rejected",
         "Mô hình mới QUA cổng chất lượng - chờ quản trị viên triển khai" if g["passed"] else "Mô hình mới KHÔNG qua cổng chất lượng: " + "; ".join(g["reasons"]))
    from . import mlflow_sync
    mlflow_sync.submit("retrain", job.id)   # run trong MLflow + đăng ký mô hình ứng viên


def poll_once():
    """Gọi định kỳ từ tác vụ nền: kiểm tra job đang chạy trên Kaggle."""
    with SessionLocal() as db:
        for job in db.scalars(select(RetrainJob).where(RetrainJob.status == "running")).all():
            code, out = _kaggle(["kernels", "status", job.external_ref], timeout=120)
            if "COMPLETE" in out:
                try:
                    _append_log(db, job, "Kernel chạy xong - tải kết quả và đánh giá qua cổng chất lượng")
                    _finish(db, job)
                except Exception as e:
                    log.exception("hoàn tất job %s lỗi", job.id)
                    job.finished_at = utcnow()
                    _set(db, job, "failed", f"Lỗi khi tải / đánh giá kết quả: {e}")
            elif "ERROR" in out or "CANCEL" in out:
                job.finished_at = utcnow()
                _set(db, job, "failed", f"Kernel Kaggle lỗi: {out.strip()[-300:]}")


def promote(db: Session, job: RetrainJob, user: User, force: bool = False):
    if job.candidate_version_id is None:
        raise ValueError("Job chưa có mô hình ứng viên")
    if job.status != "passed" and not force:
        raise ValueError("Mô hình không qua cổng chất lượng - cần xác nhận triển khai bắt buộc")
    mv = db.get(ModelVersion, job.candidate_version_id)
    registry.promote(db, mv, user, "promote_retrain" if not force else "promote_retrain_forced")
    job.status = "promoted"
    _append_log(db, job, f"Đã triển khai mô hình v{mv.version}" + (" (bỏ qua cổng chất lượng theo quyết định của quản trị viên)" if force else ""))


def auto_check():
    """Continuous training: gọi định kỳ từ tác vụ nền. Đủ `retrain_auto_min_hard` mẫu khó (báo nhầm + bỏ sót) mới từ
    job trước và đã qua thời gian nghỉ → tự bắt đầu job chính sách "hard". Khi đang có drift kéo dài (sự kiện vận hành
    "drift" đang mở) thì chỉ cần `retrain_drift_min_hard` mẫu khó. Drift mà chưa có mẫu khó → không huấn luyện
    (không có nhãn mới), sự kiện drift đã báo quản trị viên. Mô hình mới vẫn phải qua cổng chất lượng và
    chờ quản trị viên triển khai (không tự đưa lên production)."""
    from datetime import timedelta
    s = get_settings()
    if not (s.retrain_enabled and s.retrain_auto):
        return None
    with SessionLocal() as db:
        if db.scalars(select(RetrainJob).where(RetrainJob.status.in_(ACTIVE))).first():
            return None
        last = db.scalars(select(RetrainJob).order_by(RetrainJob.id.desc())).first()
        if last is not None and last.created_at.replace(tzinfo=None) > (utcnow() - timedelta(hours=s.retrain_auto_cooldown_hours)).replace(tzinfo=None):
            return None
        from . import ops
        n = summary(db)["auto"]["hard_since_last"]
        if n >= s.retrain_auto_min_hard:
            reason = f"Tự động: {n} mẫu khó mới (báo nhầm + bỏ sót) ≥ ngưỡng {s.retrain_auto_min_hard}"
        elif s.retrain_drift_trigger and n >= s.retrain_drift_min_hard and ops.open_event(db, "drift") is not None:
            # drift kéo dài: dữ liệu đã khác lúc huấn luyện → không chờ đủ retrain_auto_min_hard mẫu khó
            reason = (f"Tự động: drift dữ liệu đầu vào kéo dài và có {n} mẫu khó mới ≥ ngưỡng khi drift "
                      f"{s.retrain_drift_min_hard}")
        else:
            return None
        log.info(reason)
        job = start_job(db, None, "hard", reason)
        ops.retrain_started(db, job, reason)
        return job.id

