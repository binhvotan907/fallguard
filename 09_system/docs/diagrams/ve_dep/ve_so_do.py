r"""Vẽ các sơ đồ chính của luận văn (kiến trúc, vòng MLOps, pipeline mô hình, CI/CD)
theo kiểu khung nhóm có tiêu đề, logo công nghệ và mũi tên màu.

Chạy:  python ve_so_do.py            (xuất PNG vào 02_reports/khoa_luan/_nguon/img/sd/)
Logo: Simple Icons (CC0), lưu ở ../icons/.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ICONS = HERE.parent / "icons"
OUT = HERE.parents[3] / "02_reports" / "khoa_luan" / "_nguon" / "img" / "sd"

BRAND = {"fastapi": "#009688", "postgresql": "#4169E1", "react": "#149ECA", "docker": "#2496ED",
         "mlflow": "#0194E2", "prometheus": "#E6522C", "grafana": "#F46800", "kaggle": "#20BEFF",
         "cloudflare": "#F38020", "githubactions": "#2088FF", "expo": "#000020", "python": "#3776AB",
         "github": "#181717", "android": "#34A853", "apple": "#000000", "intel": "#0071C5"}

CUSTOM = {
    "camera": '<path d="M4 7h3l2-2h6l2 2h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1z" fill="none" stroke="C" stroke-width="2"/><circle cx="12" cy="13" r="3.5" fill="none" stroke="C" stroke-width="2"/>',
    "user": '<circle cx="12" cy="8" r="4" fill="C"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7z" fill="C"/>',
    "browser": '<rect x="2.5" y="4" width="19" height="16" rx="2" fill="none" stroke="C" stroke-width="2"/><path d="M2.5 9h19" stroke="C" stroke-width="2"/><circle cx="5.5" cy="6.5" r=".9" fill="C"/><circle cx="8.3" cy="6.5" r=".9" fill="C"/>',
    "shield": '<path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z" fill="none" stroke="C" stroke-width="2"/><path d="M8 12l3 3 5-6" fill="none" stroke="C" stroke-width="2.2"/>',
    "bell": '<path d="M6 16v-5a6 6 0 0 1 12 0v5l2 2H4z" fill="C"/><circle cx="12" cy="20.5" r="2" fill="C"/>',
    "skeleton": '<circle cx="12" cy="4" r="2.4" fill="C"/><path d="M12 6.5v7M7 9l5 1.5 5-1.5M12 13.5l-4 7M12 13.5l4 7" stroke="C" stroke-width="2" fill="none" stroke-linecap="round"/>',
    "track": '<rect x="2" y="5" width="8" height="14" rx="1.5" fill="none" stroke="C" stroke-width="2"/><rect x="14" y="5" width="8" height="14" rx="1.5" fill="none" stroke="C" stroke-width="2" stroke-dasharray="2.5 2"/>',
    "chart": '<path d="M3 20h18" stroke="C" stroke-width="2"/><path d="M4 16l4-6 4 3 4-8 4 5" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/>',
    "grid": '<path d="M3 4h18v16H3z M3 9.3h18 M3 14.6h18 M9 4v16 M15 4v16" fill="none" stroke="C" stroke-width="1.8"/>',
    "tree": '<circle cx="12" cy="4" r="2.4" fill="C"/><circle cx="6" cy="12" r="2.4" fill="C"/><circle cx="18" cy="12" r="2.4" fill="C"/><circle cx="3.5" cy="20" r="2" fill="C"/><circle cx="9" cy="20" r="2" fill="C"/><circle cx="15" cy="20" r="2" fill="C"/><circle cx="20.5" cy="20" r="2" fill="C"/><path d="M12 4L6 12M12 4l6 8M6 12l-2.5 8M6 12l3 8M18 12l-3 8M18 12l2.5 8" stroke="C" stroke-width="1.4"/>',
    "filter": '<path d="M3 4h18l-7 8v7l-4 2v-9z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/>',
    "clock": '<circle cx="12" cy="12" r="9" fill="none" stroke="C" stroke-width="2"/><path d="M12 7v5l3.5 2" stroke="C" stroke-width="2" fill="none" stroke-linecap="round"/>',
    "check": '<circle cx="12" cy="12" r="9.5" fill="C"/><path d="M7.5 12.5l3 3 6-6.5" stroke="#fff" stroke-width="2.4" fill="none"/>',
    "cross": '<circle cx="12" cy="12" r="9.5" fill="C"/><path d="M8.5 8.5l7 7M15.5 8.5l-7 7" stroke="#fff" stroke-width="2.4"/>',
    "data": '<ellipse cx="12" cy="5" rx="8" ry="2.8" fill="none" stroke="C" stroke-width="2"/><path d="M4 5v14c0 1.5 3.6 2.8 8 2.8s8-1.3 8-2.8V5M4 12c0 1.5 3.6 2.8 8 2.8s8-1.3 8-2.8" fill="none" stroke="C" stroke-width="2"/>',
    "git": '<circle cx="6" cy="5" r="2.4" fill="C"/><circle cx="6" cy="19" r="2.4" fill="C"/><circle cx="18" cy="9" r="2.4" fill="C"/><path d="M6 7.4v9.2M18 11.4c0 4-6 3-11 6" stroke="C" stroke-width="2" fill="none"/>',
    "save": '<path d="M4 4h13l3 3v13H4z" fill="none" stroke="C" stroke-width="2"/><rect x="8" y="4" width="7" height="5" fill="C"/><rect x="7" y="13" width="10" height="6" rx="1" fill="none" stroke="C" stroke-width="1.8"/>',
    "tag": '<path d="M3 12V4h8l10 10-8 8z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/><circle cx="7.5" cy="8.5" r="1.6" fill="C"/>',
    "swap": '<path d="M4 8h14l-3-3M20 16H6l3 3" stroke="C" stroke-width="2.2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
    "heart": '<path d="M3 12h4l2-5 3 10 2-6 2 1h5" stroke="C" stroke-width="2.2" fill="none" stroke-linejoin="round" stroke-linecap="round"/>',
    "cloud": '<path d="M7 18h11a4 4 0 0 0 .5-8A6 6 0 0 0 7 9a4.5 4.5 0 0 0 0 9z" fill="none" stroke="C" stroke-width="2"/>',
}


def icon(name, color=None, size=26):
    if name in CUSTOM:
        body = CUSTOM[name].replace('"C"', f'"{color or "#37474F"}"')
    else:
        svg = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
        d = re.search(r'<path d="([^"]+)"', svg).group(1)
        body = f'<path fill="{color or BRAND.get(name, "#333")}" d="{d}"/>'
    if name == "kaggle":
        return f'<svg viewBox="0 7.5 24 9" width="{size * 1.8:.0f}" height="{size * 0.68:.0f}">{body}</svg>'
    return f'<svg viewBox="0 0 24 24" width="{size}" height="{size}">{body}</svg>'


class Diagram:
    def __init__(self, W, H, font=19):
        self.W, self.H, self.font = W, H, font
        self.html, self.svg, self.labels, self.nodes, self.colors = [], [], [], {}, set()

    def panel(self, x, y, w, h, title, color, fill, icons=()):
        ic = "".join(icon(i, size=24) for i in icons)
        self.html.append(
            f'<div class="panel" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;border-color:{color};background:{fill}">'
            f'<div class="ptitle" style="background:{color}">{title}{"<span class=pic>" + ic + "</span>" if ic else ""}</div></div>')

    def node(self, key, x, y, w, h, title, sub="", icons=(), color="#455A64", fill="#FFFFFF", bold_border=False):
        self.nodes[key] = (x, y, w, h)
        ic = "".join(f'<span class="ic">{icon(i) if isinstance(i, str) else icon(*i)}</span>' for i in icons)
        self.html.append(
            f'<div class="node" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;border-color:{color};background:{fill};'
            f'{"border-width:3px;" if bold_border else ""}">'
            f'<div class="nt">{ic}<span style="color:{color}">{title}</span></div>'
            + (f'<div class="ns">{sub}</div>' if sub else "") + "</div>")

    def a(self, key, side, t=0.5):
        x, y, w, h = self.nodes[key]
        return {"t": (x + w * t, y), "b": (x + w * t, y + h), "l": (x, y + h * t), "r": (x + w, y + h * t)}[side]

    def edge(self, pts, color, label=None, at=None, dashed=False, both=False, width=3, lw=None):
        self.colors.add(color)
        cid = color.strip("#")
        d = "M" + " L".join(f"{p[0]:.1f} {p[1]:.1f}" for p in pts)
        self.svg.append(
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round" '
            f'{"stroke-dasharray=\"9 6\"" if dashed else ""} marker-end="url(#m{cid})" '
            f'{f'marker-start="url(#s{cid})"' if both else ""}/>')
        if label:
            if at is None:
                segs = list(zip(pts, pts[1:]))
                (x1, y1), (x2, y2) = max(segs, key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))
                at = ((x1 + x2) / 2, (y1 + y2) / 2)
            self.labels.append(
                f'<div class="lab" style="left:{at[0]}px;top:{at[1]}px;color:{color};border-color:{color}55;'
                f'{f"width:{lw}px;white-space:normal;" if lw else ""}">{label}</div>')

    def text(self, x, y, html, w=None, size=None, color="#37474F", align="left"):
        self.html.append(f'<div style="position:absolute;left:{x}px;top:{y}px;{f"width:{w}px;" if w else ""}'
                         f'font-size:{size or self.font - 2}px;color:{color};text-align:{align}">{html}</div>')

    def legend(self, x, y, items, gap=28):
        cx = x
        for color, name, dashed in items:
            self.colors.add(color)
            self.svg.append(f'<path d="M{cx} {y} L{cx + 46} {y}" stroke="{color}" stroke-width="3" '
                            f'{"stroke-dasharray=\"9 6\"" if dashed else ""} marker-end="url(#m{color.strip("#")})"/>')
            self.html.append(f'<div style="position:absolute;left:{cx + 56}px;top:{y - 13}px;font-size:{self.font - 2}px;'
                             f'color:#37474F;white-space:nowrap">{name}</div>')
            cx += 56 + len(name) * (self.font - 2) * 0.52 + gap

    def render(self, path):
        markers = "".join(
            f'<marker id="m{c.strip("#")}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
            f'<path d="M0 0 L10 5 L0 10 z" fill="{c}"/></marker>'
            f'<marker id="s{c.strip("#")}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
            f'<path d="M0 0 L10 5 L0 10 z" fill="{c}"/></marker>' for c in self.colors)
        f = self.font
        page = f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;background:#fff;font-family:"Segoe UI",Arial,sans-serif}}
#c{{position:relative;width:{self.W}px;height:{self.H}px;overflow:hidden;background:#fff}}
.panel{{position:absolute;border:2.5px solid;border-radius:14px;box-sizing:border-box}}
.ptitle{{position:absolute;left:-2px;top:-2px;color:#fff;font-weight:700;font-size:{f}px;padding:6px 16px;border-radius:12px 0 12px 0;display:flex;align-items:center;gap:10px;white-space:nowrap}}
.pic{{display:inline-flex;gap:6px;background:#fff;border-radius:6px;padding:2px 5px}}
.node{{position:absolute;border:2px solid;border-radius:10px;box-sizing:border-box;padding:8px 12px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;box-shadow:0 2px 5px rgba(0,0,0,.12)}}
.nt{{display:flex;align-items:center;justify-content:center;gap:8px;font-weight:700;font-size:{f}px;line-height:1.2}}
.ic{{display:inline-flex}}
.ns{{font-size:{f - 3}px;color:#37474F;margin-top:5px;line-height:1.25}}
.lab{{position:absolute;transform:translate(-50%,-50%);background:#fff;border:1.5px solid;border-radius:8px;padding:2px 8px;font-size:{f - 3}px;font-weight:600;white-space:nowrap;text-align:center;line-height:1.2}}
svg.ov{{position:absolute;left:0;top:0}}
</style></head><body><div id="c">{"".join(self.html)}
<svg class="ov" width="{self.W}" height="{self.H}"><defs>{markers}</defs>{"".join(self.svg)}</svg>
{"".join(self.labels)}</div></body></html>"""
        html_path = HERE / (Path(path).stem + ".html")
        html_path.write_text(page, encoding="utf-8")
        return html_path


