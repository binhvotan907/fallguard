"""Dựng luồng "chạy thật" mô phỏng từ keypoint UP-Fall (alldets NB28) để kiểm thử vòng MLOps khi chưa có người dùng thật.

Mỗi camera: ghép các lần thử của nhóm người được chọn thành một luồng dài (thứ tự ngẫu nhiên cố định, xen 2 giây trống giữa
các lần thử), lưu dạng camera phát lại của worker (`replay:<file.pkl>`) + bảng nhãn thật (khoảng ngã theo cột Tag 1-5).

    python build_stream.py <thư_mục_alldets> <thư_mục_ra> --subjects 8,11,13,15,17 --cameras 1,2
"""
import argparse
import json
import pickle
import random
import re
from pathlib import Path

import numpy as np

ACT = {1: "ngã về trước (tay chống)", 2: "ngã về trước (gối)", 3: "ngã về sau", 4: "ngã ngồi", 5: "ngã sang bên",
       6: "đi", 7: "đứng", 8: "ngồi", 9: "nhặt đồ", 10: "nhảy", 11: "nằm"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("alldets")
    ap.add_argument("out")
    ap.add_argument("--subjects", default="8,11,13,15,17")
    ap.add_argument("--cameras", default="1,2")
    ap.add_argument("--gap", type=float, default=2.0)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    subs = {int(x) for x in a.subjects.split(",")}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for cam in [int(x) for x in a.cameras.split(",")]:
        files = []
        for f in Path(a.alldets).rglob(f"*_C{cam}.pkl"):
            m = re.match(r"S(\d+)_A(\d+)_T(\d+)_C(\d+)", f.stem)
            if m and int(m.group(1)) in subs:
                files.append((f, *map(int, m.groups())))
        random.Random(a.seed + cam).shuffle(files)
        frames, gt, t_off = [], [], 0.0
        for f, s, act, trial, _ in files:
            d = pickle.load(open(f, "rb"))
            t = np.asarray(d["t"], float)
            tags = np.asarray(d["tags"], int)
            if len(t) < 5:
                continue
            for ti, D in zip(t, d["dets"]):
                frames.append((float(t_off + ti), np.asarray(D, np.float32).reshape(-1, 56)))
            fall = (tags >= 1) & (tags <= 5)
            row = {"clip": f.stem, "subject": s, "activity": act, "activity_name": ACT.get(act, str(act)), "trial": trial,
                   "start_t": round(t_off, 3), "end_t": round(t_off + t[-1], 3), "is_fall": act <= 5}
            if act <= 5 and fall.any():
                row["fall_start_t"] = round(t_off + float(t[fall][0]), 3)
                row["fall_end_t"] = round(t_off + float(t[fall][-1]), 3)
            gt.append(row)
            t_end = t_off + float(t[-1])
            # khoảng trống giữa hai lần thử (không có người) để tracker không nối nhầm người
            for g in np.arange(0.1, a.gap, 0.1):
                frames.append((float(t_end + g), np.zeros((0, 56), np.float32)))
            t_off = t_end + a.gap
        name = f"upfall_stream_S{'-'.join(map(str, sorted(subs)))}_C{cam}"
        pickle.dump({"frames": frames, "frame_shape": (480, 720), "source": "UP-Fall alldets (NB28)", "subjects": sorted(subs), "camera": cam},
                    open(out / f"{name}.pkl", "wb"))
        json.dump({"stream": name, "duration_s": round(t_off, 1), "clips": gt}, open(out / f"{name}_gt.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        n_fall = sum(r["is_fall"] for r in gt)
        print(f"camera {cam}: {len(gt)} lần thử ({n_fall} ngã, {len(gt) - n_fall} sinh hoạt), {t_off / 60:.1f} phút, {len(frames)} frame → {name}.pkl")


if __name__ == "__main__":
    main()
