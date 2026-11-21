"""Người chăm sóc ảo: thay người dùng thật trong vòng phản hồi MLOps khi chạy mô phỏng.

Camera mô phỏng phát lại luồng UP-Fall (build_stream.py) qua worker. Script này đăng nhập như một người dùng, theo dõi cảnh báo
và dùng nhãn thật của luồng (`*_gt.json`) để làm đúng việc một người chăm sóc sẽ làm:
  - cảnh báo đã xác nhận: nhận → đánh giá "Té ngã thật" nếu rơi vào một lần thử ngã (quanh khoảng ngã), ngược lại "Báo nhầm" → xử lý xong
  - cú ngã không có cảnh báo xác nhận nào: bấm "Báo bỏ sót" với khoảng thời gian ngã (giống người nhà kể lại sau khi xem camera)
  - cảnh báo rơi vào khoảng nối giữa hai lần thử (build_stream.py chèn --gap giây không có người): xử lý xong nhưng KHÔNG đánh giá,
    vì đó là hiện tượng của luồng ghép (người biến mất đột ngột), không phải sinh hoạt thật → không đi vào dữ liệu tái huấn luyện.
    Job 15/11 cho thấy 21/26 "báo nhầm" là loại này (18 lần ngay sau video nhảy) và không cải thiện gì trên tập giữ riêng

Thời gian: worker gán mốc thực = wall0 + t (t = thời gian trong luồng). wall0 lấy từ clip của cảnh báo đầu tiên; vị trí hiện tại của
worker trong luồng lấy từ `frame_at` của camera (heartbeat), KHÔNG ước lượng theo --speed vì worker có thể xử lý chậm hơn
(lần chạy 07/11 ước lượng theo tốc độ → báo bỏ sót trước khi worker xử lý tới cú ngã).

    python caregiver.py --api http://127.0.0.1:8000 --email admin@fallguard.local --password admin123 \
        --camera 1=streams/upfall_stream_S8-11-13-15-17_C1 --camera 2=streams/upfall_stream_S8-11-13-15-17_C2 --speed 4
"""
import argparse
import json
import pickle
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

REPORT_AFTER_S = 15.0       # báo bỏ sót khi luồng đã qua cuối khoảng ngã 15 s (bộ đệm worker giữ 90 s)
END_MARGIN_S = 15.0         # heartbeat 2 s ≈ 10 s luồng ở x5; dừng trước khi worker phát lại từ đầu


