"""Dựng kernel Kaggle `kltn-10-retrain` (tái huấn luyện bằng dữ liệu phản hồi) từ mã nguồn notebook 04 (`kltn04_src.py`).

Mọi thuật toán, đặc trưng, chia fold, cách chấm giữ nguyên notebook 04; chỉ thêm (vá có kiểm tra, sai một chỗ là dừng):
1. STAGE "phan_hoi": dữ liệu t3 (MCFD + Le2i + augmentation, URFD làm test) + dữ liệu phản hồi; chạy CV + final cho cấu hình
   FBs7 = cấu hình đang triển khai (XL3s7: XGB 43 đặc trưng, vận tốc 3 tick) + nguồn "feedback".
2. Dữ liệu phản hồi mang mã fold 60 + f → CHỈ vào tập train của các fold (VAL / TEST chọn fold == f), nên VAL PR-AUC so được
   với mô hình đang chạy.
3. Test ngoài bằng code demo: mô hình đang chạy (dataset fallguard-production-model) với mô hình mới, trên phần giữ riêng
   (UP-Fall bỏ các người làm luồng phản hồi, Le2i Lecture+Office, URFD).
4. Ghi retrain_report.json + candidate_package/ để backend đọc và quyết định qua cổng chất lượng.
"""
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
# lõi phát hiện hiện tại (có quy tắc xác nhận K); trong Docker gắn riêng file này vào FG_FALLCORE_DIR
FALLCORE = Path(os.environ.get("FG_FALLCORE_DIR") or HERE.parents[2] / "06_demo") / "fallcore.py"
SRC = HERE / "kltn04_src.py"
DEFAULT_KERNEL = "bnhvtn/kltn-10-retrain"


def _patch(s: str, old: str, new: str, count: int = 1) -> str:
    n = s.count(old)
    if n < count or n == 0:
        raise RuntimeError(f"không tìm thấy đoạn cần vá ({n} lần): {old[:80]!r}")
    return s.replace(old, new, count)


ENV_HEADER = '''# %%
# ==== FallGuard: tái huấn luyện bằng dữ liệu phản hồi (kernel kltn-10, dựng tự động từ notebook 04) ====
import os
os.environ.setdefault("MCFD_STAGE", "phan_hoi")
os.environ.setdefault("MCFD_FINAL_EXTRA", "FBs7")
os.environ.setdefault("MCFD_DEMO", "1")
os.environ.setdefault("MCFD_PARITY", "")
os.environ.setdefault("MCFD_XGB_DEVICE", "{device}")
os.environ.setdefault("HOLDOUT_EXCLUDE", "{holdout}")      # người UP-Fall đã dùng làm luồng phản hồi → bỏ khỏi test ngoài
os.environ.setdefault("RETRAIN_JOB", "{job}")
'''

EXP_ADD = '''
# ---- FallGuard tái huấn luyện: cấu hình đang triển khai (XL3s7) + dữ liệu phản hồi từ hệ thống (chỉ vào tập train) ----
_kw_fb = json.loads(json.dumps(S2_BASE))
_kw_fb.update(dict(train_sources=L + ["feedback"], aug_lowfps=True, aug_geom=True, model="xgb", ext_feats=["acc", "head", "joint"], vel_lag=3))
EXPERIMENTS["FBs7"] = make_config("FB_retrain_lag3_s7", seed=7, **_kw_fb)
'''

