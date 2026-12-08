"""Dựng kernel Kaggle `kltn-10-holdout-half`: chấm LẠI mọi mô hình trên CÙNG nửa tập giữ riêng (holdout_half.json).

Dùng nguyên script chấm của notebook tái huấn luyện (_DEMO_EVAL trong kltn04_src.py) và fallcore.py của demo/worker,
chỉ đổi: nhận nhiều gói mô hình, bỏ video ngoài danh sách nửa tập, chỉ mức xác nhận 1,5 s, chạy song song theo số nhân CPU.
Gói mô hình lấy từ dataset `fallguard-holdout-models` (mỗi thư mục con một gói).
argv: thư_mục_ra  [kernel_id]"""
import ast
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_kernel import FALLCORE, _patch  # noqa: E402

MODELS_DATASET = "bnhvtn/fallguard-holdout-models"
# thư mục con trong dataset -> tên hiển thị trong bảng kết quả
MODELS = {
    "v5_dang_chay": "v5 đang chạy (production)",
    "mo_phong_moi_phan_hoi": "Mô phỏng: mọi phản hồi",
    "mo_phong_mau_kho": "Mô phỏng: chỉ mẫu khó",
    "job1_docker1": "Job #1 (Docker 1): chỉ mẫu khó",
    "job2_docker2": "Job #2 (Docker 2): mẫu khó lúc sinh hoạt",
    "job3_web": "Job #3: phản hồi CAUCAFall",
}


def demo_eval_src() -> str:
    line = next(l for l in (HERE / "kltn04_src.py").read_text(encoding="utf-8").splitlines() if l.startswith("_DEMO_EVAL = "))
    s = ast.literal_eval(line.split("=", 1)[1].strip())
    s = _patch(s, "PKGS = {sys.argv[2]: sys.argv[1], sys.argv[4]: sys.argv[3]}\nOUT = Path(sys.argv[5])",
               "PKGS = json.loads(os.environ[\"PKGS_JSON\"])\nOUT = Path(sys.argv[1])\n"
               "KEEP = set(json.load(open(\"holdout_half.json\", encoding=\"utf-8\"))[\"names\"])")
    s = _patch(s, "import glob, os, pickle, re, sys", "import glob, json, os, pickle, re, sys")
    s = _patch(s, '    ds, name, dets = d["dataset"], d["name"], d["dets"]\n',
               '    ds, name, dets = d["dataset"], d["name"], d["dets"]\n    if name not in KEEP:          # ngoài nửa tập giữ riêng\n        return []\n')
    s = _patch(s, "for cl in (0.0, 1.5):", "for cl in (1.5,):")
    # quy tắc xác nhận tư thế K như hệ thống đang chạy (giống hệt build_kernel.py)
    s = _patch(s, "fc.MultiPersonFallDetector(det, confirm_lying=cl)", 'fc.MultiPersonFallDetector(det, confirm_lying=cl, **fc.CONFIRM_RULES["k"])')
    s = _patch(s, "ProcessPoolExecutor(4)", "ProcessPoolExecutor(os.cpu_count() or 4)")
    return s


DRIVER = '''# FallGuard: chấm lại mọi mô hình trên CÙNG nửa tập giữ riêng của cổng chất lượng
# Nửa tập: holdout_half.json (quy tắc ghi trong file). Script chấm = script test ngoài của notebook tái huấn luyện.
import glob, json, os, subprocess, sys, time
from pathlib import Path
import pandas as pd

Path("fallcore.py").write_text(__FALLCORE__, encoding="utf-8")
Path("danh_gia_ngoai_demo.py").write_text(__EVAL__, encoding="utf-8")
Path("holdout_half.json").write_text(__HALF__, encoding="utf-8")
MODELS = __MODELS__
import zipfile
for z in sorted(glob.glob("/kaggle/input/**/*.zip", recursive=True)):      # dataset tải lên bằng -r zip: mỗi gói là 1 file zip
    if Path(z).stem in MODELS:
        zipfile.ZipFile(z).extractall(Path("/kaggle/working/goi") / Path(z).stem)
CFGS = glob.glob("/kaggle/input/**/deploy_config.json", recursive=True) + glob.glob("/kaggle/working/goi/**/deploy_config.json", recursive=True)
PKGS = {name: str(Path(next(c for c in sorted(CFGS) if f"/{sub}/" in c)).parent) for sub, name in MODELS.items()}
print("gói mô hình:", json.dumps(PKGS, ensure_ascii=False, indent=1))
print("nửa tập:", len(json.loads(Path("holdout_half.json").read_text(encoding="utf-8"))["names"]), "video | CPU:", os.cpu_count(), flush=True)
OUT = Path("/kaggle/working")
t0 = time.time()
r = subprocess.run([sys.executable, "danh_gia_ngoai_demo.py", str(OUT)], env={**os.environ, "PKGS_JSON": json.dumps(PKGS, ensure_ascii=False)},
                   capture_output=True, text=True)
print(r.stdout[-3000:])
if r.returncode != 0:
    print(r.stderr[-5000:])
    raise RuntimeError("chấm lỗi")
print(f"chấm xong sau {(time.time() - t0) / 60:.1f} phút")
S = pd.read_csv(OUT / "external_demo_summary.csv")
S["mô hình"] = pd.Categorical(S["mô hình"], list(MODELS.values()), ordered=True)
S = S.sort_values(["cách chấm", "mô hình"])
pd.set_option("display.width", 250)
print(S.to_string(index=False))
S.to_csv(OUT / "external_demo_summary.csv", index=False)
'''


def build(out_dir: Path, kernel_id: str = "bnhvtn/kltn-10-holdout-half") -> Path:
    s = (DRIVER.replace("__FALLCORE__", repr(FALLCORE.read_text(encoding="utf-8")))
         .replace("__EVAL__", repr(demo_eval_src()))
         .replace("__HALF__", repr((HERE / "holdout_half.json").read_text(encoding="utf-8")))
         .replace("__MODELS__", repr(MODELS)))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "kltn_10_holdout_half.py").write_text(s, encoding="utf-8")
    meta = {"id": kernel_id, "title": kernel_id.split("/")[1], "code_file": "kltn_10_holdout_half.py", "language": "python",
            "kernel_type": "script", "is_private": True, "enable_gpu": False, "enable_internet": False,
            "dataset_sources": ["bnhvtn/fall-external-labels", MODELS_DATASET], "kernel_sources": ["bnhvtn/alldets-extraction"],
            "competition_sources": []}
    (out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return out_dir


if __name__ == "__main__":
    print("đã dựng", build(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "_build_holdout"))
