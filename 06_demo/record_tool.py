"""Quay video webcam có đánh dấu mốc té ngã, để làm bộ test thật cho mô hình.

Video lưu là hình gốc (không vẽ gì). Cửa sổ xem trước hiện đúng khung hình mô hình nhìn thấy (đã cắt 3:2) kèm khung xương
từ YOLO nano để kiểm tra camera có thấy toàn thân không; khung xương chỉ để xem, không ảnh hưởng video lưu.

Mỗi lần quay tạo 3 file trong recordings/:
    <ten>.mp4              video gốc
    <ten>_frames.csv       thời điểm thật của từng frame (webcam không giữ FPS cố định)
    <ten>_labels.json      các khoảng té ngã / sinh hoạt đã đánh dấu + mô tả vị trí camera

Phím khi quay (bấm khi cửa sổ quay đang được chọn):
    SPACE  bắt đầu ngã (lúc bắt đầu mất thăng bằng) → bấm lần nữa khi đã nằm hẳn trên sàn
    a      bắt đầu / kết thúc một hành động sinh hoạt dễ nhầm (ngồi xuống, nằm sofa, cúi nhặt đồ...)
    u      hủy mốc vừa đánh dấu (nếu bấm nhầm)
    q/ESC  dừng và lưu (đóng cửa sổ hoặc Ctrl+C cũng lưu)

Ví dụ:
    python record_tool.py --name A_01 --camera-note "laptop trên tủ cao 1.8 m, nhìn chéo xuống"
"""
import argparse
import csv
import json
import os
import sys
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


class Grabber:
    """Đọc webcam ở luồng riêng; mỗi frame kèm thời điểm thật lúc nhận."""

    def __init__(self, source, width, height, fps):
        backend = cv2.CAP_DSHOW if os.name == "nt" and str(source).isdigit() else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(int(source) if str(source).isdigit() else source, backend)
        # MJPG: phần lớn webcam chỉ đạt 30 FPS ở 720p khi dùng MJPG (mặc định YUY2 thường chỉ 5-10 FPS)
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_FPS, fps)
        if not self.cap.isOpened():
            raise RuntimeError(f"Không mở được camera {source}")
        self.queue, self.ok = [], True
        self.lock = threading.Lock()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.ok:
            ok, f = self.cap.read()
            t = time.perf_counter()
            if not ok:
                self.ok = False
                break
            with self.lock:
                self.queue.append((t, f))

    def get_all(self):
        with self.lock:
            q, self.queue = self.queue, []
        return q

    def release(self):
        self.ok = False
        time.sleep(0.1)
        self.cap.release()


class PosePreview:
    """Chạy YOLO nano trên frame mới nhất ở luồng riêng, chỉ để vẽ khung xương lên cửa sổ xem trước."""

    def __init__(self, model_path):
        from fallcore import PoseExtractor
        self.pose = PoseExtractor(model_path, imgsz=640, device=None, half=False)
        self.frame, self.row, self.ok = None, None, True
        self.lock = threading.Lock()
        threading.Thread(target=self._loop, daemon=True).start()

    def submit(self, img720):
        with self.lock:
            self.frame = img720

    def _loop(self):
        while self.ok:
            with self.lock:
                f, self.frame = self.frame, None
            if f is None:
                time.sleep(0.01)
                continue
            row = self.pose(f)
            with self.lock:
                self.row = row

    def latest(self):
        with self.lock:
            return self.row


