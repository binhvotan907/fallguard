"""Xuất ảnh PNG cho các sơ đồ Mermaid (diagrams.md + erd*.mmd) bằng trình duyệt Edge chạy ngầm (Playwright).

Chạy: python 09_system/docs/diagrams/render.py [thư_mục_xuất]   (mặc định: docs/diagrams/png)
"""
import base64
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "png"
OUT.mkdir(parents=True, exist_ok=True)

blocks = dict(re.findall(r"^## (\w+)\n```mermaid\n(.*?)```", (HERE / "diagrams.md").read_text(encoding="utf-8"), re.S | re.M))
for f in sorted(HERE.glob("erd*.mmd")):
    blocks[f.stem] = f.read_text(encoding="utf-8")

# font Mona Sans (bản TTF đi kèm ứng dụng di động, giấy phép OFL) nhúng vào trang để sơ đồ dùng cùng font với biểu đồ
FONT_DIR = HERE.parents[1] / "mobile/node_modules/@expo-google-fonts/mona-sans"
FACES = ""
for w, f in ((400, "400Regular/MonaSans_400Regular.ttf"), (600, "600SemiBold/MonaSans_600SemiBold.ttf")):
    if (FONT_DIR / f).exists():
        b64 = base64.b64encode((FONT_DIR / f).read_bytes()).decode()
        FACES += "@font-face{font-family:'Mona Sans';font-weight:%d;src:url(data:font/ttf;base64,%s) format('truetype')}" % (w, b64)

HTML = """<!doctype html><html><head><meta charset="utf-8">
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"></script>
<style>FACES_PLACEHOLDER body{margin:0;background:#fff;font-family:'Mona Sans','Segoe UI',Arial,sans-serif} #d{display:inline-block;padding:16px} #d svg{max-width:none!important}</style>
</head><body><div id="d"><pre class="mermaid">%s</pre></div>
<script>mermaid.initialize({startOnLoad:false, theme:'neutral', fontFamily:'Mona Sans, Segoe UI, Arial', fontSize:15,
 flowchart:{htmlLabels:true, curve:'basis', useMaxWidth:false}, er:{layoutDirection:'TB', fontSize:13, useMaxWidth:false}, sequence:{mirrorActors:false, useMaxWidth:false}, state:{useMaxWidth:false}});
 Promise.all([document.fonts.load("400 15px 'Mona Sans'"), document.fonts.load("600 15px 'Mona Sans'")]).then(() => mermaid.run());</script>
</body></html>"""

with sync_playwright() as p:
    br = p.chromium.launch(channel="msedge", headless=True)
    pg = br.new_page(viewport={"width": 2400, "height": 1600}, device_scale_factor=3)
    for name, src in blocks.items():
        pg.set_content((HTML % src.replace("<", "&lt;").replace(">", "&gt;").replace("&lt;br/&gt;", "<br/>")).replace("FACES_PLACEHOLDER", FACES))
        pg.wait_for_selector("#d svg", timeout=20000)
        pg.wait_for_timeout(400)
        pg.locator("#d").screenshot(path=str(OUT / f"{name}.png"))
        print("ok", name)
    br.close()
