"""Kiểm thử video tải lên: nhận video từ hàng đợi của API, chạy đúng pipeline của camera (prepare_frame → YOLO-pose →
MultiPersonFallDetector với mô hình production, ngưỡng, xác nhận tư thế quy tắc K) nhưng nhanh nhất có thể, không chờ theo
thời gian thật. Gửi về: sự kiện nghi ngã / xác nhận / hủy, xác suất theo thời gian, keypoint từng khung (phát lại trên web).

Tốc độ phân tích mặc định 10 FPS (≈ camera thật trên laptop, pose ~8-10 FPS); 0 = mọi khung hình của video.
"""
import json
import logging
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from fallcore import CONFIRM_RULES, FPS, FRAME_H, FRAME_W, FallDetector, MultiPersonFallDetector, PoseExtractor, prepare_frame

from .api import ApiClient

log = logging.getLogger("worker.video")


def ffmpeg_exe() -> str | None:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return shutil.which("ffmpeg")


def make_playback(src: Path, dst: Path) -> bool:
    """Bản H.264 / MP4 (faststart, tối đa 1280 px, không tiếng) để trình duyệt / iOS phát được mọi video
    (avi, mp4v, HEVC...). ffmpeg tự xoay theo metadata giống OpenCV → keypoint vẽ đúng chỗ."""
    exe = ffmpeg_exe()
    if not exe:
        return False
    cmd = [exe, "-y", "-loglevel", "error", "-i", str(src), "-an", "-vf", "scale='min(1280,iw)':-2", "-c:v", "libx264",
           "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=1800)
        return r.returncode == 0 and dst.exists() and dst.stat().st_size > 0
    except Exception as e:  # noqa: BLE001
        log.warning("ffmpeg lỗi: %s", e)
        return False


def crop_rect(w: int, h: int) -> list[int]:
    """Vùng cắt giữa tỉ lệ 3:2 của prepare_frame (để web vẽ keypoint đúng chỗ trên video gốc)."""
    target = FRAME_W / FRAME_H
    if w / h > target:
        nw = int(round(h * target))
        return [(w - nw) // 2, 0, nw, h]
    if w / h < target:
        nh = int(round(w / target))
        return [0, (h - nh) // 2, w, nh]
    return [0, 0, w, h]


class VideoTestRunner(threading.Thread):
    def __init__(self, api: ApiClient, models_dir: str, pose_model: str, imgsz: int, poll: float = 5.0):
        super().__init__(daemon=True, name="video-tests")
        self.api, self.models_dir, self.pose_model, self.imgsz, self.poll = api, models_dir, pose_model, imgsz, poll
        self._halt = threading.Event()
        self.pose = None

    def stop(self):
        self._halt.set()

    def run(self):
        while not self._halt.is_set():
            try:
                r = self.api.http.post("/api/worker/video-tests/claim", timeout=10)
                job = r.json() if r.status_code == 200 else None
            except Exception as e:  # noqa: BLE001
                log.debug("claim lỗi: %s", e)
                job = None
            if not job:
                self._halt.wait(self.poll)
                continue
            log.info("kiểm thử video #%s: %s", job["id"], job["name"])
            try:
                self._process(job)
            except Exception as e:  # noqa: BLE001
                log.exception("kiểm thử video #%s lỗi", job["id"])
                self._post(f"/api/worker/video-tests/{job['id']}/result", {"ok": False, "error": str(e)[:1000]})

    def _post(self, url, body):
        try:
            self.api.http.post(url, json=body, timeout=30).raise_for_status()
        except Exception as e:  # noqa: BLE001
            log.warning("gửi %s lỗi: %s", url, e)

    def _download(self, vid: int, dst: Path):
        with self.api.http.stream("GET", f"/api/worker/video-tests/{vid}/file", timeout=120) as r:
            r.raise_for_status()
            with open(dst, "wb") as fh:
                for chunk in r.iter_bytes(1 << 20):
                    fh.write(chunk)

    def _process(self, job: dict):
        import cv2
        vid, st = job["id"], job.get("settings") or {}
        model = job["model"]
        pkg = Path(model["package_path"])
        if not pkg.is_absolute():
            pkg = Path(self.models_dir) / pkg
        with tempfile.TemporaryDirectory(prefix="fg_vt_") as tmp:
            path = Path(tmp) / f"video{Path(job['name']).suffix.lower() or '.mp4'}"
            self._download(vid, path)
            cap = cv2.VideoCapture(str(path))
            if not cap.isOpened():
                raise RuntimeError("Không đọc được video (định dạng / codec không hỗ trợ)")
            src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            if not np.isfinite(src_fps) or src_fps <= 1 or src_fps > 240:
                src_fps = 30.0
            n_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            duration = n_total / src_fps if n_total else None
            afps = float(st.get("analysis_fps") or 0)
            step = max(1, int(round(src_fps / afps))) if afps > 0 else 1

            det = FallDetector(str(pkg))
            thr = st.get("threshold") or model.get("threshold")
            if thr and abs(float(thr) - det.thr) > 1e-9:
                det.thr = det.info["threshold"] = float(thr)
                det.reset()
            confirm_s, rule = float(st.get("confirm_seconds", 1.5)), st.get("confirm_rule", "k")
            multi = MultiPersonFallDetector(det, confirm_lying=confirm_s, **CONFIRM_RULES[rule])
            if self.pose is None:
                self.pose = PoseExtractor(self.pose_model, imgsz=self.imgsz, device=None if "openvino" in self.pose_model else "cpu")

            events, series, frames = [], [], []
            pending, n_conf, pose_ms, model_ms = {}, 0, [], []
            idx, t0, last_prog = -1, time.perf_counter(), 0.0
            first_rot = None
            while not self._halt.is_set():
                ok, frame = cap.read()
                idx += 1
                if not ok:
                    break
                if idx % step:
                    continue
                if first_rot is None:          # kích thước sau khi OpenCV tự xoay theo metadata (video quay dọc của điện thoại)
                    first_rot = frame.shape[1], frame.shape[0]
                t = idx / src_fps
                img = prepare_frame(frame)
                a = time.perf_counter()
                dets = self.pose.detect_all(img)
                b = time.perf_counter()
                people = multi.update(dets, t)
                c = time.perf_counter()
                pose_ms.append((b - a) * 1000)
                model_ms.append((c - b) * 1000)
                probs = [pp["out"].get("smooth", np.nan) for pp in people if pp.get("out")]
                probs = [p for p in probs if np.isfinite(p)]
                series.append([round(t, 3), round(float(max(probs)), 4) if probs else None])
                frames.append({"t": round(t, 3), "dets": np.round(dets, 1).tolist(),
                               "ids": [int(pp["id"]) for pp in people]})
                for pp in people:
                    tid = pp["id"]
                    stt = multi.people.get(tid)
                    if pp.get("pending") and tid not in pending and stt and stt["pending"]:
                        onset = stt["pending"][0]["onset"] / FPS
                        pending[tid] = onset
                        events.append({"t": round(onset, 3), "kind": "suspected", "track": int(tid)})
                    for alert_tick, onset_tick in pp.get("new_alerts", []):
                        pending.pop(tid, None)
                        n_conf += 1
                        events.append({"t": round(alert_tick / FPS, 3), "kind": "confirmed", "track": int(tid),
                                       "onset_t": round(onset_tick / FPS, 3), "prob": round(float(pp["out"].get("smooth", 0) or 0), 4)})
                    if tid in pending and not pp.get("pending") and not pp.get("new_alerts"):
                        pending.pop(tid)
                        events.append({"t": round(t, 3), "kind": "cancelled", "track": int(tid)})
                    if pp.get("cleared"):
                        events.append({"t": round(t, 3), "kind": "cleared", "track": int(tid)})
                listed = {pp["id"] for pp in people}
                for tid in [k for k in pending if k not in listed]:      # track mất khi đang chờ xác nhận
                    pending.pop(tid)
                    events.append({"t": round(t, 3), "kind": "cancelled", "track": int(tid), "lost": True})
                now = time.perf_counter()
                if now - last_prog > 2.0 and n_total:
                    last_prog = now
                    self._post(f"/api/worker/video-tests/{vid}/progress", {"progress": min(idx / n_total, 0.99), "duration_s": duration})
            cap.release()
            if self._halt.is_set():
                raise RuntimeError("worker dừng giữa chừng")
            if not frames:
                raise RuntimeError("Video không có khung hình đọc được")
            elapsed = time.perf_counter() - t0
            dur = duration or (idx / src_fps)
            vw, vh = first_rot or (w, h)
            susp = [e["t"] for e in events if e["kind"] == "suspected"]
            conf = [e["t"] for e in events if e["kind"] == "confirmed"]
            result = {
                "src_fps": round(src_fps, 3), "analysis_fps": round(src_fps / step, 3), "frames_processed": len(frames),
                "frame_size": [vw, vh], "crop": crop_rect(vw, vh), "model_frame": [int(FRAME_W), int(FRAME_H)],
                "threshold": det.thr, "confirm_seconds": confirm_s, "confirm_rule": rule, "model_version": model["label"],
                "events": events, "series": series, "n_suspected": len(susp), "n_confirmed": n_conf,
                "first_suspected_t": susp[0] if susp else None, "first_confirmed_t": conf[0] if conf else None,
                "pending_at_end": bool(pending), "elapsed_s": round(elapsed, 2), "speed_x": round(dur / elapsed, 2) if elapsed > 0 else None,
                "pose_ms": round(float(np.mean(pose_ms)), 1), "model_ms": round(float(np.mean(model_ms)), 2),
                "max_people": int(max(len(f["dets"]) for f in frames)),
            }
            dets_json = json.dumps({"frame_size": [vw, vh], "crop": result["crop"], "model_frame": result["model_frame"],
                                    "frames": frames}, separators=(",", ":")).encode()
            try:
                self.api.http.post(f"/api/worker/video-tests/{vid}/dets", files={"file": ("dets.json", dets_json, "application/json")},
                                   timeout=120).raise_for_status()
            except Exception as e:  # noqa: BLE001
                log.warning("gửi keypoint video #%s lỗi: %s", vid, e)
            play = Path(tmp) / "play.mp4"
            if make_playback(path, play):
                try:
                    with open(play, "rb") as fh:
                        self.api.http.post(f"/api/worker/video-tests/{vid}/playback", files={"file": ("play.mp4", fh, "video/mp4")},
                                           timeout=300).raise_for_status()
                except Exception as e:  # noqa: BLE001
                    log.warning("gửi bản phát lại video #%s lỗi: %s", vid, e)
            self._post(f"/api/worker/video-tests/{vid}/result", {"ok": True, "duration_s": round(dur, 3), "result": result})
            log.info("kiểm thử video #%s xong: %d khung, %d nghi ngã, %d xác nhận, x%.1f thời gian thực",
                     vid, len(frames), len(susp), n_conf, result["speed_x"] or 0)
