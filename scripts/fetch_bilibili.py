# -*- coding: utf-8 -*-
"""
B 站会员购（biligo）谷子商品采集脚本（课程个人项目样本采集）

采集方式（2026-12 改版）：
    1. 直接调会员购列表接口拿商品（itemsId / 名称 / 价格 / 想要人数），
       比早先的浏览器渲染抓卡片更稳、更快，并且能拿到 itemsId。
    2. 逐条调详情接口（mall-search-items/items/merchant/info）读取
       ipRightName（平台登记的 IP 授权名）与 brandName（厂牌），
       写到「IP授权」「品牌」两列——这是标题里往往没有、但决定 IP 归属的关键信息。
    3. IP 归属判定 = 标题 + 授权名 合并后匹配名单（名单直接从 my-app.py 抽取，避免两套标准）。

口径说明（重要，写进报告前请先看）：
    - 会员购是 B 站官方自营与授权代理渠道，价格是「官方定价」，
      与淘宝/天猫第三方店铺的成交价不同，不能直接合并计算均价或成交额。
    - 页面只提供「人想要」热度，没有「人付款」成交字段，
      因此本表不产出销量，只作官方渠道价格与热度参照。

用法：
    python scripts/fetch_bilibili.py
    python scripts/fetch_bilibili.py --keywords "吧唧,亚克力立牌" --pages 5
    python scripts/fetch_bilibili.py --skip-detail    # 不查详情，只用标题判定（快）
"""

from __future__ import annotations

import argparse
import io
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import requests

APP_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = APP_DIR / "data"
OUT_FILE = DATA_DIR / "bili_goods.csv"

LIST_URL = "https://www.biligo.com/mall/noah/search/category/v2"
DETAIL_URL = "https://mall.bilibili.com/mall-search-items/items/merchant/info"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Referer": "https://www.biligo.com/",
           "Content-Type": "application/json"}

KEYWORDS = ["吧唧", "徽章", "亚克力立牌", "色纸", "手办", "毛绒", "谷子"]
PAGES = 3
PAGE_SIZE = 30
WORKERS = 8


def load_rules() -> dict:
    """从 my-app.py 抽取品类/IP 规则，保证脚本与看板同源。"""
    src = io.open(APP_DIR / "my-app.py", encoding="utf-8").read()
    start = src.index("CATEGORY_RULES: list")
    end = src.index("PLATFORMS = [")
    ns: dict = {}
    exec(src[start:end], ns)
    return ns


RULES = load_rules()


def classify_category(title: str) -> str:
    t = (title or "").lower()
    for category, kws in RULES["CATEGORY_RULES"]:
        if any(k.lower() in t for k in kws):
            return category
    return RULES["OTHER_CATEGORY"]


def classify_ip(text: str) -> str:
    t = (text or "").lower()
    if any(k.lower() in t for k in RULES["DOMESTIC_IPS"]):
        return "国谷"
    if any(k.lower() in t for k in RULES["IMPORT_IPS"]):
        return "日谷"
    return "未知"


_PRICE_RE = re.compile(r"([0-9]+)(?:\s*\.\s*([0-9]+))?")
_WANT_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(万|千)?")


def parse_price(text) -> float | None:
    if text in (None, ""):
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


def parse_want(text) -> int | None:
    if text in (None, ""):
        return None
    m = _WANT_RE.search(str(text))
    if not m:
        return None
    num = float(m.group(1))
    if m.group(2) == "万":
        num *= 10000
    elif m.group(2) == "千":
        num *= 1000
    return int(round(num))


