# -*- coding: utf-8 -*-
"""
动漫谷子经济行业调研 —— 市场大盘与品类结构交互分析看板

课程：数据分析与可视化（2026—2027 学年第一学期 个人项目）
题目：动漫谷子经济行业调研——基于公开报告与电商数据的市场大盘与品类结构分析
作者：金尚美    学号：42513102

功能模块（对应开题报告「表 3-1 系统功能模块设计」）：
    M1 市场大盘：谷子经济市场规模时序、增速与预测
    M2 品类结构：各品类销量/成交占比，刻画"吧唧独大"结构
    M3 价格分布：各品类价格带、国谷与日谷价格差异
    M4 格局对比：国谷/日谷销量与交易额对比、关联性检验、供给侧信号
    M5 自助筛选：侧边栏条件联动刷新全部图表，口径标注完整

数据：
    主数据     data/clean_goods.csv      真实采集并清洗后的商品数据（字段见 FIELD_DICT）
    示例数据   data/clean_goods_demo.csv  首次运行自动生成，固定随机种子，仅用于跑通流程
    报告数据   已整理为下方常量，来源见「数据与口径」页

运行：streamlit run my-app.py
"""

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ----------------------------------------------------------------------------
# 0. 页面与路径配置
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="谷子经济市场大盘与品类结构看板",
    page_icon="🎴",
    layout="wide",
)

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
CLEAN_FILE = DATA_DIR / "clean_goods.csv"
DEMO_FILE = DATA_DIR / "clean_goods_demo.csv"
RAW_FILE = DATA_DIR / "raw_goods.csv"

FIELD_DICT = pd.DataFrame(
    [
        ("商品名称", "文本", "标识与记录核对"),
        ("品类", "分类", "品类结构分析核心变量"),
        ("价格", "数值（元/件）", "价格分布核心变量"),
        ("销量", "数值（件）", "结构占比参照"),
        ("IP来源", "分类（国谷/日谷）", "国谷与日谷格局分析"),
        ("平台", "文本", "渠道对照"),
        ("采集日期", "日期", "数据时效标注"),
    ],
    columns=["字段", "类型", "用途"],
)

# ----------------------------------------------------------------------------
# 1. 公开报告聚合数据（人工整理，口径与来源逐条标注）
# ----------------------------------------------------------------------------
# 谷子经济市场规模：艾媒咨询 2024、2026 两份报告
GUZI_MARKET = pd.DataFrame(
    {
        "年份": ["2024", "2025", "2026E", "2029E"],
        "规模_亿元": [1689, 2021, 2265, 3089],
        "类型": ["实际", "实际", "预测", "预测"],
        "增速_%": [40.63, 19.66, 12.07, 10.91],  # 2029E 为 2026—2029 年均复合增速
        "增速口径": ["同比", "同比", "同比", "年均复合"],
        "来源": ["艾媒咨询，2024", "艾媒咨询，2026", "艾媒咨询，2026", "艾媒咨询，2026"],
    }
)

# 二次元周边衍生市场长周期数据：前瞻产业研究院（转引自戴俊骋，2025）
DERIVED_MARKET = pd.DataFrame(
    {"年份": [2016, 2023], "规模_亿元": [53, 1024]}
)
DERIVED_CAGR = (DERIVED_MARKET["规模_亿元"].iloc[1] / DERIVED_MARKET["规模_亿元"].iloc[0]) ** (
    1 / 7
) - 1

# 品类结构报告口径：闲鱼 2025Q1（销量口径）
CATEGORY_YUYU = pd.DataFrame(
    {
        "品类": ["吧唧（徽章）", "纸制品", "亚克力制品", "其他"],
        "占比_%": [64.0, 19.0, 12.0, 5.0],
        "来源": ["闲鱼，2025"] * 4,
    }
)

