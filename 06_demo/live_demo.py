"""Demo phát hiện té ngã trực tiếp từ camera (webcam laptop, camera IP/RTSP hoặc file video).

Ví dụ:
    python live_demo.py --package ../05_models/deployed/XGB --source 0
    python live_demo.py --package ../05_models/deployed/XGB --source rtsp://user:pass@192.168.1.10:554/stream1
    python live_demo.py --package ../05_models/deployed/XGB --source video.mp4 --record out.mp4

Phím tắt: q / ESC thoát - c xác nhận (tắt) cảnh báo - r reset trạng thái - s chụp ảnh màn hình - space tạm dừng.

Cảnh báo được **chốt**: đã báo ngã thì giữ đến khi người đó đứng dậy (thân thẳng ~1,5 giây) hoặc bấm `c`.
`--confirm-gru`: chỉ báo khi XGB và GRU cùng đồng ý (ít báo nhầm hơn ~1/2, bỏ sót nhiều hơn một chút).
`--confirm-lying 1.5`: báo 2 mức - nghi ngã (cam) ngay, chỉ CẢNH BÁO (đỏ, bíp) nếu sau 1,5 s người đó không đứng / ngồi
thẳng (Notebook 35: báo nhầm giảm ~1/2, gần như không mất cú ngã ở test ngoài, cảnh báo chậm thêm 1,5 s).
`--save-dets`: lưu keypoint mọi người từng frame (không lưu ảnh) vào `logs/dets_<thời gian>.pkl` để phát lại / chẩn đoán;
khi đang chạy bấm `m` để đánh dấu thời điểm (vd lúc bắt đầu ngồi xuống / ngã).

Mặc định theo dõi **mọi người** trong khung hình và chạy mô hình cho từng người (Notebook 29/30): người/vật đứng yên
(người khác, tivi, poster) không làm hệ thống bám nhầm. `--single-person` = cách cũ (chọn một người).

Mô hình học trên timeline 30 FPS. Nếu máy xử lý pose chậm hơn 30 FPS, keypoint được nội suy lên nhịp 30 Hz theo
thời gian thật để window 1 giây và vận tốc vẫn đúng thang thời gian.
"""
import argparse
import csv
import os
import pickle
import sys
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")  # ẩn log khởi động của TensorFlow
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fallcore import (COCO17, CONFIRM_RULES, FPS, SKELETON, FallDetector, MultiPersonFallDetector, PoseExtractor, interpolate_rows,  # noqa: E402
                      prepare_frame)


class LatestFrameReader:
    """Đọc camera ở luồng riêng, luôn giữ frame mới nhất (tránh trễ dồn khi xử lý chậm, nhất là với RTSP)."""

    def __init__(self, source):
        self.is_file = not (str(source).isdigit() or str(source).startswith(("rtsp://", "http://", "https://")))
        if str(source).isdigit():
            # Windows: DirectShow mở webcam nhanh hơn nhiều so với backend mặc định (MSMF)
            backend = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
            self.cap = cv2.VideoCapture(int(source), backend)
        else:
            self.cap = cv2.VideoCapture(source)
        if str(source).isdigit():
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            self.cap.set(cv2.CAP_PROP_FPS, 30)
        if not self.cap.isOpened():
            raise RuntimeError(f"Không mở được nguồn video: {source}")
        self.src_fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
        self.frame, self.ts, self.ok, self.idx = None, 0.0, True, -1
        self.realtime, self.t_start = False, None   # realtime=True: file video chạy như camera thật (bỏ frame để theo kịp)
        self.lock = threading.Lock()
        if not self.is_file:
            threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.ok:
            ok, f = self.cap.read()
            with self.lock:
                self.ok = ok
                if ok:
                    self.frame, self.ts, self.idx = f, time.perf_counter(), self.idx + 1

    def read(self):
        if self.is_file:  # file: đọc tuần tự, thời gian lấy theo FPS của file
            if self.realtime:
                if self.t_start is None:
                    self.t_start = time.perf_counter()
                target = int((time.perf_counter() - self.t_start) * self.src_fps)
                while self.idx + 1 < target:          # bỏ các frame "đã trôi qua" trong lúc đang xử lý frame trước
                    if not self.cap.grab():
                        return False, None, self.idx / self.src_fps, self.idx
                    self.idx += 1
            ok, f = self.cap.read()
            self.idx += 1
            return ok, f, self.idx / self.src_fps, self.idx
        with self.lock:
            return self.ok and self.frame is not None, None if self.frame is None else self.frame.copy(), self.ts, self.idx

    def release(self):
        self.ok = False
        self.cap.release()