def fetch_list(session: requests.Session, keyword: str, pages: int) -> list[dict]:
    """按关键词翻页拉列表接口，返回商品条目。"""
    rows: list[dict] = []
    for page in range(1, max(pages, 1) + 1):
        body = {
            "keyword": keyword, "filters": "", "priceFlow": "", "priceCeil": "",
            "sortType": "totalrank", "sortOrder": "", "pageIndex": page,
            "pageSize": PAGE_SIZE,
            "userId": "", "state": "", "scene": "",
            "termQueries": [], "rangeQueries": [], "extra": [],
        }
        try:
            r = session.post(LIST_URL, headers=HEADERS, json=body, timeout=20)
            lst = ((r.json() or {}).get("data") or {}).get("list") or []
        except Exception as exc:
            print(f"[{keyword}] 第 {page} 页失败：{type(exc).__name__} {exc}")
            break
        if not lst:
            break
        for it in lst:
            name = str(it.get("name") or "").strip()
            price = parse_price(it.get("price"))
            if not name or price is None:
                continue
            rows.append({
                "itemsId": str(it.get("itemsId") or ""),
                "商品名称": name,
                "价格": price,
                "想要人数": parse_want(it.get("like")) or "",
                "加购/销量文案": str(it.get("itemsIndexDesc") or "")[:20],
                "链接": f"https://mall.bilibili.com/neul-next/detailuniversal/detail.html?itemsId={it.get('itemsId')}",
                "关键词": keyword,
            })
        print(f"[{keyword}] 第 {page} 页 -> {len(lst)} 条（累计 {len(rows)}）")
        if len(lst) < PAGE_SIZE:
            break
        time.sleep(0.4)
    return rows


def fetch_detail(session: requests.Session, items_id: str) -> tuple[str, str]:
    """读详情接口的 IP 授权名与品牌名。"""
    try:
        r = session.get(DETAIL_URL,
                        params={"itemsId": items_id, "itemsVersion": "", "from": "", "themeMode": 1},
                        headers={"User-Agent": UA, "Referer": "https://mall.bilibili.com/"},
                        timeout=15)
        data = (r.json() or {}).get("data") or {}
        ips = [x.get("ipRightName") for x in (data.get("ipRightList") or []) if x.get("ipRightName")]
        return " / ".join(dict.fromkeys(ips)), str(data.get("brandName") or "")
    except Exception:
        return "", ""


def main() -> None:
    ap = argparse.ArgumentParser(description="B 站会员购谷子商品采集")
    ap.add_argument("--keywords", type=str, default="", help="逗号分隔关键词，留空用默认")
    ap.add_argument("--pages", type=int, default=PAGES, help="每个关键词翻页数")
    ap.add_argument("--skip-detail", action="store_true", help="跳过详情接口，只用标题判定 IP")
    args = ap.parse_args()

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()] or KEYWORDS
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    raw: list[dict] = []
    for kw in keywords:
        raw.extend(fetch_list(session, kw, args.pages))

    # 去重（同 itemsId 保留首条）
    seen, rows = set(), []
    for r in raw:
        key = r["itemsId"] or f'{r["商品名称"]}|{r["价格"]}'
        if key in seen:
            continue
        seen.add(key)
        rows.append(r)
    print(f"\n去重后 {len(rows)} 条")

    # 详情补 IP 授权名
    if not args.skip_detail and rows:
        def work(row):
            ip, brand = fetch_detail(session, row["itemsId"])
            row["IP授权"], row["品牌"] = ip, brand
            return row

        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            rows = list(ex.map(work, rows))
        has_ip = sum(1 for r in rows if r.get("IP授权"))
        print(f"详情补充完成：{has_ip}/{len(rows)} 条拿到 IP 授权名（{has_ip/len(rows):.0%}）")

    for r in rows:
        r["品类"] = classify_category(r["商品名称"])
        r["IP来源"] = classify_ip(f'{r["商品名称"]} {r.get("IP授权", "")} {r.get("品牌", "")}')
        r["平台"] = "B站会员购"
        r["采集日期"] = date.today().isoformat()
        r.setdefault("IP授权", "")
        r.setdefault("品牌", "")

    cols = ["商品名称", "品类", "价格", "想要人数", "IP来源", "IP授权", "品牌",
            "平台", "采集日期", "链接", "关键词", "itemsId", "加购/销量文案"]

    import pandas as pd

    new = pd.DataFrame(rows).reindex(columns=cols)
    if OUT_FILE.exists():
        from datetime import datetime
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = DATA_DIR / f"bili_goods_backup_{stamp}.csv"
        OUT_FILE.replace(backup)
        print(f"旧文件已备份 -> {backup.name}")
    new.to_csv(OUT_FILE, index=False, encoding="utf-8-sig")

    print("\n===== 采集完成 =====")
    print(f"记录数：{len(new)} 条 -> {OUT_FILE}")
    if not new.empty:
        print("品类分布：")
        print(new["品类"].value_counts().to_string())
        print("IP 来源分布：")
        print(new["IP来源"].value_counts().to_string())


if __name__ == "__main__":
    main()
