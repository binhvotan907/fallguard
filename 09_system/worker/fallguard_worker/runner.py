"""Xử lý một camera: đọc luồng → YOLO-pose → MultiPersonFallDetector (fallcore, giống hệt demo) → gửi sự kiện lên API.

Sự kiện cảnh báo gửi theo `key` riêng của từng cú ngã:
    suspected (bắt đầu chờ xác nhận tư thế) → confirmed | cancelled;  confirmed → cleared (người đó tự đứng dậy)
Ngoài ra: tóm tắt dự đoán mỗi giây, chỉ số vận hành (heartbeat 2 s), mẫu đặc trưng (giám sát drift), ảnh / keypoint
quanh thời điểm ngã, và khung hình trực tiếp khi có người đang xem.
"""
import json
import logging
import threading
import time
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import numpy as np

from fallcore import CONFIRM_RULES, FPS, FallDetector, MultiPersonFallDetector, PoseExtractor, prepare_frame
from live_demo import LatestFrameReader

from .api import ApiClient
from .render import jpeg, render

log = logging.getLogger("worker.camera")

class FileAsCamera:
    """File video phát như camera thật: luồng riêng đọc file đúng tốc độ gốc và giữ khung mới nhất.
    Luồng phân tích lấy khung mới nhất (bỏ khung khi chậm, như camera thật), luồng xem trực tiếp gửi hình mượt
    không phải chờ YOLO + mô hình. Hết file: read() trả ok = False."""

    is_file = True
    threaded = True

    def __init__(self, source: str):
        import cv2
        self.cap = cv2.VideoCapture(source)
        if not self.cap.isOpened():
            raise RuntimeError(f"Không mở được nguồn video: {source}")
        self.src_fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
        self.frame, self.idx, self.ok = None, -1, True
        self.lock = threading.Lock()
        threading.Thread(target=self._loop, daemon=True, name="file-reader").start()

    def _loop(self):
        t0 = time.perf_counter()
        while self.ok:
            ok, f = self.cap.read()
            if not ok:
                with self.lock:
                    self.ok = False
                break
            with self.lock:
                self.frame, self.idx = f, self.idx + 1
            wait = t0 + (self.idx + 1) / self.src_fps - time.perf_counter()
            if wait > 0:
                time.sleep(wait)

    def read(self):
        with self.lock:
            if self.frame is None:
                return (self.ok, None, 0.0, -1) if self.ok else (False, None, 0.0, self.idx)
            if not self.ok:
                return False, None, self.idx / self.src_fps, self.idx
            return True, self.frame.copy(), self.idx / self.src_fps, self.idx

    def release(self):
        self.ok = False
        self.cap.release()


class DetsReplay:
    """Camera mô phỏng: phát lại keypoint đã lưu bằng `live_demo.py --save-dets` (source_url = "replay:<đường dẫn .pkl>").
    Không cần camera / YOLO - dùng để demo và kiểm thử toàn hệ thống. speed > 1: phát nhanh hơn thời gian thật."""

    is_file = True

    def __init__(self, path: str, speed: float = 1.0):
        import pickle
        d = pickle.load(open(path, "rb"))
        self.frames = d["frames"]
        h, w = d.get("frame_shape", (480, 720))
        self.blank = np.zeros((h, w, 3), np.uint8)
        self.speed, self.i, self.start, self.dets = float(speed), -1, None, None
        self.offset, self.last_t = 0.0, -1.0

    def read(self):
        if self.start is None:
            self.start = time.perf_counter()
        self.i += 1
        if self.i >= len(self.frames):
            return False, None, 0.0, self.i
        t, dets = self.frames[self.i]
        if t + self.offset <= self.last_t:            # log có bấm r (reset) → thời gian về 0: nối tiếp cho tăng dần
            self.offset = self.last_t + 1 / FPS - t
        t = self.last_t = t + self.offset
        wait = self.start + t / self.speed - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
        self.dets = np.asarray(dets, np.float32).reshape(-1, 56)
        return True, self.blank, float(t), self.i

    def release(self):
        pass


