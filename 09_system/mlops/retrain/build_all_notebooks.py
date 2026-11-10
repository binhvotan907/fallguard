import json, re, subprocess, sys, shutil
from pathlib import Path
FC = Path(r"C:/Users/hokhi/Desktop/IUH/KLTN/06_demo/fallcore.py").read_text(encoding="utf-8")
TO_NB = r"../build/to_nb.py"
SRC = {"01": "01_du_lieu_va_nhan", "02": "02_trich_keypoint", "03": "03_dac_trung", "04": "04_huan_luyen_mo_hinh",
       "05": "05_realtime", "06": "06_danh_gia_ngoai", "07": "07_giam_bao_nham", "08": "08_so_sanh_huong_b"}
for n in (sys.argv[1:] or SRC):
    name = SRC[n]
    s = Path(f"{name}_src.py").read_text(encoding="utf-8")
    s = s.replace("__FALLCORE__", repr(FC))
    if n == "02":
        s = s.replace('MODE = os.environ.get("KLTN_MODE", "cache")', 'MODE = os.environ.get("KLTN_MODE", "verify")')
    m = json.load(open(f"{n}_kernel-metadata.json", encoding="utf-8"))
    slug = m["id"].split("/")[1]
    if n == "08" and "bnhvtn/kltn-goi-mo-hinh" not in m["dataset_sources"]:
        m["dataset_sources"].append("bnhvtn/kltn-goi-mo-hinh")
    d = Path(f"push/{n}"); d.mkdir(parents=True, exist_ok=True)
    Path(f"push/{n}_built.py").write_text(s, encoding="utf-8")
    subprocess.run([sys.executable, TO_NB, f"push/{n}_built.py", str(d / f"{slug}.ipynb"), f"push/{n}_run.py"], check=True)
    m.update(title=slug, code_file=f"{slug}.ipynb", kernel_type="notebook", language="python")
    json.dump(m, open(d / "kernel-metadata.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(n, slug, "gpu", m.get("enable_gpu"))