def draw_skeleton(img, row):
    from fallcore import COCO17, SKELETON
    import numpy as np
    if row is None:
        return 0
    pts = {kp: (row.get(f"{kp}_x"), row.get(f"{kp}_y")) for kp in COCO17}
    ok = {kp: p for kp, p in pts.items() if p[0] is not None and np.isfinite(p[0]) and np.isfinite(p[1]) and (p[0] >= 1 or p[1] >= 1)}
    for a, b in SKELETON:
        if a in ok and b in ok:
            cv2.line(img, tuple(map(int, ok[a])), tuple(map(int, ok[b])), (0, 255, 255), 2, cv2.LINE_AA)
    for p in ok.values():
        cv2.circle(img, tuple(map(int, p)), 3, (0, 200, 0), -1)
    return len(ok)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="0", help="0 = webcam mặc định, 1 = camera thứ hai, hoặc rtsp://...")
    ap.add_argument("--name", default="", help="Tên bản ghi (mặc định: thời gian hiện tại)")
    ap.add_argument("--camera-note", default="", help="Mô tả vị trí camera: độ cao, góc nhìn, phòng...")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--no-pose", action="store_true", help="Không vẽ khung xương xem trước (nhẹ máy hơn)")
    nano = next((p for p in (HERE / "models" / "pose" / "yolo11n-pose_openvino_model",
                             HERE.parent / "05_models" / "pose" / "yolo11n-pose_openvino_model",
                             HERE.parent / "models" / "pose" / "yolo11n-pose_openvino_model") if p.exists()), "yolo11n-pose.pt")
    ap.add_argument("--pose-model", default=str(nano))
    ap.add_argument("--out", default=str(HERE / "recordings"))
    args = ap.parse_args()

    name = args.name or datetime.now().strftime("rec_%Y%m%d_%H%M%S")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if (out / f"{name}.mp4").exists():
        raise SystemExit(f"Đã có bản ghi tên {name}, hãy đặt tên khác")

    preview = None
    if not args.no_pose:
        print("Đang nạp YOLO nano để xem trước khung xương...", flush=True)
        try:
            preview = PosePreview(args.pose_model)
        except Exception as e:  # không có model / ultralytics → vẫn quay bình thường
            print(f"  Không nạp được ({type(e).__name__}: {e}) → quay không có khung xương")
    from fallcore import prepare_frame

    grab = Grabber(args.source, args.width, args.height, args.fps)
    writer, n, t0, now = None, 0, None, 0.0
    fall_open = adl_open = None
    falls, adls, events = [], [], []
    recent = deque(maxlen=90)
    frames_csv = open(out / f"{name}_frames.csv", "w", newline="", encoding="utf-8")
    fw = csv.writer(frames_csv)
    fw.writerow(["frame", "t_s"])
    win_name = "Quay video test - KLTN"
    print(f"Đang quay: {out / (name + '.mp4')}\nSPACE = mốc ngã, a = mốc sinh hoạt, u = hủy mốc, q = dừng")
    try:
        while True:
            batch = grab.get_all()
            if not batch:
                if not grab.ok:
                    break
                time.sleep(0.003)
                continue
            for t, f in batch:
                if writer is None:
                    h, w = f.shape[:2]
                    writer = cv2.VideoWriter(str(out / f"{name}.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), args.fps, (w, h))
                    t0 = t
                writer.write(f)
                fw.writerow([n, f"{t - t0:.4f}"])
                recent.append(t)
                n += 1
            now = batch[-1][0] - t0
            fps_now = (len(recent) - 1) / (recent[-1] - recent[0]) if len(recent) > 10 and recent[-1] > recent[0] else 0.0

            vis = prepare_frame(batch[-1][1])  # đúng khung hình mô hình nhìn thấy
            n_kp = None
            if preview is not None:
                preview.submit(vis.copy())
                n_kp = draw_skeleton(vis, preview.latest())
            state = "DANG NGA" if fall_open is not None else ("SINH HOAT" if adl_open is not None else "")
            color = (0, 0, 255) if fall_open is not None else ((0, 165, 255) if adl_open is not None else (255, 255, 255))
            cv2.rectangle(vis, (0, 0), (720, 62), (0, 0, 0), -1)
            cv2.circle(vis, (16, 18), 7, (0, 0, 255), -1)
            cv2.putText(vis, f"REC {now:5.1f}s | nga: {len(falls)} | sinh hoat: {len(adls)} {state}", (30, 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)
            fps_col = (0, 200, 0) if fps_now >= 20 else (0, 0, 255)
            cv2.putText(vis, f"camera {fps_now:4.1f} FPS" + ("  (THAP: them den / doi --width 640 --height 480)" if 0 < fps_now < 20 else ""),
                        (10, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.5, fps_col, 1, cv2.LINE_AA)
            if n_kp is not None and n_kp < 8:
                cv2.putText(vis, "KHONG THAY DU NGUOI - lui xa / chinh camera", (10, 470), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                            (0, 0, 255), 2, cv2.LINE_AA)
            cv2.imshow(win_name, vis)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27) or cv2.getWindowProperty(win_name, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key == ord(" "):
                if fall_open is None:
                    fall_open = now
                    print(f"  [{now:6.1f}s] bắt đầu ngã")
                else:
                    falls.append([round(fall_open, 2), round(now, 2)])
                    events.append("fall")
                    print(f"  [{now:6.1f}s] kết thúc ngã ({now - fall_open:.1f}s)")
                    fall_open = None
            elif key == ord("a"):
                if adl_open is None:
                    adl_open = now
                    print(f"  [{now:6.1f}s] bắt đầu sinh hoạt")
                else:
                    adls.append([round(adl_open, 2), round(now, 2)])
                    events.append("adl")
                    print(f"  [{now:6.1f}s] kết thúc sinh hoạt")
                    adl_open = None
            elif key == ord("u"):
                if fall_open is not None or adl_open is not None:
                    fall_open = adl_open = None
                    print("  hủy mốc đang mở")
                elif events:
                    (falls if events.pop() == "fall" else adls).pop()
                    print("  hủy mốc vừa đánh dấu")
    except KeyboardInterrupt:
        print("  (Ctrl+C) dừng quay")
    finally:
        grab.release()
        if preview is not None:
            preview.ok = False
        if writer is not None:
            writer.release()
        frames_csv.close()
        cv2.destroyAllWindows()
        dur = now if n else 0.0
        labels = {"video": f"{name}.mp4", "frames": n, "duration_s": round(dur, 2),
                  "measured_fps": round(n / dur, 2) if dur else None, "falls": falls, "adl": adls,
                  "camera_note": args.camera_note, "recorded_at": datetime.now().isoformat(timespec="seconds")}
        json.dump(labels, open(out / f"{name}_labels.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print(f"Đã lưu {n} frame ({dur:.1f}s, {labels['measured_fps']} FPS) | {len(falls)} lần ngã, {len(adls)} đoạn sinh hoạt")
        if labels["measured_fps"] and labels["measured_fps"] < 20:
            print("  CHÚ Ý: FPS thấp → bật thêm đèn, hoặc thử --width 640 --height 480")


if __name__ == "__main__":
    main()