def beep():
    try:
        import winsound
        threading.Thread(target=lambda: [winsound.Beep(1800, 180) for _ in range(3)], daemon=True).start()
    except Exception:
        print("\a", end="", flush=True)


def draw_skeleton(vis, row, color=(255, 255, 0), label=None):
    pts = {kp: (row.get(f"{kp}_x", np.nan), row.get(f"{kp}_y", np.nan)) for kp in COCO17}
    ok = {kp: np.isfinite(x) and np.isfinite(y) and not (x < 1 and y < 1) for kp, (x, y) in pts.items()}
    for a, b in SKELETON:
        if ok[a] and ok[b]:
            cv2.line(vis, tuple(map(int, pts[a])), tuple(map(int, pts[b])), color, 2)
    for kp, (x, y) in pts.items():
        if ok[kp]:
            cv2.circle(vis, (int(x), int(y)), 3, (0, 255, 255), -1)
    if label and np.isfinite(row.get("bbox_x1", np.nan)):
        x1, y1 = int(row["bbox_x1"]), int(row["bbox_y1"])
        cv2.rectangle(vis, (x1, y1), (int(row["bbox_x2"]), int(row["bbox_y2"])), color, 1)
        cv2.putText(vis, label, (x1, max(y1 - 6, 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)


def draw(frame, row, det, hist, info, alert_until, now, pose_fps, paused, people=None):
    vis = frame.copy()
    h, w = vis.shape[:2]
    if people is None:
        draw_skeleton(vis, row)
    else:
        for pp in people:
            if not pp["seen"] or pp["row"] is None:
                continue
            o = pp["out"]
            sm = o.get("smooth", np.nan)
            color = (0, 0, 255) if pp.get("fallen") else ((0, 140, 255) if (o.get("detecting") or pp.get("pending")) else (255, 255, 0))
            label = f"#{pp['id']} {sm:.2f}" if np.isfinite(sm) else f"#{pp['id']}"
            draw_skeleton(vis, pp["row"], color, label + (" DA NGA" if pp.get("fallen") else (" NGHI NGA" if pp.get("pending") else "")))

    fallen_ids = [pp["id"] for pp in (people or []) if pp.get("fallen")]
    alerting = bool(fallen_ids) if people is not None else now < alert_until
    if alerting:
        cv2.rectangle(vis, (0, 0), (w - 1, h - 1), (0, 0, 255), 10)
        cv2.rectangle(vis, (0, h // 2 - 40), (w, h // 2 + 40), (0, 0, 200), -1)
        cv2.putText(vis, "PHAT HIEN TE NGA!", (w // 2 - 230, h // 2 + 15), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (255, 255, 255), 3, cv2.LINE_AA)
        if people is not None:
            cv2.putText(vis, f"nguoi #{', #'.join(map(str, fallen_ids))} - bam C de xac nhan", (w // 2 - 230, h // 2 + 35),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    elif det.get("detecting"):
        cv2.rectangle(vis, (0, 0), (w - 1, h - 1), (0, 140, 255), 4)

    # bảng thông tin
    panel = np.full((110, w, 3), 25, np.uint8)
    p = det.get("smooth", np.nan)
    p = p if np.isfinite(p) else 0.0
    thr = info["threshold"]
    cv2.putText(panel, f"P(Fall) {p:.2f}  thr {thr:.2f}", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.rectangle(panel, (10, 35), (w - 10, 50), (70, 70, 70), -1)
    cv2.rectangle(panel, (10, 35), (10 + int((w - 20) * p), 50), (0, 0, 255) if p >= thr else (0, 200, 0), -1)
    tx = 10 + int((w - 20) * thr)
    cv2.line(panel, (tx, 32), (tx, 53), (0, 200, 255), 2)
    n_people = sum(1 for pp in (people or []) if pp["seen"])
    pending = any(pp.get("pending") for pp in (people or []))
    status = "TAM DUNG" if paused else ("CANH BAO" if alerting else ("NGHI NGA - DANG XAC NHAN" if pending else
                                                                    ("DANG PHAT HIEN" if det.get("detecting") else "BINH THUONG")))
    who = f"   {n_people} nguoi" if people is not None else ""
    cv2.putText(panel, f"{status}{who}   pose {pose_fps:4.1f} FPS   model {info.get('experiment')}", (10, 75),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1, cv2.LINE_AA)
    # sparkline 3 giây
    if len(hist) > 1:
        xs = np.linspace(10, w - 10, len(hist)).astype(int)
        ys = [int(105 - 25 * (v if np.isfinite(v) else 0)) for v in hist]
        for i in range(1, len(xs)):
            cv2.line(panel, (xs[i - 1], ys[i - 1]), (xs[i], ys[i]), (255, 255, 255), 1)
        cv2.line(panel, (10, int(105 - 25 * thr)), (w - 10, int(105 - 25 * thr)), (0, 200, 255), 1)
    return np.vstack([vis, panel])


def main():
    ap = argparse.ArgumentParser(description="Demo phát hiện té ngã từ camera")
    ap.add_argument("--package", required=True, help="Thư mục gói triển khai (config.json, scaler.json, deploy_config.json, model.keras)")
    ap.add_argument("--source", default="0", help="0 = webcam; rtsp://... = camera IP; hoặc đường dẫn file video")
    ap.add_argument("--pose-model", default="yolo11m-pose.pt", help="Model pose (.pt hoặc thư mục OpenVINO *_openvino_model)")
    ap.add_argument("--imgsz", type=int, default=640, help="Kích thước ảnh vào YOLO (huấn luyện dùng 1280)")
    ap.add_argument("--device", default="cpu", help="cpu / 0 (GPU NVIDIA) / intel:gpu (OpenVINO iGPU)")
    ap.add_argument("--record", default="", help="Ghi video overlay ra file mp4")
    ap.add_argument("--realtime", action="store_true",
                    help="File video: chạy như camera thật (bỏ frame để theo kịp thời gian), nhanh hơn và giống điều kiện chạy trên laptop")
    ap.add_argument("--no-display", action="store_true", help="Không mở cửa sổ (chạy nền / kiểm thử)")
    ap.add_argument("--max-seconds", type=float, default=0, help="Dừng sau N giây (0 = chạy đến khi thoát)")
    ap.add_argument("--file-fps", type=float, default=0, help="Ghi đè FPS của file video nếu metadata sai (vd MCFD: 30)")
    ap.add_argument("--single-person", action="store_true", help="Cách cũ: chỉ chọn một người (mặc định: theo dõi mọi người)")
    ap.add_argument("--confirm-gru", action="store_true", help="Chỉ báo khi XGB và GRU cùng đồng ý (ít báo nhầm hơn)")
    ap.add_argument("--confirm-package", default="", help="Gói GRU dùng cho --confirm-gru (mặc định tự tìm T3_gru)")
    ap.add_argument("--confirm-lying", type=float, default=0.0,
                    help="Giây chờ xác nhận tư thế sau khi nghi ngã (0 = báo ngay; khuyến nghị 1.5)")
    ap.add_argument("--confirm-rule", choices=sorted(CONFIRM_RULES), default="k", help="Quy tắc xác nhận tư thế: k = mặc định (ngồi trước camera thấp không bị coi là nằm), v0 = bản Notebook 35")
    ap.add_argument("--threshold", type=float, default=0,
                    help="Ghi đè ngưỡng cảnh báo (0 = dùng ngưỡng của gói, 0.85). Vd 0.90 = ít báo nhầm hơn nhưng bỏ sót nhiều hơn")
    ap.add_argument("--save-dets", action="store_true",
                    help="Lưu keypoint từng frame (không lưu ảnh) vào logs/dets_<thời gian>.pkl; phím m = đánh dấu thời điểm")
    args = ap.parse_args()

    print("Đang nạp mô hình (khoảng 10-30 giây)...", flush=True)
    det_model = FallDetector(args.package)
    if args.threshold:
        det_model.thr = det_model.info["threshold"] = float(args.threshold)
        det_model.reset()
    pose = PoseExtractor(args.pose_model, imgsz=args.imgsz, device=None if "openvino" in args.pose_model else args.device,
                         half=args.device not in ("cpu", None) and "openvino" not in args.pose_model)
    print("Đang mở camera / nguồn video...", flush=True)
    reader = LatestFrameReader(args.source)
    if args.file_fps and reader.is_file:
        reader.src_fps = args.file_fps
    reader.realtime = bool(args.realtime)
    # video ghi ra: file xử lý đủ frame → 1 frame ghi / 1 frame gốc (đúng FPS gốc); camera / --realtime → 15 FPS,
    # lặp frame theo thời gian thật của luồng để video ghi ra có đúng thời lượng (không nhanh / chậm theo tốc độ máy)
    rec_fps = reader.src_fps if (reader.is_file and not args.realtime) else 15.0
    rec_by_time = not (reader.is_file and not args.realtime)
    writer_box, rec_written = [None], [0]

    def write_rec(vis, stream_t):
        if writer_box[0] is None:
            writer_box[0] = cv2.VideoWriter(args.record, cv2.VideoWriter_fourcc(*"mp4v"), rec_fps, (vis.shape[1], vis.shape[0]))
        n = max(int(round(stream_t * rec_fps)) - rec_written[0], 0 if rec_written[0] else 1) if rec_by_time else 1
        for _ in range(n):
            writer_box[0].write(vis)
        rec_written[0] += n
    print(f"Model: {det_model.info} | pose: {args.pose_model} imgsz={args.imgsz} | nguồn: {args.source} ({reader.src_fps:.0f} FPS)")

    log_dir = Path(__file__).resolve().parent / "logs"
    log_dir.mkdir(exist_ok=True)
    stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
    log_path = log_dir / f"alerts_{stamp}.csv"
    dets_log = {"args": vars(args), "frames": [], "marks": [], "resets": []} if args.save_dets else None
    log = open(log_path, "w", newline="", encoding="utf-8")
    logw = csv.writer(log)
    logw.writerow(["wall_time", "stream_time_s", "episode_start_s", "probability", "person_id"])
    confirm = None
    if args.confirm_gru and not args.single_person:
        here = Path(__file__).resolve().parent
        cands = [args.confirm_package] if args.confirm_package else [here.parent / "05_models" / "candidates" / "T3_gru", here / "models" / "fall_model_T3_gru"]
        pkg2 = next((Path(c) for c in cands if c and (Path(c) / "deploy_config.json").exists()), None)
        if pkg2 is None:
            raise SystemExit("Không tìm thấy gói GRU cho --confirm-gru (dùng --confirm-package)")
        confirm = FallDetector(pkg2)
        print(f"Xác nhận bằng GRU: {confirm.info}")
    multi = None if args.single_person else MultiPersonFallDetector(det_model, confirm=confirm, confirm_lying=args.confirm_lying,
                                                                              **CONFIRM_RULES[args.confirm_rule])
    if multi is not None and args.confirm_lying > 0:
        print(f"Báo 2 mức: chờ xác nhận tư thế {args.confirm_lying:.1f} s sau khi nghi ngã (quy tắc {args.confirm_rule})")
    people, person_alert_until = [], {}

    prev_row, prev_t, t0_stream = None, None, None
    hist = deque(maxlen=90)
    pose_times = deque(maxlen=30)
    alert_until, paused, last_det = 0.0, False, {}
    last_idx = -1
    start = time.perf_counter()
    try:
        while True:
            ok, frame, ts, idx = reader.read()
            if not ok:
                if reader.is_file:
                    break
                time.sleep(0.005)
                continue
            if idx == last_idx:  # chưa có frame mới
                time.sleep(0.002)
                continue
            last_idx = idx
            if paused:
                key = cv2.waitKey(30) & 0xFF if not args.no_display else 255
                if key == ord(" "):
                    paused = False
                elif key in (ord("q"), 27):
                    break
                continue

            img = prepare_frame(frame)
            tp = time.perf_counter()
            if multi is not None:
                dets = pose.detect_all(img)
                pose_times.append(time.perf_counter() - tp)
                if t0_stream is None:
                    t0_stream = ts
                people = multi.update(dets, ts - t0_stream)
                if dets_log is not None:
                    dets_log.setdefault("frame_shape", img.shape[:2])
                    dets_log["frames"].append((ts - t0_stream, np.array(dets, dtype=np.float32, copy=True)))
                now = time.perf_counter()
                for pp in people:
                    if pp.get("cleared"):
                        print(f"[{datetime.now():%H:%M:%S}] Người #{pp['id']} đã đứng dậy → tắt cảnh báo")
                    for alert_frame, ep_start in pp["new_alerts"]:
                        alert_until = person_alert_until[pp["id"]] = now + 3.0
                        beep()
                        logw.writerow([datetime.now().isoformat(timespec="seconds"), round(alert_frame / FPS, 2),
                                       round(ep_start / FPS, 2), round(float(pp["out"].get("smooth", np.nan)), 3), pp["id"]])
                        log.flush()
                        print(f"[{datetime.now():%H:%M:%S}] CẢNH BÁO TÉ NGÃ - người #{pp['id']} (t = {alert_frame / FPS:.1f} s)")
                    pp["alerting"] = now < person_alert_until.get(pp["id"], 0)
                seen = [pp for pp in people if pp["seen"]]
                top = max(seen, key=lambda pp: np.nan_to_num(pp["out"].get("smooth", np.nan), nan=-1.0), default=None)
                last_det = top["out"] if top else {}
                hist.append(last_det.get("smooth", np.nan))
                pose_fps = len(pose_times) / max(sum(pose_times), 1e-9)
                vis = draw(img, None, last_det, list(hist), det_model.info, alert_until, now, pose_fps, paused, people=people)
                if args.record:
                    write_rec(vis, ts - t0_stream)
                if not args.no_display:
                    cv2.imshow("Phat hien te nga - KLTN", vis)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), 27):
                        break
                    if key == ord("r"):
                        multi.reset(); t0_stream = None; hist.clear(); person_alert_until.clear()
                        if dets_log is not None:
                            dets_log["resets"].append(len(dets_log["frames"]))
                    if key == ord("m") and dets_log is not None and dets_log["frames"]:
                        dets_log["marks"].append(dets_log["frames"][-1][0])
                        print(f"[{datetime.now():%H:%M:%S}] Đánh dấu t = {dets_log['marks'][-1]:.1f} s")
                    if key == ord("c") and multi.fallen:
                        print(f"[{datetime.now():%H:%M:%S}] Đã xác nhận cảnh báo người #{', #'.join(map(str, multi.fallen))}")
                        multi.clear()
                    if key == ord("s"):
                        cv2.imwrite(str(log_dir / f"snapshot_{datetime.now():%H%M%S}.jpg"), vis)
                    if key == ord(" "):
                        paused = True
                if args.max_seconds and time.perf_counter() - start > args.max_seconds:
                    break
                continue
            row = pose(img)
            pose_times.append(time.perf_counter() - tp)

            # ---- đưa vào timeline 30 Hz ----
            if t0_stream is None:
                t0_stream, prev_t = ts, ts
                n_steps = 1
            else:
                n_steps = int(round((ts - t0_stream) * FPS)) - int(round((prev_t - t0_stream) * FPS))
            for i in range(1, n_steps + 1):
                r = row if (prev_row is None or i == n_steps) else interpolate_rows(prev_row, row, i / n_steps)
                last_det = det_model.step(r)
                hist.append(last_det["smooth"])
                for alert_frame, ep_start in last_det["new_alerts"]:
                    alert_until = time.perf_counter() + 3.0
                    beep()
                    logw.writerow([datetime.now().isoformat(timespec="seconds"), round(alert_frame / FPS, 2),
                                   round(ep_start / FPS, 2), round(float(last_det["smooth"]), 3)])
                    log.flush()
                    print(f"[{datetime.now():%H:%M:%S}] CẢNH BÁO TÉ NGÃ (t = {alert_frame / FPS:.1f} s)")
            prev_row, prev_t = row, ts

            pose_fps = len(pose_times) / max(sum(pose_times), 1e-9)
            vis = draw(img, row, last_det, list(hist), det_model.info, alert_until, time.perf_counter(), pose_fps, paused)
            if args.record:
                write_rec(vis, ts - t0_stream)
            if not args.no_display:
                cv2.imshow("Phat hien te nga - KLTN", vis)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                if key == ord("r"):
                    det_model.reset(); pose.reset(); prev_row = None; t0_stream = None; hist.clear()
                if key == ord("s"):
                    cv2.imwrite(str(log_dir / f"snapshot_{datetime.now():%H%M%S}.jpg"), vis)
                if key == ord(" "):
                    paused = True
            if args.max_seconds and time.perf_counter() - start > args.max_seconds:
                break
    finally:
        reader.release()
        log.close()
        if writer_box[0] is not None:
            writer_box[0].release()
        cv2.destroyAllWindows()
        print("Log cảnh báo:", log_path)
        if dets_log is not None and dets_log["frames"]:
            dets_path = log_dir / f"dets_{stamp}.pkl"
            with open(dets_path, "wb") as f:
                pickle.dump(dets_log, f)
            print(f"Keypoint {len(dets_log['frames'])} frame, {len(dets_log['marks'])} mốc đánh dấu:", dets_path)


if __name__ == "__main__":
    main()
