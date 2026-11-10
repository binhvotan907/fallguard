"""Chấm điểm mô hình trên các video tự quay bằng record_tool.py.

Bước 1 (chậm, chỉ làm một lần cho mỗi model pose): chạy YOLO trên mọi frame → lưu keypoint vào recordings/cache/.
Bước 2 (nhanh): chạy lõi phát hiện trên keypoint đã lưu, có thể mô phỏng tốc độ pose của máy thật (--sim-fps 8),
rồi so cảnh báo với mốc đã đánh dấu.

Một cú ngã được tính là phát hiện nếu có cảnh báo trong [bắt đầu - 0,5 s, kết thúc + 1,5 s] (mốc bấm tay nên nới rộng
hơn MCFD một chút). Mọi cảnh báo ngoài các khoảng đó là báo nhầm; báo nhầm rơi vào đoạn sinh hoạt đã đánh dấu được đếm riêng.

Ví dụ:
    python eval_recordings.py --package ..\\05_models\\deployed\\XGB --pose-model ..\\05_models\\pose\\yolo11m-pose_openvino_model
    python eval_recordings.py ... --sim-fps 8          # giống laptop chạy trực tiếp
    python eval_recordings.py ... --threshold 0.90     # thử ngưỡng khác
"""
import argparse
import csv
import json
import pickle
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fallcore import CONFIRM_RULES, FPS, FallDetector, MultiPersonFallDetector, PoseExtractor, interpolate_rows, prepare_frame  # noqa: E402

PRE_S, POST_S = 0.5, 1.5


def pose_cache(rec_dir, name, pose_model, imgsz, device, all_people=False):
    """all_people=True: lưu mọi người phát hiện được (chế độ nhiều người); False: một người như PoseExtractor."""
    tag = f"{Path(pose_model).name.replace('.pt', '')}_{imgsz}" + ("_all" if all_people else "")
    path = rec_dir / "cache" / f"{name}__{tag}.pkl"
    if path.exists():
        return pickle.load(open(path, "rb"))
    path.parent.mkdir(exist_ok=True)
    ts = [float(r["t_s"]) for r in csv.DictReader(open(rec_dir / f"{name}_frames.csv", encoding="utf-8"))]
    pose = PoseExtractor(pose_model, imgsz=imgsz, device=None if "openvino" in pose_model else device,
                         half=device not in ("cpu", None) and "openvino" not in pose_model)
    cap = cv2.VideoCapture(str(rec_dir / f"{name}.mp4"))
    rows, i, t_start = [], 0, time.time()
    while True:
        ok, f = cap.read()
        if not ok:
            break
        rows.append(pose.detect_all(prepare_frame(f)) if all_people else pose(prepare_frame(f)))
        i += 1
        if i % 300 == 0:
            print(f"    pose {name}: {i}/{len(ts)} frame ({i / (time.time() - t_start):.1f} FPS)", flush=True)
    cap.release()
    n = min(len(rows), len(ts))
    data = {"t": ts[:n], ("dets" if all_people else "rows"): rows[:n], "pose": tag}
    pickle.dump(data, open(path, "wb"))
    return data


def run_multi(mp, data, sim_fps):
    """Chế độ nhiều người: tracker + mỗi người một bộ phát hiện (giống live_demo)."""
    mp.reset()
    last_t, alerts = -1e9, []
    for t, dets in zip(data["t"], data["dets"]):
        if sim_fps and t - last_t < 1.0 / sim_fps - 1e-6:
            continue
        last_t = t
        for p in mp.update(dets, t):
            alerts += [a for a, _ in p["new_alerts"]]
    return sorted(alerts), None


def run_detector(det, data, sim_fps):
    """Giống vòng lặp live_demo: lấy frame theo tốc độ pose giả lập, nội suy keypoint lên nhịp 30 Hz theo thời gian thật."""
    det.reset()
    prev_row, prev_tick, last_t = None, -1, -1e9
    probs = []
    for t, row in zip(data["t"], data["rows"]):
        if sim_fps and t - last_t < 1.0 / sim_fps - 1e-6:
            continue
        last_t = t
        tick = int(round(t * FPS))
        if tick <= prev_tick:
            continue
        for j in range(prev_tick + 1, tick + 1):
            r = row if (prev_row is None or j == tick) else interpolate_rows(prev_row, row, (j - prev_tick) / (tick - prev_tick))
            out = det.step(r)
            probs.append((j, out["prob"], out["smooth"]))
        prev_row, prev_tick = row, tick
    return [a[0] for a in det.alarm.notifications], probs


