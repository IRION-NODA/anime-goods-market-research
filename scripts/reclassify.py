"""按看板最新规则重洗已采集的数据（品类、IP 来源、定制类剔除）。

用途：my-app.py 里的 IP 名单、品类规则或定制剔除规则更新后，
用本脚本把 data/*.csv 里的「品类」「IP来源」重算一遍，并剔除定制印刷类商品，
避免看板里残留大量「未知」或已不该出现的品类。

规则来源：直接从 my-app.py 顶部常量区抽取，保证与看板一致，不另维护一份。

用法：
    python scripts/reclassify.py            # 重洗 clean_goods.csv 与 bili_goods.csv
    python scripts/reclassify.py --dry-run  # 只打印变化，不写文件
"""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "my-app.py"
FILES = [ROOT / "data" / "clean_goods.csv", ROOT / "data" / "bili_goods.csv"]


def load_rules() -> dict:
    src = io.open(APP, encoding="utf-8").read()
    start = src.index("CATEGORY_RULES: list")
    end = src.index("PLATFORMS = [")
    ns: dict = {}
    exec(src[start:end], ns)  # 仅执行常量定义段，无副作用
    ns["CUSTOM_PATTERN"] = re.search(r'^CUSTOM_PATTERN = "(.+)"$', src, re.M).group(1)
    return ns


def classify(title: str, rules: dict) -> tuple[str, str]:
    t = str(title or "").strip().lower()
    cat = rules["OTHER_CATEGORY"]
    for name, kws in rules["CATEGORY_RULES"]:
        if any(k.lower() in t for k in kws):
            cat = name
            break
    ip = "未知"
    for kw in rules["DOMESTIC_IPS"]:
        if kw.lower() in t:
            ip = "国谷"
            break
    else:
        for kw in rules["IMPORT_IPS"]:
            if kw.lower() in t:
                ip = "日谷"
                break
        else:
            for kw in rules.get("OVERSEAS_IPS", []):
                if kw.lower() in t:
                    ip = "其他IP"
                    break
    return cat, ip


def main() -> None:
    dry = "--dry-run" in sys.argv
    rules = load_rules()
    pat = rules["CUSTOM_PATTERN"]

    for path in FILES:
        if not path.exists():
            print(f"[跳过] {path.name} 不存在")
            continue
        df = pd.read_csv(path)
        before = len(df)
        if "商品名称" not in df.columns:
            print(f"[跳过] {path.name} 无商品名称列")
            continue

        names = df["商品名称"].astype(str)
        custom_mask = names.str.contains(pat, regex=True, na=False)
        non_goods_mask = names.str.contains(rules["NON_GOODS_PATTERN"], regex=True, na=False)
        brand_mask = names.str.contains(rules.get("NON_ANIME_BRAND_PATTERN", "^\b$"), regex=True, na=False)
        non_goods_mask = non_goods_mask | brand_mask
        drop_mask = custom_mask | non_goods_mask
        df = df.loc[~drop_mask].copy()
        dropped = int(custom_mask.sum())
        dropped_non_goods = int((non_goods_mask & ~custom_mask).sum())

        old_ip = df["IP来源"].astype(str) if "IP来源" in df.columns else pd.Series(["未知"] * len(df))
        old_cat = df["品类"].astype(str) if "品类" in df.columns else pd.Series([""] * len(df))
        # IP 判定要合并标题 + 平台登记的 IP 授权名 + 品牌，与 my-app.load_bili 保持一致
        text = df["商品名称"].astype(str)
        auth_cols = [c for c in ("IP授权", "品牌") if c in df.columns]
        if auth_cols:
            text = text + " " + df[auth_cols].fillna("").astype(str).agg(" ".join, axis=1)
        new = [classify(n, rules) for n in text]
        df["品类"] = [c for c, _ in new]
        df["IP来源"] = [i for _, i in new]

        unk_before = int((old_ip == "未知").sum())
        unk_after = int((df["IP来源"] == "未知").sum())
        cat_changed = int((old_cat != df["品类"]).sum())

        print(
            f"{path.name}: {before} → {len(df)} 条"
            f"（剔除定制类 {dropped}、非谷子杂货 {dropped_non_goods}）｜ 未知 IP {unk_before} → {unk_after}"
            f"｜品类改判 {cat_changed}"
        )
        if not dry:
            df.to_csv(path, index=False, encoding="utf-8-sig")

    print("干跑模式，未写文件" if dry else "已写回 CSV")


if __name__ == "__main__":
    main()