def epoch(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def iso(x: float) -> str:
    return datetime.fromtimestamp(x, timezone.utc).isoformat()


class Cam:
    def __init__(self, cid: int, stem: str):
        self.cid = cid
        self.gt = json.load(open(stem + "_gt.json", encoding="utf-8"))
        frames = pickle.load(open(stem + ".pkl", "rb"))["frames"]
        self.t_first = float(frames[0][0])       # worker đặt t = 0 ở frame đầu
        self.duration = float(frames[-1][0]) - self.t_first
        self.clips = self.gt["clips"]
        self.falls = [c for c in self.clips if c["is_fall"] and "fall_start_t" in c]
        self.wall0 = None
        self.t_now = -1.0
        self.to_resolve = []
        self.done_alerts, self.reported = set(), set()
        self.confirmed_st = []                   # thời điểm (luồng) onset của cảnh báo xác nhận
        self.stats = {"true_fall": 0, "false_alarm": 0, "missed": 0, "skipped": 0, "gap": 0}

    def st(self, wall: float) -> float:          # mốc thực → thời gian trong file gt
        return wall - self.wall0 + self.t_first

    def trial_at(self, t: float):
        return next((c for c in self.clips if c["start_t"] - 1.0 <= t <= c["end_t"] + 1.0), None)

    def in_gap(self, t: float) -> bool:          # ngoài mọi lần thử = trong khoảng trống không có người
        return not any(c["start_t"] <= t <= c["end_t"] for c in self.clips)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--email", default="admin@fallguard.local")
    ap.add_argument("--password", default="admin123")
    ap.add_argument("--camera", action="append", required=True, help="id=đường_dẫn_không_đuôi (có .pkl và _gt.json)")
    ap.add_argument("--speed", type=float, default=4.0, help="chỉ để ghi log; vị trí luồng lấy từ frame_at")
    ap.add_argument("--poll", type=float, default=1.0)
    ap.add_argument("--out", default="caregiver_log.json")
    a = ap.parse_args()

    s = requests.Session()
    r = s.post(f"{a.api}/api/auth/login", data={"username": a.email, "password": a.password}, timeout=10)
    r.raise_for_status()
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    cams = {}
    for spec in a.camera:
        cid, stem = spec.split("=", 1)
        cams[int(cid)] = Cam(int(cid), stem)
    events = []
    print(f"người chăm sóc ảo: {len(cams)} camera, tốc độ x{a.speed}")

    while True:
        now = time.time()
        for cam in cams.values():
            # cảnh báo chưa có đánh giá (bỏ qua cảnh báo bị hệ thống tự hủy - người dùng không phải làm gì)
            items = s.get(f"{a.api}/api/alerts", params={"camera_id": cam.cid, "size": 200, "verdict": "none"}, timeout=10).json()["items"]
            for al in sorted(items, key=lambda x: x["id"]):
                if al["id"] in cam.done_alerts or al["status"] == "suspected":
                    continue
                if cam.wall0 is None:
                    if not al["has_clip"]:
                        continue                      # chờ clip (có wall0)
                    cam.wall0 = float(s.get(f"{a.api}/api/alerts/{al['id']}/clip", timeout=20).json()["wall0"])
                    print(f"camera {cam.cid}: wall0 = {cam.wall0:.3f}")
                t_on = cam.st(epoch(al["onset_at"]))
                tr = cam.trial_at(t_on)
                true = bool(tr and tr["is_fall"] and "fall_start_t" in tr and tr["fall_start_t"] - 3.0 <= t_on <= tr["end_t"] + 1.0)
                if not true and cam.in_gap(t_on):
                    # không có người trong khung hình: không phải sinh hoạt thật để dạy mô hình → đóng cảnh báo, không gắn nhãn
                    if al["status"] == "confirmed":
                        s.post(f"{a.api}/api/alerts/{al['id']}/acknowledge", timeout=10)
                    if al["status"] in ("confirmed", "acknowledged"):
                        s.post(f"{a.api}/api/alerts/{al['id']}/resolve", json={"note": "người chăm sóc ảo: khoảng nối luồng mô phỏng, không đánh giá"}, timeout=10)
                    cam.done_alerts.add(al["id"])
                    cam.stats["gap"] += 1
                    events.append({"camera": cam.cid, "alert": al["id"], "verdict": None, "gap": True, "t": round(t_on, 2)})
                    print(f"camera {cam.cid}: cảnh báo #{al['id']} t={t_on:.1f}s → khoảng nối, không đánh giá")
                    continue
                verdict = "true_fall" if true else "false_alarm"
                if al["status"] == "confirmed":
                    s.post(f"{a.api}/api/alerts/{al['id']}/acknowledge", timeout=10)
                if al["status"] in ("confirmed", "acknowledged"):   # tới nơi, xử lý xong khi lần thử đã kết thúc (người đó đã được đỡ dậy)
                    cam.to_resolve.append((al["id"], (tr["end_t"] if tr else t_on) + 2.0))
                s.post(f"{a.api}/api/alerts/{al['id']}/verdict", json={"verdict": verdict, "note": tr["clip"] if tr else "ngoài lần thử"}, timeout=10)
                cam.done_alerts.add(al["id"])
                cam.stats[verdict] += 1
                if true:
                    cam.confirmed_st.append(t_on)
                events.append({"camera": cam.cid, "alert": al["id"], "verdict": verdict, "t": round(t_on, 2), "trial": tr["clip"] if tr else None})
                print(f"camera {cam.cid}: cảnh báo #{al['id']} t={t_on:.1f}s → {verdict} ({tr['clip'] if tr else '-'})")
            if cam.wall0 is None:
                continue
            # vị trí thật của worker trong luồng (heartbeat gửi mốc frame vừa xử lý); worker có thể chậm hơn --speed
            fa = s.get(f"{a.api}/api/cameras/{cam.cid}", timeout=10).json().get("frame_at")
            if not fa:
                continue
            t_now = cam.st(epoch(fa))
            cam.t_now = t_now
            for aid, due in [x for x in cam.to_resolve if t_now >= x[1]]:
                cam.to_resolve.remove((aid, due))
                s.post(f"{a.api}/api/alerts/{aid}/resolve", json={"note": "người chăm sóc ảo"}, timeout=10)   # đã tự đứng dậy → API bỏ qua
            for f in cam.falls:
                if f["clip"] in cam.reported or t_now < f["fall_end_t"] + REPORT_AFTER_S:
                    continue
                cam.reported.add(f["clip"])
                if any(f["start_t"] - 1.0 <= t <= f["end_t"] + 1.0 for t in cam.confirmed_st):
                    continue
                if t_now - f["fall_end_t"] > 80:      # bộ đệm 90 s của worker đã trôi qua - không còn keypoint
                    cam.stats["skipped"] += 1
                    continue
                w0 = cam.wall0 - cam.t_first
                body = {"camera_id": cam.cid, "start_at": iso(w0 + f["fall_start_t"] - 0.5), "end_at": iso(w0 + f["fall_end_t"] + 0.5),
                        "note": f"người chăm sóc ảo: {f['activity_name']} ({f['clip']})"}
                r = s.post(f"{a.api}/api/alerts/missed", json=body, timeout=10)
                cam.stats["missed"] += r.status_code == 201
                events.append({"camera": cam.cid, "missed": f["clip"], "t": f["fall_start_t"], "status": r.status_code})
                print(f"camera {cam.cid}: báo bỏ sót {f['clip']} ({f['activity_name']}) t={f['fall_start_t']:.1f}s → {r.status_code}")
        finished = all(c.wall0 is not None and c.t_now - c.t_first > c.duration - END_MARGIN_S for c in cams.values())
        Path(a.out).write_text(json.dumps({"stats": {c.cid: c.stats for c in cams.values()}, "events": events}, ensure_ascii=False, indent=1),
                               encoding="utf-8")
        if finished:
            break
        time.sleep(a.poll)
    print("xong:", json.dumps({c.cid: c.stats for c in cams.values()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
