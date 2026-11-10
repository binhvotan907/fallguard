"""FallGuard worker - chạy mô hình phát hiện té ngã cho các camera được khai báo trên hệ thống.

    cd 09_system/worker
    python -m fallguard_worker --api http://localhost:8000 --token dev-worker-token

Worker lấy danh sách camera + phiên bản mô hình production từ API; khi quản trị viên đổi cấu hình camera hoặc
promote / rollback mô hình, worker tự khởi động lại camera tương ứng với cấu hình mới.
"""
import argparse
import logging
import os
import signal
import sys
import time
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

KLTN = Path(__file__).resolve().parents[3]


def main():
    ap = argparse.ArgumentParser(description="FallGuard worker")
    ap.add_argument("--api", default=os.environ.get("FG_API_URL", "http://localhost:8000"))
    ap.add_argument("--token", default=os.environ.get("FG_WORKER_TOKEN", "dev-worker-token"))
    ap.add_argument("--fallcore-dir", default=os.environ.get("FG_FALLCORE_DIR", str(KLTN / "06_demo")),
                    help="Thư mục chứa fallcore.py / live_demo.py (một nguồn code duy nhất với demo)")
    ap.add_argument("--pose-model", default=os.environ.get("FG_POSE_MODEL",
                                                           str(KLTN / "05_models" / "pose" / "yolo11m-pose_openvino_model")))
    ap.add_argument("--models-dir", default=os.environ.get("FG_MODELS_DIR", str(KLTN / "05_models")),
                    help="Thư mục gói mô hình trên máy worker (registry lưu đường dẫn tương đối với thư mục này)")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--cameras", default="", help="Chỉ chạy các camera id này, vd 1,3 (mặc định: mọi camera đang bật)")
    ap.add_argument("--loop-files", action="store_true", help="Nguồn là file video: phát lặp lại (demo)")
    ap.add_argument("--replay-speed", type=float, default=1.0, help="Camera replay:<file .pkl>: tốc độ phát lại")
    ap.add_argument("--poll", type=float, default=10.0, help="Chu kỳ kiểm tra thay đổi cấu hình (giây)")
    ap.add_argument("--no-video-tests", action="store_true", help="Không nhận video kiểm thử tải lên từ web / app")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    sys.path.insert(0, str(Path(args.fallcore_dir).resolve()))
    from .api import ApiClient
    from .runner import CameraRunner
    from .video_tests import VideoTestRunner

    log = logging.getLogger("worker")
    api = ApiClient(args.api, args.token)
    only = {int(x) for x in args.cameras.split(",") if x.strip()}
    runners: dict[int, tuple[CameraRunner, tuple]] = {}
    stop = {"flag": False}
    signal.signal(signal.SIGINT, lambda *_: stop.update(flag=True))
    vt = None
    if not args.no_video_tests:
        vt = VideoTestRunner(api, args.models_dir, args.pose_model, args.imgsz)
        vt.start()

    def signature(cam, model):
        return (cam["source_url"], cam["privacy_mode"], cam["threshold"], cam["confirm_seconds"], cam["confirm_rule"],
                model["version_id"] if model else None)

    while not stop["flag"]:
        try:
            cfg = api.get_config()
        except Exception as e:
            log.warning("Không lấy được cấu hình từ %s: %s", args.api, e)
            time.sleep(args.poll)
            continue
        model = cfg.get("model")
        if model and not Path(model["package_path"]).is_absolute():
            model["package_path"] = str(Path(args.models_dir) / model["package_path"])
        wanted = {c["id"]: c for c in cfg["cameras"] if not only or c["id"] in only}
        for cid in list(runners):
            r, sig = runners[cid]
            if cid not in wanted or sig != signature(wanted[cid], model) or not r.is_alive():
                why = ("đã tắt / xóa" if cid not in wanted else "cấu hình thay đổi" if sig != signature(wanted[cid], model)
                       else "luồng đã dừng - khởi động lại")
                log.info("Dừng camera %s (%s)", cid, why)
                r.stop()
                r.join(timeout=15)
                del runners[cid]
        if model is None:
            log.warning("Registry chưa có mô hình production")
        else:
            for cid, cam in wanted.items():
                if cid not in runners:
                    r = CameraRunner(cam, model, api, args.pose_model, args.imgsz, args.loop_files, args.replay_speed)
                    r.start()
                    runners[cid] = (r, signature(cam, model))
                    log.info("Bắt đầu camera %s - %s", cid, cam["name"])
        for _ in range(int(args.poll * 10)):
            if stop["flag"]:
                break
            time.sleep(0.1)

    log.info("Đang dừng...")
    if vt is not None:
        vt.stop()
    for r, _ in runners.values():
        r.stop()
    for r, _ in runners.values():
        r.join(timeout=15)
    api.close()


if __name__ == "__main__":
    main()