# 品类结构报告口径：戴俊骋（2025，人民论坛）
CATEGORY_DAI = pd.DataFrame(
    {
        "品类": ["吧唧（徽章）", "卡牌类", "其他品类"],
        "占比区间": ["约 40%", "30%—40%", "约 20%"],
    }
)

# 供给侧信号：国际商报（2026）
SUPPLY_SIDE = pd.DataFrame(
    [
        ("2025H1 闭店或计划闭店谷子店", "≥155 家", "国际商报，2026"),
        ("头部连锁「潮玩星球」门店数", "148 → 99 家", "国际商报，2026"),
        ("头部连锁「暴蒙」门店数", "59 → 22 家", "国际商报，2026"),
        ("2025 年新开业谷子店", "1292 家", "国际商报，2026"),
        ("上海谷店数量", "239 → 387 家", "国际商报，2026"),
        ("2025 年新店一年内退出比例", "约 14%", "国际商报，2026"),
        ("2025Q1 国谷交易额 / 日谷交易额", "1.2 倍", "闲鱼，2025"),
        ("国风题材谷子销量同比", "+167%", "闲鱼，2025"),
    ],
    columns=["指标", "数值", "来源"],
)


# ----------------------------------------------------------------------------
# 2. 商品数据：读取清洗结果，缺失时生成固定种子的示例数据
# ----------------------------------------------------------------------------
CATEGORY_PROFILE = {
    # 品类: (销量权重, 价格下界, 价格上界, 价格偏态参数)
    "吧唧（徽章）": (0.44, 12, 68),
    "纸制品": (0.18, 5, 35),
    "亚克力制品": (0.14, 18, 88),
    "卡牌": (0.12, 8, 55),
    "毛绒": (0.07, 45, 220),
    "手办": (0.05, 120, 680),
}
DOMESTIC_IPS = ["原神", "崩坏：星穹铁道", "明日方舟", "光与夜之恋", "第五人格", "时光代理人", "非人哉"]
IMPORT_IPS = ["咒术回战", "名侦探柯南", "排球少年", "鬼灭之刃", "蓝色监狱", "间谍过家家", "葬送的芙莉莲"]
PLATFORMS = ["淘宝", "天猫", "闲鱼", "哔哩哔哩会员购"]


def _make_demo_goods(n: int = 240, seed: int = 42) -> pd.DataFrame:
    """生成固定随机种子的示例商品数据，用于在真实采集完成前跑通看板流程。"""
    rng = np.random.default_rng(seed)

    cats = list(CATEGORY_PROFILE.keys())
    weights = np.array([v[0] for v in CATEGORY_PROFILE.values()])
    weights = weights / weights.sum()
    cat_col = rng.choice(cats, size=n, p=weights)

    rows = []
    for i, cat in enumerate(cat_col, start=1):
        _, lo, hi = CATEGORY_PROFILE[cat]
        # 对数正态分布放大长尾，贴合谷子"低价高频 + 少量高价"的价格形态
        mu = np.log((lo + hi) / 2)
        price = float(np.clip(rng.lognormal(mu, 0.45), lo, hi))
        is_domestic = rng.random() < 0.57  # 样本内国谷商品数略占多数
        if not is_domestic:
            price = round(price * 1.12, 1)  # 日谷同品类价格整体略高，贴合报告的价格差异描述
        ip_pool = DOMESTIC_IPS if is_domestic else IMPORT_IPS
        ip = ip_pool[int(rng.integers(0, len(ip_pool)))]
        sales = int(max(1, rng.gamma(1.6, 60)))
        rows.append(
            {
                "商品名称": f"{ip} {cat} 周边",
                "品类": cat,
                "价格": round(price, 1),
                "销量": sales,
                "IP来源": "国谷" if is_domestic else "日谷",
                "平台": PLATFORMS[int(rng.integers(0, len(PLATFORMS)))],
                "采集日期": "2026-11-20",
            }
        )
    return pd.DataFrame(rows)


