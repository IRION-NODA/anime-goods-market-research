# -*- coding: utf-8 -*-
"""
千岛（qiandao.cn）谷子图鉴采集。

采集路径（实测结论）：
  - 站内搜索 /search、市场页 /wow-market 有阿里云滑块 WAF + 登录门槛，匿名抓不到商品 → 不走。
  - sitemap 的 spus.xml 被 acw_sc__v2 WAF 拦 → 不用。
  - 可行：用 DeepSeek Search 以 site:qiandao.cn 发现 SPU 页面 → 取 id →
    逐条 GET https://daolink.qiandao.cn/spu?id=<id>（匿名 200，SSR 直出）→
    解析 <meta name="description"> 里的一行结构化字段。

数据口径（务必注意）：
  - "发售价格"是品牌官方建议零售价（含税），人民币或日元（日元按汇率折算），不是二手成交价；
  - "浏览 / 想要 / 拥有"是社区热度指标，可作第二个热度来源（看板目前只有 B 站会员购有点亮热度）；
  - 一个 SPU 常是"系列/盒"，可能多款打包价，与淘宝单品的统计口径不同，不宜直接合并计算。

用法：
  python scripts/fetch_qiandao.py                    # 默认 30 个检索词 × 20 条
  python scripts/fetch_qiandao.py --count 30 --fresh
"""
from __future__ import annotations

import argparse
import html
import os
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_FILE = DATA_DIR / "qiandao_goods.csv"

SEARCH_URL = "https://api.deepseek.com/v1/tools/search"
DETAIL_URL = "https://daolink.qiandao.cn/spu?id={sid}"
SITE = "site:qiandao.cn"
JP_RATE = 0.048

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

KEYWORDS = [
    # 品类泛搜
    "吧唧", "徽章", "立牌", "亚克力立牌", "毛绒玩偶", "手办", "纸片", "挂件", "色纸", "镭射票",
    # 国谷热门
    "原神 吧唧", "崩坏星穹铁道 吧唧", "第五人格 吧唧", "光与夜之恋 吧唧", "恋与深空 吧唧",
    "天官赐福 吧唧", "时光代理人 吧唧", "非人哉 徽章", "魔道祖师 吧唧", "王者荣耀 吧唧",
    # 日谷热门
    "咒术回战 吧唧", "排球少年 吧唧", "名侦探柯南 吧唧", "蓝色监狱 吧唧", "葬送的芙莉莲 吧唧",
    "间谍过家家 吧唧", "文豪野犬 吧唧", "世界计划 吧唧", "初音未来 吧唧", "海贼王 吧唧",
    # 毛绒 / 手办 / 立牌
    "三丽鸥 毛绒", "宝可梦 毛绒", "吉伊卡哇 毛绒", "原神 立牌", "排球少年 立牌",
]

CATEGORY_RULES = [
    (("吧唧", "徽章", "缶バッジ"), "吧唧（徽章）"),
    (("亚克力", "立牌", "挂件", "钥匙扣", "钥匙链"), "亚克力制品"),
    (("毛绒", "玩偶", "娃娃", "团子", "公仔"), "毛绒"),
    (("手办", "景品", "模型", "粘土人", "雕像"), "手办"),
    (("纸片", "色纸", "明信片", "贴纸", "文件夹", "拍立得", "镭射票", "卡片"), "纸制品"),
]

KV_KEYS = ["IP", "角色", "出品公司", "发售日期", "发售价格", "尺寸", "材质", "分类", "品类"]


def category_of(*texts: str) -> str:
    blob = " ".join(t for t in texts if t)
    for keys, cat in CATEGORY_RULES:
        if any(k in blob for k in keys):
            return cat
    return "其他"


def _num(tok: str) -> int:
    tok = (tok or "").strip().lower()
    if not tok:
        return 0
    mult = 1
    if tok.endswith("k"):
        mult, tok = 1000, tok[:-1]
    elif tok.endswith(("w", "万")):
        mult, tok = 10000, tok.rstrip("w万")
    try:
        return int(float(tok) * mult)
    except ValueError:
        return 0


def parse_price(raw: str) -> tuple[float | None, str]:
    """'15元/包' → (15.0,'元')；'583円(税込)/个' → (27.98,'円')"""
    if not raw:
        return None, ""
    m = re.search(r"([\d,]+(?:\.\d+)?)\s*(元|円|¥|￥)", raw)
    if not m:
        return None, ""
    v = float(m.group(1).replace(",", ""))
    unit = m.group(2)
    if unit in {"円", "¥", "￥"}:
        return round(v * JP_RATE, 2), ("円" if unit == "円" else "JPY")
    return round(v, 2), "元"


