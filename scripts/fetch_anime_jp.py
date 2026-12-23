# -*- coding: utf-8 -*-
"""
采集日本官方渠道谷子定价（Animate 通贩、各 IP 官网商店）

思路：用 DeepSeek Search 接口按日文品类词检索日本官网商品页，从标题与摘要中抽取
日元价格，形成「日方官方定价参照」数据集。不抓第三方二手（煤炉等）——二手挂牌价
含代购费、汇率与炒作溢价，与官方一手定价不可比。

数据口径：
    平台记「日本官方」；价格字段同时保留日元原价与折算人民币（参考汇率，随脚本参数）；
    只作为价格层级参照，不参与国内主样本的结构占比与成交额统计。

用法：
    python scripts/fetch_anime_jp.py                # 默认 8 个品类词，每词 20 条候选
    python scripts/fetch_anime_jp.py --count 30
    python scripts/fetch_anime_jp.py --rate 0.048   # 自定义日元兑人民币汇率

输出：data/jp_official_goods.csv
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

SEARCH_URL = "https://api.deepseek.com/v1/tools/search"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
OUT_FILE = DATA_DIR / "jp_official_goods.csv"

# 只保留日本官方 / 授权一手通贩站点，避免混入煤炉、雅虎拍卖等二手平台
# 新增：AmiAmi（日本最大周边通贩）、宝可梦中心官方、KADOKAWA 官方店、ブシロード官方、三丽鸥官方
SITE_FILTER = (
    "site:anime-store.jp OR site:animate-onlineshop.jp OR site:aniplexplus.com "
    "OR site:goodsmile.com OR site:movic.jp OR site:bandainamco-am.co.jp "
    "OR site:amiami.com OR site:pokemoncenter-online.com OR site:kadokawa.co.jp "
    "OR site:bushiroad-creative.com OR site:sanrio.co.jp"
)

# 品类词（日文）→ 本项目品类
CATEGORY_MAP = {
    "缶バッジ": "吧唧（徽章）",
    "トレーディング缶バッジ": "吧唧（徽章）",
    "カンバッジ": "吧唧（徽章）",
    "アクリルスタンド": "亚克力制品",
    "アクリルキーホルダー": "亚克力制品",
    "アクリルチャーム": "亚克力制品",
    "ラバーストラップ": "亚克力制品",
    "色紙": "纸制品",
    "クリアファイル": "纸制品",
    "ステッカー": "纸制品",
    "ポストカード": "纸制品",
    "ぬいぐるみ": "毛绒",
    "マスコット": "毛绒",
    "フィギュア": "手办",
    "タペストリー": "其他",
}

KEYWORDS = list(CATEGORY_MAP.keys())

# 价格抽取：¥1,234 / 1,234円 / 1,234円(税込)
_YEN_RE = re.compile(r"(?:[¥￥]\s*([0-9][0-9,]*)|([0-9][0-9,]*)\s*円)")

# 整盒 / 套装商品：价格是 BOX 总价，与单件价格不可比，单独剔除
_SET_RE = re.compile(r"BOX|box|セット|コンプリート|全種|盒裝|禮盒|單位／盒|単位/BOX|1BOX|まとめ")
# 列表页 / 站点导航页等非商品标题
_NOISE_RE = re.compile(r"最新动态|產品類別|商品一覧|検索結果|サイトマップ")


def is_noise(title: str) -> bool:
    """判定是否为列表页/站点页标题，或整盒套装，需剔除。"""
    t = str(title or "").strip()
    if len(t) < 10:
        return True
    if _NOISE_RE.search(t):
        return True
    if _SET_RE.search(t):
        return True
    # 形如「SKジャパン｜Anime Store.JP - 產品類別: マスコット」：无书名号包裹的站点列表页
    if ("｜" in t or "|" in t) and not any(ch in t for ch in "『《【"):
        return True
    return False


def yen_price(text: str) -> float | None:
    """从文本中取第一个日元价格；过滤 100 日元以下的图标价与异常值。"""
    m = _YEN_RE.search(str(text or ""))
    if not m:
        return None
    raw = m.group(1) or m.group(2)
    try:
        val = float(raw.replace(",", ""))
    except ValueError:
        return None
    if val < 100 or val > 200000:  # 排除运费标识、天价整箱等噪声
        return None
    return val


def search(query: str, count: int, key: str) -> list[dict]:
    resp = requests.post(
        SEARCH_URL,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"query": query, "count": count, "need_content": False},
        timeout=45,
    )
    if resp.status_code == 429:
        time.sleep(3)
        return search(query, count, key)
    resp.raise_for_status()
    return resp.json().get("results") or []


def category_of(keyword: str) -> str:
    for kw, cat in CATEGORY_MAP.items():
        if kw in keyword:
            return cat
    return "其他"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=40, help="每个关键词返回条数（1-50）")
    ap.add_argument("--rate", type=float, default=0.048, help="日元兑人民币参考汇率")
    ap.add_argument("--clean-only", action="store_true", help="不联网，仅对已有 CSV 重新清洗")
    ap.add_argument("--fresh", action="store_true", help="不与历史 CSV 合并，直接覆盖")
    args = ap.parse_args()

    if args.clean_only:
        if not OUT_FILE.exists():
            print(f"错误：{OUT_FILE} 不存在")
            return 1
        df = pd.read_csv(OUT_FILE, encoding="utf-8-sig")
        before = len(df)
        df = df[~df["商品名称"].map(is_noise)].reset_index(drop=True)
        df["价格_元"] = (df["价格_日元"] * args.rate).round(2)
        df.to_csv(OUT_FILE, index=False, encoding="utf-8-sig")
        print(f"清洗完成：{before} → {len(df)} 条")
        print(df.groupby("品类")["价格_日元"].median().round(0).to_string())
        return 0

    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not key:
        print("错误：未配置环境变量 DEEPSEEK_API_KEY")
        return 1

    today = date.today().isoformat()
    rows: list[dict] = []
    seen: set[str] = set()

    for kw in KEYWORDS:
        query = f"{kw} {SITE_FILTER}"
        try:
            results = search(query, args.count, key)
        except Exception as exc:
            print(f"[跳过] {kw}：{type(exc).__name__}: {exc}")
            continue

        hit = 0
        for r in results:
            url = (r.get("url") or "").split("#")[0]
            if not url or url in seen:
                continue
            price = yen_price(r.get("title")) or yen_price(r.get("summary")) or yen_price(r.get("snippet"))
            title = (r.get("title") or "")[:80]
            if not price or is_noise(title):
                continue
            seen.add(url)
            rows.append(
                {
                    "商品名称": (r.get("title") or "")[:80],
                    "品类": category_of(kw),
                    "价格_日元": round(price, 0),
                    "价格_元": round(price * args.rate, 2),
                    "平台": "日本官方",
                    "站点": r.get("site_name") or "",
                    "检索词": kw,
                    "采集日期": today,
                    "链接": url,
                    "权威度": r.get("authority"),
                }
            )
            hit += 1
        print(f"{kw}: 命中 {hit} 条（候选 {len(results)}）")
        time.sleep(1.2)  # 控制 QPS，避免触发限流

    if not rows:
        print("未采集到数据，检查关键词或接口返回。")
        return 1

    df = pd.DataFrame(rows).sort_values(["品类", "价格_日元"]).reset_index(drop=True)

    # 默认与历史样本合并（按链接去重），避免单次采集覆盖掉此前数据
    if not args.fresh and OUT_FILE.exists():
        try:
            old = pd.read_csv(OUT_FILE, encoding="utf-8-sig")
            if not old.empty:
                _before = len(old)
                df = pd.concat([old, df], ignore_index=True)
                df = df.drop_duplicates(subset=["链接"] if "链接" in df.columns else None)
                print(f"与历史样本合并：原 {_before} 条 + 本次 → 去重后 {len(df)} 条")
        except (OSError, ValueError, pd.errors.EmptyDataError):
            print("历史 CSV 读取失败，本次结果直接覆盖")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_FILE, index=False, encoding="utf-8-sig")

    print(f"\n共 {len(df)} 条 → {OUT_FILE}")
    print(df["品类"].value_counts().to_string())
    if "站点" in df.columns:
        print("站点分布：")
        print(df["站点"].value_counts().head(10).to_string())
    print(f"日元价格中位数：{df['价格_日元'].median():.0f} 円（折算约 {df['价格_元'].median():.1f} 元）")
    print(f"参考汇率：1 日元 = {args.rate} 元人民币")
    return 0


if __name__ == "__main__":
    sys.exit(main())