@st.cache_data(show_spinner=False)
def load_goods() -> tuple[pd.DataFrame, str]:
    """返回（商品数据, 数据来源说明）。优先真实清洗数据，其次示例数据。"""
    if CLEAN_FILE.exists():
        return pd.read_csv(CLEAN_FILE), f"真实清洗数据：{CLEAN_FILE.name}"
    if RAW_FILE.exists():
        raw = pd.read_csv(RAW_FILE)
        cleaned = raw.dropna(subset=["品类", "价格", "销量", "IP来源"]).copy()
        cleaned["价格"] = pd.to_numeric(cleaned["价格"], errors="coerce")
        cleaned = cleaned.dropna(subset=["价格"])
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        cleaned.to_csv(CLEAN_FILE, index=False, encoding="utf-8-sig")
        return cleaned, f"由 {RAW_FILE.name} 清洗生成：{CLEAN_FILE.name}"
    if DEMO_FILE.exists():
        return pd.read_csv(DEMO_FILE), f"示例数据：{DEMO_FILE.name}（非真实采集）"
    demo = _make_demo_goods()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    demo.to_csv(DEMO_FILE, index=False, encoding="utf-8-sig")
    return demo, f"示例数据：{DEMO_FILE.name}（首次运行自动生成，非真实采集）"


df_all, data_source_note = load_goods()

# ----------------------------------------------------------------------------
# 3. M5 自助筛选（侧边栏）
# ----------------------------------------------------------------------------
with st.sidebar:
    st.header("筛选条件")
    st.caption("调整任一条件后，全部图表即时重算并刷新。")

    all_cats = sorted(df_all["品类"].unique())
    all_src = sorted(df_all["IP来源"].unique())
    all_plat = sorted(df_all["平台"].unique()) if "平台" in df_all else []

    sel_cats = st.multiselect("品类", all_cats, default=all_cats)
    sel_src = st.multiselect("IP 来源", all_src, default=all_src)
    sel_plat = st.multiselect("平台 / 渠道", all_plat, default=all_plat) if all_plat else []

    p_min, p_max = float(df_all["价格"].min()), float(df_all["价格"].max())
    price_lo, price_hi = st.slider(
        "价格区间（元）",
        min_value=float(np.floor(p_min)),
        max_value=float(np.ceil(p_max)),
        value=(float(np.floor(p_min)), float(np.ceil(p_max))),
        step=1.0,
    )

    st.divider()
    st.caption("数据来源")
    st.write(data_source_note)
    with st.expander("口径说明"):
        st.markdown(
            "- **M1 市场大盘**采用公开报告口径（艾媒咨询、前瞻产业研究院），为宏观年度数据，"
            "不随商品筛选条件变化，图表内已标注口径来源。\n"
            "- **M2—M4** 默认采用当前筛选后的商品样本口径，页面同步显示样本量。\n"
            "- 价格单位为元/件，销量单位为件，统计对象为样本内商品，不外推总体。"
        )

mask = (
    df_all["品类"].isin(sel_cats)
    & df_all["IP来源"].isin(sel_src)
    & df_all["价格"].between(price_lo, price_hi)
)
if sel_plat:
    mask &= df_all["平台"].isin(sel_plat)
f = df_all[mask].copy()

# ----------------------------------------------------------------------------
# 4. 页面标题与 KPI
# ----------------------------------------------------------------------------
st.title("🎴 动漫谷子经济：市场大盘与品类结构看板")
st.caption(
    "数据分析与可视化 · 个人项目　|　金尚美 42513102　|　"
    "题目：动漫谷子经济行业调研——基于公开报告与电商数据的市场大盘与品类结构分析"
)

if f.empty:
    st.warning("当前筛选条件下没有商品记录，请放宽品类、IP 来源或价格区间。")
    st.stop()