# màu dùng chung
RED, GRAY, ORANGE, PURPLE, BLUE, GREEN, TEAL = "#C62828", "#546E7A", "#EF6C00", "#6A1B9A", "#1565C0", "#2E7D32", "#00838F"


def kien_truc():
    D = Diagram(1300, 830)
    D.panel(325, 12, 600, 150, "Người dùng (gia đình)", ORANGE, "#FFF6EC")
    D.node("web", 345, 60, 270, 86, "Trình duyệt web", "máy tính, điện thoại", ["browser", "react"], color=ORANGE)
    D.node("app", 635, 60, 270, 86, "Ứng dụng di động", "báo động, thông báo đẩy", ["expo", "android"], color=ORANGE)

    D.panel(15, 200, 270, 490, "Trong nhà", GREEN, "#F0F8F0")
    D.node("cam", 35, 250, 230, 110, "Camera", "IP (RTSP), điện thoại (HTTP), webcam", [("camera", GREEN)], color=GREEN)
    D.node("wk", 35, 420, 230, 250, "Worker",
           "YOLO11-pose (OpenVINO, CPU)<br>fallcore: 43 đặc trưng, XGBoost, hậu xử lý<br><b>ảnh không rời khỏi nhà</b>",
           ["python", "intel"], color=GREEN)

    D.panel(325, 200, 600, 490, "Máy chủ - Docker Compose", BLUE, "#EEF4FB", icons=["docker"])
    D.node("tun", 345, 245, 560, 72, "Cloudflare Tunnel", "HTTPS ra Internet, chỉ mở cổng của API", ["cloudflare"], color="#E65100")
    D.node("api", 345, 340, 250, 330, "API FastAPI",
           "REST (83 endpoint)<br>WebSocket<br>phục vụ giao diện web<br>tác vụ nền: drift, sự cố, tái huấn luyện, đồng bộ MLflow",
           ["fastapi"], color=BLUE, bold_border=True)
    D.node("db", 655, 340, 250, 72, "PostgreSQL", "15 bảng", ["postgresql"], color=BLUE)
    D.node("ml", 655, 425, 250, 72, "MLflow", "thí nghiệm, registry", ["mlflow"], color=BLUE)
    D.node("pr", 655, 510, 250, 72, "Prometheus", "số liệu, 6 luật cảnh báo", ["prometheus"], color=BLUE)
    D.node("gf", 655, 598, 250, 72, "Grafana", "dashboard vận hành", ["grafana"], color=BLUE)

    D.panel(965, 200, 320, 490, "Dịch vụ bên ngoài", PURPLE, "#F6EFFA")
    D.node("gh", 985, 250, 280, 130, "GitHub Actions", "CI: 5 job kiểm thử, build<br>CD: runner trên máy chủ", ["github", "githubactions"],
           color="#263238")
    D.node("kg", 985, 430, 280, 240, "Kaggle",
           "dataset phản hồi (có phiên bản)<br>kernel kltn-10-retrain, GPU T4<br>trả về mô hình ứng viên và báo cáo",
           ["kaggle"], color=PURPLE)

    # luồng phát hiện và cảnh báo
    D.edge([D.a("cam", "b"), D.a("wk", "t")], RED, "khung hình", at=(205, 390))
    D.edge([(265, 545), (345, 545)], RED)
    D.edge([(470, 340), (470, 317)], RED)
    D.edge([(480, 245), (480, 146)], RED, "WebSocket", at=(480, 196))
    D.edge([(770, 245), (770, 146)], RED, "thông báo, sự kiện", at=(770, 196))
    # lưu trữ
    D.edge([(595, 376), (655, 376)], GRAY, both=True)
    D.edge([(595, 461), (655, 461)], GRAY, both=True)
    # giám sát
    D.edge([(655, 546), (595, 546)], ORANGE, dashed=True)
    D.text(598, 553, "/metrics", size=14, color=ORANGE)
    D.edge([(780, 582), (780, 598)], ORANGE)
    # tái huấn luyện
    D.edge([(470, 670), (470, 718), (1125, 718), (1125, 670)], PURPLE, "phản hồi, mã huấn luyện  /  mô hình ứng viên, báo cáo",
           at=(800, 718), both=True)
    # triển khai
    D.edge([(985, 315), (925, 315)], BLUE, dashed=True)
    D.text(931, 288, "CD", size=15, color=BLUE)

    D.legend(40, 785, [(RED, "Phát hiện và cảnh báo", False), (GRAY, "Lưu trữ", False), (ORANGE, "Giám sát", True),
                       (PURPLE, "Tái huấn luyện", False), (BLUE, "Triển khai", True)], gap=22)
    return D