FEEDBACK_LOAD = '''    if DATA_ENV == "t3_feedback":
        # ---- FallGuard: clip keypoint quanh từng cảnh báo (worker gửi) + đánh giá của người chăm sóc ----
        import glob as _gl3
        from fallcore import IoUTracker as _IoUTracker3, det_to_row as _det_to_row3
        G_FEEDBACK = 6
        _lab_path = next(iter(sorted(_gl3.glob("/kaggle/input/**/feedback_labels.csv", recursive=True))), None)


        def _rows30_fb(rows, times):
            out, src_, prev_row, prev_tick = [], [], None, -1
            for i_, (t_, row) in enumerate(zip(times, rows)):
                tick = int(round(t_ * FPS))
                if tick <= prev_tick:
                    continue
                for j in range(prev_tick + 1, tick + 1):
                    out.append(row if (prev_row is None or j == tick) else interpolate_row_dicts(prev_row, row, (j - prev_tick) / (tick - prev_tick)))
                    src_.append(i_)
                prev_row, prev_tick = row, tick
            return out, np.array(src_)


        n_fb, n_fb_skip, FB_STATS = 0, 0, {"fall": 0, "adl": 0}
        if _lab_path is None:
            print("KHÔNG có dữ liệu phản hồi (feedback_labels.csv)")
        else:
            _fb_dir = Path(_lab_path).parent
            _lab = pd.read_csv(_lab_path)
            print("Dữ liệu phản hồi:", len(_lab), "clip |", _lab["label"].value_counts().to_dict(), "|", _lab["source"].value_counts().to_dict())
            for i_, r_ in _lab.reset_index(drop=True).iterrows():
                _cp = _fb_dir / r_["clip_file"]
                clip = json.load(open(_cp if _cp.exists() else _fb_dir / "clips" / r_["clip_file"], encoding="utf-8"))
                frames = clip.get("frames", [])
                if len(frames) < 10:
                    n_fb_skip += 1
                    continue
                times_ = np.array([f["t"] for f in frames], float)
                dets_ = [np.asarray(f["dets"], np.float32).reshape(-1, 56) for f in frames]
                trk = _IoUTracker3()
                per_frame = [trk.update(D_, float(tt)) for D_, tt in zip(dets_, times_)]
                t_ref = float(r_["fall_start_t"]) if r_["label"] == "fall" else float(r_["onset_t"])
                boxes = {}
                for fr_, lst in enumerate(per_frame):
                    for tid, det_ in lst:
                        if det_ is not None:
                            boxes.setdefault(tid, []).append((fr_, det_[:4]))
                motion = {}
                for tid, bl in boxes.items():
                    ts_ = times_[[x[0] for x in bl]]
                    if len(bl) < 5 or not (ts_[0] - 1.0 <= t_ref <= ts_[-1] + 1.0):
                        continue
                    b_ = np.array([x[1] for x in bl])
                    c2 = np.c_[(b_[:, 0] + b_[:, 2]) / 2, (b_[:, 1] + b_[:, 3]) / 2]
                    motion[tid] = float(np.abs(np.diff(c2, axis=0)).sum() / (np.median(b_[:, 3] - b_[:, 1]) + 1e-6))
                if not motion:
                    n_fb_skip += 1
                    continue
                subj = max(motion, key=motion.get)
                fr_idx = [fr_ for fr_, lst in enumerate(per_frame) if any(tid == subj for tid, _ in lst)]
                rows_ = [_det_to_row3(dict(per_frame[fr_])[subj]) for fr_ in fr_idx]
                rows30, src_ = _rows30_fb(rows_, times_[fr_idx] - times_[fr_idx[0]])
                if len(rows30) < 40:
                    n_fb_skip += 1
                    continue
                tt_ = times_[np.asarray(fr_idx)[src_]]
                states = np.ones(len(rows30), dtype=int)
                if r_["label"] == "fall":
                    a0_, a1_ = float(r_["fall_start_t"]), float(r_["fall_end_t"])
                    states[(tt_ >= a0_) & (tt_ <= a1_)] = 2
                    states[tt_ > a1_] = 3
                chute = 500 + n_fb
                assert chute < 1000, "quá nhiều clip phản hồi cho dải mã chute 500-999"
                df_ = pd.DataFrame(rows30).reindex(columns=VALUE_COLS)
                df_.insert(0, "chute", chute); df_.insert(1, "camera", int(r_.get("camera_id", 1)))
                df_.insert(2, "frame", np.arange(len(df_))); df_.insert(3, "ma_trang_thai", states)
                df_.insert(4, "fold", code(G_FEEDBACK, i_ % N_FOLDS))
                ext_parts.append(df_)
                DATASET_OF[chute] = "feedback"
                FB_STATS[r_["label"]] += 1
                n_fb += 1
        print(f"Phản hồi: {n_fb} clip đưa vào TRAIN ({FB_STATS}), {n_fb_skip} bỏ qua (quá ngắn / không chọn được người)")
    mem("đã nạp dữ liệu ngoài")'''