turnover = (f["价格"] * f["销量"]).sum()
domestic_turnover = (f.loc[f["IP来源"] == "国谷", "价格"] * f.loc[f["IP来源"] == "国谷", "销量"]).sum()

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("样本商品数", f"{len(f):,} 条", f"占全样本 {len(f) / len(df_all):.0%}")
k2.metric("平均价格", f"{f['价格'].mean():,.1f} 元")
k3.metric("价格中位数", f"{f['价格'].median():,.1f} 元")
k4.metric("样本成交额", f"{turnover / 10000:,.1f} 万元")
k5.metric("国谷成交额占比", f"{domestic_turnover / turnover:.1%}" if turnover else "—")

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["M1 市场大盘", "M2 品类结构", "M3 价格分布", "M4 格局对比", "数据与口径"]
)

# ----------------------------------------------------------------------------
# M1 市场大盘
# ----------------------------------------------------------------------------
with tab1:
    left, right = st.columns([3, 2])

    with left:
        fig = go.Figure()
        for label, color in [("实际", "#4C78A8"), ("预测", "#A8C5E2")]:
            part = GUZI_MARKET[GUZI_MARKET["类型"] == label]
            fig.add_bar(
                x=part["年份"],
                y=part["规模_亿元"],
                name=f"{label}规模",
                marker_color=color,
                text=[f"{v:,}" for v in part["规模_亿元"]],
                textposition="outside",
            )
        fig.add_trace(
            go.Scatter(
                x=GUZI_MARKET["年份"],
                y=GUZI_MARKET["增速_%"],
                name="增速（%，右轴）",
                mode="lines+markers+text",
                yaxis="y2",
                line=dict(color="#E45756", width=2),
                text=[f"{v:.1f}%" for v in GUZI_MARKET["增速_%"]],
                textposition="top center",
            )
        )
        fig.update_layout(
            title="中国谷子经济市场规模与增速（口径：艾媒咨询）",
            yaxis=dict(title="市场规模（亿元）"),
            yaxis2=dict(title="增速（%）", overlaying="y", side="right", showgrid=False),
            legend=dict(orientation="h", y=1.12),
            margin=dict(t=80),
            bargap=0.45,
        )
        st.plotly_chart(fig, width="stretch")
        st.caption("注：2026E、2029E 为报告预测值；2029E 增速为 2026—2029 年年均复合增速。")

    with right:
        st.markdown("**增速与规模明细**")
        st.dataframe(
            GUZI_MARKET[["年份", "规模_亿元", "类型", "增速_%", "增速口径"]].rename(
                columns={"规模_亿元": "规模（亿元）", "增速_%": "增速（%）"}
            ),
            hide_index=True,
            width="stretch",
        )
        st.markdown("**长周期参照：二次元周边衍生市场**")
        fig2 = px.line(
            DERIVED_MARKET,
            x="年份",
            y="规模_亿元",
            markers=True,
            title=f"2016—2023 规模变化（CAGR {DERIVED_CAGR:.1%}）",
        )
        fig2.update_traces(line=dict(color="#54A24B", width=3), marker=dict(size=10))
        fig2.update_layout(
            yaxis_title="规模（亿元）",
            xaxis=dict(dtick=1),
            margin=dict(t=60, b=10),
            height=260,
        )
        st.plotly_chart(fig2, width="stretch")
        st.caption("来源：前瞻产业研究院（转引自戴俊骋，2025）；报告仅披露端点值，共 5 年以上的时序口径以艾媒报告为主。")

    st.info(
        "**M1 结论**：谷子经济已进入千亿级规模区间，2024 年同比增长 40.63% 后增速回落，"
        "2025 年增速约 19.66%，2026 年预测 2265 亿元，行业由爆发式扩张转向中速增长。",
        icon="📌",
    )