def vong_mlops():
    D = Diagram(1200, 830)
    D.panel(15, 12, 360, 400, "1. Phát triển", GREEN, "#F0F8F0")
    D.node("data", 35, 62, 320, 96, "Dữ liệu", "MCFD, Le2i (huấn luyện)<br>Le2i, URFD, UP-Fall (test ngoài)", [("data", GREEN)], color=GREEN)
    D.node("train", 35, 210, 320, 180, "Huấn luyện + kiểm định",
           "notebook Kaggle kltn-04<br>5 fold theo kịch bản<br>chọn ngưỡng trên VAL", ["kaggle"], color=GREEN)

    D.panel(420, 12, 360, 400, "2. Registry", BLUE, "#EEF4FB")
    D.node("reg", 440, 62, 320, 150, "Model Registry",
           "MLflow + cơ sở dữ liệu<br>staging / production / archived", ["mlflow", "postgresql"], color=BLUE, bold_border=True)
    D.node("adm", 440, 272, 320, 118, "Quản trị viên duyệt", "đưa lên production<br>hoặc quay lại bản trước",
           [("user", BLUE)], color=BLUE)

    D.panel(825, 12, 360, 400, "3. Vận hành", ORANGE, "#FFF6EC")
    D.node("wk", 845, 62, 320, 110, "Phục vụ: Worker", "nạp bản production,<br>kiểm tra cấu hình mỗi 10 s", ["python"], color=ORANGE)
    D.node("fb", 845, 232, 155, 158, "Phản hồi", "té thật, báo nhầm, bỏ sót", [("user", ORANGE)], color=ORANGE)
    D.node("mon", 1010, 232, 155, 158, "Giám sát", "Prometheus, Grafana, drift PSI", ["prometheus"], color=ORANGE)

    D.panel(420, 460, 765, 360, "4. Tái huấn luyện", PURPLE, "#F6EFFA")
    D.node("trig", 925, 510, 240, 130, "Kích hoạt", "đủ ngưỡng phản hồi mới<br>(admin đặt: 5, 10, 20...)<br>hoặc admin bấm",
           [("clock", PURPLE)], color=PURPLE)
    D.node("ker", 695, 510, 200, 130, "Kernel Kaggle", "kltn-10-retrain<br>mã của kltn-04<br>+ clip phản hồi", [], color=PURPLE)
    D.node("gate", 440, 510, 230, 175, "Cổng chất lượng",
           "VAL PR-AUC cao hơn<br>phát hiện không giảm<br>báo nhầm không tăng", [("shield", "#B8860B")],
           color="#8D6E00", fill="#FFFBEA", bold_border=True)
    D.node("rej", 695, 720, 200, 80, "Loại", "ghi lý do, mở sự cố", [("cross", RED)], color=RED)

    D.panel(15, 460, 360, 360, "5. Theo dõi sau khi đổi", RED, "#FDF0F0")
    D.node("watch", 35, 510, 320, 210, "So với bản trước (14 ngày)",
           "báo nhầm mỗi giờ giám sát<br>tỉ lệ bỏ sót<br>(từ phản hồi người dùng)", [("chart", RED)], color=RED)
    D.text(35, 735, "Chất lượng giảm: mở sự cố, hiện nút quay lại bản trước", w=320, size=15, color=RED, align="center")

    D.edge([D.a("data", "b"), D.a("train", "t")], GREEN)
    D.edge([(355, 300), (397, 300), (397, 140), (440, 140)], GREEN, "đăng ký", at=(397, 220))
    D.edge([(760, 137), (845, 117)], BLUE, "production", at=(802, 104))
    D.edge([D.a("wk", "b", 0.25), (922, 232)], ORANGE)
    D.edge([D.a("wk", "b", 0.75), (1087, 232)], ORANGE)
    D.edge([(922, 390), (922, 450), (1045, 450), (1045, 510)], ORANGE, "phản hồi", at=(985, 450))
    D.edge([(925, 575), (895, 575)], PURPLE)
    D.edge([(695, 575), (670, 575)], PURPLE)
    D.edge([(600, 510), (600, 390)], "#8D6E00", "đạt: staging", at=(600, 440))
    D.edge([(670, 650), (682, 650), (682, 760), (695, 760)], RED, "không đạt", at=(682, 705))
    D.edge([(600, 272), (600, 212)], BLUE, "duyệt", at=(600, 242))
    D.edge([(355, 600), (397, 600), (397, 440), (470, 440), (470, 390)], RED, dashed=True)
    return D


