"""Ghi lịch sử thực nghiệm của khóa luận (04_results) vào MLflow Tracking.

Mỗi nhóm thí nghiệm → một experiment, mỗi dòng của experiments_log*.csv → một run (thời điểm chạy gốc, tham số cấu hình,
mọi chỉ số VAL / OOF / hậu xử lý, file kết quả nhỏ của thí nghiệm làm artifact). Hai job tái huấn luyện mô phỏng
(04_results/16_retrain) → experiment "FallGuard - Tái huấn luyện" kèm mô hình ứng viên (pyfunc, không đăng ký registry
vì chúng nằm trong CSDL mô phỏng). Chạy lại nhiều lần không tạo trùng (khóa: tag fallguard.key).

    python 09_system/mlops/mlflow/backfill.py --tracking-uri http://localhost:5000

Không huấn luyện lại gì - chỉ đọc file kết quả đã có, chạy vài phút trên CPU.
"""
import argparse
import ast
import csv
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
SYSTEM = Path(__file__).resolve().parents[2]
KLTN = SYSTEM.parent
RES = KLTN / "04_results"
sys.path.insert(0, str(SYSTEM / "backend"))

from app.services import mlflow_sync as ms  # noqa: E402

NB04 = "kltn-04-huan-luyen-mo-hinh"
GROUPS = [
    ("KLTN 02.1 - Tối ưu vòng 1 (1D-CNN)", ["02_optimization/round1/experiments_log_v3.csv"], NB04,
     "Thay đổi riêng lẻ trên baseline V2: vùng bỏ qua, bỏ vị trí tuyệt đối, điểm giữa, đặc trưng hình dạng, window dài."),
    ("KLTN 02.2 - Tối ưu vòng 2", ["02_optimization/round2/experiments_log_v3.csv"], NB04,
     "Sửa keypoint (0,0), ghép các thay đổi có lợi, augmentation nhiễu / mất keypoint; 2 seed mỗi cấu hình."),
    ("KLTN 02.3 - Tối ưu vòng 3 (GRU, TCN, focal)", ["02_optimization/round3/experiments_log_v3.csv"], NB04,
     "Tune hậu xử lý theo giây báo sai / giờ; so sánh time-warp, GRU, TCN, focal loss."),
    ("KLTN 05 - Huấn luyện đa bộ dữ liệu (T0-T4)", ["05_multidataset_training/T0-T4_le2i_aug/experiments_log_all.csv"], NB04,
     "Thêm Le2i vào 5 fold, augmentation FPS thấp và hình học mô phỏng điều kiện triển khai."),
    ("KLTN 06 - So sánh GRU / LSTM / RF / XGBoost", ["06_model_comparison/lstm_rf_xgb/experiments_log_v3.csv",
                                                     "06_model_comparison/xgb_final/experiments_log_v3.csv"], NB04,
     "Cùng dữ liệu và giao thức T3; mô hình cây trên 6 thống kê của cửa sổ. XGBoost được chọn triển khai."),
    ("KLTN 09 - XGBoost đặc trưng mở rộng (43 đặc trưng)", ["09_xgb_ext_features/experiments_log_v3.csv"], NB04,
     "Thêm gia tốc hông, đầu, góc khớp (6 đặc trưng) vào XGBoost."),
    ("KLTN 11 - Thêm UP-Fall và mẫu âm khó", ["11_upfall_hardneg/experiments_log_v3.csv", "11_upfall_hardneg/experiments_log_s42.csv"],
     "kltn-04b-upfall-hardneg", "UP-Fall 10 người × 2 camera ± trọng số mẫu âm khó ×3. Không triển khai (báo nhầm test ngoài tăng)."),
    ("KLTN 13 - Vận tốc nhiều tick (vel_lag)", ["13_vel_smoothing/mcfd_experiments_v3/experiments_log_v3.csv"], NB04,
     "Vận tốc tính qua k = 1 / 3 / 5 tick. k = 3 (M37_lag3_s7) là mô hình đang triển khai."),
]
SKIP_COLS = {"experiment", "timestamp", "config"}
ART_EXT = {".csv", ".json", ".png", ".md", ".txt", ".log"}


def parse_cfg(s: str) -> dict:
    for f in (json.loads, ast.literal_eval):
        try:
            v = f(s)
            if isinstance(v, dict):
                return v
        except Exception:
            pass
    return {}


