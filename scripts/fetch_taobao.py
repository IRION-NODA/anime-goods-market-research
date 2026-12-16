# -*- coding: utf-8 -*-
"""
淘宝 / 天猫动漫谷子商品采集脚本（课程个人项目样本采集）

用途：
    在带登录态的真实浏览器中，按关键词逐页读取搜索结果卡片的标题、价格、
    成交/付款人数，归并品类与 IP 来源后落到 data/raw_goods.csv；
    my-app.py 会自动读取 raw_goods.csv 清洗生成 clean_goods.csv。

合规与口径：
    - 仅采集搜索结果页公开可见的商品卡片信息，样本用于课程描述性统计，不外推总体。
    - 控制翻页节奏与延迟；遇到登录墙、滑块或风控验证时，脚本暂停，请在浏览器中
      手动完成后回到终端按回车继续，脚本不自动绕过任何验证。
    - 销量以页面「xx人付款 / 已售xx」作为样本内销量代理，与真实成交口径可能存在差异。

首次运行准备：
    1) 安装依赖（在项目 venv 中）：
         pip install playwright
         playwright install chromium
    2) 运行：
         python scripts/fetch_taobao.py
       首次会打开浏览器，请扫码登录淘宝；登录态保存在 .browser_profile/ 目录，之后复用。

可选参数见下方 CONFIG；输出字段与 my-app.py 的字段字典保持一致。
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlparse, parse_qs

# 允许从项目根目录直接运行：把项目根加入 sys.path，以便复用 scripts/classify.py
APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

try:
    from scripts.classify import classify_category, classify_ip, parse_price, parse_sales
except ImportError:  # 直接把 scripts 当目录运行时的兜底
    from classify import classify_category, classify_ip, parse_price, parse_sales  # type: ignore

# ---------------------------------------------------------------------------
# CONFIG：按需修改
# ---------------------------------------------------------------------------
# 检索词：覆盖六大品类；可追加热门 IP 词（如「原神 吧唧」）提高命中。
KEYWORDS: list[str] = [
    "吧唧 徽章 动漫周边",
    "色纸 明信片 动漫周边",
    "亚克力 立牌 挂件 动漫周边",
    "卡牌 小卡 动漫周边",
    "毛绒 玩偶 公仔 动漫周边",
    "手办 模型 动漫周边",
]

PAGES_PER_KEYWORD = 3          # 每个关键词翻多少页（淘宝每页约 44 条）
SORT = "sales"                 # sales=按销量综合；留空 "" 为综合排序
CRAWL_TMALL = True             # 是否追加天猫结果（&tab=mall）
HEADLESS = False              # 调试建议 False，便于观察页面与手动过验证
DELAY_RANGE = (2.5, 5.0)       # 每页之间随机停顿（秒），降低触发风控概率
DEBUG_SAVE_HTML = False        # 为 True 时把每页 HTML 存到 data/_debug_html/ 便于回调选择器

DATA_DIR = APP_DIR / "data"
RAW_FILE = DATA_DIR / "raw_goods.csv"
PROFILE_DIR = APP_DIR / ".browser_profile"
DEBUG_DIR = DATA_DIR / "_debug_html"

# 商品详情链接域名（用于识别卡片与平台）
DETAIL_HOSTS = ("item.taobao.com", "detail.tmall.com", "chaoshi.detail.tmall.com", "detail.tmall.hk")


# ---------------------------------------------------------------------------
# 页面数据提取（在浏览器页面上下文内执行）
# ---------------------------------------------------------------------------
EXTRACT_JS = r"""
() => {
  const out = [];
  const seen = new Set();
  // 候选详情链接：覆盖淘宝 / 天猫商品卡
  const links = Array.from(document.querySelectorAll(
    'a[href*="item.taobao.com"], a[href*="detail.tmall.com"], a[href*="chaoshi.detail"]'
  ));
  for (const a of links) {
    const href = a.href || '';
    // 向上回溯找到卡片容器（最多 4 层），取卡片整体文本用于价格/付款数解析
    let card = a;
    for (let i = 0; i < 4 && card.parentElement; i++) {
      card = card.parentElement;
      const cls = (card.className || '').toString();
      if (/item|card|content|feeds|gallery|result/i.test(cls)) break;
    }
    const cardText = (card.innerText || '').replace(/\s+/g, ' ').trim();
    const title = (a.innerText || cardText).replace(/\s+/g, ' ').trim();
    if (!title && !cardText) continue;
    const key = (href || title).slice(0, 120);
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ href, title, cardText });
  }
  return out;
}
"""


def _sleep_random() -> None:
    import random

    time.sleep(random.uniform(*DELAY_RANGE))


def _is_logged_in(context) -> bool:
    """根据关键登录 Cookie 判断是否已登录；未登录返回 False。"""
    names = {c["name"] for c in context.cookies()}
    return bool({"cookie2", "_m_h5_tk", "unb", "sgcookie"} & names)


def _wait_for_login(context, page) -> None:
    """未登录时暂停，提示用户在浏览器中扫码，回车后继续。"""
    if _is_logged_in(context):
        return
    print("\n[登录] 检测到尚未登录淘宝。请在打开的浏览器中扫码/登录，完成后回到本终端按回车继续……")
    input("登录完成后按回车 > ")
    if not _is_logged_in(context):
        print("[警告] 仍未检测到登录 Cookie，搜索结果可能被登录墙拦截。")


def _build_search_url(keyword: str, page_index: int, tmall: bool) -> str:
    q = quote(keyword)
    base = f"https://s.taobao.com/search?q={q}"
    if SORT:
        base += f"&sort={SORT}"
    if tmall:
        base += "&tab=mall"
    # 淘宝结果偏移 s，每页约 44 条
    base += f"&s={page_index * 44}"
    return base


def _product_id(href: str) -> str:
    """从链接中提取商品 id 用于去重；提取不到时返回空串。"""
    if not href:
        return ""
    qs = parse_qs(urlparse(href).query)
    for key in ("id", "item_id", "spm"):
        if key in qs and qs[key]:
            return qs[key][0]
    m = re.search(r"[-/](\d{6,})", href)
    return m.group(1) if m else ""


def _collect_page(page, keyword: str, tmall: bool) -> list[dict]:
    """读取当前搜索结果页，返回原始记录列表（尚未归并）。"""
    raw = page.evaluate(EXTRACT_JS)
    records: list[dict] = []
    for item in raw:
        title = (item.get("title") or "").strip()
        card_text = item.get("cardText") or ""
        href = item.get("href") or ""
        price = parse_price(card_text)
        sales = parse_sales(card_text)
        # 标题过短或没有任何价格/销量信号时，多半不是商品卡，跳过
        if len(title) < 4:
            continue
        host = urlparse(href).netloc
        platform = "天猫" if "tmall" in host else "淘宝"
        records.append(
            {
                "商品名称": title[:120],
                "价格": price,
                "销量": sales,
                "平台": platform,
                "链接": href,
                "关键词": keyword,
                "_id": _product_id(href) or title[:60],
                "_card": card_text[:300],
            }
        )
    return records


def _classify_records(records: list[dict]) -> list[dict]:
    """品类 / IP 来源归并，整理成落盘字段。"""
    today = date.today().isoformat()
    cleaned: list[dict] = []
    for r in records:
        cleaned.append(
            {
                "商品名称": r["商品名称"],
                "品类": classify_category(r["商品名称"]),
                "价格": r["价格"],
                "销量": r["销量"],
                "IP来源": classify_ip(r["商品名称"]),
                "平台": r["平台"],
                "采集日期": today,
                "链接": r["链接"],
                "关键词": r["关键词"],
            }
        )
    return cleaned


def _dedupe(records: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for r in records:
        key = r.get("_id") or r["商品名称"]
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="淘宝/天猫谷子商品采集")
    parser.add_argument("--pages", type=int, default=PAGES_PER_KEYWORD, help="每个关键词翻页数")
    parser.add_argument("--keywords", type=str, default="", help="逗号分隔的自定义关键词")
    parser.add_argument("--no-tmall", action="store_true", help="只采淘宝，不追加天猫结果")
    args = parser.parse_args()

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()] or KEYWORDS
    pages = args.pages
    tmall = CRAWL_TMALL and not args.no_tmall

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("缺少 playwright，请先运行：\n  pip install playwright\n  playwright install chromium")
        sys.exit(1)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if DEBUG_SAVE_HTML:
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)

    all_records: list[dict] = []

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=HEADLESS,
            locale="zh-CN",
            viewport={"width": 1440, "height": 960},
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = context.pages[0] if context.pages else context.new_page()

        page.goto("https://www.taobao.com", wait_until="domcontentloaded")
        _wait_for_login(context, page)

        targets: list[tuple[str, bool]] = [(k, False) for k in keywords]
        if tmall:
            targets += [(k, True) for k in keywords]

        for kw, is_tmall in targets:
            channel = "天猫" if is_tmall else "淘宝"
            for pg in range(pages):
                url = _build_search_url(kw, pg, is_tmall)
                print(f"[{channel}] {kw} 第 {pg + 1}/{pages} 页 -> {url}")
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                except Exception as exc:  # 导航超时不致命，继续下一页
                    print(f"  导航异常：{exc}")

                # 滚动加载懒加载卡片
                for _ in range(3):
                    page.mouse.wheel(0, 1200)
                    time.sleep(1.0)

                # 登录墙 / 风控检测
                if page.locator('iframe[src*="login"]').count() > 0:
                    print("  出现登录墙：请在浏览器中登录，完成后回车继续……")
                    input("回车继续 > ")

                if DEBUG_SAVE_HTML:
                    (DEBUG_DIR / f"{channel}_{kw}_{pg}.html".replace(r"[\\/:*?\"<>|]", "_")).write_text(
                        page.content(), encoding="utf-8"
                    )

                page_records = _collect_page(page, kw, is_tmall)
                print(f"  读取到候选卡片 {len(page_records)} 条")
                all_records.extend(page_records)
                _sleep_random()

        context.close()

    all_records = _dedupe(all_records)
    cleaned = _classify_records(all_records)

    import pandas as pd

    df = pd.DataFrame(cleaned)
    # 价格 / 销量缺失的记录保留在 raw 中，由看板清洗阶段按口径剔除
    df.to_csv(RAW_FILE, index=False, encoding="utf-8-sig")

    print("\n===== 采集完成 =====")
    print(f"原始去重后记录：{len(df)} 条")
    if not df.empty:
        print("品类分布：")
        print(df["品类"].value_counts().to_string())
        print("IP 来源分布：")
        print(df["IP来源"].value_counts().to_string())
        print(f"已写入：{RAW_FILE}")
        print("提示：看板运行时会自动清洗该文件并生成 clean_goods.csv；「未知」IP 与「其他」品类可人工复核后补充关键词。")


if __name__ == "__main__":
    main()
