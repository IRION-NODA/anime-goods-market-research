# -*- coding: utf-8 -*-
"""
淘宝 / 天猫动漫谷子商品采集脚本（课程个人项目样本采集）

用途：
    在带登录态的真实浏览器中，按关键词逐页读取搜索结果卡片的标题、价格、
    成交/付款人数，归并品类与 IP 来源后落到 data/raw_goods.csv；
    my-app.py 会自动读取 raw_goods.csv 清洗生成 clean_goods.csv。

合规与口径：
    - 仅采集搜索结果页公开可见的商品卡片信息，样本用于课程描述性统计，不外推总体。
    - 控制翻页节奏与延迟；遇到登录墙、滑块或风控验证时，脚本轮询等待你在浏览器中
      手动完成，不自动绕过任何验证。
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

# 允许从项目根目录直接运行
APP_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# 标题归并规则（与 my-app.py 口径一致，脚本自带、独立可运行）
# ---------------------------------------------------------------------------
CATEGORY_RULES: list[tuple[str, list[str]]] = [
    ("手办", ["手办", "模型", "figure", "雕像", "拼装", "gk", "景品", "黏土人", "粘土人", "盒蛋"]),
    ("毛绒", ["毛绒", "玩偶", "公仔", "棉花娃娃", "抱枕", "团子", "布偶", "挂件玩偶", "毛绒挂件", "娃包"]),
    ("卡牌", ["卡牌", "小卡", "卡册", "卡套", "收藏卡", "抽卡", "集卡", "卡包", "拍立得卡"]),
    ("吧唧（徽章）", ["吧唧", "徽章", "胸针", "pin", "吧跡", "吧唧徽章"]),
    ("纸制品", ["色纸", "明信片", "书签", "海报", "信笺", "信纸", "贴纸", "拍立得", "手账", "纸卡", "方卡", "镭射票", "票根"]),
    ("亚克力制品", ["亚克力", "立牌", "挂件", "钥匙扣", "钥匙圈", "滴胶", "砖", "透卡", "亚克力砖", "挂饰", "徽章框", "吧唧托"]),
]
OTHER_CATEGORY = "其他"

DOMESTIC_IPS: list[str] = [
    "原神", "崩坏：星穹铁道", "星穹铁道", "崩铁", "崩坏三", "崩坏3", "崩坏",
    "明日方舟", "方舟", "光与夜之恋", "光夜", "第五人格", "第五", "恋与深空",
    "恋与制作人", "世界之外", "未定事件簿", "王者荣耀", "蛋仔派对", "蛋仔",
    "迷你世界", "绝区零", "zzz", "阴阳师", "平安京", "决战平安京", "闪耀暖暖",
    "暖暖", "无限暖暖", "食物语", "花亦山", "绘旅人", "时空中的绘旅人",
    "江南百景图", "非人哉", "时光代理人", "凹凸世界", "一人之下", "镇魂街",
    "魔道祖师", "魔道", "天官赐福", "天官", "狐妖小红娘", "狐妖", "罗小黑",
    "罗小黑战记", "灵笼", "雾山五行", "大理寺日志", "汉化日记", "茶啊二中",
    "中国奇谭", "熊出没", "喜羊羊", "哪吒", "大圣归来", "画江湖", "镖人",
]

IMPORT_IPS: list[str] = [
    "咒术回战", "咒术", "名侦探柯南", "柯南", "排球少年", "排球!!", "haikyuu",
    "鬼灭之刃", "鬼灭", "蓝色监狱", "蓝锁", "blue lock", "间谍过家家",
    "葬送的芙莉莲", "芙莉莲", "火影忍者", "火影", "海贼王", "one piece", "航海王",
    "龙珠", "dragon ball", "初音未来", "miku", "vocaloid", "进击的巨人", "巨人",
    "东京复仇者", "东复", "黑执事", "网球王子", "夏目友人帐", "夏目",
    "魔卡少女樱", "百变小樱", "小樱", "钢之炼金术师", "我的英雄学院", "我英",
    "东京喰种", "食尸鬼", "银魂", "我推的孩子", "偶像梦幻祭", "ensemble stars",
    "刀剑乱舞", "文豪野犬", "文野", "家庭教师", "reborn", "黑子的篮球",
    "黑篮", "free!", "弦音", "强风吹拂", "辉夜大小姐", "会长是女仆",
    "哈利波特", "harry potter", "马尔福", "赫敏", "chiikawa", "吉伊卡哇",
    "吉伊", "乌萨奇", "自嘲熊", "魔法少女小圆", "鹿目圆", "晓美焰",
    "镜音铃", "镜音连", "kagamine", "轻松熊", "rilakkuma", "多罗猫",
]

_PRICE_RE = re.compile(r"[￥¥]\s*([0-9]+)(?:\s*\.\s*([0-9]+))?")

# 定制印刷类商品（来图定制 / 自印 / DIY 打印等）非正版流通品，与看板清洗口径保持一致
CUSTOM_RE = re.compile(r"定制|定做|订做|来图|自印|自制|代打|DIY|diy|打印|素材包|电子版|模板")
_SALES_RE = re.compile(
    r"([0-9]+(?:\.[0-9]+)?)\s*(万|千|k|K)?\s*\+?\s*(?:人付款|人收货|人想买|付款|收货|已售|销量)"
)
# 标题截断标记：价格、引号评价、评价/付款人数、地区与促销文案，出现在商品名之后
_TITLE_CUT_RE = re.compile(
    r"[￥¥]|“|\"|近30天|近7天|近30日|近7日|品牌新客|当日有效|人付款|人收货|人想买|"
    r"人评价|人逛过|人感兴趣|官方立减|补贴后|优惠后|首单价|"
    r"淘金币|包邮|退货宝|现货|在售|常规发售|限量发售|直降|入选.*?榜"
)


def _lower(text: str) -> str:
    return (text or "").strip().lower()


def classify_category(title: str) -> str:
    t = _lower(title)
    for category, keywords in CATEGORY_RULES:
        for kw in keywords:
            if kw.lower() in t:
                return category
    return OTHER_CATEGORY


def classify_ip(title: str) -> str:
    t = _lower(title)
    for kw in DOMESTIC_IPS:
        if kw.lower() in t:
            return "国谷"
    for kw in IMPORT_IPS:
        if kw.lower() in t:
            return "日谷"
    return "未知"


def classify_shop(shop: str) -> str:
    """按店铺名归类：旗舰店 / 专卖店 / 专营店 / 官方店 / 其他 / 未知。

    旗舰店与官方店由品牌或授权方直营，价格更接近官方定价，也更少出现来图定制。
    """
    s = (shop or "").strip()
    if not s:
        return "未知"
    if "旗舰店" in s:
        return "旗舰店"
    if "专卖店" in s:
        return "专卖店"
    if "专营店" in s:
        return "专营店"
    if "官方" in s:
        return "官方店"
    return "其他店铺"


def _clean_title(text: str) -> str:
    """截掉商品名之后的评价、价格、地区、促销等卡片杂文，保留标题主体。"""
    t = (text or "").strip()
    m = _TITLE_CUT_RE.search(t)
    if m:
        t = t[: m.start()]
    t = re.sub(r"[“”\"'‘’]", " ", t)
    return t.strip(" -·,，、")


def parse_price(text: str) -> float | None:
    if not text:
        return None
    m = _PRICE_RE.search(str(text))  # 整数与小数分组匹配，避免把紧随的销量数字并入价格
    if not m:
        return None
    try:
        price = float(m.group(1))
        if m.group(2):
            price += int(m.group(2)) / (10 ** len(m.group(2)))
        return round(price, 2)
    except ValueError:
        return None


def parse_sales(text: str) -> int | None:
    if not text:
        return None
    m = _SALES_RE.search(str(text))
    if not m:
        return None
    value = float(m.group(1))
    unit = m.group(2)
    if unit == "万":
        value *= 10000
    elif unit in ("千", "k", "K"):
        value *= 1000
    return int(round(value))

# ---------------------------------------------------------------------------
# CONFIG：按需修改
# ---------------------------------------------------------------------------
# 检索词：品类词打底 + 同义长尾词 + IP 定向词（IP 词显著提高国/日谷命中率）
KEYWORDS: list[str] = [
    # 品类词
    "吧唧 徽章 动漫周边",
    "色纸 明信片 动漫周边",
    "亚克力 立牌 挂件 动漫周边",
    "毛绒 玩偶 公仔 动漫周边",
    "手办 模型 动漫周边",
    # 同义与长尾词
    "谷子 动漫周边",
    "二次元 周边 徽章",
    "动漫周边 礼物",
    "动漫徽章 正版",
    "官方 吧唧 正版",
    # IP 定向词（覆盖当期热门国谷与日谷）
    "原神 吧唧 周边",
    "崩坏 星穹铁道 周边",
    "绝区零 周边",
    "恋与深空 周边",
    "第五人格 周边",
    "光与夜之恋 周边",
    "明日方舟 周边",
    "世界之外 周边",
    "初音未来 周边",
    "排球少年 周边",
    "蓝色监狱 周边",
    "咒术回战 周边",
    "名侦探柯南 周边",
    "葬送的芙莉莲 周边",
    "间谍过家家 周边",
    "我推的孩子 周边",
    "鬼灭之刃 周边",
    "chiikawa 吉伊卡哇 周边",
    "三丽鸥 周边",
    "宝可梦 周边",
    "哈利波特 周边",
]

PAGES_PER_KEYWORD = 6          # 每个关键词翻多少页（淘宝每页约 44 条）
SORT = "sales"                 # sales=按销量综合；留空 "" 为综合排序
CRAWL_TMALL = True             # 是否追加天猫结果（&tab=mall）
HEADLESS = False              # 调试建议 False，便于观察页面与手动过验证
DELAY_RANGE = (2.5, 5.0)       # 每页之间随机停顿（秒），降低触发风控概率
DEBUG_SAVE_HTML = True         # 为 True 时把每页 HTML 存到 data/_debug_html/ 便于回调选择器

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
  // 店铺名正则：多数卡片会把「XX旗舰店 / 专卖店 / 官方店」写在卡片文本里
  const SHOP_RE = /([\u4e00-\u9fa5A-Za-z0-9·()（）\.\-]{2,25}?(?:旗舰店|专卖店|专营店|官方店|企业店))/;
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

    // 店铺名：优先取店铺链接/节点文本，退化为卡片文本里的「…旗舰店」
    let shop = '';
    const shopEl = card.querySelector(
      '[class*="ShopInfo"] [class*="ShopName"], [class*="shopName"], [class*="ShopName"], a[href*="shop"]'
    );
    if (shopEl) shop = (shopEl.innerText || shopEl.textContent || '').replace(/\s+/g, ' ').trim();
    if (!shop) {
      const m = cardText.match(SHOP_RE);
      if (m) shop = m[1];
    }
    out.push({ href, title, cardText, shop });
  }
  return out;
}
"""