def pipeline():
    D = Diagram(1200, 640)
    D.panel(15, 12, 370, 450, "Trích xuất khung xương", GREEN, "#F0F8F0")
    D.node("f", 35, 62, 330, 105, "Khung hình camera", "RTSP, HTTP, webcam<br>khoảng 8 đến 30 khung/giây", [("camera", GREEN)], color=GREEN)
    D.node("y", 35, 202, 330, 105, "YOLO11-pose", "17 khớp COCO cho mỗi người<br>OpenVINO, ảnh 640", [("skeleton", GREEN)], color=GREEN)
    D.node("t", 35, 342, 330, 100, "Theo dõi nhiều người", "IoU ≥ 0,2; mỗi người một<br>bộ phát hiện riêng", [("track", GREEN)], color=GREEN)

    D.panel(415, 12, 370, 450, "Đặc trưng và mô hình", BLUE, "#EEF4FB")
    D.node("ft", 435, 62, 330, 105, "43 đặc trưng nhân quả", "vị trí, vận tốc 3 tick, gia tốc,<br>góc thân, hình dáng, góc khớp", [("chart", BLUE)], color=BLUE)
    D.node("w", 435, 202, 330, 105, "Cửa sổ 30 tick (1 s)", "6 thống kê × 43 đặc trưng<br>= vector 258 chiều", [("grid", BLUE)], color=BLUE)
    D.node("x", 435, 342, 330, 100, "XGBoost (537 cây)", "xác suất ngã của cửa sổ", [("tree", BLUE)], color=BLUE, bold_border=True)

    D.panel(815, 12, 370, 450, "Hậu xử lý và xác nhận", PURPLE, "#F6EFFA")
    D.node("k", 835, 62, 330, 105, "K-of-N và chặn mép", "≥ 6/10 tick vượt ngưỡng 0,65<br>bỏ qua người chạm mép khung", [("filter", PURPLE)], color=PURPLE)
    D.node("s", 835, 202, 330, 105, "Nghi ngã", "giữ trạng thái đã ngã<br>đến khi người đứng dậy", [("bell", ORANGE)], color=PURPLE)
    D.node("c", 835, 342, 330, 100, "Xác nhận tư thế 1,5 s", "quy tắc K: thân nghiêng,<br>thân ngắn, khung bao thấp", [("clock", PURPLE)], color=PURPLE)

    D.node("ok", 815, 540, 175, 88, "Cảnh báo", "gửi người nhà", [("check", RED)], color=RED)
    D.node("no", 1010, 540, 175, 88, "Hủy", "người vẫn thẳng", [("cross", GRAY)], color=GRAY)

    for a, b, col in [("f", "y", GREEN), ("y", "t", GREEN), ("ft", "w", BLUE), ("w", "x", BLUE), ("k", "s", PURPLE), ("s", "c", PURPLE)]:
        D.edge([D.a(a, "b"), D.a(b, "t")], col)
    D.edge([(365, 392), (400, 392), (400, 114), (435, 114)], "#37474F")
    D.edge([(765, 392), (800, 392), (800, 114), (835, 114)], "#37474F")
    D.edge([(940, 442), (940, 470), (902, 470), (902, 540)], RED, "vẫn nằm / khuất", at=(902, 505))
    D.edge([(1060, 442), (1060, 470), (1097, 470), (1097, 540)], GRAY, "đứng / ngồi thẳng", at=(1097, 505))

    D.node("fc", 15, 520, 770, 108, "fallcore.py: một mã nguồn dùng chung",
           "notebook huấn luyện, worker của hệ thống và bước kiểm định mô hình trong CI<br>dùng cùng mã tính đặc trưng, suy luận và hậu xử lý",
           ["python"], color="#37474F", fill="#F5F7F8")
    return D