TRAIN_CODES_ADD = '''    if cfg.get("le2i_m640"):
        codes += [code(G_LE2I640, f) for f in train_folds]
    if "feedback" in cfg.get("train_sources", []):      # FallGuard: dữ liệu phản hồi chỉ vào train (mã 60 + f)
        codes += [code(6, f) for f in train_folds]
    return codes'''

HOLDOUT_FILTER = '''        FILES.append(f)\\nimport re as _re_h\\n_EXC = {int(x) for x in os.environ.get("HOLDOUT_EXCLUDE", "").split(",") if x.strip()}\\nFILES = [f for f in FILES if not (Path(f).parent.name.startswith("upfall") and int(_re_h.search(r"S(\\\\d+)_A", Path(f).name).group(1)) in _EXC)]\\nprint("bỏ người UP-Fall đã dùng làm luồng phản hồi:", sorted(_EXC), flush=True)\\nACT = {'''

REPORT = '''

# %% [markdown]
# ## FallGuard: báo cáo tái huấn luyện (backend đọc retrain_report.json + candidate_package/)

# %%
import shutil as _sh_r
_rep = {"job": os.environ.get("RETRAIN_JOB"), "kernel_stage": STAGE, "holdout_exclude": os.environ.get("HOLDOUT_EXCLUDE", ""),
        "feedback": {"clips_used": int(globals().get("n_fb", 0)), "skipped": int(globals().get("n_fb_skip", 0)), "by_label": globals().get("FB_STATS", {})}}
_fb_row = next((r for r in log_rows if r.get("experiment") == EXPERIMENTS["FBs7"]["name"]), None)
_rep["new"] = {"experiment": EXPERIMENTS["FBs7"]["name"], "val_pr_auc": float(_fb_row["val_pr_auc_mean"]) if _fb_row and "val_pr_auc_mean" in _fb_row else None}
try:
    _old_row = OLD_BY_NAME.loc["M37_lag3_s7"] if len(OLD_BY_NAME) and "M37_lag3_s7" in OLD_BY_NAME.index else None
    _rep["old"] = {"experiment": "M37_lag3_s7", "val_pr_auc": float(_old_row["val_pr_auc_mean"]) if _old_row is not None else None}
except Exception as _e:
    _rep["old"] = {"experiment": "M37_lag3_s7", "val_pr_auc": None, "error": str(_e)}
_sum_path = OUTPUT_ROOT / "external_demo_summary.csv"
if _sum_path.exists():
    _S = pd.read_csv(_sum_path)
    _rep["holdout"] = _S.to_dict(orient="records")
_eval_path = OUTPUT_ROOT / "external_demo_eval.csv"
if _eval_path.exists():
    _E = pd.read_csv(_eval_path)
    _E = _E[_E["xác nhận (s)"] == 1.5]
    _agg = {}
    for _m, _g in _E.groupby("mô hình"):
        _fa, _ad = _g[_g.is_fall], _g[~_g.is_fall]
        _agg["old" if _m.startswith("đang chạy") else "new"] = {"falls_detected": int(_fa["báo (chờ dở = ngã)"].sum()), "falls_total": int(len(_fa)),
                                                               "adl_alarms": int(_ad["báo (chờ dở = ngã)"].sum()), "adl_total": int(len(_ad))}
    _rep["holdout_confirm_1_5"] = _agg
_pkg_new = FINAL_DIRS.get(FINAL_KEYS_RESOLVED.get("EXTRA"))
if _pkg_new:
    _sh_r.copytree(_pkg_new, OUTPUT_ROOT / "candidate_package", dirs_exist_ok=True)
    _rep["package_dir"] = "candidate_package"
(OUTPUT_ROOT / "retrain_report.json").write_text(json.dumps(_rep, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(json.dumps(_rep, ensure_ascii=False, indent=2, default=str)[:4000])
'''