# ----------------------------------------------------------------------------
# M2 品类结构
# ----------------------------------------------------------------------------
with tab2:
    st.markdown("#### 品类结构：为什么「吧唧」占据主导")
    mode = st.radio(
        "统计口径",
        ["商品样本口径（当前筛选）", "报告口径（闲鱼 2025Q1 销量占比）"],
        horizontal=True,
    )

    if mode.startswith("商品样本"):
        tmp = f.assign(成交额=f["价格"] * f["销量"])
        struct = (
            tmp.groupby("品类")
            .agg(商品数=("成交额", "count"), 销量=("销量", "sum"), 成交额=("成交额", "sum"))
            .reset_index()
        )
        struct["销量占比_%"] = struct["销量"] / struct["销量"].sum() * 100
        struct["成交额占比_%"] = struct["成交额"] / struct["成交额"].sum() * 100
        struct["均价_元"] = struct["成交额"] / struct["销量"]
        struct = struct.sort_values("销量占比_%", ascending=False)

        c1, c2 = st.columns([1, 1])
        with c1:
            fig = px.pie(
                struct,
                names="品类",
                values="销量占比_%",
                hole=0.45,
                title="各品类销量占比（样本口径）",
            )
            fig.update_traces(textinfo="label+percent")
            st.plotly_chart(fig, width="stretch")
        with c2:
            fig = px.bar(
                struct.sort_values("销量占比_%"),
                x="销量占比_%",
                y="品类",
                orientation="h",
                text="销量占比_%",
                title="销量占比与成交额占比对比",
                color="品类",
            )
            fig.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig.update_layout(showlegend=False, xaxis_title="占比（%）", yaxis_title="")
            st.plotly_chart(fig, width="stretch")

        st.markdown("**结构表（当前筛选样本）**")
        st.dataframe(
            struct[["品类", "商品数", "销量", "成交额", "销量占比_%", "成交额占比_%", "均价_元"]].round(2),
            hide_index=True,
            width="stretch",
        )
        st.caption(f"样本量 {len(f)} 条；占比为该筛选样本内的相对结构，不外推总体。")

    else:
        c1, c2 = st.columns([1, 1])
        with c1:
            fig = px.pie(
                CATEGORY_YUYU,
                names="品类",
                values="占比_%",
                hole=0.45,
                title="闲鱼口径品类销量占比（2025Q1）",
            )
            fig.update_traces(textinfo="label+percent")
            st.plotly_chart(fig, width="stretch")
        with c2:
            fig = px.bar(
                CATEGORY_YUYU,
                x="品类",
                y="占比_%",
                text="占比_%",
                title="品类占比（报告口径）",
                color="品类",
            )
            fig.update_traces(texttemplate="%{text:.0f}%", textposition="outside")
            fig.update_layout(showlegend=False, yaxis_title="占比（%）")
            st.plotly_chart(fig, width="stretch")

        st.markdown("**两套口径的差异（正说明需要统一、可复现的口径）**")
        cmp_df = pd.DataFrame(
            {
                "口径": ["闲鱼 2025Q1（销量）", "戴俊骋 2025（人民论坛）"],
                "吧唧占比": ["约 64%", "约 40%"],
                "纸制品/卡牌占比": ["纸制品约 19%", "卡牌类 30%—40%"],
                "亚克力占比": ["约 12%", "—"],
                "其他": ["约 5%", "约 20%"],
            }
        )
        st.dataframe(cmp_df, hide_index=True, width="stretch")
        st.caption("差异主要源于统计平台与品类划分方式不同：二手平台销量口径、媒体评论口径与电商成交口径不可直接比较。")

    st.info(
        "**M2 结论**：吧唧（徽章）是销量与成交的双主导品类——单价低、格位多、复购快、"
        "易形成套装与绑定消费，因此在品类结构中稳定占据四成以上至六成的份额，其次为纸制品与亚克力制品。",
        icon="📌",
    )

