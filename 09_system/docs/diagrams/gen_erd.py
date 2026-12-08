"""Sinh sơ đồ ERD (Mermaid) và bảng mô tả cột từ chính các model SQLAlchemy của backend, để tài liệu luôn khớp với CSDL thật.

Chạy:  cd 09_system/backend && python ../docs/diagrams/gen_erd.py
Kết quả: docs/diagrams/erd.mmd (toàn bộ), erd_<nhóm>.mmd (theo nhóm), erd_columns.json (cột từng bảng).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))
from app.core.db import Base  # noqa: E402
import app.models  # noqa: E402,F401  (đăng ký các bảng)

GROUPS = {
    "nguoi_dung_camera": ["users", "camera_assignments", "cameras", "invites", "push_tokens", "audit_logs"],
    "canh_bao_van_hanh": ["cameras", "alerts", "alert_events", "predictions", "camera_metrics", "feature_samples", "users"],
    "mlops": ["model_versions", "retrain_jobs", "ops_events", "video_tests", "cameras", "users"],
}


def col_type(c):
    t = type(c.type).__name__
    return {"UTCDateTime": "datetime", "String": "string", "Text": "text", "Integer": "int", "Float": "float",
            "Boolean": "bool", "JSON": "json"}.get(t, t.lower())


def table_info(t):
    cols = []
    for c in t.columns:
        fk = next(iter(c.foreign_keys), None)
        cols.append({"name": c.name, "type": col_type(c), "pk": c.primary_key, "nullable": c.nullable,
                     "fk": f"{fk.column.table.name}.{fk.column.name}" if fk else None,
                     "unique": bool(c.unique), "index": bool(c.index)})
    return cols


def mermaid(tables, keys_only=False):
    lines = ["erDiagram"]
    md = Base.metadata.tables
    for name in tables:
        t = md[name]
        lines.append(f"    {name} {{")
        for c in table_info(t):
            if keys_only and not (c["pk"] or c["fk"]):
                continue
            tag = "PK" if c["pk"] else ("FK" if c["fk"] else "")
            lines.append(f"        {c['type']} {c['name']} {tag}".rstrip())
        lines.append("    }")
    seen = set()
    for name in tables:
        for c in table_info(md[name]):
            if c["fk"]:
                ref = c["fk"].split(".")[0]
                if ref in tables and (ref, name, c["name"]) not in seen:
                    seen.add((ref, name, c["name"]))
                    card = "||--o|" if c["unique"] else "||--o{"
                    lines.append(f'    {ref} {card} {name} : "{c["name"]}"')
    return "\n".join(lines) + "\n"


md = Base.metadata.tables
names = sorted(md)
(HERE / "erd.mmd").write_text(mermaid(names, keys_only=True), encoding="utf-8")
for g, tabs in GROUPS.items():
    (HERE / f"erd_{g}.mmd").write_text(mermaid(tabs), encoding="utf-8")
(HERE / "erd_columns.json").write_text(json.dumps({n: table_info(md[n]) for n in names}, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(names), "bảng:", ", ".join(names))
