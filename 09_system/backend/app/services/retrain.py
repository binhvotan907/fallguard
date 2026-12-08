"""Pipeline tái huấn luyện (MLOps): phản hồi người dùng → dataset Kaggle → kernel kltn-10-retrain → cổng chất lượng → staging.

Các bước của một job (RetrainJob.status):
  pending → exporting (xuất clip + nhãn phản hồi, gói mô hình đang chạy) → uploading (dataset Kaggle)
  → running (kernel kltn-10 trên CPU Kaggle: CV 5 fold + final + test ngoài trên phần giữ riêng)
  → passed / rejected (cổng chất lượng) | failed;  passed (hoặc admin chấp nhận) → promoted (triển khai)

Dữ liệu: mọi phản hồi có clip keypoint (té ngã thật → ngã, báo nhầm → không ngã, báo bỏ sót → ngã), tích lũy từ trước tới nay.

Kích hoạt: quản trị viên bấm (bất kể số phản hồi), hoặc tự động khi số phản hồi mới kể từ job trước ≥ ngưỡng quản trị viên
đặt (cấu hình lưu ở <media_dir>/retrain_config.json). Tắt tự động mà đủ ngưỡng → sự cố "retrain_ready" báo quản trị viên.

Cổng chất lượng (so với mô hình đang chạy, cùng dữ liệu đánh giá) - phải đạt cả 3:
  - VAL PR-AUC (MCFD + Le2i, grouped CV) LỚN HƠN mô hình đang chạy
  - test ngoài giữ riêng, xác nhận tư thế 1,5 s: số cú ngã phát hiện được KHÔNG GIẢM
    và số video sinh hoạt bị báo nhầm KHÔNG TĂNG
Kết quả test ngoài của mô hình đang chạy được lưu lại theo phiên bản (metrics["holdout_confirm_1_5"]) để job sau khỏi chấm lại.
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
HOLDOUT_SET = "half_v1"   # nửa tập giữ riêng cố định; trùng build_kernel.HOLDOUT_SET (kết quả cũ chỉ dùng lại khi cùng tập)
DUP_WINDOW_S = 4.0  # mô phỏng 07/11: báo lặp cùng cú ngã cách 0,2-3,3 s; hai cú ngã liên tiếp khác nhau cách ≥ 6 s (trừ 1 cặp 2,9 s)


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


def _counts(rs) -> dict:
    return {"total": len(rs), "true_fall": sum(a.verdict == "true_fall" and a.resolution != "missed" for a in rs),
            "false_alarm": sum(a.verdict == "false_alarm" for a in rs), "missed": sum(a.resolution == "missed" for a in rs)}


def new_feedback(db: Session, rows=None) -> list:
    """Phản hồi (có clip) được đánh giá sau thời điểm tạo job gần nhất - bộ đếm cho ngưỡng tự động."""
    rows = feedback_query(db) if rows is None else rows
    last = db.scalars(select(RetrainJob).order_by(RetrainJob.id.desc())).first()
    return [a for a in rows if last is None or a.verdict_at is None or a.verdict_at > last.created_at]


# ------------------------------------------------------------------ cấu hình (quản trị viên chỉnh trên web)
CONFIG_LIMITS = {"min_feedback": (1, 1000)}


def _config_path() -> Path:
    return get_settings().media_dir / "retrain_config.json"


def get_config() -> dict:
    s = get_settings()
    cfg = {"auto_enabled": s.retrain_auto, "min_feedback": s.retrain_auto_min_feedback}
    p = _config_path()
    if p.exists():
        try:
            saved = json.loads(p.read_text(encoding="utf-8"))
            cfg.update({k: saved[k] for k in cfg if k in saved})
        except (OSError, ValueError):
            log.warning("không đọc được %s - dùng cấu hình mặc định", p)
    return cfg


def set_config(db: Session, user: User | None, changes: dict) -> dict:
    cfg = get_config()
    if "min_feedback" in changes:
        lo, hi = CONFIG_LIMITS["min_feedback"]
        v = int(changes["min_feedback"])
        if not lo <= v <= hi:
            raise ValueError(f"Ngưỡng phải từ {lo} đến {hi}")
        cfg["min_feedback"] = v
    if "auto_enabled" in changes:
        cfg["auto_enabled"] = bool(changes["auto_enabled"])
    p = _config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    db.add(AuditLog(user_id=user.id if user else None, action="retrain.config", target="retrain", detail=cfg))
    db.commit()
    hub.publish("retrain.updated", {"config": cfg})
    return cfg


def summary(db: Session) -> dict:
    rows = feedback_query(db)
    since = new_feedback(db, rows)
    no_clip = db.scalar(select(func.count(Alert.id)).where(Alert.verdict.is_not(None), Alert.clip_path.is_(None))) or 0
    s, cfg = get_settings(), get_config()
    return {"config": cfg,
            "auto": {"enabled": cfg["auto_enabled"], "min_feedback": cfg["min_feedback"], "new_feedback": len(since),
                     "ready": len(since) >= cfg["min_feedback"]},
            "all": _counts(rows), "since_last_job": _counts(since), "without_clip": no_clip,
            "enabled": s.retrain_enabled, "kernel": s.retrain_kernel, "holdout_exclude": s.retrain_holdout_exclude,
            "active_job": next((j.id for j in db.scalars(select(RetrainJob).where(RetrainJob.status.in_(ACTIVE)))), None)}


# ------------------------------------------------------------------ xuất dữ liệu
POLICY = "Mọi phản hồi: té ngã thật (ngã), báo nhầm (không ngã), báo bỏ sót (ngã)"


def export_feedback(db: Session, out: Path) -> dict:
    media = get_settings().media_dir
    # clip nằm trong thư mục con clips/: khi tải lên Kaggle, cả thư mục được nén thành 1 file zip (-r zip) thay vì gửi từng file
    if out.exists():
        shutil.rmtree(out)
    (out / "clips").mkdir(parents=True)
    rows, stats = [], {"fall": 0, "adl": 0, "alert": 0, "missed": 0, "duplicate": 0}
    last_fall: dict[int, float] = {}
    for a in feedback_query(db):
        src = media / a.clip_path
        if not src.exists():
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
        shutil.copyfile(src, out / "clips" / name)
        rows.append({"alert_id": a.id, "clip_file": name, "label": label, "source": "missed" if missed else "alert", "camera_id": a.camera_id,
                     "onset_t": round(onset, 3), "fall_start_t": round(f0, 3) if label == "fall" else "", "fall_end_t": round(f1, 3) if label == "fall" else ""})
        stats[label] += 1
        stats["missed" if missed else "alert"] += 1
    with open(out / "feedback_labels.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["alert_id", "clip_file", "label", "source", "camera_id", "onset_t", "fall_start_t", "fall_end_t"])
        w.writeheader()
        w.writerows(rows)
    return {"n": len(rows), "policy": "all", **stats}


def cached_old_holdout(db: Session, base: ModelVersion | None) -> dict | None:
    """Kết quả test ngoài giữ riêng (xác nhận 1,5 s) của mô hình đang chạy, nếu đã chấm ở job trước → job mới khỏi chấm lại."""
    if base is None:
        return None
    jobs = db.scalars(select(RetrainJob).where((RetrainJob.base_version_id == base.id) | (RetrainJob.candidate_version_id == base.id))
                      .order_by(RetrainJob.id.desc()))
    for j in jobs:
        if ((j.report or {}).get("kaggle") or {}).get("holdout_set") != HOLDOUT_SET:   # chấm trên tập khác (vd. tập đầy đủ trước đây)
            continue
        h = (((j.report or {}).get("kaggle") or {}).get("holdout_confirm_1_5")) or {}
        res = h.get("old") if j.base_version_id == base.id else h.get("new")   # từng là mô hình gốc / mô hình ứng viên của job đó
        if res and all(k in res for k in ("falls_detected", "falls_total", "adl_alarms", "adl_total")):
            return res
    return None


def _dataset_meta(d: Path, slug: str, title: str):
    (d / "dataset-metadata.json").write_text(json.dumps({"title": title, "id": slug, "licenses": [{"name": "CC0-1.0"}]}), encoding="utf-8")


def _publish_dataset(db: Session, job: RetrainJob, d: Path, slug: str, title: str):
    _dataset_meta(d, slug, title)
    code, out = _kaggle(["datasets", "status", slug], timeout=120)
    exists = code == 0 and ("ready" in out.lower() or "pending" in out.lower())
    # -r zip: thư mục con (clips/) được nén và tải lên một lần - tải hàng trăm file JSON riêng lẻ có thể mất hàng giờ
    args = (["datasets", "version", "-p", str(d), "-m", f"FallGuard retrain job {job.id}", "-q", "-r", "zip"] if exists
            else ["datasets", "create", "-p", str(d), "-q", "-r", "zip"])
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
            stats = export_feedback(db, wd / "feedback")
            job.n_feedback = stats["n"]
            job.report = {**(job.report or {}), "export": stats}
            if (job.report or {}).get("trigger"):
                _append_log(db, job, job.report["trigger"])
            _append_log(db, job, f"Dữ liệu: {POLICY}")
            _append_log(db, job, f"Đã xuất {stats['n']} clip: {stats['fall']} té ngã ({stats['missed']} báo bỏ sót), {stats['adl']} báo nhầm")
            if stats["n"] == 0:
                raise RuntimeError("không có clip phản hồi nào (cần ít nhất 1 cảnh báo đã đánh giá, có clip keypoint)")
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
            old_cached = cached_old_holdout(db, prod)
            job.report = {**(job.report or {}), "old_holdout_cached": old_cached}
            db.commit()
            if old_cached:
                _append_log(db, job, f"Dùng lại kết quả của mô hình đang chạy v{prod.version} trên tập giữ riêng (chỉ chấm mô hình mới)")
            _set(db, job, "uploading", "Tải dữ liệu phản hồi và gói mô hình đang chạy lên Kaggle")
            user = s.kaggle_user
            _publish_dataset(db, job, wd / "feedback", f"{user}/{s.retrain_feedback_dataset}", "FallGuard feedback")
            _publish_dataset(db, job, pd_dir, f"{user}/{s.retrain_production_dataset}", "FallGuard production model")
            sys.path.insert(0, str(SYSTEM_DIR / "mlops" / "retrain"))
            import build_kernel  # noqa: E402
            # mỗi job một kernel riêng: job sau không đè phiên bản / kết quả của job trước trên Kaggle
            kernel_ref = f"{user}/{s.retrain_kernel}-job{job_id}"
            kdir = build_kernel.build(wd / "kernel", job=str(job_id), holdout_exclude=s.retrain_holdout_exclude,
                                      kernel_id=kernel_ref, feedback_dataset=f"{user}/{s.retrain_feedback_dataset}",
                                      production_dataset=f"{user}/{s.retrain_production_dataset}", gpu=s.retrain_gpu,
                                      skip_old=bool(old_cached))
            code, out = _kaggle(["kernels", "push", "-p", str(kdir)], timeout=600)
            if code != 0:
                raise RuntimeError(f"đẩy kernel lỗi: {out[-800:]}")
            job.external_ref = kernel_ref
            job.started_at = utcnow()
            _set(db, job, "running", f"Đã đẩy kernel {job.external_ref} lên Kaggle ({'GPU T4' if s.retrain_gpu else 'CPU'}): CV 5 fold + final + test ngoài giữ riêng")
        except Exception as e:
            log.exception("retrain job %s lỗi", job_id)
            job.finished_at = utcnow()
            _set(db, job, "failed", f"Lỗi: {e}")


def start_job(db: Session, user: User | None, reason: str | None = None) -> RetrainJob:
    """Quản trị viên bấm thì chạy bất kể số phản hồi (cần ít nhất 1 clip lúc xuất); tự động thì auto_check gọi khi đủ ngưỡng."""
    s, cfg = get_settings(), get_config()
    with _lock:
        if db.scalars(select(RetrainJob).where(RetrainJob.status.in_(ACTIVE))).first():
            raise ValueError("Đang có một job tái huấn luyện chạy")
        n_new = len(new_feedback(db))
        job = RetrainJob(status="pending", created_by_id=user.id if user else None,
                         report={"policy": "all", "new_feedback": n_new,
                                 "threshold": cfg["min_feedback"], **({"trigger": reason} if reason else {})})
        db.add(job)
        db.add(AuditLog(user_id=user.id if user else None, action="retrain.start" if user else "retrain.auto", target="retrain",
                        detail={"reason": reason, "new_feedback": n_new}))
        db.commit()
        db.refresh(job)
    from . import ops
    ops.resolve(db, "retrain_ready", f"Đã bắt đầu job tái huấn luyện #{job.id}")
    if not s.retrain_enabled:
        _set(db, job, "failed", "Tái huấn luyện bị tắt (FG_RETRAIN_ENABLED=false)")
        return job
    threading.Thread(target=_pipeline, args=(job.id,), daemon=True, name=f"retrain-{job.id}").start()
    return job


# ------------------------------------------------------------------ theo dõi + cổng chất lượng
def gate(report: dict) -> dict:
    """Mô hình mới phải: VAL PR-AUC > cũ; số cú ngã phát hiện trên tập giữ riêng không giảm; số video sinh hoạt bị báo không tăng."""
    reasons, checks = [], []
    new_v, old_v = (report.get("new") or {}).get("val_pr_auc"), (report.get("old") or {}).get("val_pr_auc")
    if new_v is not None and old_v is not None:
        ok = new_v > old_v
        checks.append({"name": "val_pr_auc", "old": old_v, "new": new_v, "ok": ok})
        if not ok:
            reasons.append(f"VAL PR-AUC không cao hơn mô hình đang chạy ({new_v:.4f} so với {old_v:.4f})")
    else:
        reasons.append("Thiếu VAL PR-AUC (kernel không chạy CV) - không đủ căn cứ")
    h = report.get("holdout_confirm_1_5") or {}
    o, n = h.get("old"), h.get("new")
    if o and n:
        r_old, r_new = o["falls_detected"] / max(o["falls_total"], 1), n["falls_detected"] / max(n["falls_total"], 1)
        # cùng tập giữ riêng → so số cú ngã; khác số video (hiếm) thì so tỉ lệ
        ok_r = n["falls_detected"] >= o["falls_detected"] if n["falls_total"] == o["falls_total"] else r_new >= r_old
        ok_f = n["adl_alarms"] <= o["adl_alarms"]
        checks.append({"name": "holdout_recall", "old": round(r_old, 4), "new": round(r_new, 4), "ok": ok_r,
                       "old_detail": f"{o['falls_detected']}/{o['falls_total']}", "new_detail": f"{n['falls_detected']}/{n['falls_total']}"})
        checks.append({"name": "holdout_false_alarms", "old": o["adl_alarms"], "new": n["adl_alarms"], "ok": ok_f,
                       "old_detail": f"{o['adl_alarms']}/{o['adl_total']}", "new_detail": f"{n['adl_alarms']}/{n['adl_total']}"})
        if not ok_r:
            reasons.append(f"Phát hiện ngã trên tập giữ riêng giảm ({n['falls_detected']}/{n['falls_total']} so với "
                           f"{o['falls_detected']}/{o['falls_total']})")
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
    # mô hình đang chạy: kernel bỏ qua khi đã có kết quả từ job trước → điền lại (báo cáo job này cũng là bộ đệm cho job sau)
    h = report.setdefault("holdout_confirm_1_5", {})
    cached = (job.report or {}).get("old_holdout_cached")
    if not h.get("old") and cached:
        h["old"] = cached
        report["holdout_old_source"] = "cache"
    # mô hình đang chạy là bản tái huấn luyện → VAL PR-AUC cũ lấy từ chính phiên bản đó (cùng cách đo, seed 7)
    if base and base.experiment != (report.get("old") or {}).get("experiment") and (base.metrics or {}).get("val_pr_auc") is not None:
        report["old"] = {"experiment": base.experiment, "val_pr_auc": float(base.metrics["val_pr_auc"]), "source": f"v{base.version}"}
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
    """Gọi định kỳ từ tác vụ nền (và ngay sau mỗi lần người dùng đánh giá / báo bỏ sót).

    Đủ ngưỡng phản hồi mới (té ngã thật + báo nhầm + bỏ sót, kể từ job trước; quản trị viên đặt trên web):
      - bật tự động → tự bắt đầu job, báo quản trị viên;
      - tắt tự động → mở sự cố "retrain_ready" (một lần, kèm thông báo đẩy) để quản trị viên bấm khi muốn.
    Mô hình mới vẫn phải qua cổng chất lượng và chờ quản trị viên triển khai (không tự đưa lên production)."""
    s = get_settings()
    if not s.retrain_enabled:
        return None
    from . import ops
    with SessionLocal() as db:
        if db.scalars(select(RetrainJob).where(RetrainJob.status.in_(ACTIVE))).first():
            return None
        cfg = get_config()
        n, need = len(new_feedback(db)), cfg["min_feedback"]
        if n < need:
            ops.resolve(db, "retrain_ready", f"Chưa đủ phản hồi mới ({n}/{need})")   # vd. quản trị viên nâng ngưỡng
            return None
        if not cfg["auto_enabled"]:
            ops.retrain_ready(db, n, need)
            return None
        reason = f"Tự động: {n} phản hồi mới ≥ ngưỡng {need}"
        log.info(reason)
        try:
            job = start_job(db, None, reason)
        except ValueError:          # job khác vừa bắt đầu
            return None
        ops.retrain_started(db, job, reason)
        return job.id


def check_after_feedback():
    """Gắn vào BackgroundTasks của API sau khi có phản hồi mới: kiểm tra ngưỡng ngay, không chờ vòng nền 2 phút."""
    try:
        auto_check()
    except Exception:
        log.exception("kiểm tra tái huấn luyện sau phản hồi lỗi")