# ----------------------------------------------------------------------------
# M3 价格分布
# ----------------------------------------------------------------------------
with tab3:
    st.markdown("#### 价格分布：各品类价格带与国谷/日谷差异")

    c1, c2 = st.columns([3, 2])
    with c1:
        fig = px.box(
            f,
            x="品类",
            y="价格",
            color="品类",
            points="outliers",
            title="各品类价格分布（箱线图，当前筛选样本）",
        )
        fig.update_layout(showlegend=False, yaxis_title="价格（元/件）", xaxis_title="")
        st.plotly_chart(fig, width="stretch")
    with c2:
        fig = px.histogram(
            f,
            x="价格",
            nbins=30,
            color="IP来源",
            barmode="overlay",
            opacity=0.75,
            title="价格分布直方图（国谷 vs 日谷）",
        )
        fig.update_layout(
            yaxis_title="商品数（条）", xaxis_title="价格（元/件）", legend_title="IP 来源"
        )
        st.plotly_chart(fig, width="stretch")

    st.markdown("**价格分位数表（当前筛选样本）**")
    q = (
        f.groupby("品类")["价格"]
        .agg(
            商品数="count",
            均价="mean",
            中位数="median",
            P25=lambda s: s.quantile(0.25),
            P75=lambda s: s.quantile(0.75),
            最低="min",
            最高="max",
        )
        .reset_index()
        .sort_values("中位数", ascending=False)
    )
    st.dataframe(q.round(1), hide_index=True, width="stretch")

    st.markdown("**国谷与日谷的价格差异（同品类对照）**")
    cross = (
        f.pivot_table(index="品类", columns="IP来源", values="价格", aggfunc="median")
        .rename(columns={"国谷": "国谷中位价", "日谷": "日谷中位价"})
        .reset_index()
    )
    if {"国谷中位价", "日谷中位价"}.issubset(cross.columns):
        cross["价差（日谷−国谷）"] = cross["日谷中位价"] - cross["国谷中位价"]
        cross["日谷/国谷"] = (cross["日谷中位价"] / cross["国谷中位价"]).round(2)
    st.dataframe(cross.round(1), hide_index=True, width="stretch")

    st.info(
        "**M3 结论**：价格呈现明显的「双峰 + 长尾」形态——吧唧、纸制品集中在 20—60 元的低价高频区间，"
        "毛绒与手办抬高了整体长尾；同品类内日谷中位价普遍高于国谷，价格差异构成国谷份额反超的重要原因。",
        icon="📌",
    )

# ----------------------------------------------------------------------------
# M4 格局对比
# ----------------------------------------------------------------------------
with tab4:
    st.markdown("#### 格局对比：国谷与日谷、国产 IP 与进口 IP")

    tmp = f.assign(成交额=f["价格"] * f["销量"])
    pattern = (
        tmp.groupby("IP来源")
        .agg(商品数=("成交额", "count"), 销量=("销量", "sum"), 成交额=("成交额", "sum"))
        .reset_index()
    )
    pattern["销量占比_%"] = pattern["销量"] / pattern["销量"].sum() * 100
    pattern["成交额占比_%"] = pattern["成交额"] / pattern["成交额"].sum() * 100

    c1, c2 = st.columns([3, 2])
    with c1:
        long_df = pattern.melt(
            id_vars="IP来源",
            value_vars=["销量", "成交额"],
            var_name="指标",
            value_name="数值",
        )
        fig = px.bar(
            long_df,
            x="IP来源",
            y="数值",
            color="指标",
            barmode="group",
            text="数值",
            title="国谷 vs 日谷：销量与成交额对比（当前筛选样本）",
        )
        fig.update_traces(texttemplate="%{text:,.0f}", textposition="outside")
        fig.update_layout(yaxis_title="数值（件 / 元）", xaxis_title="")
        st.plotly_chart(fig, width="stretch")
    with c2:
        fig = px.pie(
            pattern,
            names="IP来源",
            values="成交额",
            hole=0.45,
            title="成交额占比",
        )
        fig.update_traces(textinfo="label+percent")
        st.plotly_chart(fig, width="stretch")

    st.dataframe(pattern.round(2), hide_index=True, width="stretch")

    # 关联性检验：品类 × IP 来源（可选依赖 scipy）
    st.markdown("**品类与 IP 来源的关联性检验**")
    try:
        from scipy.stats import chi2_contingency

        ct = pd.crosstab(f["品类"], f["IP来源"], values=f["销量"], aggfunc="sum").fillna(0)
        if ct.shape[0] > 1 and ct.shape[1] > 1:
            chi2, p, dof, _ = chi2_contingency(ct)
            verdict = "拒绝独立假设：品类与 IP 来源的销量结构存在显著关联" if p < 0.05 else "不能拒绝独立假设：样本内未见显著关联"
            st.write(f"卡方统计量 χ² = {chi2:.3f}，自由度 = {dof}，p 值 = {p:.4f} → {verdict}")
            st.caption("检验基于当前筛选样本的品类 × IP 来源销量列联表；样本量变化时结论可能随之变化。")
        else:
            st.caption("当前筛选后列联表维度不足，无法进行卡方检验。")
    except ImportError:
        st.caption("未安装 scipy，卡方检验跳过；安装后（pip install scipy）可自动启用。")

    st.markdown("**供给侧信号：总量扩张、经营分化**")
    st.dataframe(SUPPLY_SIDE, hide_index=True, width="stretch")

    st.info(
        "**M4 结论**：样本内国谷成交额高于日谷（报告口径 2025Q1 国谷交易额为日谷 1.2 倍，具体倍数见上表），"
        "但同期门店端出现闭店潮与新开店并存的分化，说明行业处于「总量扩张、结构分化」阶段，"
        "而非整体退潮。",
        icon="📌",
    )

