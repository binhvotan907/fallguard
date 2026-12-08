"""Chốt NỬA tập giữ riêng của cổng chất lượng (cố định, không dựa vào kết quả chấm).

Quy tắc: chia video theo nhóm (bộ, ngã/sinh hoạt, mã hoạt động A1..A11 với UP-Fall), xếp tên theo thứ tự tự nhiên
(S7 < S9 < S12, video (2) < video (10)), lấy video thứ 1, 3, 5, ... của mỗi nhóm.
Đầu vào chỉ dùng DANH SÁCH video (cột bộ, mục, is_fall) của một lần chấm trước, không dùng cột kết quả.
argv: file_external_demo_eval.csv  -> ghi holdout_half.json cạnh file này"""
import json, re, sys
from pathlib import Path
import pandas as pd

d = pd.read_csv(sys.argv[1])[["bộ", "mục", "is_fall"]].drop_duplicates()
nat = lambda s: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)]
d["nhom"] = d.apply(lambda r: (r["bộ"], bool(r["is_fall"]), re.search(r"_A(\d+)_", r["mục"]).group(1) if r["bộ"].startswith("UP-Fall") else ""), axis=1)
keep = []
for _, g in d.groupby("nhom"):
    keep += sorted(g["mục"], key=nat)[::2]
d["giu"] = d["mục"].isin(keep)
print(d.groupby(["bộ", "is_fall"])["giu"].agg(["sum", "count"]).to_string())
print("giữ", d.giu.sum(), "/", len(d), "| ngã", int(d[d.is_fall].giu.sum()), "| sinh hoạt", int(d[~d.is_fall].giu.sum()))
out = Path(__file__).with_name("holdout_half.json")
out.write_text(json.dumps({"rule": __doc__.split("\n\n")[1].strip(), "names": sorted(keep, key=nat)}, ensure_ascii=False, indent=0), encoding="utf-8")
print("ghi", out)