def parse_detail(html_text: str, sid: str) -> dict | None:
    desc_m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', html_text, re.I)
    if not desc_m:
        return None
    desc = html.unescape(desc_m.group(1))

    kw_m = re.search(r'<meta\s+name="keywords"\s+content="([^"]*)"', html_text, re.I)
    keywords = html.unescape(kw_m.group(1)) if kw_m else ""

    # 名称：desc 第一段最准（'徽章-收藏家COLLECTOR第十弹《浮梦幻境ONEIROS》'）；
    # keywords 形如 '系列名 | IP - 品类'，只作兜底，避免把 IP 名当商品名
    name = ""
    if keywords:
        head = keywords.split("|", 1)[0].strip()
        if head:
            name = head

    # '名称。2.3k 浏览 · 5 想要。IP：王者荣耀；出品公司：…'
    parts = [p.strip() for p in desc.split("。") if p.strip()]
    kv_blob = ""
    heat_blob = ""
    for p in parts:
        if "：" in p or ":" in p:
            kv_blob += p + "；"
        elif "浏览" in p or "想要" in p or "拥有" in p:
            heat_blob += p

    fields: dict[str, str] = {}
    for seg in re.split(r"[；;]", kv_blob):
        if "：" in seg or ":" in seg:
            k, _, v = seg.replace("：", ":").partition(":")
            k, v = k.strip(), v.strip()
            if k in KV_KEYS and k not in fields:
                fields[k] = v

    if not name:
        name = parts[0] if parts else ""

    views = re.search(r"([\d.]+[kw万]?)\s*浏览", heat_blob or desc, re.I)
    wants = re.search(r"([\d.]+[kw万]?)\s*想要", heat_blob or desc, re.I)
    owns = re.search(r"([\d.]+[kw万]?)\s*拥有", heat_blob or desc, re.I)

    price, unit = parse_price(fields.get("发售价格", ""))
    if price is None:
        return None

    cls = fields.get("分类", "")
    return {
        "来源平台": "千岛",
        "商品名": name,
        "IP": fields.get("IP", ""),
        "角色": fields.get("角色", ""),
        "出品公司": fields.get("出品公司", ""),
        "发售日期": fields.get("发售日期", ""),
        "分类原文": cls,
        "品类": category_of(cls, name, keywords),
        "发售价格原文": fields.get("发售价格", ""),
        "价格_元": price,
        "原币种": unit,
        "浏览数": _num(views.group(1)) if views else 0,
        "想要人数": _num(wants.group(1)) if wants else 0,
        "拥有人数": _num(owns.group(1)) if owns else 0,
        "链接": f"https://qiandao.cn/spu?id={sid}",
        "检索词": "",
    }


def search_ids(sess: requests.Session, query: str, count: int, key: str) -> list[str]:
    try:
        r = sess.post(
            SEARCH_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"query": f"{query} {SITE}", "count": count, "need_content": False},
            timeout=50,
        )
        if r.status_code != 200:
            print(f"  ! search HTTP {r.status_code}")
            return []
        res = r.json().get("results") or []
    except (requests.RequestException, ValueError) as e:
        print(f"  ! search {type(e).__name__}: {str(e)[:60]}")
        return []

    ids: list[str] = []
    for it in res:
        url = it.get("url") or ""
        m = re.search(r"/spu\?(?:id|spuId)=(\d+)", url)
        if m:
            ids.append(m.group(1))
    # 保序去重
    return list(dict.fromkeys(ids))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=20, help="每个检索词返回条数（1-50）")
    ap.add_argument("--rate", type=float, default=0.048, help="日元兑人民币参考汇率")
    ap.add_argument("--fresh", action="store_true", help="不与历史 CSV 合并")
    ap.add_argument("--sleep", type=float, default=0.5, help="详情页请求间隔（秒）")
    args = ap.parse_args()
    global JP_RATE
    JP_RATE = args.rate

    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not key:
        sys.exit("缺少 DEEPSEEK_API_KEY 环境变量")

    sess = requests.Session()
    sess.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})

    all_ids: list[str] = []
    for i, kw in enumerate(KEYWORDS, 1):
        ids = search_ids(sess, kw, args.count, key)
        print(f"[{i}/{len(KEYWORDS)}] {kw}: 发现 {len(ids)} 个 SPU")
        all_ids.extend(ids)
        time.sleep(0.4)

    all_ids = list(dict.fromkeys(all_ids))
    print(f"\n合计 {len(all_ids)} 个唯一 SPU，开始抓详情…")

    rows: list[dict] = []
    for i, sid in enumerate(all_ids, 1):
        try:
            r = sess.get(DETAIL_URL.format(sid=sid), timeout=25)
            rec = parse_detail(r.text, sid) if r.status_code == 200 else None
        except requests.RequestException:
            rec = None
        if rec is not None:
            rec["检索词"] = ""
            rows.append(rec)
        if i % 40 == 0:
            print(f"  进度 {i}/{len(all_ids)}：成功 {len(rows)} 条")
        time.sleep(args.sleep)

    if not rows:
        sys.exit("没有采到任何带价条目（可能模型落盘后需重跑，或页面结构变化）")

    df = pd.DataFrame(rows)
    print(f"\n详情解析成功 {len(df)} 条 / 尝试 {len(all_ids)} 个（成功率 {len(df)/len(all_ids)*100:.0f}%）")

    if not args.fresh and OUT_FILE.exists():
        try:
            old = pd.read_csv(OUT_FILE, encoding="utf-8-sig")
            n_old = len(old)
            df = pd.concat([old, df], ignore_index=True).drop_duplicates(subset=["链接"])
            print(f"与历史样本合并：{n_old} + 本次 → {len(df)} 条")
        except (OSError, ValueError, pd.errors.EmptyDataError):
            pass

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_FILE, index=False, encoding="utf-8-sig")

    print(f"\n共 {len(df)} 条 → {OUT_FILE}")
    print("\n品类分布：")
    print(df["品类"].value_counts().to_string())
    print("\n价格中位数：%.1f 元" % df["价格_元"].median())
    print("IP 命中率：%.1f%%" % (df["IP"].astype(str).str.strip().ne("").mean() * 100))
    print("有想要人数占比：%.1f%%" % ((df["想要人数"] > 0).mean() * 100))
    print("\n原币种分布：")
    print(df["原币种"].value_counts().to_string())


if __name__ == "__main__":
    main()