HEARTBEAT_S, FLUSH_S, CLIP_BEFORE_S, CLIP_AFTER_S, BUFFER_S, LIVE_FPS = 2.0, 5.0, 10.0, 5.0, 90.0, 8.0
PREVIEW_FPS = 12.0   # camera thật: hình xem trực tiếp lấy khung mới nhất, tách khỏi tốc độ chạy mô hình
LOST_S, RECONNECT_S = 10.0, 5.0   # camera mạng không có khung mới quá LOST_S giây → mở lại sau RECONNECT_S giây


class CameraLost(RuntimeError):
    """Camera mạng ngừng gửi khung hình (điện thoại tắt màn hình, Wi-Fi chập chờn...)."""


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def fnum(v):
    return None if v is None or not np.isfinite(v) else round(float(v), 4)


class CameraRunner(threading.Thread):
    def __init__(self, cam: dict, model: dict, api: ApiClient, pose_model: str, imgsz: int, loop_files: bool,
                 replay_speed: float = 1.0):
        super().__init__(daemon=True, name=f"cam-{cam['id']}")
        self.replay_speed = replay_speed
        self.cam, self.model_cfg, self.api = cam, model, api
        self.pose_model, self.imgsz, self.loop_files = pose_model, imgsz, loop_files
        self._halt = threading.Event()
        self.pool = ThreadPoolExecutor(1, thread_name_prefix=f"live-{cam['id']}")
        self._live_busy = False

    @property
    def cid(self) -> int:
        return self.cam["id"]

    def stop(self):
        self._halt.set()

    # ------------------------------------------------------------------ vòng đời
    def run(self):
        while not self._halt.is_set():
            try:
                ended = self._run()
                if not self.loop_files:
                    if ended:
                        self._idle_after_file()
                    break
            except CameraLost as e:                 # mất tín hiệu: báo lên web rồi mở lại camera (mô hình đã nạp sẵn, mở lại nhanh)
                log.warning("camera %s: %s", self.cid, e)
                self.api.heartbeat({"camera_id": self.cid, "status": "error", "message": str(e)})
                self._halt.wait(RECONNECT_S)
            except Exception as e:
                log.exception("camera %s lỗi", self.cid)
                self.api.heartbeat({"camera_id": self.cid, "status": "error", "message": str(e)[:500]})
                self._halt.wait(10)

    def _hb(self, status: str, message: str | None = None, **metrics) -> dict:
        return self.api.heartbeat({"camera_id": self.cid, "status": status, "message": message,
                                   "model_version": self.model_cfg["label"], **metrics})

    def _idle_after_file(self):
        """Nguồn là file, không --loop-files: phát hết thì dừng, nhưng vẫn gửi heartbeat để camera không bị coi là mất kết
        nối (tránh sự cố "Camera mất kết nối") và vẫn nhận lệnh "báo bỏ sót" cho các cú ngã cuối (bộ đệm keypoint 90 s).
        Tắt rồi bật lại camera trên web, hoặc chạy lại worker, để phát lại từ đầu."""
        log.info("camera %s: đã phát hết video - dừng phát", self.cid)
        while not self._halt.is_set():
            try:
                res = self._hb("online", "Đã phát hết video. Tắt rồi bật lại camera để phát lại")
                for c in res.get("commands", []):
                    self._command(c)
            except Exception:
                log.exception("camera %s: heartbeat sau khi phát hết video lỗi", self.cid)
            self._halt.wait(HEARTBEAT_S)

    def _build(self):
        self._hb("starting", "Đang nạp mô hình")
        det = FallDetector(self.model_cfg["package_path"])
        thr = self.cam.get("threshold") or self.model_cfg.get("threshold")
        if thr and abs(float(thr) - det.thr) > 1e-9:
            det.thr = det.info["threshold"] = float(thr)
            det.reset()
        multi = MultiPersonFallDetector(det, confirm_lying=float(self.cam["confirm_seconds"]),
                                        **CONFIRM_RULES[self.cam.get("confirm_rule") or "k"])
        src = str(self.cam["source_url"])
        if src.startswith("replay:"):
            return det, multi, None, DetsReplay(src[len("replay:"):], self.replay_speed)
        pose = PoseExtractor(self.pose_model, imgsz=self.imgsz, device=None if "openvino" in self.pose_model else "cpu")
        self._hb("starting", "Đang mở camera")
        reader = LatestFrameReader(src)
        if reader.is_file:              # file video chạy như camera thật (đọc ở luồng riêng, xem trực tiếp mượt)
            reader.release()
            reader = FileAsCamera(src)
        return det, multi, pose, reader

    def _run(self):
        det, multi, pose, reader = self._build()
        self.det, self.multi = det, multi
        log.info("camera %s (%s) chạy - mô hình %s, ngưỡng %.2f, xác nhận %.1f s quy tắc %s", self.cid, self.cam["name"],
                 self.model_cfg["label"], det.thr, float(self.cam["confirm_seconds"]), self.cam.get("confirm_rule"))
        self.pending, self.open = {}, {}            # track id → key cảnh báo (đang chờ xác nhận / đã ngã)
        self.viewers, self.last_people, self.last_dets = 0, [], np.zeros((0, 56), np.float32)
        preview_stop = threading.Event()
        if not reader.is_file or getattr(reader, "threaded", False):   # luồng xem trực tiếp riêng (không chờ mô hình)
            threading.Thread(target=self._preview_loop, args=(reader, preview_stop), daemon=True,
                             name=f"preview-{self.cid}").start()
        self.buffer = deque()                       # (t, dets) 20 s gần nhất cho clip keypoint
        self.clip_jobs = []
        self.preds, self.feats = [], []
        self.prob_hist, self.alert_peak = {}, {}     # track id → (t, xác suất) gần đây; xác suất cao nhất của cú ngã đang báo
        self.sec, self.sec_acc = None, None
        m = {"n": 0, "pose": 0.0, "model": 0.0, "people": 0.0, "kp": [], "t": time.perf_counter()}
        viewers, last_live, last_hb, last_flush = 0, 0.0, 0.0, time.perf_counter()
        t0, wall0, last_idx = None, None, -1
        last_frame_t = time.perf_counter()          # lần cuối nhận được khung hình mới (phát hiện mất tín hiệu)
        try:
            while not self._halt.is_set():
                ok, frame, ts, idx = reader.read()
                if not ok or idx == last_idx:
                    if not ok and reader.is_file:
                        return True                  # hết file (vòng ngoài mở lại nếu --loop-files)
                    if not reader.is_file and time.perf_counter() - last_frame_t > LOST_S:
                        # camera mạng (DroidCam, RTSP) rớt dù chỉ một lần thì OpenCV không tự đọc tiếp → thoát để run() mở lại;
                        # không có nhánh này worker im lặng mãi, web chỉ thấy "Mất kết nối"
                        raise CameraLost(f"Mất tín hiệu camera hơn {LOST_S:.0f} s - đang kết nối lại")
                    time.sleep(0.005 if not ok else 0.002)
                    continue
                last_idx, last_frame_t = idx, time.perf_counter()
                img = prepare_frame(frame) if pose is not None else frame
                tp = time.perf_counter()
                dets = pose.detect_all(img) if pose is not None else reader.dets
                tm = time.perf_counter()
                if t0 is None:
                    t0, wall0 = ts, time.time()
                t = ts - t0
                people = multi.update(dets, t)
                te = time.perf_counter()
                self.last_people, self.last_dets = people, dets
                wall = wall0 + t
                self.wall0 = wall0

                self.buffer.append((t, dets))
                while self.buffer and self.buffer[0][0] < t - BUFFER_S:
                    self.buffer.popleft()
                self._events(people, img, t)
                self._aggregate(people, wall, (te - tp) * 1000)
                self._clips(t)

                m["n"] += 1
                m["pose"] += (tm - tp) * 1000
                m["model"] += (te - tm) * 1000
                m["people"] += len(dets)
                if len(dets):
                    m["kp"].append(float(np.mean(dets[:, 7::3])))

                now = time.perf_counter()
                if reader.is_file and not getattr(reader, "threaded", False) and viewers > 0 and now - last_live >= 1 / LIVE_FPS                         and not self._live_busy:
                    last_live, self._live_busy = now, True
                    vis = render(img, people, bool(self.cam.get("privacy_mode", True)), dets)
                    self.pool.submit(self._send_live, vis)
                if now - last_hb >= HEARTBEAT_S:
                    el = max(now - m["t"], 1e-6)
                    n = max(m["n"], 1)
                    res = self._hb("online", None, fps=round(m["n"] / el, 2), pose_ms=round(m["pose"] / n, 1),
                                   model_ms=round(m["model"] / n, 2), n_people=round(m["people"] / n, 2),
                                   kp_conf=round(float(np.mean(m["kp"])), 3) if m["kp"] else None, frame_at=iso(wall))
                    m = {"n": 0, "pose": 0.0, "model": 0.0, "people": 0.0, "kp": [], "t": now}
                    last_hb = now
                    viewers = self.viewers = int(res.get("viewers", 0) or 0)
                    for c in res.get("commands", []):
                        self._command(c)
                if now - last_flush >= FLUSH_S:
                    self._flush()
                    last_flush = now
        finally:
            preview_stop.set()
            self._flush()
            reader.release()

    def _preview_loop(self, reader, stop: threading.Event):
        """Gửi khung hình mới nhất của camera (~12 FPS) kèm khung xương của lần phân tích gần nhất.
        Hình không phải chờ YOLO + mô hình (~150-200 ms / khung trên CPU) nên mượt và gần thời gian thực."""
        last_idx = -1
        while not stop.is_set() and not self._halt.is_set():
            t_start = time.perf_counter()
            if self.viewers > 0:
                ok, frame, _, idx = reader.read()
                if ok and frame is not None and idx != last_idx:
                    last_idx = idx
                    vis = render(prepare_frame(frame), self.last_people, bool(self.cam.get("privacy_mode", True)), self.last_dets)
                    self.api.frame(self.cid, jpeg(vis, 70))
            stop.wait(max(0.0, 1 / PREVIEW_FPS - (time.perf_counter() - t_start)) if self.viewers > 0 else 0.5)

    def _send_live(self, vis):
        try:
            self.api.frame(self.cid, jpeg(vis, 70))
        finally:
            self._live_busy = False

    # ------------------------------------------------------------------ sự kiện cảnh báo
    def _post_event(self, key, kind, t, track_id=None, onset_t=None, prob=None):
        body = {"key": key, "camera_id": self.cid, "kind": kind, "at": iso(self.wall0 + t), "track_id": track_id,
                "probability": fnum(prob), "model_version": self.model_cfg["label"]}
        if onset_t is not None:
            body["onset_at"] = iso(self.wall0 + onset_t)
        self.api.send("POST", "/api/worker/alerts", critical=True, json=body)
        log.info("camera %s: %s %s (người #%s)", self.cid, kind, key, track_id)

    def _peak(self, tid, onset: float, now_prob: float) -> float:
        """Xác suất cao nhất của người này từ 1 s trước lúc bắt đầu ngã. Lúc xác nhận (sau khi chờ xác nhận tư thế) người đã
        nằm yên nên xác suất tức thời thường rất thấp - không phản ánh độ tin cậy của cú ngã."""
        vals = [p for tt, p in self.prob_hist.get(tid, ()) if tt >= onset - 1.0]
        if np.isfinite(now_prob):
            vals.append(float(now_prob))
        return max(vals) if vals else float("nan")

    def _events(self, people, img, t):
        multi = self.multi
        listed = set()
        for pp in people:
            tid = pp["id"]
            listed.add(tid)
            prob = pp["out"].get("smooth", np.nan) if pp.get("out") else np.nan
            hist = self.prob_hist.setdefault(tid, deque(maxlen=200))
            if np.isfinite(prob):
                hist.append((t, float(prob)))
            st = multi.people.get(tid)
            if pp.get("pending") and tid not in self.pending and st and st["pending"]:
                key = uuid.uuid4().hex[:16]
                self.pending[tid] = key
                onset = st["pending"][0]["onset"] / FPS
                self.alert_peak[tid] = self._peak(tid, onset, prob)
                self._post_event(key, "suspected", onset, tid, onset, self.alert_peak[tid])
            for alert_tick, onset_tick in pp.get("new_alerts", []):
                key = self.pending.pop(tid, None) or uuid.uuid4().hex[:16]
                self.alert_peak[tid] = max(self.alert_peak.get(tid, 0.0), self._peak(tid, onset_tick / FPS, prob))
                pp["peak"] = self.alert_peak[tid]
                self._post_event(key, "confirmed", alert_tick / FPS, tid, onset_tick / FPS, self.alert_peak[tid])
                self.open[tid] = key
                snap = render(img, people, bool(self.cam.get("privacy_mode", True)), self.buffer[-1][1] if self.buffer else None)
                self.api.send("POST", f"/api/worker/alerts/{key}/snapshot",
                              files={"file": ("snapshot.jpg", jpeg(snap, 85), "image/jpeg")})
                self.clip_jobs.append({"due": t + CLIP_AFTER_S, "key": key, "onset": onset_tick / FPS,
                                       "confirm": alert_tick / FPS, "track_id": tid})
            if tid in self.pending and not pp.get("pending") and not pp.get("new_alerts"):
                self._post_event(self.pending.pop(tid), "cancelled", t, tid)
                self.alert_peak.pop(tid, None)
            if pp.get("cleared") and tid in self.open:
                self._post_event(self.open.pop(tid), "cleared", t, tid)
                self.alert_peak.pop(tid, None)
            if (pp.get("fallen") or pp.get("pending")) and tid in self.alert_peak:
                pp["peak"] = self.alert_peak[tid]          # khung hình hiển thị xác suất cao nhất của cú ngã, không phải lúc đã nằm yên
        for tid in [k for k in self.pending if k not in listed]:   # track biến mất khi chưa xác nhận
            self._post_event(self.pending.pop(tid), "cancelled", t, tid)
        # tracker đổi ID của người đã ngã → chuyển key sang ID mới (fallcore đã chuyển trạng thái "đã ngã")
        fallen = set(multi.fallen)
        lost = [k for k in self.open if k not in fallen]
        new = [k for k in fallen if k not in self.open]
        for old, nw in zip(lost, new):
            self.open[nw] = self.open.pop(old)
        for old in lost[len(new):]:
            self.open.pop(old, None)

    def _command(self, c: dict):
        if c.get("type") == "dump_clip":      # người dùng báo bỏ sót → lưu keypoint quanh khoảng được báo (bộ đệm 90 s)
            t0, t1 = float(c["start_at"]) - self.wall0, float(c["end_at"]) - self.wall0
            frames = [{"t": round(tt, 3), "dets": np.round(d, 2).tolist()} for tt, d in self.buffer if t0 - CLIP_BEFORE_S <= tt <= t1 + CLIP_AFTER_S]
            if not frames:
                log.warning("camera %s: không còn keypoint trong bộ đệm cho khoảng bỏ sót %.1f-%.1f s", self.cid, t0, t1)
                return
            clip = {"version": 1, "camera_id": self.cid, "model_version": self.model_cfg["label"], "fps": FPS, "frame_size": [720, 480],
                    "track_id": None, "onset_t": round(t0, 3), "confirm_t": round(t1, 3), "wall0": self.wall0, "kind": "missed",
                    "columns": "x1,y1,x2,y2,conf + 17 keypoint COCO × (x,y,conf)", "frames": frames}
            self.api.send("POST", f"/api/worker/alerts/{c['alert_key']}/clip",
                          files={"file": ("clip.json", json.dumps(clip, separators=(",", ":")).encode(), "application/json")})
            log.info("camera %s: lưu clip bỏ sót %s (%d frame)", self.cid, c["alert_key"], len(frames))
            return
        if c.get("type") == "clear":
            tid = next((k for k, v in self.open.items() if v == c.get("alert_key")), c.get("track_id"))
            if tid is not None:
                self.multi.clear(tid)
                self.open.pop(tid, None)
                log.info("camera %s: người chăm sóc đã xử lý cảnh báo người #%s", self.cid, tid)

    def _clips(self, t):
        due = [j for j in self.clip_jobs if t >= j["due"]]
        if not due:
            return
        self.clip_jobs = [j for j in self.clip_jobs if t < j["due"]]
        for j in due:
            frames = [{"t": round(tt, 3), "dets": np.round(d, 2).tolist()} for tt, d in self.buffer
                      if j["onset"] - CLIP_BEFORE_S <= tt <= t]
            clip = {"version": 1, "camera_id": self.cid, "model_version": self.model_cfg["label"], "fps": FPS,
                    "frame_size": [720, 480], "track_id": j["track_id"], "onset_t": round(j["onset"], 3),
                    "confirm_t": round(j["confirm"], 3), "wall0": self.wall0,
                    "columns": "x1,y1,x2,y2,conf + 17 keypoint COCO × (x,y,conf)", "frames": frames}
            self.api.send("POST", f"/api/worker/alerts/{j['key']}/clip",
                          files={"file": ("clip.json", json.dumps(clip, separators=(",", ":")).encode(), "application/json")})

    # ------------------------------------------------------------------ lịch sử dự đoán / drift
    def _aggregate(self, people, wall, latency_ms):
        sec = int(wall)
        if self.sec is not None and sec != self.sec:
            self._close_second()
        if self.sec != sec:
            self.sec, self.sec_acc = sec, {"n": 0, "probs": [], "detecting": False, "pending": False, "fallen": False,
                                           "lat": [], "feat": None}
        a = self.sec_acc
        seen = [pp for pp in people if pp.get("seen")]
        a["n"] = max(a["n"], len(seen))
        a["lat"].append(latency_ms)
        for pp in people:
            sm = pp["out"].get("smooth", np.nan) if pp.get("out") else np.nan
            if np.isfinite(sm):
                a["probs"].append(float(sm))
            a["detecting"] |= bool(pp.get("out", {}).get("detecting"))
            a["pending"] |= bool(pp.get("pending"))
            a["fallen"] |= bool(pp.get("fallen"))
        if a["feat"] is None:
            for pp in seen:
                st = self.multi.people.get(pp["id"])
                if st and st["det"].buf_raw:
                    a["feat"] = [fnum(x) for x in st["det"].buf_raw[-1]]
                    break

    def _close_second(self):
        a = self.sec_acc
        state = "fallen" if a["fallen"] else "suspected" if a["pending"] else "detecting" if a["detecting"] else "normal"
        self.preds.append({"ts": iso(self.sec), "n_people": a["n"],
                           "max_prob": fnum(max(a["probs"])) if a["probs"] else None,
                           "mean_prob": fnum(float(np.mean(a["probs"]))) if a["probs"] else None,
                           "label": "fall" if a["detecting"] else "not_fall", "state": state,
                           "latency_ms": round(float(np.mean(a["lat"])), 1) if a["lat"] else None})
        if a["feat"] is not None:
            self.feats.append([iso(self.sec), a["feat"]])

    def _flush(self):
        mv = self.model_cfg["label"]
        if self.preds:
            self.api.send("POST", "/api/worker/predictions", json={"camera_id": self.cid, "model_version": mv, "items": self.preds})
            self.preds = []
        if self.feats:
            self.api.send("POST", "/api/worker/features", json={"camera_id": self.cid, "model_version": mv, "items": self.feats})
            self.feats = []