def cicd():
    D = Diagram(1300, 560)
    D.panel(15, 12, 200, 535, "Phát triển", "#263238", "#F3F5F6")
    D.node("dev", 30, 200, 170, 150, "Lập trình viên", "git push<br>lên nhánh main", [], color="#263238")

    D.panel(255, 12, 420, 535, "CI: GitHub Actions (5 job song song)", BLUE, "#EEF4FB", icons=["githubactions"])
    jobs = [("Backend", "pytest, 27 ca kiểm thử", ["python"]),
            ("Kiểm định mô hình", "MLflow pyfunc = fallcore", ["mlflow"]),
            ("Web", "build giao diện React", ["react"]),
            ("Di động", "kiểm tra kiểu TypeScript", ["expo"]),
            ("Docker", "build image API", ["docker"])]
    for i, (t, s, ic) in enumerate(jobs):
        D.node(f"j{i}", 275, 62 + i * 95, 380, 78, t, s, ic, color=BLUE)

    D.panel(715, 12, 570, 535, "CD: runner tự host trên máy chủ", GREEN, "#F0F8F0")
    steps = [("Cập nhật mã", "git merge --ff-only", "git"),
             ("Sao lưu", "CSDL + media", "save"),
             ("Giữ image cũ", "gắn nhãn :previous", "tag"),
             ("Build image API", "", "docker"),
             ("Thay container API", "", "swap")]
    for i, (t, s, ic) in enumerate(steps):
        D.node(f"s{i}", 735, 62 + i * 95, 255, 78, t, s, [(ic, GREEN)] if ic in CUSTOM else [ic], color=GREEN)
    D.node("h", 1030, 155, 235, 110, "Kiểm tra sức khỏe", "/api/health trong 120 s", [("heart", "#8D6E00")], color="#8D6E00",
           fill="#FFFBEA", bold_border=True)
    D.node("ok", 1030, 330, 235, 80, "Triển khai xong", "", [("check", GREEN)], color=GREEN)
    D.node("bad", 1030, 445, 235, 85, "Quay lui image cũ", "báo job thất bại", [("cross", RED)], color=RED)

    D.edge([(200, 275), (255, 275)], "#263238")
    D.edge([(675, 275), (697, 275), (697, 101), (735, 101)], BLUE, "5/5 đạt", at=(697, 190))
    for i in range(4):
        D.edge([(862, 140 + i * 95), (862, 157 + i * 95)], GREEN)
    D.edge([(990, 481), (1010, 481), (1010, 210), (1030, 210)], GREEN)
    D.edge([(1147, 265), (1147, 330)], GREEN, "khỏe", at=(1147, 297))
    D.edge([(1265, 210), (1278, 210), (1278, 487), (1265, 487)], RED, "lỗi", at=(1278, 350))
    return D


def main():
    from playwright.sync_api import sync_playwright
    OUT.mkdir(parents=True, exist_ok=True)
    todo = {"kien_truc": kien_truc, "vong_mlops": vong_mlops, "pipeline_mo_hinh": pipeline, "cicd": cicd}
    names = sys.argv[1:] or list(todo)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        for n in names:
            D = todo[n]()
            hp = D.render(OUT / f"{n}.png")
            pg = b.new_page(viewport={"width": D.W, "height": D.H}, device_scale_factor=3)
            pg.goto(hp.as_uri())
            pg.locator("#c").screenshot(path=str(OUT / f"{n}.png"))
            pg.close()
            print("ok", n)
        b.close()


if __name__ == "__main__":
    main()