def flatten(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(flatten(v, key + "."))
        else:
            out[key] = json.dumps(v, ensure_ascii=False) if isinstance(v, (list, tuple)) else v
    return out


def ts_ms(s: str) -> int | None:
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return int(datetime.strptime(s.strip(), fmt).timestamp() * 1000)
        except Exception:
            pass
    return None


def existing_keys(c, exp_id: str) -> set[str]:
    return {r.data.tags.get("fallguard.key") for r in c.search_runs([exp_id], max_results=5000)}


def log_small_files(c, run_id: str, d: Path, dest: str | None = None, budget: int = 6_000_000):
    used = 0
    for f in sorted(d.iterdir()):
        if f.is_file() and f.suffix.lower() in ART_EXT and f.stat().st_size < 2_000_000 and used + f.stat().st_size <= budget:
            c.log_artifact(run_id, str(f), dest)
            used += f.stat().st_size


def backfill_groups(c):
    n_new = 0
    for name, files, notebook, desc in GROUPS:
        exp = ms.experiment_id(c, name, f"{desc}\n\nNguồn: 04_results/{files[0].rsplit('/', 1)[0]} - notebook Kaggle `{notebook}`.")
        have = existing_keys(c, exp)
        for rel in files:
            path = RES / rel
            base = path.parent
            for row in csv.DictReader(open(path, encoding="utf-8")):
                exp_name = row["experiment"]
                key = f"{rel}#{exp_name}"
                if key in have:
                    continue
                start = ts_ms(row.get("timestamp", ""))
                seed = re.search(r"_s(\d+)$", exp_name)
                cfg = parse_cfg(row.get("config", ""))
                tags = {"fallguard.key": key, ms.TAG_EXP: exp_name, "fallguard.source": "04_results", "notebook": notebook,
                        "results_dir": f"04_results/{base.relative_to(RES).as_posix()}", "seed": seed.group(1) if seed else None,
                        "model_type": cfg.get("model")}
                r = c.create_run(exp, start_time=start, run_name=exp_name, tags={k: v for k, v in tags.items() if v})
                params, metrics = {f"config.{k}": v for k, v in flatten(cfg).items()}, {}
                for k, v in row.items():
                    if k in SKIP_COLS or v in (None, ""):
                        continue
                    try:
                        metrics[k] = float(v)
                    except ValueError:
                        params[k] = v
                ms.log_run_data(c, r.info.run_id, params, metrics, ts_ms=start)
                for d in (base / exp_name, base / "mcfd_experiments_v3" / exp_name):
                    if d.is_dir():
                        log_small_files(c, r.info.run_id, d, "results")
                        break
                rt = row.get("runtime_min")
                end = start + int(float(rt) * 60_000) if start and rt not in (None, "") else start
                c.set_terminated(r.info.run_id, end_time=end)
                n_new += 1
        print(f"  {name}: {len(existing_keys(c, exp))} run")
    return n_new


def backfill_retrain(c):
    exp = ms.experiment_id(c, ms.EXP_RETRAIN, "Mỗi run = một job tái huấn luyện từ phản hồi người dùng (kernel Kaggle kltn-10-retrain).")
    have = existing_keys(c, exp)
    sys.path.insert(0, str(SYSTEM / "backend"))
    from app.services.retrain import gate   # cổng chất lượng của hệ thống (cùng ngưỡng mặc định)
    jobs = [("job2_tat_ca_phan_hoi", 2, "all", "retrain_job0002"), ("job3_mau_kho", 3, "hard", "retrain_job0003")]
    for folder, job_id, policy, pkg in jobs:
        key = f"16_retrain/{folder}"
        if key in have:
            continue
        d = RES / "16_retrain" / folder
        rep = json.loads((d / "retrain_report.json").read_text(encoding="utf-8"))
        labels = list(csv.DictReader(open(d / "feedback_labels.csv", encoding="utf-8")))
        export = {"n": len(labels), "fall": sum(r["label"] == "fall" for r in labels), "adl": sum(r["label"] == "adl" for r in labels),
                  "missed": sum(r["source"] == "missed" for r in labels)}
        params, metrics, tags = ms.retrain_run_data({"policy": policy, "kaggle": rep, "gate": gate(rep), "export": export})
        params.update({"base_model": "v5 M37_lag3_s7", "kaggle_kernel": "bnhvtn/kltn-10-retrain", "holdout_exclude": "8,11,13,15,17",
                       "gpu": job_id == 3})
        start = int((d / "kltn-10-retrain.log").stat().st_mtime * 1000) if (d / "kltn-10-retrain.log").exists() else None
        r = c.create_run(exp, run_name=f"retrain-job-{job_id} (mô phỏng 07/11)", start_time=start,
                         tags={"fallguard.key": key, "fallguard.retrain_job": str(job_id), "fallguard.source": "04_results/16_retrain",
                               "simulation": "UP-Fall nhóm A (người 8, 11, 13, 15, 17), người chăm sóc ảo", ms.TAG_EXP: pkg, **tags})
        ms.log_run_data(c, r.info.run_id, params, metrics, ts_ms=start)
        log_small_files(c, r.info.run_id, d, "results")
        c.set_terminated(r.info.run_id, end_time=start)
        pkg_dir = KLTN / "05_models" / "candidates" / pkg
        if (pkg_dir / "deploy_config.json").exists():
            ms.log_package_model(c, r.info.run_id, pkg_dir)
        print(f"  retrain job {job_id}: gate {tags['gate']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tracking-uri", default=os.environ.get("FG_MLFLOW_TRACKING_URI", "http://localhost:5000"))
    a = ap.parse_args()
    os.environ["FG_MLFLOW_TRACKING_URI"] = a.tracking_uri
    from app.core.config import get_settings
    get_settings.cache_clear()
    c = ms._client()
    print("MLflow:", a.tracking_uri)
    n = backfill_groups(c)
    backfill_retrain(c)
    print(f"Xong: {n} run thí nghiệm mới.")


if __name__ == "__main__":
    main()