def score(alerts, lab):
    wins = [(int(round((s - PRE_S) * FPS)), int(round((e + POST_S) * FPS))) for s, e in lab["falls"]]
    adl = [(int(round(s * FPS)), int(round(e * FPS))) for s, e in lab.get("adl", [])]
    hit = [any(a <= x <= b for x in alerts) for a, b in wins]
    lat = [(min(x for x in alerts if a <= x <= b) / FPS - s) * 1000 for (a, b), (s, _), h in zip(wins, lab["falls"], hit) if h]
    false = [x for x in alerts if not any(a <= x <= b for a, b in wins)]
    false_adl = [x for x in false if any(a <= x <= b for a, b in adl)]
    return {"falls": len(wins), "detected": sum(hit), "latency_ms": lat, "false_alerts": len(false),
            "false_in_adl": len(false_adl), "adl_segments": len(adl),
            "adl_alerted": sum(any(a <= x <= b for x in false) for a, b in adl), "false_times_s": [round(x / FPS, 1) for x in false]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--package", required=True)
    ap.add_argument("--pose-model", default="yolo11m-pose.pt")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--recordings", default=str(Path(__file__).resolve().parent / "recordings"))
    ap.add_argument("--sim-fps", type=float, default=0, help="Mô phỏng tốc độ pose của máy thật (0 = dùng mọi frame)")
    ap.add_argument("--threshold", type=float, default=0)
    ap.add_argument("--out", default="", help="Ghi kết quả từng bản ghi ra CSV")
    ap.add_argument("--single-person", action="store_true", help="Cách cũ: chỉ chọn một người (mặc định: theo dõi mọi người)")
    ap.add_argument("--confirm-lying", type=float, default=0.0, help="Giây chờ xác nhận tư thế sau khi nghi ngã (0 = báo ngay)")
    ap.add_argument("--confirm-rule", choices=sorted(CONFIRM_RULES), default="k", help="Quy tắc xác nhận tư thế: k = mặc định (ngồi trước camera thấp không bị coi là nằm), v0 = bản Notebook 35")
    args = ap.parse_args()

    rec_dir = Path(args.recordings)
    labels = sorted(rec_dir.glob("*_labels.json"))
    if not labels:
        raise SystemExit(f"Không có bản ghi nào trong {rec_dir}")
    det = FallDetector(args.package)
    if args.threshold:
        det.thr = det.info["threshold"] = float(args.threshold)
    mp = None if args.single_person else MultiPersonFallDetector(det, confirm_lying=args.confirm_lying,
                                                                         **CONFIRM_RULES[args.confirm_rule])
    print(f"Model {det.info} | pose {args.pose_model} @{args.imgsz} | sim-fps {args.sim_fps or 'mọi frame'} | "
          f"{'một người' if mp is None else 'nhiều người'}")
    rows, tot = [], {"falls": 0, "detected": 0, "false_alerts": 0, "false_in_adl": 0, "adl_segments": 0, "adl_alerted": 0, "dur": 0.0}
    lat_all = []
    for lp in labels:
        lab = json.load(open(lp, encoding="utf-8"))
        name = lp.name[: -len("_labels.json")]
        data = pose_cache(rec_dir, name, args.pose_model, args.imgsz, args.device, all_people=mp is not None)
        alerts, _ = run_detector(det, data, args.sim_fps) if mp is None else run_multi(mp, data, args.sim_fps)
        s = score(alerts, lab)
        dur = data["t"][-1] if data["t"] else 0.0
        print(f"  {name}: ngã {s['detected']}/{s['falls']} | báo nhầm {s['false_alerts']} "
              f"(trong đoạn sinh hoạt {s['false_in_adl']}) tại {s['false_times_s']} | {dur / 60:.1f} phút")
        rows.append({"recording": name, "duration_s": round(dur, 1), "camera_note": lab.get("camera_note", ""),
                     **{k: v for k, v in s.items() if k not in ("latency_ms", "false_times_s")},
                     "latency_median_ms": float(np.median(s["latency_ms"])) if s["latency_ms"] else None,
                     "false_times_s": " ".join(map(str, s["false_times_s"]))})
        for k in ("falls", "detected", "false_alerts", "false_in_adl", "adl_segments", "adl_alerted"):
            tot[k] += s[k]
        tot["dur"] += dur
        lat_all += s["latency_ms"]
    print("\nTỔNG:")
    print(f"  Phát hiện ngã: {tot['detected']}/{tot['falls']}" + (f" ({tot['detected'] / tot['falls']:.0%})" if tot["falls"] else ""))
    if lat_all:
        print(f"  Độ trễ trung vị: {np.median(lat_all):.0f} ms")
    print(f"  Báo nhầm: {tot['false_alerts']} trong {tot['dur'] / 60:.1f} phút"
          + (f" ({tot['false_alerts'] / (tot['dur'] / 3600):.0f}/giờ)" if tot["dur"] else ""))
    if tot["adl_segments"]:
        print(f"  Đoạn sinh hoạt bị báo nhầm: {tot['adl_alerted']}/{tot['adl_segments']}")
    if args.out:
        with open(args.out, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print("Đã ghi", args.out)


if __name__ == "__main__":
    main()