# ----------------------------------------------------------------------------
# M5 数据与口径（筛选联动结果、导出、字段字典、评估指标）
# ----------------------------------------------------------------------------
with tab5:
    st.markdown("#### 数据来源与口径")
    st.write(f"当前商品数据：**{data_source_note}**")
    st.caption(
        "报告数据：艾媒咨询（2024、2026）、闲鱼（2025）、戴俊骋（2025，人民论坛）、"
        "前瞻产业研究院（2025）、国际商报（2026）、国泰君安（2026）"
    )

    st.markdown("**商品数据字段字典**")
    st.dataframe(FIELD_DICT, hide_index=True, width="stretch")

    st.markdown("**清洗规则**")
    st.markdown(
        "1. 剔除品类、价格、销量、IP 来源任一关键字段为空的记录；\n"
        "2. 价格统一为元/件，去除区间价与运费，取主商品价格；\n"
        "3. 品类名称归并为 6 类：吧唧（徽章）、纸制品、亚克力制品、卡牌、毛绒、手办；\n"
        "4. IP 来源按 IP 出品方归并为「国谷 / 日谷」两类；\n"
        "5. 原始文件 raw_*.csv 与清洗文件 clean_*.csv 分别保存，清洗不覆盖原始记录。"
    )

    st.markdown("**当前筛选结果与导出**")
    st.write(f"筛选后样本量：{len(f)} 条 / 全样本 {len(df_all)} 条")
    show_cols = [c for c in ["商品名称", "品类", "价格", "销量", "IP来源", "平台", "采集日期"] if c in f.columns]
    st.dataframe(f[show_cols].head(200), hide_index=True, width="stretch")

    d1, d2 = st.columns(2)
    d1.download_button(
        "⬇ 下载筛选后商品数据（CSV）",
        f[show_cols].to_csv(index=False).encode("utf-8-sig"),
        file_name="filtered_goods.csv",
        mime="text/csv",
        width="stretch",
    )
    d2.download_button(
        "⬇ 下载价格统计表（CSV）",
        q.round(2).to_csv(index=False).encode("utf-8-sig"),
        file_name="price_stats.csv",
        mime="text/csv",
        width="stretch",
    )

st.divider()
st.caption(
    "本看板为课程个人项目成果，仅做样本内描述性统计与结构对比，不构成对任何平台、品牌或行业的投资与经营建议。"
)
