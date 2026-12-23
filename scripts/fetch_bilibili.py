# -*- coding: utf-8 -*-
"""
B 站会员购（biligo）谷子商品采集脚本（课程个人项目样本采集）

用途：
    按关键词打开会员购搜索列表页，从渲染后的卡片读取商品名、价格、想要人数，
    落到 data/bili_goods.csv。

口径说明（重要，写进报告前请先看）：
    - 会员购是 B 站官方自营与授权代理渠道，价格是「官方定价」，
      与淘宝/天猫第三方店铺的成交价不同，不能直接合并计算均价或成交额。
    - 页面只提供「人想要」热度，没有「人付款」成交字段，
      因此本表不产出销量，只作官方渠道价格与热度参照。

用法：
    python scripts/fetch_bilibili.py
    python scripts/fetch_bilibili.py --keywords "吧唧,亚克力立牌" --pages 2
"""

from __future__ import annotations

import argparse
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote

APP_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = APP_DIR / "data"
OUT_FILE = DATA_DIR / "bili_goods.csv"

KEYWORDS = ["吧唧", "徽章", "亚克力立牌", "色纸", "手办", "毛绒", "卡牌", "谷子"]
PAGES = 3
HEADLESS = True
SCROLL_STEPS = 4
DELAY = 1.8

EXTRACT_JS = """
() => {
  const out = [];
  document.querySelectorAll('.goods-item').forEach(el => {
    const name = (el.querySelector('.name')?.innerText || '').trim().replace(/\\s+/g, ' ');
    const priceTxt = (el.querySelector('.price')?.innerText || '').trim();
    const like = (el.querySelector('.like')?.innerText || '').trim();
    const a = el.querySelector('a[href]');
    const href = a ? a.href : '';
    if (name && priceTxt) out.push({name, priceTxt, like, href});
  });
  return out;
}
"""

# 品类 / IP 规则与 my-app.py、fetch_taobao.py 保持一致
CATEGORY_RULES: list[tuple[str, list[str]]] = [
    ("手办", ["手办", "模型", "figure", "雕像", "拼装", "gk", "景品", "黏土人", "粘土人", "盒蛋"]),
    ("毛绒", ["毛绒", "玩偶", "公仔", "棉花娃娃", "抱枕", "团子", "布偶", "毛绒挂件"]),
    ("卡牌", ["卡牌", "小卡", "卡册", "卡套", "收藏卡", "抽卡", "集卡", "卡包", "拍立得卡"]),
    ("吧唧（徽章）", ["吧唧", "徽章", "胸针", "吧跡"]),
    ("纸制品", ["色纸", "明信片", "书签", "海报", "信笺", "信纸", "贴纸", "拍立得", "手账", "纸卡", "方卡", "镭射票", "票根"]),
    ("亚克力制品", ["亚克力", "立牌", "挂件", "钥匙扣", "钥匙圈", "滴胶", "亚克力砖", "挂饰", "徽章框", "吧唧托"]),
]
DOMESTIC_IPS = [
    "原神", "星穹铁道", "崩铁", "崩坏", "明日方舟", "光与夜之恋", "光夜", "第五人格",
    "恋与深空", "恋与制作人", "世界之外", "未定事件簿", "王者荣耀", "蛋仔派对", "绝区零",
    "阴阳师", "闪耀暖暖", "无限暖暖", "绘旅人", "时光代理人", "凹凸世界", "一人之下",
    "镇魂街", "魔道祖师", "天官赐福", "狐妖小红娘", "罗小黑", "灵笼", "非人哉",
    "中国奇谭", "熊出没", "哪吒", "蔚蓝档案", "碧蓝航线", "少女前线", "鸣潮",
]
IMPORT_IPS = [
    "咒术回战", "咒术", "名侦探柯南", "柯南", "排球少年", "haikyuu", "鬼灭之刃", "鬼灭",
    "蓝色监狱", "蓝锁", "blue lock", "间谍过家家", "葬送的芙莉莲", "芙莉莲", "火影忍者",
    "海贼王", "航海王", "龙珠", "初音未来", "miku", "vocaloid", "进击的巨人",
    "东京复仇者", "黑执事", "网球王子", "夏目友人帐", "魔卡少女樱", "百变小樱",
    "钢之炼金术师", "我的英雄学院", "银魂", "我推的孩子", "偶像梦幻祭", "刀剑乱舞",
    "文豪野犬", "家庭教师", "黑子的篮球", "强风吹拂", "辉夜大小姐",
    "哈利波特", "chiikawa", "吉伊卡哇", "吉伊", "乌萨奇", "魔法少女小圆", "鹿目圆", "晓美焰",
]


def classify_category(title: str) -> str:
    t = (title or "").lower()
    for category, kws in CATEGORY_RULES:
        if any(k.lower() in t for k in kws):
            return category
    return "其他"


def classify_ip(title: str) -> str:
    t = (title or "").lower()
    if any(k.lower() in t for k in DOMESTIC_IPS):
        return "国谷"
    if any(k.lower() in t for k in IMPORT_IPS):
        return "日谷"
    return "未知"