def _sleep_random() -> None:
    import random

    time.sleep(random.uniform(*DELAY_RANGE))


def _is_logged_in(context) -> bool:
    """根据登录后才会写入的用户标识 Cookie（unb）判断；匿名 token 不算登录。"""
    names = {c["name"] for c in context.cookies()}
    return "unb" in names


def _wait_for_login(context, page, timeout: int = 600) -> None:
    """未登录时轮询等待扫码登录；检测到登录 Cookie 后自动继续，无需回终端回车。"""
    if _is_logged_in(context):
        return
    print("[登录] 未检测到登录态，请在弹出的浏览器中扫码登录淘宝……")
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(2)
        if _is_logged_in(context):
            print("[登录] 已检测到登录态，继续采集。")
            return
    print("[警告] 登录等待超时，继续尝试（结果可能被登录墙拦截）。")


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
        title = _clean_title(item.get("title") or "")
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
                "店铺": (item.get("shop") or "").strip()[:60],
                "平台": platform,
                "链接": href,
                "关键词": keyword,
                "_id": _product_id(href) or title[:60],
                "_card": card_text[:300],
            }
        )
    return records


def _classify_records(records: list[dict]) -> list[dict]:
    """品类 / IP 来源 / 店铺类型归并，整理成落盘字段；定制印刷类商品在采集端即剔除。"""
    today = date.today().isoformat()
    cleaned: list[dict] = []
    for r in records:
        if CUSTOM_RE.search(str(r["商品名称"])):
            continue  # 来图定制 / 自印 / DIY 等非正版流通品，价格仅为印刷成本
        _shop = str(r.get("店铺") or "").strip()
        cleaned.append(
            {
                "商品名称": r["商品名称"],
                "品类": classify_category(r["商品名称"]),
                "价格": r["价格"],
                "销量": r["销量"],
                "IP来源": classify_ip(r["商品名称"]),
                "店铺": _shop,
                "店铺类型": classify_shop(_shop),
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
    parser.add_argument("--fresh", action="store_true", help="不与历史 raw 合并，直接覆盖")
    parser.add_argument("--headless", action="store_true", help="无头模式（复用已登录 profile 时可用，更快）")
    parser.add_argument(
        "--flagship-only",
        action="store_true",
        help="只保留旗舰店/官方店/专卖店/专营店样本，剔除个人与其他店铺",
    )
    args = parser.parse_args()

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()] or KEYWORDS
    pages = args.pages
    tmall = CRAWL_TMALL and not args.no_tmall
    headless = HEADLESS or args.headless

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
            headless=headless,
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
                    print("  出现登录墙：请在浏览器中登录，脚本将自动等待……")
                    _wait_for_login(context, page, timeout=120)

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

    # 默认与已有 raw 合并去重（按链接），避免单次采集中断导致历史样本丢失；--fresh 则整体覆盖
    if not args.fresh and RAW_FILE.exists():
        try:
            old = pd.read_csv(RAW_FILE, encoding="utf-8-sig")
            if not old.empty:
                before = len(old)
                df = pd.concat([old, df], ignore_index=True)
                df = df.drop_duplicates(subset=[c for c in ("链接", "商品名称") if c in df.columns])
                print(f"与历史样本合并：原 {before} 条 + 本次 → 去重后 {len(df)} 条")
        except (OSError, ValueError, pd.errors.EmptyDataError):
            print("历史 raw 读取失败，本次结果直接覆盖写入")

    # 价格 / 销量缺失的记录保留在 raw 中，由看板清洗阶段按口径剔除
    if args.flagship_only and "店铺类型" in df.columns:
        _keep = {"旗舰店", "官方店", "专卖店", "专营店"}
        _before = len(df)
        df = df[df["店铺类型"].isin(_keep)].reset_index(drop=True)
        print(f"仅保留品牌店铺（旗舰/官方/专卖/专营）：{_before} → {len(df)} 条")

    df.to_csv(RAW_FILE, index=False, encoding="utf-8-sig")

    print("\n===== 采集完成 =====")
    print(f"原始去重后记录：{len(df)} 条")
    if not df.empty:
        print("品类分布：")
        print(df["品类"].value_counts().to_string())
        print("IP 来源分布：")
        print(df["IP来源"].value_counts().to_string())
        if "店铺类型" in df.columns:
            print("店铺类型分布：")
            print(df["店铺类型"].value_counts().to_string())
            _fs = df[df["店铺类型"].isin(["旗舰店", "官方店", "专卖店", "专营店"])]
            print(f"其中品牌店铺（旗舰/官方/专卖/专营）{len(_fs)} 条，占 {len(_fs) / len(df):.1%}")
        print(f"已写入：{RAW_FILE}")
        print("提示：看板运行时会自动清洗该文件并生成 clean_goods.csv；「未知」IP 与「其他」品类可人工复核后补充关键词。")


if __name__ == "__main__":
    main()