def build(out_dir: Path, job: str = "manual", holdout_exclude: str = "8,11,13,15,17", kernel_id: str = DEFAULT_KERNEL,
          feedback_dataset: str = "bnhvtn/fallguard-feedback", production_dataset: str = "bnhvtn/fallguard-production-model",
          gpu: bool = False) -> Path:
    s = SRC.read_text(encoding="utf-8")
    # CPU: CV + final XGBoost ~3 giờ (job 2, 07/11); GPU T4 nhanh hơn nhiều (XGBoost cuda, kết quả có thể lệch rất nhỏ so với CPU)
    s = ENV_HEADER.format(holdout=holdout_exclude, job=job, device="cuda" if gpu else "cpu") + s
    s = _patch(s, "__FALLCORE__", repr(FALLCORE.read_text(encoding="utf-8")))
    # test ngoài dùng quy tắc xác nhận tư thế K như hệ thống đang chạy
    s = _patch(s, "fc.MultiPersonFallDetector(det, confirm_lying=cl)", 'fc.MultiPersonFallDetector(det, confirm_lying=cl, **fc.CONFIRM_RULES["k"])')
    # 1. cấu hình FBs7 (sau khối NB37)
    s = _patch(s, "\n\ndef _seeds(keys, seeds=(7, 42)):", EXP_ADD + "\n\ndef _seeds(keys, seeds=(7, 42)):")
    # 2. stage phan_hoi
    s = _patch(s, '    "final": dict(final_nn=["T3s7", "Ls7"],',
               '    "phan_hoi": dict(du_lieu="t3_feedback", final_cay=["EXTRA"], bang=["van_toc"], demo=True),\n    "final": dict(final_nn=["T3s7", "Ls7"],')
    # 3. nạp dữ liệu phản hồi
    s = _patch(s, '    mem("đã nạp dữ liệu ngoài")', FEEDBACK_LOAD)
    # 4. mã fold phản hồi chỉ vào train
    s = _patch(s, '''    if cfg.get("le2i_m640"):
        codes += [code(G_LE2I640, f) for f in train_folds]
    return codes''', TRAIN_CODES_ADD)
    # 5. test ngoài: gói đang chạy (dataset production) vs mới, bỏ người UP-Fall của luồng phản hồi
    s = _patch(s, '_gl.glob("/kaggle/input/**/fall-fa33-package/**/XGB/deploy_config.json", recursive=True) or _gl.glob("/kaggle/input/**/XGB/deploy_config.json", recursive=True)',
               '_gl.glob("/kaggle/input/**/production_model/deploy_config.json", recursive=True) or _gl.glob("/kaggle/input/**/fallguard-production-model/**/deploy_config.json", recursive=True)')
    s = _patch(s, '"XGB43 k=1 (fall-fa33-package)"', '"đang chạy (production)"')
    s = _patch(s, '        FILES.append(f)\\nACT = {', HOLDOUT_FILTER)
    s += REPORT
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "kltn_10_retrain.py").write_text(s, encoding="utf-8")
    meta = json.loads((HERE / "kltn04_kernel-metadata.json").read_text(encoding="utf-8"))
    meta.update({"id": kernel_id, "title": kernel_id.split("/")[1], "code_file": "kltn_10_retrain.py", "kernel_type": "script",
                 "enable_gpu": bool(gpu), "enable_internet": False, "is_private": True})
    meta["dataset_sources"] = [d for d in meta["dataset_sources"] if d != "bnhvtn/fall-fa33-package"] + [feedback_dataset, production_dataset]
    (out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return out_dir


if __name__ == "__main__":
    import sys
    p = build(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "_build")
    print("đã dựng", p)