_PRICE_RE = re.compile(r"([0-9]+)(?:\s*\.\s*([0-9]+))?")


def parse_price(text: str) -> float | None:
    """价格形如「22 .04」「269」「16 起」，取首个数值，整数与小数分组避免粘连。"""
    if not text:
        return None
    m = _PRICE_RE.search(str(text))
    if not m:
        return None
    try:
        val = float(m.group(1))
        if m.group(2):
            val += int(m.group(2)) / (10 ** len(m.group(2)))
        return round(val, 2)
    except ValueError:
        return None


_WANT_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(万|千)?")


def parse_want(text: str) -> int | None:
    if not text:
        return None
    m = _WANT_RE.search(str(text))
    if not m:
        return None
    num = float(m.group(1))
    unit = m.group(2)
    if unit == "万":
        num *= 10000
    elif unit == "千":
        num *= 1000
    return int(round(num))


def collect(page, keyword: str, pages: int) -> list[dict]:
    """滚动到底加载全部卡片后提取；pages 控制最多执行几轮「滚动→加载更多」。"""
    rows: dict[str, dict] = {}
    url = f"https://www.biligo.com/list.html?noTitleBar=1&keyword={quote(keyword)}"
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)

    last_count = 0
    for rnd in range(1, max(pages, 1) + 1):
        # 连续滚动直到卡片数不再增长（最多 12 次），触发懒加载
        stable = 0
        for _ in range(12):
            page.mouse.wheel(0, 1800)
            page.wait_for_timeout(1100)
            n = page.locator(".goods-item").count()
            if n <= last_count:
                stable += 1
                if stable >= 3:
                    break
            else:
                stable = 0
                last_count = n

        cards = page.evaluate(EXTRACT_JS)
        new = 0
        for c in cards:
            name = c["name"]
            price = parse_price(c["priceTxt"])
            if not name or price is None:
                continue
            key = f"{name}|{price}"
            if key in rows:
                continue
            rows[key] = {
                "商品名称": name,
                "品类": classify_category(name),
                "价格": price,
                "想要人数": parse_want(c["like"]) or "",
                "IP来源": classify_ip(name),
                "平台": "B站会员购",
                "采集日期": date.today().isoformat(),
                "链接": c.get("href") or "",
                "关键词": keyword,
            }
            new += 1
        print(f"[{keyword}] 第 {rnd}/{pages} 轮 -> 卡片 {len(cards)} 个，累计去重 {len(rows)} 条（新增 {new}）")

        # 尝试点「加载更多 / 下一页」，无控件则依赖滚动
        clicked = False
        for sel in ['text=加载更多', 'a:has-text("下一页")', 'button:has-text("下一页")',
                    '[class*="load-more"]', '[class*="next"]']:
            try:
                loc = page.locator(sel).first
                if loc.count() > 0 and loc.is_enabled():
                    loc.click(timeout=2500)
                    page.wait_for_timeout(2600)
                    clicked = True
                    break
            except Exception:
                continue
        if not clicked and new == 0:
            print("  无新数据且无翻页控件，结束该词")
            break
        time.sleep(DELAY)

    return list(rows.values())


def main() -> None:
    ap = argparse.ArgumentParser(description="B 站会员购谷子商品采集")
    ap.add_argument("--keywords", type=str, default="", help="逗号分隔关键词，留空用默认")
    ap.add_argument("--pages", type=int, default=PAGES, help="每个关键词翻页数")
    args = ap.parse_args()

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()] or KEYWORDS
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("缺少 playwright，请先运行：pip install playwright && playwright install chromium")
        raise SystemExit(1)

    all_rows: list[dict] = []
    with sync_playwright() as p:
        b = p.chromium.launch(headless=HEADLESS)
        ctx = b.new_context(locale="zh-CN", viewport={"width": 1440, "height": 1200},
                            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"))
        page = ctx.new_page()
        for kw in keywords:
            try:
                all_rows.extend(collect(page, kw, args.pages))
            except Exception as exc:
                print(f"[{kw}] 失败：{type(exc).__name__} {exc}")
        b.close()

    # 与历史文件合并去重
    import pandas as pd

    df = pd.DataFrame(all_rows)
    if OUT_FILE.exists() and not df.empty:
        try:
            old = pd.read_csv(OUT_FILE, encoding="utf-8-sig")
            df = pd.concat([old, df], ignore_index=True)
            df = df.drop_duplicates(subset=["商品名称", "价格"])
        except (OSError, ValueError, pd.errors.EmptyDataError):
            pass

    df.to_csv(OUT_FILE, index=False, encoding="utf-8-sig")
    print("\n===== 采集完成 =====")
    print(f"记录数：{len(df)} 条 -> {OUT_FILE}")
    if not df.empty:
        print("品类分布：")
        print(df["品类"].value_counts().to_string())
        print("IP 来源分布：")
        print(df["IP来源"].value_counts().to_string())


if __name__ == "__main__":
    main()
