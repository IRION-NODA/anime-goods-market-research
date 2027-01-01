# -*- coding: utf-8 -*-
"""把 static/ 下的页面素材压成 WebP 并内联为 base64，生成 assets_inline.py。

为什么要内联：Streamlit Community Cloud 上 `/app/static/...` 的静态路由
不可靠（常返回 404），导致角色图、贴纸条、页签图标不显示。
内联成 data URI 后与部署环境无关，本地与云端都一定显示。

用法：python scripts/build_assets.py
"""
import base64
import io
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(ROOT, "static")
TARGET = os.path.join(ROOT, "assets_inline.py")

# 文件名（不含扩展名） -> 目标最大宽度（px）
SPEC = {
    "chara_stand": 420,
    "chara_sit": 360,
    "chara_dots": 400,
    "tab_deco": 900,
    "tab_ic_1_market": 96,
    "tab_ic_2_category": 96,
    "tab_ic_3_price": 96,
    "tab_ic_4_compare": 96,
    "tab_ic_5_shop": 96,
    "tab_ic_5_chat": 96,
    "tab_ic_6_channel": 96,
    "tab_ic_7_field": 96,
    "tab_ic_8_sales": 96,
}
QUALITY = 82
WRAP = 96


def to_uri(path: str, max_w: int) -> str:
    im = Image.open(path).convert("RGBA")
    if im.width > max_w:
        h = round(im.height * max_w / im.width)
        im = im.resize((max_w, h), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=QUALITY, method=6)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return "data:image/webp;base64," + b64, len(buf.getvalue())


def main() -> None:
    lines = [
        "# -*- coding: utf-8 -*-",
        '"""页面内联素材（WebP + base64）。',
        "",
        "由 scripts/build_assets.py 自动生成，请勿手改。",
        "改图后重新运行：python scripts/build_assets.py",
        '"""',
        "",
        "ASSETS = {",
    ]
    total = 0
    for name, max_w in SPEC.items():
        p = os.path.join(STATIC, f"{name}.png")
        uri, size = to_uri(p, max_w)
        total += size
        chunks = [uri[i:i + WRAP] for i in range(0, len(uri), WRAP)]
        lines.append(f'    "{name}": (')
        for c in chunks:
            lines.append(f'        "{c}"')
        lines.append("    ),")
        print(f"{name:22s} {size/1024:7.1f} KB")
    lines.append("}")
    lines.append("")

    with open(TARGET, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"\n合计 {total/1024:.1f} KB 二进制 -> {TARGET}")


if __name__ == "__main__":
    main()
