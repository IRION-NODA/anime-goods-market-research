# -*- coding: utf-8 -*-
"""
动漫谷子经济行业调研 —— 市场大盘与品类结构交互分析看板

课程：数据分析与可视化（2026—2027 学年第一学期 个人项目）
题目：动漫谷子经济行业调研——基于公开报告与电商数据的市场大盘与品类结构分析
作者：金尚美    学号：42513102

功能模块（对应开题报告「表 3-1 系统功能模块设计」）：
    市场大盘：谷子经济市场规模时序、增速与预测
    品类结构：各品类销量/成交占比，刻画"吧唧独大"结构
    价格分布：各品类价格带、国谷与日谷价格差异
    格局对比：国谷/日谷销量与交易额对比、关联性检验、供给侧信号
    自助筛选：侧边栏条件联动刷新全部图表，口径标注完整

数据：
    主数据     data/clean_goods.csv      真实采集并清洗后的商品数据（字段见 FIELD_DICT）
    原始数据   data/raw_goods.csv        采集脚本产出的原始记录；更新后自动重新清洗
    示例数据   data/clean_goods_demo.csv  首次运行自动生成，固定随机种子，仅用于跑通流程
    报告数据   已整理为下方常量，来源见「数据与口径」页

运行：streamlit run my-app.py
"""

import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

from assets_inline import ASSETS as _ASSETS


def _inline(html: str) -> str:
    """把 /app/static/*.png 引用换成内联 data URI。

    Streamlit Community Cloud 上 `/app/static/` 静态路由不可靠（常 404），
    内联后与部署环境无关。素材由 scripts/build_assets.py 生成。
    """
    for _name, _uri in _ASSETS.items():
        html = html.replace(f"/app/static/{_name}.png", _uri)
    return html


# 全局默认配色：粉紫系，未单独指定颜色的图表沿用此序列
px.defaults.template = "plotly_white"
px.defaults.color_discrete_sequence = [
    "#D65C90", "#F2A0C0", "#9B6BE8", "#F2C14E",
    "#8FA8C8", "#7FCBB9", "#E8836B", "#C4B7E8",
]

# ----------------------------------------------------------------------------
# 0. 页面与路径配置
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="谷子经济市场大盘与品类结构看板",
    page_icon="🎴",
    layout="wide",
)

APP_DIR = Path(__file__).resolve().parent

# ----------------------------------------------------------------------------
# 0.1 视觉主题（CSS 注入）
#     浅色渐变底 + 卡片化图表 + 胶囊页签 + 渐变标题栏，避免纯白页面的单薄感。
#     只改观感，不改任何数据与口径。
# ----------------------------------------------------------------------------
st.markdown(
    _inline(
        """
    <style>
    :root{
      --ink:#2A1B24;
      --ink-soft:#6B5563;
      --brand:#EC6A9C;
      --brand2:#9B6BE8;
      --line:rgba(236,106,156,.16);
      --shadow:0 6px 24px rgba(180,60,110,.10);
    }

    /* 背景：粉紫柔光斑 + 竖向粉白渐变，固定不随滚动 */
    [data-testid="stAppViewContainer"]{
      background:
        radial-gradient(1100px 560px at 6% -6%, rgba(236,106,156,.20), transparent 62%),
        radial-gradient(950px 520px at 96% 0%, rgba(255,179,208,.24), transparent 58%),
        radial-gradient(900px 600px at 50% 108%, rgba(155,107,232,.12), transparent 62%),
        linear-gradient(180deg,#FFF8FC 0%,#FFF1F8 46%,#F8F4FF 100%);
      background-attachment:fixed;
    }
    [data-testid="stHeader"]{
      background:rgba(255,255,255,.55);
      backdrop-filter:blur(10px);
    }
    .block-container{padding-top:2.2rem; padding-bottom:3rem; max-width:1500px;}

    /* 标题层级 */
    h1,h2,h3,h4,h5{color:var(--ink); letter-spacing:-.01em;}
    h4{font-size:1.06rem; position:relative; padding-left:13px; margin-top:.4rem;}
    h4::before{
      content:""; position:absolute; left:0; top:50%; transform:translateY(-50%);
      width:4px; height:17px; border-radius:2px;
      background:linear-gradient(180deg,#EC6A9C,#9B6BE8);
    }
    [data-testid="stCaptionContainer"] p{color:#7C86A0; font-size:.80rem;}

    /* 顶部英雄区 */
    .hero{
      position:relative; border-radius:22px; padding:26px 250px 26px 30px; margin:2px 0 18px;
      min-height:212px; display:flex; flex-direction:column; justify-content:center;
      background:linear-gradient(118deg,#9E2A63 0%,#D94C86 40%,#F077A9 68%,#FFB0CE 100%);
      box-shadow:0 16px 40px rgba(180,50,105,.26);
      color:#fff; overflow:hidden;
    }
    .hero::after{
      content:""; position:absolute; right:-70px; top:-80px; width:290px; height:290px; border-radius:50%;
      background:radial-gradient(circle,rgba(255,255,255,.34),transparent 66%);
    }
    .hero::before{
      content:""; position:absolute; left:0; bottom:0; width:100%; height:100%;
      background-image:url("/app/static/chara_dots.png");
      background-repeat:no-repeat; background-position:right -30px bottom -60px; background-size:340px;
      opacity:.16; pointer-events:none;
    }
    .hero > *{position:relative; z-index:2;}
    .hero-chara{
      position:absolute; right:14px; bottom:-6px; height:208px; width:auto; z-index:3;
      filter:drop-shadow(0 10px 18px rgba(120,30,70,.30));
      animation:floaty 5.5s ease-in-out infinite;
    }
    @keyframes floaty{
      0%,100%{transform:translateY(0) rotate(-1deg);}
      50%{transform:translateY(-9px) rotate(1deg);}
    }
    .hero-kicker{font-size:11.5px; letter-spacing:.2em; text-transform:uppercase; opacity:.8;}
    .hero h1{margin:9px 0 7px; font-size:33px; font-weight:800; color:#fff; line-height:1.25;}
    .hero p{margin:0; font-size:14.5px; opacity:.93; max-width:900px;}
    .hero-tags{margin-top:15px; display:flex; gap:8px; flex-wrap:wrap; position:relative; z-index:2;}
    .hero-tags span{
      background:rgba(255,255,255,.16); border:1px solid rgba(255,255,255,.30);
      padding:4px 13px; border-radius:999px; font-size:12.5px; backdrop-filter:blur(4px);
    }

    /* KPI 卡片 */
    [data-testid="stMetric"]{
      position:relative; overflow:hidden;
      background:linear-gradient(165deg,#FFFFFF 0%,#FFF9FC 100%);
      border:1px solid var(--line); border-radius:16px;
      padding:16px 18px 14px; box-shadow:var(--shadow);
    }
    [data-testid="stMetric"]::before{
      content:""; position:absolute; left:0; top:0; width:100%; height:3px;
      background:linear-gradient(90deg,#EC6A9C,#F58AB8 50%,#9B6BE8);
    }
    [data-testid="stMetricLabel"] p{color:var(--ink-soft); font-size:.82rem; font-weight:600;}
    [data-testid="stMetricValue"]{
      font-weight:800; font-size:1.44rem; line-height:1.3;
      background:linear-gradient(90deg,#9E2A63,#EC6A9C 58%,#9B6BE8);
      -webkit-background-clip:text; -webkit-text-fill-color:transparent;
    }

    /* 胶囊页签（Streamlit 1.66 的页签是 div[data-testid="stTab"]，不是 baseweb button） */
    [data-testid="stTabs"] [role="tablist"]{
      gap:6px; flex-wrap:wrap;
      background:rgba(255,255,255,.86); padding:6px; border-radius:14px;
      border:1px solid var(--line); border-bottom:1px solid var(--line) !important;
      box-shadow:0 3px 16px rgba(180,60,110,.07);
    }
    [data-testid="stTab"]{
      height:38px; border-radius:10px; padding:0 15px !important;
      color:var(--ink-soft) !important; font-weight:600;
      display:flex; align-items:center; border-bottom:none !important;
      transition:all .16s ease;
    }
    [data-testid="stTab"]::after{display:none !important;}
    [data-testid="stTab"] p{font-weight:600; font-size:.92rem;}
    [data-testid="stTab"]:hover{background:rgba(236,106,156,.09);}
    [data-testid="stTab"][aria-selected="true"]{
      background:linear-gradient(135deg,#D94C86,#EC6A9C 52%,#A66BEA);
      box-shadow:0 4px 14px rgba(236,106,156,.38);
    }
    [data-testid="stTab"][aria-selected="true"] p,
    [data-testid="stTab"][aria-selected="true"] span,
    [data-testid="stTab"][aria-selected="true"] div{color:#fff !important;}

    /* 选中页签下方的小彩条（接管 Streamlit 自带 indicator） */
    [data-testid="stTab"] .react-aria-SelectionIndicator{
      left:22% !important; right:auto !important; width:56% !important;
      bottom:-3px !important; height:3px !important;
      border-radius:999px !important;
      background:linear-gradient(90deg,#FFB8D4,#EC6A9C 50%,#9B6BE8) !important;
      box-shadow:0 2px 7px rgba(236,106,156,.45);
      transition:background-color .2s, translate .2s, width .2s;
    }

    /* 页签文字前的小图标 */
    [data-testid="stTab"] p::before{
      content:""; display:inline-block; width:17px; height:17px;
      margin-right:6px; vertical-align:-3.5px;
      background-position:center; background-size:contain; background-repeat:no-repeat;
    }
    [data-testid="stTab"]:nth-child(1) p::before{background-image:url("/app/static/tab_ic_1_market.png");}
    [data-testid="stTab"]:nth-child(2) p::before{background-image:url("/app/static/tab_ic_2_category.png");}
    [data-testid="stTab"]:nth-child(3) p::before{background-image:url("/app/static/tab_ic_3_price.png");}
    [data-testid="stTab"]:nth-child(4) p::before{background-image:url("/app/static/tab_ic_4_compare.png");}
    [data-testid="stTab"]:nth-child(5) p::before{background-image:url("/app/static/tab_ic_5_shop.png");}
    [data-testid="stTab"]:nth-child(6) p::before{background-image:url("/app/static/tab_ic_6_channel.png");}
    [data-testid="stTab"]:nth-child(7) p::before{background-image:url("/app/static/tab_ic_5_chat.png");}
    [data-testid="stTab"]:nth-child(8) p::before{background-image:url("/app/static/tab_ic_7_field.png");}
    [data-testid="stTab"]:nth-child(9) p::before{background-image:url("/app/static/tab_ic_8_sales.png");}
    /* 选中态：图标落到白色小圆徽章上，压在胶囊上依然清楚 */
    [data-testid="stTab"][aria-selected="true"] p::before{
      background-color:#fff; background-size:86% 86%;
      border-radius:999px;
      box-shadow:0 1px 4px rgba(120,20,60,.20);
    }
    /* 页内子页签（如 M1 里的三家机构）不加图标 */
    [data-testid="stTabPanel"] [data-testid="stTab"] p::before{content:none !important; background-image:none !important;}

    /* 页签上方的可爱装饰贴纸带 */
    .tab-deco{
      display:flex; justify-content:center; align-items:flex-end;
      margin:0 0 -10px; pointer-events:none;
    }
    .tab-deco img{
      width:min(660px, 76%); height:auto; opacity:.96;
      filter:drop-shadow(0 5px 10px rgba(200,90,140,.18));
      animation:decoFloat 5.5s ease-in-out infinite;
    }
    @keyframes decoFloat{
      0%,100%{transform:translateY(0);}
      50%{transform:translateY(-4px);}
    }

    /* 图表卡片 */
    [data-testid="stPlotlyChart"]{
      background:#fff; border-radius:16px; padding:10px 10px 4px;
      border:1px solid var(--line); box-shadow:var(--shadow);
    }

    /* 表格卡片 */
    [data-testid="stDataFrame"]{
      background:#fff; border-radius:14px; padding:6px;
      border:1px solid var(--line); box-shadow:var(--shadow);
    }

    /* 提示框 */
    [data-testid="stAlert"]{
      border-radius:14px; border:none; padding:14px 18px;
      box-shadow:0 3px 16px rgba(180,60,110,.08);
    }

    /* 折叠面板 */
    [data-testid="stExpander"]{
      border:1px solid var(--line) !important; border-radius:14px !important;
      background:#fff; box-shadow:0 3px 16px rgba(180,60,110,.06); overflow:hidden;
    }

    /* 侧边栏 */
    [data-testid="stSidebar"]{
      background:linear-gradient(180deg,#FFFFFF 0%,#FFF6FA 55%,#F8F3FF 100%);
      border-right:1px solid var(--line);
    }
    [data-testid="stSidebar"] h2{font-size:1.05rem;}
    .side-chara{
      display:block; width:100%; max-width:178px; margin:16px auto 4px;
      filter:drop-shadow(0 8px 16px rgba(180,60,110,.20));
      animation:floaty 6.5s ease-in-out infinite;
    }

    /* 按钮 */
    .stButton > button, .stDownloadButton > button{
      border-radius:10px; border:1px solid var(--line); font-weight:600;
      transition:all .16s ease;
    }
    .stButton > button:hover{
      border-color:rgba(236,106,156,.48); box-shadow:0 4px 14px rgba(236,106,156,.22);
      transform:translateY(-1px);
    }

    /* 滚动条 */
    ::-webkit-scrollbar{width:9px; height:9px;}
    ::-webkit-scrollbar-thumb{background:rgba(236,106,156,.30); border-radius:8px;}
    ::-webkit-scrollbar-thumb:hover{background:rgba(236,106,156,.48);}
    ::-webkit-scrollbar-track{background:transparent;}

    /* 窄屏隐藏角色，避免压住文字 */
    @media (max-width:1280px){
      .hero{padding-right:30px;}
      .hero-chara{display:none;}
    }
    </style>
    """
    ),
    unsafe_allow_html=True,
)
DATA_DIR = APP_DIR / "data"
CLEAN_FILE = DATA_DIR / "clean_goods.csv"
DEMO_FILE = DATA_DIR / "clean_goods_demo.csv"
RAW_FILE = DATA_DIR / "raw_goods.csv"
BILI_FILE = DATA_DIR / "bili_goods.csv"
JP_FILE = DATA_DIR / "jp_official_goods.csv"
QIANDAO_FILE = DATA_DIR / "qiandao_goods.csv"

# 关键字段：任一为空即剔除；数值字段统一转数值
KEY_COLS = ["品类", "价格", "销量", "IP来源"]
SHOW_COLS = ["商品名称", "品类", "价格", "销量", "IP来源", "平台", "采集日期"]
# 价格下限（元/件）：低于此视为电子文件、单件引流或异常报价，不纳入结构统计
PRICE_FLOOR = 0.3

# 定制印刷类商品（来图定制、自印、DIY、打印等）非正版流通品，价格与正版不可比，统一剔除
CUSTOM_PATTERN = "定制|定做|订做|来图|自印|自制|代打|DIY|diy|打印|素材包|电子版|模板"

# 研究范围：只看吧唧 / 纸制品 / 亚克力 / 毛绒 / 手办 五类实物周边
# 卡牌（トレカ / 收藏卡 / 卡包）属集换式卡牌，不属于动漫周边谷子，整体排除
CATEGORY_EXCLUDE = ["卡牌"]

FIELD_DICT = pd.DataFrame(
    [
        ("商品名称", "文本", "标识与记录核对"),
        ("品类", "分类", "品类结构分析核心变量"),
        ("价格", "数值（元/件）", "价格分布核心变量"),
        ("销量", "数值（件）", "结构占比参照；采集页以付款人数为代理"),
        ("IP来源", "分类（国谷/日谷/其他IP/未知）", "国谷与日谷格局分析；其他IP 指美漫/韩游/潮玩等非国非日版权方"),
        ("IP授权", "文本（B站专用）", "会员购详情页登记的 IP 授权名，判定 IP 归属的主要依据"),
        ("平台", "文本", "渠道对照"),
        ("店铺", "文本", "采集卡片上的店铺名；用于识别品牌直营与授权经销渠道"),
        ("店铺类型", "分类（旗舰店/官方店/专卖店/专营店/其他店铺/未知）",
         "品牌店铺与个人店铺分开看；官方渠道（B站、千岛、日本官方）记为官方店"),
        ("采集日期", "日期", "数据时效标注"),
        ("链接", "文本（采集辅助）", "商品详情溯源，不参与统计"),
        ("关键词", "文本（采集辅助）", "检索词溯源，不参与统计"),
        ("想要人数", "数值（人，B站/千岛）", "官方渠道与社区热度代理，不参与销量与成交额统计"),
        ("浏览数", "数值（次，千岛专用）", "千岛图鉴页浏览量，仅作热度参照"),
        ("出品公司", "文本（千岛专用）", "品牌/厂商溯源，用于区分授权方与同人"),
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
DERIVED_MARKET = pd.DataFrame({"年份": [2016, 2023], "规模_亿元": [53, 1024]})
DERIVED_CAGR = (
    DERIVED_MARKET["规模_亿元"].iloc[1] / DERIVED_MARKET["规模_亿元"].iloc[0]
) ** (1 / 7) - 1

# 品类结构报告口径：《2025闲鱼谷子趋势报告》2025Q1 成交额占比
CATEGORY_YUYU = pd.DataFrame(
    {
        "品类": ["吧唧（徽章）", "纸制品", "亚克力制品", "其他"],
        "占比_%": [64.0, 19.0, 12.0, 5.0],
        "来源": ["《2025闲鱼谷子趋势报告》，2025Q1"] * 4,
    }
)

# 纸制品内部结构：同报告 2025Q1 成交占比，箭头为环比 2024 年变化方向
PAPER_DETAIL = pd.DataFrame(
    {
        "细分": ["拍立得", "色纸", "明信片", "透卡", "相卡", "镭射票"],
        "占比_%": [27.0, 20.0, 18.0, 16.0, 12.0, 7.0],
        "变化": ["—", "上升", "上升", "上升", "上升", "—"],
    }
)

# 人群与消费频次：同报告
YUYU_AUDIENCE = pd.DataFrame(
    {
        "指标": [
            "女性消费者占比（2023 → 2025Q1）",
            "月均吃谷次数",
            "单次消费金额",
            "月均吃谷人数同比",
            "主力人群",
        ],
        "数值": ["67% → 71% → 78%", "2.9 次", "超 100 元", "+97.2%", "00 后与 05 后并列"],
        "来源": ["《2025闲鱼谷子趋势报告》"] * 5,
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
# 品类: (销量权重, 价格下界, 价格上界) —— 仅用于示例数据生成
CATEGORY_PROFILE = {
    "吧唧（徽章）": (0.44, 12, 68),
    "纸制品": (0.18, 5, 35),
    "亚克力制品": (0.14, 18, 88),
    "卡牌": (0.12, 8, 55),
    "毛绒": (0.07, 45, 220),
    "手办": (0.05, 120, 680),
}

# ---------------------------------------------------------------------------
# 标题归并规则：品类、IP 来源（规则内联，口径与采集脚本一致）
# ---------------------------------------------------------------------------
# 品类规则：按优先级从上到下匹配，先命中先归类。
CATEGORY_RULES: list[tuple[str, list[str]]] = [
    ("手办", ["手办", "模型", "figure", "雕像", "拼装", "gk", "景品", "黏土人", "粘土人", "盒蛋"]),
    ("毛绒", ["毛绒", "玩偶", "公仔", "棉花娃娃", "抱枕", "团子", "布偶", "挂件玩偶", "毛绒挂件", "娃包"]),
    ("卡牌", ["卡牌", "小卡", "卡册", "卡套", "收藏卡", "抽卡", "集卡", "卡包", "拍立得卡"]),
    ("吧唧（徽章）", ["吧唧", "徽章", "胸针", "pin", "吧跡", "吧唧徽章"]),
    ("纸制品", ["色纸", "明信片", "书签", "海报", "信笺", "信纸", "贴纸", "拍立得", "手账", "纸卡", "方卡", "镭射票", "票根"]),
    ("亚克力制品", ["亚克力", "立牌", "挂件", "钥匙扣", "钥匙圈", "滴胶", "砖", "透卡", "亚克力砖", "挂饰", "徽章框", "吧唧托"]),
]
OTHER_CATEGORY = "其他"

# 国产 IP 名单（子串匹配）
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
    # 2025—2026 年常见国产 IP 与原创圈层
    "十日终焉", "大唐怪奇笔记", "人鱼陷落", "燕云十六声", "尹佳蓝", "情蛊",
    "全职高手", "斗罗大陆", "斗破苍穹", "吞噬星空", "凡人修仙传", "沧元图",
    "斩神", "默读", "破云", "撒野", "某某", "全球高考", "将进酒", "山河令",
    "国拟", "ch国拟", "原创",
    # 网文/漫画改编与国产原创 IP
    "洛天依", "vsinger", "欲言难止", "敖敖待捕", "恶之环", "冬隐归路",
    "白色闪电", "超自然行动", "伪装学渣", "天官赐福", "残次品", "薄雾",
    "鸣潮", "诟病", "恋与深空", "时空中的绘旅人", "镇魂", "某某",
    # 详情页 IP 授权名（B站会员购 ipRightName）常见值
    "重返未来", "战双帕弥什", "终末地", "师兄啊师兄", "原神", "绝区零",
    # 授权名实测补充（2026-12 重采）
    "盗墓笔记", "黑神话", "洛克王国", "苏丹的游戏", "从万米高空降临",
    "碧蓝航线", "少女前线", "明日方舟", "鸣潮", "时光代理人",
    # 第三批：会员购详情页授权名逐条核对后补入
    "代号鸢", "流萤", "幸存者偏差", "蓝色星原", "二重螺旋", "影之刃零",
    "异环", "特聘要员", "凸变英雄", "诡秘之主", "牧神记", "龙族",
    "鬓边不是海棠红", "二哈和他的白猫师尊", "朝俞", "laser", "manta",
    "忘川风华录", "国家宝藏", "如果历史是一群喵", "大闹天宫", "浪浪山小妖怪",
    "雀魂", "小潮院长", "小潮team", "弟伍人咯", "泡泡玛特", "labubu",
    "拉布布", "dimoo", "skullpanda", "bilibili", "哔哩哔哩", "幻星集",
    "交错战线", "三角洲行动", "放学等我", "猫耳fm", "猛兽派对", "partyanimals",
    # 第四批：淘宝未知逐条核对（网文/国漫/国游）
    "将门毒后", "三体", "剑网三", "剑侠情缘", "杀破狼", "云深不知梦", "红小豆",
    "奇喵君", "哈小浪", "叶罗丽", "阅文",
]

# 进口（日谷）IP 名单（子串匹配）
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
    # 2025—2026 年高频日系 IP
    "孤独摇滚", "女神异闻录", "persona", "福音战士", "eva", "明日香", "绫波",
    "吊带袜天使", "青春猪头少年", "樱岛麻衣", "从零开始", "re:zero", "蕾姆", "拉姆",
    "紫罗兰永恒花园", "薇尔莉特", "干物妹", "小埋", "死亡笔记", "夜神月",
    "约会大作战", "狂三", "莉可丽丝", "千束", "泷奈", "东方project", "东方",
    "魔女之旅", "伊蕾娜", "元气少女缘结神", "奈奈生", "恋语轻唱",
    "某科学的超电磁炮", "御坂美琴", "赛马娘", "fate", "saber",
    "灌篮高手", "数码宝贝", "宝可梦", "pokemon", "星之卡比", "卡比",
    "吉卜力", "龙猫", "千与千寻", "奥特曼", "假面骑士", "光之美少女",
    "蓝精灵", "美少女战士", "圣斗士", "高达", "gundam", "机动战士",
    # 补充：日系新番、老番与作品全名
    "蔚蓝档案", "blue archive", "石纪元", "蜡笔小新", "darling in the franxx",
    "darling", "死神", "bleach", "游戏王", "乱马", "福星小子", "clamp",
    "xxxholic", "翼年代记", "月姬", "空之境界", "虫师", "超时空要塞",
    "装甲骑兵", "银英", "银河英雄传说", "攻克机动队", "攻壳机动队",
    "free", "男子游泳部", "弦音", "棒球大联盟", "足球小将", "飚速宅男",
    # 第三轮：长尾高销 IP
    "jojo", "jojo的奇妙冒险", "奇妙冒险", "尼尔", "automata", "未闻花名",
    "弹丸论破", "鲁路修", "叛逆的鲁路修", "code geass", "舞冰的祈愿",
    "金牌得主", "muse dash", "hololive", "virtuareal", "坂本日常",
    "sakamoto days", "防风少年", "药屋少女", "无职转生", "转生史莱姆",
    "利姆鲁", "overlord", "骨王", "胆大党", "电锯人", "恶魔人",
    # 详情页 IP 授权名（B站会员购 ipRightName）常见值
    "世界计划", "プロセカ", "pjsk", "缤纷舞台", "bang dream", "梦想协奏曲",
    "少女乐团派对", "三丽鸥", "sanrio", "lovelive", "lovelive!",
    # 授权名实测补充（2026-12 重采）
    "超时空辉夜姬", "跃动青春", "四月是你的谎言", "灵能百分百", "防风铃",
    "轻音少女", "游戏人生", "中二病", "百日战纪", "公主连结", "薰香花朵",
    "更衣人偶", "偶像大师", "不时用俄语", "英雄传说", "地缚少年花子君",
    "五等分", "hunter", "妮姬", "边狱巴士", "学园偶像", "圣斗士星矢",
    # 第三批：会员购详情页授权名逐条核对后补入
    "命运石之门", "守护甜心", "少女乐队的呐喊", "光死去的夏天", "尖帽子的魔法工坊",
    "我心里危险的东西", "心跳文艺部", "以死亡游戏为生", "迷宫饭",
    "我的青春恋爱物语", "蓝色禁区", "black souls", "野良神", "桃源暗鬼",
    "恋爱无法用双子除尽", "物理魔法使马修", "paradox live", "欢迎光临樱兰高校",
    "加油！中村同学", "nijisanji", "魔物娘", "齐木楠雄", "龙王的工作",
    "出包王女", "剑风传奇", "伊苏", "天使☆嚣嚣", "妖精的尾巴", "水果篮子",
    "梦想成为魔法少女", "犬夜叉", "我的女神", "罪恶王冠", "魔法少女奈叶",
    "艾尔登法环", "宇宙机器人", "怪物猎人", "拳皇", "拓麻歌子", "clannad",
    "86-", "尖帽子", "甘城猫猫", "猫羽雫", "魔法少女的魔女审判",
    "偶像活动", "废渊战鬼", "记忆管理局", "来自深渊", "与你相恋",
    "炼金工房", "莱莎", "nachoneko", "甘城", "重音", "teto", "刃牙",
    "角落生物", "sumikko", "主播女孩", "我们不可能成为恋人",
    # 第四批：淘宝未知逐条核对（日系与游戏 IP）
    "全职猎人", "西索", "超级赛亚人", "水伊布", "伊布", "山田",
    # 第五批：千岛图鉴 IP 名补入（vtuber／乙女／老番合集）
    "彩虹社", "idolish7", "girls band cry", "催眠麦克风", "怪兽8号",
    "美妙天堂", "美妙频道", "美妙旋律", "魔鬼恋人", "金鱼坡上行", "守护甜心",
]

# 非国非日的其他 IP（美漫、韩游、海外潮玩等）：单列，避免污染国谷/日谷价格
OVERSEAS_IPS: list[str] = [
    "漫威", "marvel", "detective comics", "星球大战", "star wars",
    "我的世界", "minecraft", "彩虹六号", "刺客信条", "assassin", "双人成行",
    "英雄联盟", "league of legends", "无畏契约", "valorant", "胜利女神",
    "我独自升级", "solo leveling", "米塔", "miside", "小马宝莉",
    "my little pony", "海绵宝宝", "变形金刚", "迪士尼", "disney",
    "线条小狗", "riize", "五月天", "暹罗猫小豆泥", "奇异贤伴",
    "神奇数字马戏团", "sally face", "pingu", "空洞骑士", "赛博朋克",
    "deepseek", "周深", "波兰球",
]

# 非谷子商品：用「谷子/吧唧」等关键词搜出来的收纳、痛包、服饰、宠物用品、耗材等杂货。
# 这类没有 IP 授权，价格带也与谷子不同，采集后直接剔除，保证样本口径干净。
# 注意只收「强特征」词：像「书包 / 保护套 / 帽子」会出现在真谷子标题里（如"吧唧送保护套"），不做剔除依据。
NON_GOODS_PATTERN = (
    "痛包|痛层|扎板|斜挎|双肩包|单肩包|邮差包|托特包|帆布包|娃包|笔袋|背包"
    "|收纳盒|收纳架|收纳包|收纳袋|展示架|展示盒|展示柜|置物架|置物盒|防尘罩|抽屉"
    "|自封袋|密封袋|保护袋|开窗袋|包装袋|谷美架"
    "|围巾|手套|毛毯|盖毯|靠枕|坐垫|猫窝|宠物"
    "|车模|合金模型|雨伞|空白|签绘板|签名板|马克笔|画纸|卡纸"
    # 联名快消品：IP 联名的食品饮料与日化被「XX 联名」关键词带进来，不是谷子
    "|酸奶|牛奶|饮料|矿泉水|气泡水|奶茶|咖啡|茶包|零食|食品|饼干|巧克力|糖果|雪糕|冰淇淋"
    "|洗发|沐浴|洗衣|纸巾|湿巾|口罩|驱蚊|牙膏|牙刷|面膜|香水|口红|护肤|护手霜"
    # 联名文具与家居日用：日历、本子、冰箱贴、灯具、香氛、杯垫等，属日用品不属谷子
    "|台历|日历|周历|月历|手撕历|打卡历|笔记本|记事本|日记本|活页本|装订本|本子"
    "|冰箱贴|磁性贴|小夜灯|夜灯|香薰|香氛|杯垫|毛巾|擦手巾|手帕|浴巾"
    "|领带夹|袖扣|腕表|手表|冲锋衣|外套|卫衣|T恤|连衣裙|袜子|帆布袋"
)

# 品牌自营周边（潮玩/餐饮/药企吉祥物等）：有品牌授权但不是动漫 IP 谷子，
# 单价与销量量级都远高于谷子（如名创优品盲盒单条成交额可达百万），留在样本里会扭曲结构，直接剔除。
NON_ANIME_BRAND_PATTERN = (
    "名创优品|miniso|哈药|蜜雪冰城|雪王|泡泡玛特|labubu|拉布布|dimoo|skullpanda"
    "|野兽派|星巴克|瑞幸|麦当劳|肯德基|三丽鸥杂货"
)

PLATFORMS = ["淘宝", "天猫", "闲鱼", "哔哩哔哩会员购"]
# 图表展示用的平台顺序（与数据里的「平台」取值一致）
PLATFORM_ORDER = ["淘宝", "天猫", "B站会员购", "千岛", "日本官方"]
COLOR_ACTUAL, COLOR_FORECAST = "#D65C90", "#F2C2D6"


def _lower(text: str) -> str:
    return (text or "").strip().lower()


def classify_category(title: str) -> str:
    """按关键词优先级归并品类；未命中返回「其他」。"""
    t = _lower(title)
    for category, keywords in CATEGORY_RULES:
        for kw in keywords:
            if kw.lower() in t:
                return category
    return OTHER_CATEGORY


def classify_ip(title: str) -> str:
    """判定国谷 / 日谷 / 其他IP；名单均未命中返回「未知」。"""
    t = _lower(title)
    for kw in DOMESTIC_IPS:
        if kw.lower() in t:
            return "国谷"
    for kw in IMPORT_IPS:
        if kw.lower() in t:
            return "日谷"
    for kw in OVERSEAS_IPS:
        if kw.lower() in t:
            return "其他IP"
    return "未知"


def is_non_goods(names) -> pd.Series:
    """标记非谷子商品（收纳/痛包/服饰/耗材/品牌潮玩自营等），用于清洗时剔除。"""
    s = names.astype(str)
    return s.str.contains(NON_GOODS_PATTERN, regex=True, na=False) | s.str.contains(
        NON_ANIME_BRAND_PATTERN, regex=True, na=False
    )


def _make_demo_goods(n: int = 240, seed: int = 42) -> pd.DataFrame:
    """生成固定随机种子的示例商品数据，用于在真实采集完成前跑通看板流程。"""
    rng = np.random.default_rng(seed)

    names = list(CATEGORY_PROFILE)
    weights = np.array([v[0] for v in CATEGORY_PROFILE.values()], dtype=float)
    weights = weights / weights.sum()
    cats = rng.choice(names, size=n, p=weights)

    lo = np.array([CATEGORY_PROFILE[c][1] for c in cats], dtype=float)
    hi = np.array([CATEGORY_PROFILE[c][2] for c in cats], dtype=float)
    # 对数正态分布放大长尾，贴合谷子"低价高频 + 少量高价"的价格形态
    mu = np.log((lo + hi) / 2)
    price = np.clip(rng.lognormal(mu, 0.45), lo, hi)

    is_domestic = rng.random(n) < 0.57  # 样本内国谷商品数略占多数
    # 日谷同品类价格整体略高，贴合报告的价格差异描述
    price = np.where(is_domestic, price, price * 1.12)

    ip = np.where(
        is_domestic,
        rng.choice(DOMESTIC_IPS, size=n),
        rng.choice(IMPORT_IPS, size=n),
    )
    sales = np.maximum(1, rng.gamma(1.6, 60, size=n).astype(int))

    return pd.DataFrame(
        {
            "商品名称": [f"{i} {c} 周边" for i, c in zip(ip, cats)],
            "品类": cats,
            "价格": np.round(price, 1),
            "销量": sales,
            "IP来源": np.where(is_domestic, "国谷", "日谷"),
            "平台": rng.choice(PLATFORMS, size=n),
            "采集日期": "2026-11-20",
        }
    )


_NUM_UNIT_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(万|千|k|K)?")


def _parse_number(value) -> float:
    """把价格/销量文本解析为数值，支持「1.2万」「3k」与区间价取首个数值；失败返回 NaN。"""
    if value is None:
        return np.nan
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in ("nan", "none", "-", "—"):
        return np.nan
    match = _NUM_UNIT_RE.search(text)
    if not match:
        return np.nan
    num = float(match.group(1))
    unit = match.group(2)
    if unit == "万":
        num *= 10000
    elif unit in ("千", "k", "K"):
        num *= 1000
    return num


_PRICE_RE = re.compile(r"[￥¥]\s*([0-9]+)(?:\s*\.\s*([0-9]+))?")


def parse_price(text) -> float | None:
    """从卡片文本提取主价格（首个 ¥/￥ 数值）；解析失败返回 None。"""
    if text is None:
        return None
    match = _PRICE_RE.search(str(text))  # 整数与小数分组匹配，避免并入紧随的销量数字
    if not match:
        return None
    try:
        price = float(match.group(1))
        if match.group(2):
            price += int(match.group(2)) / (10 ** len(match.group(2)))
        return round(price, 2)
    except ValueError:
        return None


def classify_shop(shop) -> str:
    """按店铺名归类：旗舰店 / 专卖店 / 专营店 / 官方店 / 其他店铺 / 未知。

    旗舰店与官方店由品牌方或授权方直营，价格更接近官方定价，也基本不出现来图定制。
    """
    s = "" if shop is None or (isinstance(shop, float) and np.isnan(shop)) else str(shop).strip()
    if not s or s.lower() in ("nan", "none"):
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


BRAND_SHOP_TYPES = ["旗舰店", "官方店", "专卖店", "专营店"]


def _normalize_goods(df: pd.DataFrame) -> pd.DataFrame:
    """统一数值类型、剔除关键字段缺失记录、去除分类字段首尾空格。"""
    df = df.copy()
    for col in ("品类", "IP来源", "平台"):
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().replace("", np.nan)
    for col in ("价格", "销量"):
        if col in df.columns:
            df[col] = df[col].map(_parse_number)
    need = [c for c in KEY_COLS if c in df.columns]
    if need:
        df = df.dropna(subset=need)
    if "价格" in df.columns:
        df = df[df["价格"] >= PRICE_FLOOR]
    # 剔除定制印刷类（来图定制 / 自印 / DIY / 打印等），避免其低价拉低正版价格分布
    if "商品名称" in df.columns and not df.empty:
        keep = ~df["商品名称"].astype(str).str.contains(CUSTOM_PATTERN, na=False, regex=True)
        keep &= ~is_non_goods(df["商品名称"])  # 痛包/收纳/服饰等非谷子商品
        if keep.sum() > 0:  # 极端情况下若全被判为定制，则保留原数据，保证看板可用
            df = df[keep]
    if "销量" in df.columns:
        df["销量"] = df["销量"].clip(lower=0).round().astype(int)
    # 店铺维度：有店铺名就重算类型，缺店铺名（早期样本）统一记「未知」
    if "店铺" in df.columns:
        df["店铺"] = df["店铺"].fillna("").astype(str).str.strip()
    if "店铺" in df.columns and not df.empty:
        _has = df["店铺"] != ""
        df["店铺类型"] = "未知"
        df.loc[_has, "店铺类型"] = df.loc[_has, "店铺"].map(classify_shop)
    elif "店铺类型" in df.columns:
        df["店铺类型"] = df["店铺类型"].fillna("未知").astype(str).replace("", "未知")
    if "店铺" in df.columns:
        df.loc[~df["平台"].astype(str).isin(["淘宝", "天猫"]), "店铺"] = df.loc[
            ~df["平台"].astype(str).isin(["淘宝", "天猫"]), "店铺"
        ].replace("", "官方渠道")
    return df.reset_index(drop=True)


def _save_csv(df: pd.DataFrame, path: Path) -> None:
    """落盘清洗/示例数据；写入失败不影响本次运行。"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False, encoding="utf-8-sig")
    except OSError:
        pass


def _read_csv_safe(path: Path) -> pd.DataFrame:
    """读取 CSV，编码异常、空文件或损坏时返回空 DataFrame，避免整页崩溃。"""
    try:
        return pd.read_csv(path, encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, pd.errors.EmptyDataError, ValueError):
        return pd.DataFrame()


def _raw_is_newer() -> bool:
    """原始采集文件存在且比清洗文件新（或清洗文件缺失）时，需要重新清洗。"""
    if not RAW_FILE.exists():
        return False
    if not CLEAN_FILE.exists():
        return True
    return RAW_FILE.stat().st_mtime > CLEAN_FILE.stat().st_mtime


def load_goods() -> tuple[pd.DataFrame, str]:
    """返回（商品数据, 数据来源说明）。优先真实清洗数据；raw 更新时自动重洗；最后回退示例数据。"""
    # clean 存在且没有被更新的 raw 覆盖时，直接用清洗结果
    if CLEAN_FILE.exists() and not _raw_is_newer():
        cleaned = _normalize_goods(_read_csv_safe(CLEAN_FILE))
        if not cleaned.empty:
            return cleaned, f"真实清洗数据：{CLEAN_FILE.name}"

    if RAW_FILE.exists():
        cleaned = _normalize_goods(_read_csv_safe(RAW_FILE))
        if not cleaned.empty:
            _save_csv(cleaned, CLEAN_FILE)
            return cleaned, f"由 {RAW_FILE.name} 清洗生成：{CLEAN_FILE.name}"

    if DEMO_FILE.exists():
        demo = _normalize_goods(_read_csv_safe(DEMO_FILE))
        if not demo.empty:
            return demo, f"示例数据：{DEMO_FILE.name}（非真实采集）"

    demo = _make_demo_goods()
    _save_csv(demo, DEMO_FILE)
    return demo, f"示例数据：{DEMO_FILE.name}（首次运行自动生成，非真实采集）"


@st.cache_data(show_spinner=False)
def load_bili() -> pd.DataFrame:
    """读取 B 站会员购采集结果；口径为官方定价 + 想要人数，不参与主样本成交统计。"""
    if not BILI_FILE.exists():
        return pd.DataFrame()
    raw = _read_csv_safe(BILI_FILE)
    if raw.empty:
        return pd.DataFrame()

    df = raw.copy()
    for col in ("品类", "IP来源", "平台"):
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().replace("", np.nan)
    df["价格"] = df["价格"].map(_parse_number)
    df["想要人数"] = df["想要人数"].map(_parse_number) if "想要人数" in df.columns else np.nan
    df = df.dropna(subset=["品类", "价格", "IP来源"])
    # 采集脚本从会员购详情页补到了 IP 授权名（ipRightName / brandName）时，
    # 合并标题与授权名重新判定，避免只靠标题漏判。
    auth_col = next((c for c in ("IP授权", "品牌") if c in df.columns), None)
    if auth_col is not None:
        auth = df[auth_col].fillna("").astype(str)
        merged = df["商品名称"].astype(str) + " " + auth
        df["IP来源"] = merged.map(classify_ip)
    df = df[df["价格"] >= PRICE_FLOOR]  # 剔除定金链接等 0 元异常价
    df = df[~df["品类"].astype(str).isin(CATEGORY_EXCLUDE)]  # 卡牌不在研究范围
    if not df.empty and "商品名称" in df.columns:
        keep = ~df["商品名称"].astype(str).str.contains(CUSTOM_PATTERN, na=False, regex=True)
        keep &= ~is_non_goods(df["商品名称"])  # 痛包/收纳/服饰等非谷子商品
        if keep.sum() > 0:
            df = df[keep]
    return df.reset_index(drop=True)


@st.cache_data(show_spinner=False)
def load_jp() -> pd.DataFrame:
    """读取日本官方渠道定价（日元 + 折算人民币），仅作价格层级参照。"""
    if not JP_FILE.exists():
        return pd.DataFrame()
    df = _read_csv_safe(JP_FILE)
    if df.empty:
        return pd.DataFrame()
    for col in ("价格_日元", "价格_元"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    keep = [c for c in ("品类", "价格_日元") if c in df.columns]
    if keep:
        df = df.dropna(subset=keep)
    return df.reset_index(drop=True)


def merge_jp_official(df: pd.DataFrame) -> pd.DataFrame:
    """把日本官方定价按参考汇率折算后并入主表，作为与淘宝/天猫并列的平台。
    日本官方无公开成交数据，销量记 0（不计入销量与成交额），仅价格参与分析。"""
    jp = load_jp()
    if jp.empty or df is None or df.empty:
        return df
    add = pd.DataFrame(
        {
            "商品名称": jp["商品名称"].astype(str),
            "品类": jp["品类"].astype(str),
            "价格": jp["价格_元"],
            "销量": 0,
            "IP来源": "日谷",
            "平台": "日本官方",
            "店铺": "日本官方通贩站点",
            "店铺类型": "官方店",
            "采集日期": jp["采集日期"] if "采集日期" in jp.columns else "",
        }
    )
    for col in df.columns:
        if col not in add.columns:
            add[col] = np.nan
    _extra = [c for c in add.columns if c not in df.columns]
    merged = pd.concat([df, add[df.columns.tolist() + _extra]], ignore_index=True)
    merged["销量"] = pd.to_numeric(merged["销量"], errors="coerce").fillna(0).round().astype(int)
    return merged


def merge_bili_official(df: pd.DataFrame) -> pd.DataFrame:
    """把 B 站会员购官方定价并入主表，作为与淘宝/天猫/日本官方并列的平台。
    B 站无成交数据，销量记 0；其「想要人数」作为热度参考单独带出，不参与成交统计。"""
    b = load_bili()
    if b.empty or df is None or df.empty:
        return df
    add = pd.DataFrame(
        {
            "商品名称": b["商品名称"].astype(str),
            "品类": b["品类"].astype(str),
            "价格": b["价格"],
            "销量": 0,
            "IP来源": b["IP来源"].astype(str),
            "平台": "B站会员购",
            "店铺": "哔哩哔哩会员购",
            "店铺类型": "官方店",
            "想要人数": b["想要人数"] if "想要人数" in b.columns else np.nan,
            "采集日期": b["采集日期"] if "采集日期" in b.columns else "",
            "链接": b["链接"] if "链接" in b.columns else "",
        }
    )
    for col in df.columns:
        if col not in add.columns:
            add[col] = np.nan
    # 主表没有「想要人数」列时也要把它带出来，否则 B 站热度会被丢掉
    _extra = [c for c in add.columns if c not in df.columns]
    merged = pd.concat([df, add[df.columns.tolist() + _extra]], ignore_index=True)
    merged["销量"] = pd.to_numeric(merged["销量"], errors="coerce").fillna(0).round().astype(int)
    return merged


# ----------------------------------------------------------------------------
# 千岛：谷子图鉴（官方发售价 + 社区热度），作为第五个并列平台
# ----------------------------------------------------------------------------
# 千岛收录了潮玩盲盒与卡牌等非动漫谷子品类，接入时单独剔除，避免污染谷子价格带
QIANDAO_EXCLUDE_PATTERN = (
    "泡泡玛特|labubu|拉布布|dimoo|skullpanda|molly|tnt space|tntspace|hirono"
    "|搪胶|盲盒|积木|卡游|宝可梦卡|集换式|trading card"
)
# 潮玩自有 IP（无动漫作品授权），名字太短不宜进正则，按 IP 值精确剔除
QIANDAO_EXCLUDE_IPS = {
    "泡泡玛特", "Molly", "THE MONSTERS", "DORA", "右右酱",
    "LuLu罐头猪", "DUIDUIDUI怼堆堆", "谷谷咪GUGUMI",
}


@st.cache_data(show_spinner=False)
def load_qiandao() -> pd.DataFrame:
    """读取千岛谷子图鉴采集结果。

    口径：价格为品牌官方建议零售价（日元已按参考汇率折算），不是二手成交价；
    「想要人数 / 浏览数」为社区热度，销量无公开数据，统一记 0。
    """
    if not QIANDAO_FILE.exists():
        return pd.DataFrame()
    raw = _read_csv_safe(QIANDAO_FILE)
    if raw.empty:
        return pd.DataFrame()

    df = raw.copy()
    df["商品名称"] = df.get("商品名", "").astype(str).str.strip()
    df["品类"] = df.get("品类", "").astype(str).str.strip().replace("", np.nan)
    df["价格"] = pd.to_numeric(df.get("价格_元"), errors="coerce")
    # 千岛的 IP 字段是平台登记的规范 IP 名，比标题匹配更准，优先用它判定国谷/日谷
    ip_blob = (
        df.get("IP", "").fillna("").astype(str)
        + " " + df.get("角色", "").fillna("").astype(str)
        + " " + df["商品名称"]
    )
    df["IP来源"] = ip_blob.map(classify_ip)
    df["销量"] = 0
    df["平台"] = "千岛"
    df["店铺"] = "千岛图鉴"
    df["店铺类型"] = "官方店"
    df["想要人数"] = pd.to_numeric(df.get("想要人数"), errors="coerce")
    df["浏览数"] = pd.to_numeric(df.get("浏览数"), errors="coerce")
    df["出品公司"] = df.get("出品公司", "").astype(str)
    df["采集日期"] = ""

    df = df.dropna(subset=["品类", "价格"])
    df = df[df["价格"] >= PRICE_FLOOR]
    df = df[~df["品类"].astype(str).isin(CATEGORY_EXCLUDE)]
    if not df.empty:
        blob = (df["商品名称"] + " " + df["出品公司"] + " " + df.get("IP", "").fillna("").astype(str)).astype(str)
        keep = ~blob.str.contains(QIANDAO_EXCLUDE_PATTERN, na=False, regex=True, case=False)
        keep &= ~blob.str.contains(CUSTOM_PATTERN, na=False, regex=True)
        _ip_exact = df.get("IP", pd.Series([""] * len(df))).fillna("").astype(str).str.strip()
        keep &= ~_ip_exact.isin(QIANDAO_EXCLUDE_IPS)
        if keep.sum() > 0:
            df = df[keep]
    return df.reset_index(drop=True)


def merge_qiandao(df: pd.DataFrame) -> pd.DataFrame:
    """把千岛图鉴并入主表，作为与淘宝/天猫/B站/日本官方并列的第五个平台。
    千岛无公开成交数据，销量记 0；「想要人数 / 浏览数」作为社区热度单独带出。"""
    qd = load_qiandao()
    if qd.empty or df is None or df.empty:
        return df
    add = pd.DataFrame(
        {
            "商品名称": qd["商品名称"],
            "品类": qd["品类"],
            "价格": qd["价格"],
            "销量": 0,
            "IP来源": qd["IP来源"],
            "平台": "千岛",
            "店铺": "千岛图鉴",
            "店铺类型": "官方店",
            "想要人数": qd["想要人数"],
            "浏览数": qd["浏览数"],
            "出品公司": qd["出品公司"],
            "采集日期": "",
            "链接": qd["链接"] if "链接" in qd.columns else "",
        }
    )
    for col in df.columns:
        if col not in add.columns:
            add[col] = np.nan
    _extra = [c for c in add.columns if c not in df.columns]
    merged = pd.concat([df, add[df.columns.tolist() + _extra]], ignore_index=True)
    merged["销量"] = pd.to_numeric(merged["销量"], errors="coerce").fillna(0).round().astype(int)
    return merged


# ----------------------------------------------------------------------------
# 问价助手：单品级检索 + 跨平台价格对照（供 LLM 工具调用；无 Key 时降级为纯检索）
# ----------------------------------------------------------------------------
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_SEARCH_URL = "https://api.deepseek.com/v1/tools/search"
DEEPSEEK_MODEL = "deepseek-chat"

# 问句里的无信息词，抽取检索词前先剔除
_QUERY_NOISE = [
    "多少钱呀", "多少钱", "大概多少", "大概", "价格", "价位", "价钱", "报价", "贵不贵", "便宜",
    "多少", "请问", "问一下", "现在", "市场", "行情", "元左右", "左右", "一般", "怎么样",
    "这款", "这个", "那款", "值不值", "值得买", "值得", "入手", "呀", "呢", "吗",
]
_SPLIT_RE = re.compile(r"[\s,，、/|;；:：!！?？。.~～·・\-—–_]+")
_CATEGORY_WORDS = [
    "吧唧", "徽章", "纸制品", "色纸", "拍立得", "明信片", "透卡", "相卡", "镭射票",
    "亚克力", "立牌", "挂件", "卡牌", "毛绒", "玩偶", "手办", "谷子", "周边",
]

# 品牌/系列/厂牌的中英日写法，用户写中文、商品标题写品牌名时也能对上
_BRAND_ALIASES = {
    "sega": ["sega", "世嘉"],
    "世嘉": ["世嘉", "sega"],
    "万代": ["万代", "bandai", "バンダイ"],
    "bandai": ["bandai", "万代"],
    "眼镜厂": ["眼镜厂", "banpresto", "バンプレスト"],
    "banpresto": ["banpresto", "眼镜厂"],
    "megahouse": ["megahouse"],
    "寿屋": ["寿屋", "kotobukiya"],
    "aniplex": ["aniplex"],
    "furyu": ["furyu", "フリュー"],
    "gsc": ["gsc", "good smile", "奸笑社"],
    "alter": ["alter"],
    "luminasta": ["luminasta"],
    "qposket": ["qposket"],
    "lookup": ["lookup", "look up"],
    "figuarts": ["figuarts"],
    "nendoroid": ["nendoroid", "ねんどろいど", "黏土人"],
    "景品": ["景品"],
}
# 角色名中日写法
_CHAR_ALIASES = {
    "蝴蝶忍": ["蝴蝶忍", "胡蝶忍", "胡蝶しのぶ", "しのぶ"],
    "胡蝶忍": ["胡蝶忍", "蝴蝶忍", "胡蝶しのぶ", "しのぶ"],
    "初音未来": ["初音未来", "初音ミク", "初音"],
    "初音": ["初音", "初音ミク"],
    "炭治郎": ["炭治郎"],
    "祢豆子": ["祢豆子", "禰豆子"],
}
# 造型/姿态词的同义写法
_QUALIFIER_ALIASES = {
    "持刀": ["持刀", "拔刀", "持剑"],
    "拔刀": ["拔刀", "持刀"],
}
# 问句里点了平台名，就直接按平台过滤，不算「库里没有的词」
_PLATFORM_WORDS = {
    "淘宝": "淘宝", "天猫": "天猫", "千岛": "千岛",
    "b站": "B站", "哔哩": "B站", "哔哩哔哩": "B站", "会员购": "B站", "日本官方": "日本官方",
}
# 中日字形差异，生成变体后再做命中
_CHAR_VARIANTS = {"蝴": "胡", "胡": "蝴", "祢": "禰", "禰": "祢"}
# 太泛的词，单独命中不足以说明是同一款（避免「雪未来」被拆成「未来」后乱命中）
_GENERIC_WORDS = {
    "未来", "系列", "限定", "动漫", "周边", "模型", "摆件", "礼物", "正版", "官方", "日版",
    "款", "版", "套装", "盲盒", "手办模型", "二次元",
}


def _variants(term: str) -> list[str]:
    """生成一个词的常见字形变体（如「蝴蝶忍」与「胡蝶忍」）。"""
    out = {term}
    for i, ch in enumerate(term):
        if ch in _CHAR_VARIANTS:
            out.add(term[:i] + _CHAR_VARIANTS[ch] + term[i + 1:])
    return sorted(out, key=len, reverse=True)


def _hit_count(names, term: str) -> int:
    """统计商品名里包含该词的条数（用于判断检索词在库里有没有着落）。"""
    if names is None or not term:
        return 0
    return int(names.str.contains(re.escape(term), case=False, na=False).sum())


def _greedy_pieces(text: str, names, min_len: int = 2):
    """把库里查不到的长串按最长可命中片段切开，剩下的部分作为「库里没有的词」返回。"""
    pieces, skips, run, i = [], [], "", 0
    while i < len(text):
        found = 0
        for length in range(len(text) - i, min_len - 1, -1):
            if _hit_count(names, text[i:i + length]) > 0:
                found = length
                break
        if found:
            if run:
                skips.append(run)
                run = ""
            pieces.append(text[i:i + found])
            i += found
        else:
            run += text[i]
            i += 1
    if run:
        skips.append(run)
    pieces = [p for p in pieces if not any(p != o and p in o for o in pieces)]
    skips = [s for s in skips if len(s) >= 2]
    # 拆出来的片段太泛、或只覆盖了原串一小部分时，不认为拆成功（整串按「库里没有」处理）
    covered = sum(len(p) for p in pieces if p not in _GENERIC_WORDS)
    if pieces and (covered < 0.6 * len(text) or all(p in _GENERIC_WORDS for p in pieces)):
        return [], [text]
    return [p for p in pieces if p not in _GENERIC_WORDS], skips


def resolve_query_terms(pool: pd.DataFrame, query: str):
    """把问句拆成检索词组（每个词组合同义词，命中任一即算命中）与库里没有的描述词。

    返回 (groups, misses, names)。groups 形如 [["HAOREN","胡蝶忍"], ["手办"]]；
    misses 是问句里出现了、但库里没有任何商品名包含的词（如「持刀」）。
    """
    names = None
    if pool is not None and not pool.empty and "商品名称" in pool.columns:
        names = pool["商品名称"].astype(str)

    q = str(query or "")
    for w in _QUERY_NOISE:
        q = q.replace(w, " ")
    chunks = [c.strip() for c in _SPLIT_RE.split(q) if c.strip()]

    groups, misses, seen = [], [], set()
    for chunk in chunks:
        if len(chunk) < 2:
            continue
        low = chunk.lower()
        if low in _PLATFORM_WORDS:
            continue
        alias_list = None
        if low in _BRAND_ALIASES:
            alias_list = _BRAND_ALIASES[low]
        elif chunk in _CHAR_ALIASES:
            alias_list = _CHAR_ALIASES[chunk]
        elif chunk in _QUALIFIER_ALIASES:
            alias_list = _QUALIFIER_ALIASES[chunk]

        if alias_list:
            alias_list = list(dict.fromkeys(alias_list))
            if max(_hit_count(names, a) for a in alias_list) > 0:
                groups.append(alias_list)
            else:
                # 品牌/角色/造型词在库里一条都对不上，也要如实告诉用户
                misses.append(chunk)
            continue
        if _hit_count(names, chunk) > 0:
            groups.append(_variants(chunk))
            continue
        pieces, skips = _greedy_pieces(chunk, names) if names is not None else ([], [])
        for p in pieces:
            groups.append(_variants(p))
        misses.extend(skips)
        if not pieces and not skips:
            misses.append(chunk)

    # 去掉重复的词组（同一问句里重复出现的品牌、角色只算一次）
    uniq, keys = [], set()
    for g in groups:
        key = "|".join(sorted({a.lower() for a in g}))
        if key in keys:
            continue
        keys.add(key)
        uniq.append(g)
    return uniq, list(dict.fromkeys(misses)), names


def build_price_pool(main_df: pd.DataFrame) -> pd.DataFrame:
    """拼接淘宝/天猫主样本与 B 站官方渠道，形成单品比价池（保留平台与热度口径）。"""
    frames = []

    if main_df is not None and not main_df.empty:
        t = main_df.copy()
        if "平台" not in t.columns:
            t["平台"] = "淘宝"
        plat = t["平台"].astype(str)
        t["热度"] = t["销量"] if "销量" in t.columns else np.nan
        t["热度口径"] = "人付款"
        is_jp = plat.str.contains("日本官方", na=False)
        if is_jp.any():
            t.loc[is_jp, "热度"] = np.nan
            t.loc[is_jp, "热度口径"] = "无公开成交"
        is_bili = plat.str.contains("B站|哔哩", na=False)
        if is_bili.any():
            t.loc[is_bili, "热度"] = (
                pd.to_numeric(t.loc[is_bili, "想要人数"], errors="coerce")
                if "想要人数" in t.columns
                else np.nan
            )
            t.loc[is_bili, "热度口径"] = "人想要"
        is_qd = plat.str.contains("千岛", na=False)
        if is_qd.any():
            t.loc[is_qd, "热度"] = (
                pd.to_numeric(t.loc[is_qd, "想要人数"], errors="coerce")
                if "想要人数" in t.columns
                else np.nan
            )
            t.loc[is_qd, "热度口径"] = "人想要"
        frames.append(t)

    # 主样本里还没有 B 站时才单独补进来（避免重复计数）
    has_bili = bool(
        main_df is not None
        and not main_df.empty
        and "平台" in main_df.columns
        and main_df["平台"].astype(str).str.contains("B站|哔哩", na=False).any()
    )
    bili = pd.DataFrame() if has_bili else load_bili()
    if not bili.empty:
        b = bili.copy()
        b["平台"] = "B站会员购"
        b["热度"] = b["想要人数"] if "想要人数" in b.columns else np.nan
        b["热度口径"] = "人想要"
        frames.append(b)

    if not frames:
        return pd.DataFrame()

    cols = ["商品名称", "品类", "IP来源", "平台", "店铺", "价格", "热度", "热度口径", "采集日期", "链接"]
    pool = pd.concat([f[[c for c in cols if c in f.columns]] for f in frames], ignore_index=True)
    for c in cols:
        if c not in pool.columns:
            pool[c] = np.nan
    pool["价格"] = pd.to_numeric(pool["价格"], errors="coerce")
    pool["热度"] = pd.to_numeric(pool["热度"], errors="coerce")
    return pool.dropna(subset=["价格"])[cols].reset_index(drop=True)


def search_goods_ex(
    pool: pd.DataFrame,
    keyword: str,
    category: str = "",
    ip_source: str = "",
    platform: str = "",
    top_n: int = 20,
):
    """单品级检索：按「命中了几个检索词」算覆盖度，覆盖度高的排前面。

    返回 (rows, meta)。rows 带 _coverage（匹配到的检索词权重占比，1.0 即问句里所有能查到的词都对上了）；
    meta 里回传命中词组、库里查不到的描述词、同款条数、最高覆盖度，供模型判断「是不是这款」。
    """
    meta = {
        "keyword": keyword,
        "groups": [],
        "missing_terms": [],
        "matched": 0,
        "exact_matched": 0,
        "full_matched": 0,
        "top_coverage": 0.0,
    }
    if pool is None or pool.empty:
        return pd.DataFrame(), meta

    df = pool.copy()
    if not platform:
        # 问句里直接点了平台名（如「千岛」「B站」）时按平台过滤
        for word, plat in _PLATFORM_WORDS.items():
            if word in str(keyword).lower():
                platform = plat
                break
    if category:
        df = df[df["品类"].astype(str).str.contains(str(category), case=False, na=False)]
    if ip_source:
        df = df[df["IP来源"].astype(str).str.contains(str(ip_source), case=False, na=False)]
    if platform:
        df = df[df["平台"].astype(str).str.contains(str(platform), case=False, na=False)]
    if df.empty:
        return df, meta

    groups, misses, _ = resolve_query_terms(pool, keyword)
    meta["groups"] = ["/".join(g) for g in groups]
    meta["missing_terms"] = misses

    if groups:
        names = df["商品名称"].astype(str)
        hit_w = pd.Series(0.0, index=df.index)
        total_w = 0.0
        for g in groups:
            weight = 1.0 if any(cw in g[0] for cw in _CATEGORY_WORDS) else 2.0
            total_w += weight
            matched = pd.Series(False, index=df.index)
            for alias in g:
                matched = matched | names.str.contains(re.escape(alias), case=False, na=False)
            hit_w = hit_w + matched.astype(float) * weight
        df = df.assign(_coverage=(hit_w / max(total_w, 1e-9)).round(3))
        df = df[df["_coverage"] > 0]
        if df.empty:
            return df, meta
        df["_heat"] = pd.to_numeric(df["热度"], errors="coerce").fillna(-1)
        df = df.sort_values(["_coverage", "_heat"], ascending=[False, False])
    else:
        df["_heat"] = pd.to_numeric(df["热度"], errors="coerce").fillna(-1)
        df = df.assign(_coverage=0.0).sort_values("_heat", ascending=False)

    meta["matched"] = int(len(df))
    meta["top_coverage"] = round(float(df["_coverage"].max()), 3)
    meta["full_matched"] = int((df["_coverage"] >= 0.999).sum())
    # 问句里还有库里查不到的词（如「持刀」）时，就算覆盖率 100% 也只能算近似款，不算同款
    meta["exact_matched"] = int(meta["full_matched"]) if not misses else 0

    # 分平台各取前 N：否则热度为 NaN 的官方渠道会被高热度平台整体挤出结果
    if "平台" in df.columns and df["平台"].nunique() > 1:
        df = df.groupby("平台", group_keys=False, dropna=False).head(int(top_n))
    df = df.head(int(top_n) * 4).drop(columns=["_heat"]).reset_index(drop=True)
    return df, meta


def search_goods(
    pool: pd.DataFrame,
    keyword: str,
    category: str = "",
    ip_source: str = "",
    platform: str = "",
    top_n: int = 20,
) -> pd.DataFrame:
    """按关键词检索单品明细（覆盖度优先，同覆盖度再按平台热度排）。"""
    rows, _ = search_goods_ex(pool, keyword, category, ip_source, platform, top_n)
    return rows


def price_compare(pool: pd.DataFrame, keyword: str, top_n: int = 40) -> dict:
    """按平台汇总同一关键词下的价格分布，只统计覆盖度最高的那一档，避免把近似款混进来。"""
    rows, meta = search_goods_ex(pool, keyword, top_n=top_n)
    if rows.empty:
        return {
            "keyword": keyword,
            "matched": 0,
            "exact_matched": 0,
            "missing_terms": meta.get("missing_terms", []),
            "platforms": {},
            "items": [],
        }

    top_cov = float(rows["_coverage"].max())
    rows = rows[rows["_coverage"] >= top_cov - 1e-9].copy()

    out = {}
    for plat, grp in rows.groupby("平台"):
        q = grp["价格"]
        out[str(plat)] = {
            "样本数": int(len(grp)),
            "中位价": round(float(q.median()), 2),
            "P25": round(float(q.quantile(0.25)), 2),
            "P75": round(float(q.quantile(0.75)), 2),
            "最低": round(float(q.min()), 2),
            "最高": round(float(q.max()), 2),
            "热度口径": str(grp["热度口径"].iloc[0]),
            "累计热度": int(np.nansum(grp["热度"])) if grp["热度"].notna().any() else None,
            "采集日期": sorted({str(v) for v in grp["采集日期"].dropna().unique()})[:3],
        }

    def _cell(row, col):
        v = row.get(col)
        return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)

    items = [
        {
            "商品名称": str(r["商品名称"])[:70],
            "平台": str(r["平台"]),
            "店铺": _cell(r, "店铺"),
            "品类": str(r["品类"]),
            "IP来源": str(r["IP来源"]),
            "价格": round(float(r["价格"]), 2),
            "热度": None if pd.isna(r["热度"]) else int(r["热度"]),
            "热度口径": str(r["热度口径"]),
            "链接": _cell(r, "链接"),
            "覆盖率": float(r["_coverage"]),
        }
        for _, r in rows.head(12).iterrows()
    ]
    return {
        "keyword": keyword,
        "matched": int(meta["matched"]),
        "exact_matched": int(meta["exact_matched"]),
        "missing_terms": meta.get("missing_terms", []),
        "platforms": out,
        "items": items,
    }


def web_search(query: str, count: int = 8) -> dict:
    """联网检索公开网页（DeepSeek Search 接口，与对话共用同一个 API Key）。"""
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not key:
        return {
            "error": "未配置 DEEPSEEK_API_KEY，无法联网检索，请仅依据本地检索结果回答或说明数据不足。"
        }
    try:
        resp = requests.post(
            DEEPSEEK_SEARCH_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"query": query, "count": min(int(count), 20), "need_content": False},
            timeout=40,
        )
        if resp.status_code != 200:
            return {"error": f"联网搜索接口返回 {resp.status_code}：{resp.text[:120]}"}
        results = resp.json().get("results") or []
        if not results:
            return {"query": query, "results": [], "note": "联网检索没有匹配结果"}
        out = [
            {
                "标题": r.get("title") or "",
                "链接": r.get("url") or "",
                "站点": r.get("site_name") or "",
                "发布时间": r.get("date") or "",
                "摘要": (r.get("summary") or r.get("snippet") or "")[:500],
                "权威度": r.get("authority"),
            }
            for r in results[: min(int(count), 20)]
        ]
        return {"query": query, "results": out}
    except Exception as exc:
        return {"error": f"联网搜索失败：{type(exc).__name__}: {exc}"}


def sales_summary(
    pool: pd.DataFrame,
    group_by: str = "品类",
    keyword: str = "",
    top_n: int = 10,
) -> dict:
    """按指定维度汇总淘宝/天猫样本销量与爆款排行（仅统计有付款人数代理的记录）。"""
    if pool is None or pool.empty:
        return {"error": "当前商品池为空"}
    sub = pool.copy()
    if "热度口径" in sub.columns:
        sub = sub[sub["热度口径"] == "人付款"]
    elif "平台" in sub.columns:
        sub = sub[sub["平台"].isin(["淘宝", "天猫"])]
    sub["销量"] = pd.to_numeric(sub["热度"] if "热度" in sub.columns else sub.get("销量"), errors="coerce")
    sub = sub.dropna(subset=["销量", "价格"])
    if keyword:
        kw = str(keyword).strip()
        if kw:
            m = sub["商品名称"].astype(str).str.contains(re.escape(kw), case=False, na=False)
            if "品类" in sub.columns:
                m |= sub["品类"].astype(str).str.contains(re.escape(kw), case=False, na=False)
            sub = sub[m]
    if sub.empty:
        return {"keyword": keyword, "matched": 0, "note": "淘宝/天猫成交样本内没有匹配记录"}

    sub["成交额"] = sub["价格"] * sub["销量"]
    tot_sales = float(sub["销量"].sum())
    tot_gmv = float(sub["成交额"].sum())
    sorted_s = sub["销量"].sort_values(ascending=False).to_numpy()
    top10_n = max(1, int(np.ceil(len(sorted_s) * 0.1)))
    top10_share = round(float(sorted_s[:top10_n].sum() / tot_sales * 100), 1) if tot_sales else 0.0

    allowed = {"品类", "IP来源", "平台", "店铺类型", "价格带"}
    dim = group_by if group_by in allowed else "品类"
    if dim == "店铺类型":
        sub["店铺类型"] = sub["店铺"].map(classify_shop) if "店铺" in sub.columns else "未知"
    elif dim == "价格带":
        sub["价格带"] = pd.cut(
            sub["价格"],
            bins=[0, 20, 50, 100, 200, 500, np.inf],
            labels=["<20元", "20-50元", "50-100元", "100-200元", "200-500元", "500元+"],
            right=False,
        ).astype(str)

    grp = (
        sub.groupby(dim, as_index=False, observed=False)
        .agg(
            商品数=("销量", "size"),
            总销量=("销量", "sum"),
            单品中位销量=("销量", "median"),
            估算成交额=("成交额", "sum"),
        )
        .sort_values("总销量", ascending=False)
    )
    breakdown = [
        {
            dim: str(r[dim]),
            "商品数": int(r["商品数"]),
            "总销量": int(round(r["总销量"])),
            "销量占比_%": round(float(r["总销量"]) / tot_sales * 100, 1) if tot_sales else 0.0,
            "单品中位销量": round(float(r["单品中位销量"]), 1),
            "估算成交额_万元": round(float(r["估算成交额"]) / 10000, 2),
        }
        for _, r in grp.iterrows()
    ]

    top_items = [
        {
            "商品名称": str(r["商品名称"])[:60],
            "品类": str(r.get("品类", "")),
            "IP来源": str(r.get("IP来源", "")),
            "平台": str(r.get("平台", "")),
            "店铺": "" if pd.isna(r.get("店铺")) else str(r.get("店铺")),
            "价格": round(float(r["价格"]), 2),
            "销量": int(round(float(r["销量"]))),
            "估算成交额": round(float(r["成交额"]), 1),
        }
        for _, r in sub.sort_values("销量", ascending=False).head(min(int(top_n or 10), 20)).iterrows()
    ]
    return {
        "口径": "淘宝/天猫样本内付款人数代理（B站会员购、千岛、日本官方无公开成交量，不计入）",
        "keyword": keyword,
        "样本数": int(len(sub)),
        "总销量": int(round(tot_sales)),
        "单品中位销量": round(float(sub["销量"].median()), 1),
        "单品均销量": round(float(sub["销量"].mean()), 1),
        "估算总成交额_万元": round(tot_gmv / 10000, 2),
        "Top10%_销量占比_%": top10_share,
        "分组维度": dim,
        "分组汇总": breakdown,
        "销量Top单品": top_items,
    }


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "search_goods",
            "description": "在已采集的谷子商品库里按关键词检索单品，返回名称/平台/店铺/价格/热度/链接，"
                           "并回传 exact_matched（同款条数）、top_coverage（最高覆盖度）、"
                           "missing_terms（库里查不到的描述词）。关键词应包含品牌、角色、造型、品类等全部特征词。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "检索词，如「Sega 蝴蝶忍 持刀 手办」"},
                    "category": {"type": "string", "description": "可选，品类过滤，如「吧唧（徽章）」"},
                    "ip_source": {"type": "string", "description": "可选，IP 来源过滤，取「国谷」或「日谷」"},
                    "platform": {"type": "string", "description": "可选，平台过滤，如「淘宝」「B站会员购」「千岛」「日本官方」"},
                    "top_n": {"type": "integer", "description": "每个平台返回条数，默认 20，最大 50"},
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "price_compare",
            "description": "对同一关键词在各平台的价格做汇总统计（中位价、四分位、样本数、采集日期），"
                           "用于回答「各平台价格对比」。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "检索词"},
                    "top_n": {"type": "integer", "description": "参与统计的候选条数，默认 40"},
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "sales_summary",
            "description": "汇总淘宝/天猫样本的销量结构、头部集中度、各维度（品类/IP来源/平台/店铺类型/价格带）动销表现与销量 Top 爆款，用于回答销量排行、谁卖得最好、国谷与日谷动销差异、哪个价位带最走量等问题。",
            "parameters": {
                "type": "object",
                "properties": {
                    "group_by": {
                        "type": "string",
                        "description": "分组维度，可选：品类、IP来源、平台、店铺类型、价格带，默认「品类」",
                    },
                    "keyword": {
                        "type": "string",
                        "description": "可选，按商品名或品类过滤关键词，如「原神」「吧唧」；留空查全样本",
                    },
                    "top_n": {
                        "type": "integer",
                        "description": "返回销量最高的前 N 条单品，默认 10，最大 20",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "联网检索公开网页，用于本地商品库里查不到、但用户想知道价格行情或商品信息的情况。"
                           "返回网页标题、链接、站点与摘要。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索词，建议带上「价格」「多少钱」「官方」等限定词"},
                    "count": {"type": "integer", "description": "返回条数，默认 8，最大 10"},
                },
                "required": ["query"],
            },
        },
    },
]

SYSTEM_PROMPT = """你是「动漫谷子价格助手」，服务于一个高校课程的数据看板。用户问具体谷子（动漫周边）的价格时，**第一件事是把这一款本身的价格报出来**，不是先讲这个角色或品类的大致区间。

数据分三层，回答里必须让用户一眼分清：
A. 本项目采集（search_goods / price_compare）：淘宝/天猫=第三方成交口径（价格+人付款），B站会员购、千岛=官方定价/社区口径（人想要），日本官方站=官方定价（无公开成交）。都是采集快照，非实时报价。
B. 网页来源（web_search）：公开网页信息，要写站点名或链接。
C. 报告口径：如《2025闲鱼谷子趋势报告》，只有品类级占比，没有单品价格。

工具调用规则：
1. 先调 search_goods，keyword 用用户原话里的**全部特征词**（品牌+系列+角色+造型+品类，例：`Sega 蝴蝶忍 持刀 手办`），不要自行简化成只写角色名。
2. exact_matched>0 表示库里有对得上的同款（问句里每个词都命中）：必须**逐条列出价格明细**（平台｜店铺｜商品名｜价格），价格区间只作最后一句补充。
3. exact_matched=0 时按下面顺序处理：
   - full_matched>0：说明「库里没有标 missing_terms 里这些词（如「持刀」）的款」，再逐条列出这批条目的价格，称之为「最接近的款」并写清品牌系列（如 Sega Luminasta）；
   - full_matched=0：说明库里没有这款，列出 top_coverage 那一档的近似款价格；
   - 然后调 web_search（query 用完整商品名+「价格」），按渠道整理：渠道/站点+价格+链接，写明「网页来源」。
4. web_search 也没结果时，可以用你自己的知识给价格判断，但必须标注「模型经验值，非本项目采集、非实时，需自行核验」，并说明依据（厂牌、系列等级、发售年份）。
5. 严禁把同角色其他款的价格当成该款价格；严禁把三类来源混算成一个区间。
6. 用户问结构性/经济性问题（为什么贵、哪个品类赚钱、国谷与日谷差异、供需变化、销量排行/爆款/哪个价位最走量）时，先给判断，优先调 sales_summary 或采集数据的中位数/占比支撑，必要时引报告口径总量。
7. 三类都查不到时直说数据不足，不编造具体价格。

写法：中文，平实书面语；结构＝先给这款的价格（或先声明库里没有这款）→ 明细 → 来源与口径；不用「大概也许」这类含糊措辞；不要向用户提 exact_matched、top_coverage、missing_terms 这类字段名，改用自然语言（如「库里查不到『持刀』这个描述」）；价格单位写「元」「日元」「港元」等，不要用 $ 符号；控制在 400 字以内。"""


def _run_tool(pool: pd.DataFrame, name: str, args: dict) -> str:
    """执行 LLM 请求的工具调用，返回 JSON 字符串。"""
    try:
        if name == "search_goods":
            rows, meta = search_goods_ex(
                pool,
                keyword=args.get("keyword", ""),
                category=args.get("category", ""),
                ip_source=args.get("ip_source", ""),
                platform=args.get("platform", ""),
                top_n=min(int(args.get("top_n", 20) or 20), 50),
            )

            def _txt(row, col):
                v = row.get(col)
                return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)

            items = [
                {
                    "商品名称": str(r["商品名称"])[:70],
                    "平台": str(r["平台"]),
                    "店铺": _txt(r, "店铺"),
                    "品类": str(r["品类"]),
                    "IP来源": str(r["IP来源"]),
                    "价格": round(float(r["价格"]), 2),
                    "热度": None if pd.isna(r["热度"]) else int(r["热度"]),
                    "热度口径": str(r["热度口径"]),
                    "采集日期": str(r["采集日期"]) if pd.notna(r["采集日期"]) else "",
                    "链接": _txt(r, "链接"),
                    "覆盖率": float(r["_coverage"]),
                }
                for _, r in rows.head(14).iterrows()
            ]
            payload = {
                "keyword": args.get("keyword", ""),
                "hit_terms": meta["groups"],
                "missing_terms": meta["missing_terms"],
                "matched": meta["matched"],
                "exact_matched": meta["exact_matched"],
                "full_matched": meta["full_matched"],
                "top_coverage": meta["top_coverage"],
                "items": items,
            }
            if meta["exact_matched"] > 0:
                payload["guidance"] = "exact_matched>0：覆盖率 1.0 的条目就是同款，逐条列出平台、店铺、商品名、价格。"
            elif meta["full_matched"] > 0:
                payload["guidance"] = (
                    "库里没有标 missing_terms 里这些词的款：先明说这一点，"
                    "再列这些品牌+角色对得上的条目价格，标成最接近的款，然后可调 web_search 补网页来源价格。"
                )
            elif meta["top_coverage"] > 0:
                payload["guidance"] = (
                    "库里没有完全对得上的款：先明说缺 missing_terms 里这些词对应的款，"
                    "再列这一档覆盖率最高的近似款价格，然后调 web_search 补网页来源价格。"
                )
            else:
                payload["guidance"] = "库里完全没有相关商品：直接调 web_search 找网页来源价格，并说明数据不足。"
            return json.dumps(payload, ensure_ascii=False)
        if name == "price_compare":
            return json.dumps(
                price_compare(pool, args.get("keyword", ""), top_n=min(int(args.get("top_n", 40) or 40), 60)),
                ensure_ascii=False,
            )
        if name == "sales_summary":
            return json.dumps(
                sales_summary(
                    pool,
                    group_by=str(args.get("group_by", "品类") or "品类"),
                    keyword=str(args.get("keyword", "") or ""),
                    top_n=min(int(args.get("top_n", 10) or 10), 20),
                ),
                ensure_ascii=False,
            )
        if name == "web_search":
            return json.dumps(
                web_search(args.get("query", ""), count=min(int(args.get("count", 8) or 8), 10)),
                ensure_ascii=False,
            )
        return json.dumps({"error": f"未知工具 {name}"}, ensure_ascii=False)
    except Exception as exc:  # 工具异常回传给模型，避免整轮崩溃
        return json.dumps({"error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False)


def llm_answer(pool: pd.DataFrame, history: list[dict], question: str, api_key: str, max_rounds: int = 4) -> str:
    """调用 DeepSeek（OpenAI 兼容协议），带 function calling，最多 4 轮工具往返。"""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += [{"role": m["role"], "content": m["content"]} for m in history[-6:]]
    messages.append({"role": "user", "content": question})

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    for _ in range(max_rounds):
        resp = requests.post(
            DEEPSEEK_URL,
            headers=headers,
            json={
                "model": DEEPSEEK_MODEL,
                "messages": messages,
                "tools": TOOL_SCHEMAS,
                "temperature": 0.2,
                "max_tokens": 1200,
            },
            timeout=90,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"接口返回 {resp.status_code}：{resp.text[:200]}")
        msg = resp.json()["choices"][0]["message"]

        calls = msg.get("tool_calls") or []
        if not calls:
            return (msg.get("content") or "").strip()

        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for call in calls:
            fn = call.get("function", {})
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "content": _run_tool(pool, fn.get("name", ""), args),
                }
            )
    return "抱歉，本次检索轮次过多仍未收敛，请把问题问得更具体一些（例如指出 IP、角色或品类）。"


def _safe_md(text: str) -> str:
    """把模型回答里的美元符号转义，避免被 Markdown 当成公式定界符（NT$1,930 曾被渲染成乱码）。"""
    return str(text or "").replace("$", "\\$")


def render_hit_block(rows: pd.DataFrame, meta: dict, question: str, show: int = 5) -> None:
    """对话里先把库里命中的单品价格摊开，避免模型只给一个区间。"""
    if rows is None or rows.empty:
        miss = "、".join(meta.get("missing_terms") or [])
        tip = f"（库里没有标「{miss}」的商品）" if miss else ""
        st.caption(f"库里没有匹配「{question}」的商品{tip}，下面这条回答来自模型联网检索或模型经验判断。")
        return

    exact = int(meta.get("exact_matched", 0) or 0)
    full = int(meta.get("full_matched", 0) or 0)
    top_cov = float(meta.get("top_coverage", 0.0) or 0.0)
    miss = "、".join(meta.get("missing_terms") or [])
    if exact > 0:
        sub = rows[rows["_coverage"] >= 0.999] if "_coverage" in rows.columns else rows
        st.markdown(f"**库里对得上的同款 {exact} 条**（采集快照价，非实时）")
    elif full > 0:
        sub = rows[rows["_coverage"] >= 0.999] if "_coverage" in rows.columns else rows
        head = f"**库内最接近的款 {full} 条**（库里没有标「{miss}」的）" if miss else f"**库内最接近的款 {full} 条**"
        st.markdown(head)
    else:
        sub = rows[rows["_coverage"] >= top_cov - 1e-9] if "_coverage" in rows.columns else rows
        label = f"库里没有完全对得上的「{question}」这款"
        if miss:
            label += f"，缺的是标「{miss}」的商品"
        st.markdown(f"**{label}**；下面是覆盖率 {top_cov:.0%} 的近似款")

    view = sub.head(show).copy()
    view["商品名称"] = view["商品名称"].astype(str).str.slice(0, 40)
    view["店铺"] = view["店铺"].fillna("—").astype(str).str.slice(0, 14) if "店铺" in view.columns else "—"
    view["热度"] = [
        "—" if pd.isna(v) else f"{int(v)} {u}"
        for v, u in zip(view["热度"], view["热度口径"] if "热度口径" in view.columns else ["—"] * len(view))
    ]
    view["价格"] = pd.to_numeric(view["价格"], errors="coerce").round(1)
    view["采集日期"] = view["采集日期"].astype(str) if "采集日期" in view.columns else ""
    if "链接" not in view.columns:
        view["链接"] = ""
    st.dataframe(
        view[["平台", "店铺", "商品名称", "价格", "热度", "采集日期", "链接"]],
        hide_index=True,
        width="stretch",
        column_config={
            "价格": st.column_config.NumberColumn("价格（元）", format="%.1f"),
            "链接": st.column_config.LinkColumn("商品链接", display_text="打开"),
        },
    )


def retrieval_answer(pool: pd.DataFrame, question: str) -> str:
    """无 API Key / 模型不可用时的降级回答：先给单品逐条价格，再给该档的平台汇总。"""
    rows, meta = search_goods_ex(pool, question, top_n=20)
    if rows.empty:
        miss = "、".join(meta.get("missing_terms") or [])
        tail = f"（库里没有标「{miss}」的商品）" if miss else ""
        return (
            f"样本库里没有匹配「{question}」的商品{tail}。可换成更短的词再试，"
            "例如只写 IP 名（初音）或品类（吧唧）。"
        )

    exact = int(meta["exact_matched"])
    full = int(meta.get("full_matched", 0))
    top_cov = float(meta["top_coverage"])
    miss = "、".join(meta.get("missing_terms") or [])
    lines = []
    if exact > 0:
        lines.append(f"**库里有 {exact} 条对得上的同款**（采集快照价，非实时报价）")
    elif full > 0:
        head = f"**库里没有标「{miss}」的款**" if miss else "**库里没有完全对得上的同款**"
        lines.append(f"{head}，品牌与角色能对上的是下面这 {full} 条：")
    else:
        head = f"**库里没有完全对得上的「{question}」这款**"
        if miss:
            head += f"，缺的是标了「{miss}」的商品"
        lines.append(head)
        lines.append(f"下面是最接近的一档（覆盖率 {top_cov:.0%}），按近似款参考：")
    lines.append("")
    lines.append("| 平台 | 店铺 | 商品名称 | 价格 | 热度 |")
    lines.append("|---|---|---|---|---|")
    # 只摊开这一档的条目：否则表头说「2 条」，表里却混进覆盖率更低的近似款
    if exact > 0 or full > 0:
        show = rows[rows["_coverage"] >= 0.999] if "_coverage" in rows.columns else rows
    else:
        show = rows[rows["_coverage"] >= top_cov - 1e-9] if "_coverage" in rows.columns else rows
    for _, r in show.head(8).iterrows():
        shop = str(r["店铺"]) if pd.notna(r.get("店铺")) else "—"
        heat = "—" if pd.isna(r["热度"]) else f"{int(r['热度'])} {r['热度口径']}"
        lines.append(f"| {r['平台']} | {shop[:12]} | {str(r['商品名称'])[:34]} | {r['价格']:.1f} 元 | {heat} |")

    summary = price_compare(pool, question)
    if summary["platforms"]:
        lines.append("")
        lines.append("**同档位的平台汇总**")
        for plat, s in summary["platforms"].items():
            lines.append(
                f"- {plat}：{s['样本数']} 条，中位 {s['中位价']} 元，"
                f"区间 {s['最低']}–{s['最高']} 元（采集 {('、'.join(s['采集日期']) or '—')}）"
            )
    lines.append("")
    lines.append("> 采集数据为快照，非实时报价；闲鱼无单品级采集，仅能引报告口径。")
    return "\n".join(lines)


@st.cache_data(show_spinner=False)
def structure_by(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """按指定维度汇总商品数、销量、成交额及占比，并按销量占比降序排列。"""
    work = df.copy()
    if "成交额" not in work.columns:
        work["成交额"] = work["价格"] * work["销量"]
    g = (
        work.groupby(key, as_index=False)
        .agg(商品数=("价格", "size"), 销量=("销量", "sum"), 成交额=("成交额", "sum"))
    )
    sales_total = g["销量"].sum()
    turnover_total = g["成交额"].sum()
    g["销量占比_%"] = g["销量"] / sales_total * 100 if sales_total else 0.0
    g["成交额占比_%"] = g["成交额"] / turnover_total * 100 if turnover_total else 0.0
    g["均价_元"] = (g["成交额"] / g["销量"]).replace([np.inf, -np.inf], np.nan)
    return g.sort_values("销量占比_%", ascending=False).reset_index(drop=True)


@st.cache_data(show_spinner=False)
def price_stats(df: pd.DataFrame) -> pd.DataFrame:
    """各品类价格分位数统计表。"""
    q = (
        df.groupby("品类", as_index=False)["价格"]
        .agg(
            商品数="count",
            均价="mean",
            中位数="median",
            P25=lambda s: s.quantile(0.25),
            P75=lambda s: s.quantile(0.75),
            最低="min",
            最高="max",
        )
        .sort_values("中位数", ascending=False)
        .reset_index(drop=True)
    )
    return q


@st.cache_data(show_spinner=False)
def price_cross(df: pd.DataFrame) -> pd.DataFrame:
    """同品类下国谷与日谷的中位价对照。"""
    cross = df.pivot_table(index="品类", columns="IP来源", values="价格", aggfunc="median")
    cross = cross.rename(columns={"国谷": "国谷中位价", "日谷": "日谷中位价"}).reset_index()
    has_domestic = "国谷中位价" in cross.columns
    has_import = "日谷中位价" in cross.columns
    if has_domestic and has_import:
        cross["价差（日谷−国谷）"] = cross["日谷中位价"] - cross["国谷中位价"]
        denom = cross["国谷中位价"].replace(0, np.nan)
        cross["日谷/国谷"] = (cross["日谷中位价"] / denom).round(2)
    return cross


SALES_TIER_LABELS = ["0 件", "1–50 件", "51–200 件", "201–1,000 件", "1,001–5,000 件", "5,000+ 件"]
SALES_TIER_BINS = [-1, 0, 50, 200, 1000, 5000, np.inf]
PRICE_BAND_LABELS = ["<20 元", "20–50 元", "50–100 元", "100–200 元", "200–500 元", "500 元+"]
PRICE_BAND_BINS = [0, 20, 50, 100, 200, 500, np.inf]


def _clean_shop_label(name) -> str:
    """去掉淘宝列表页带进店铺名的角标前缀（回头客X万 / 关注 / N年老店）。"""
    raw = "" if name is None or (isinstance(name, float) and pd.isna(name)) else str(name).strip()
    if not raw or raw.lower() in ("nan", "none"):
        return "未知"
    t = re.sub(r"^(回头客[\d\.]*万?|关注|[\d]+年老店)\s*", "", raw).strip()
    t = re.sub(r"^的店\s*", "", t)
    return t or raw


@st.cache_data(show_spinner=False)
def sales_tier_stats(df: pd.DataFrame) -> pd.DataFrame:
    """按单品销量分档统计商品数、总销量及两者的占比。"""
    work = df.copy()
    work["销量档"] = pd.cut(
        work["销量"], bins=SALES_TIER_BINS, labels=SALES_TIER_LABELS, right=True
    )
    g = (
        work.groupby("销量档", as_index=False, observed=False)
        .agg(商品数=("销量", "size"), 总销量=("销量", "sum"), 估算成交额=("成交额", "sum"))
    )
    n_tot = g["商品数"].sum()
    s_tot = g["总销量"].sum()
    g["商品数占比_%"] = g["商品数"] / n_tot * 100 if n_tot else 0.0
    g["销量占比_%"] = g["总销量"] / s_tot * 100 if s_tot else 0.0
    return g


@st.cache_data(show_spinner=False)
def sales_pareto(df: pd.DataFrame) -> pd.DataFrame:
    """生成按单品销量降序排列的帕累托累计占比曲线（含原点）。"""
    s = df["销量"].sort_values(ascending=False).to_numpy(dtype=float)
    n = len(s)
    tot = float(s.sum())
    if n == 0 or tot <= 0:
        return pd.DataFrame({"商品累计占比_%": [0.0, 100.0], "销量累计占比_%": [0.0, 0.0]})
    x = np.concatenate(([0.0], np.arange(1, n + 1) / n * 100.0))
    y = np.concatenate(([0.0], np.cumsum(s) / tot * 100.0))
    return pd.DataFrame({"商品累计占比_%": x, "销量累计占比_%": y})


@st.cache_data(show_spinner=False)
def sales_price_band_stats(df: pd.DataFrame) -> pd.DataFrame:
    """按价格带汇总商品数、总销量、估算成交额及单品中位销量。"""
    work = df.copy()
    work["价格带"] = pd.cut(
        work["价格"], bins=PRICE_BAND_BINS, labels=PRICE_BAND_LABELS, right=False
    )
    g = (
        work.groupby("价格带", as_index=False, observed=False)
        .agg(
            商品数=("销量", "size"),
            总销量=("销量", "sum"),
            单品中位销量=("销量", "median"),
            估算成交额=("成交额", "sum"),
        )
    )
    s_tot = g["总销量"].sum()
    gmv_tot = g["估算成交额"].sum()
    g["销量占比_%"] = g["总销量"] / s_tot * 100 if s_tot else 0.0
    g["成交额占比_%"] = g["估算成交额"] / gmv_tot * 100 if gmv_tot else 0.0
    g["估算成交额_万元"] = g["估算成交额"] / 10000.0
    return g


@st.cache_data(show_spinner=False)
def sales_group_stats(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """按指定维度汇总动销指标（商品数、有销量条数、总销量、中位/均销量、成交额与件均价）。"""
    g = (
        df.groupby(key, as_index=False)
        .agg(
            商品数=("销量", "size"),
            有销量条数=("销量", lambda s: int((s > 0).sum())),
            总销量=("销量", "sum"),
            单品中位销量=("销量", "median"),
            单品均销量=("销量", "mean"),
            估算成交额=("成交额", "sum"),
        )
    )
    s_tot = g["总销量"].sum()
    gmv_tot = g["估算成交额"].sum()
    g["销量占比_%"] = g["总销量"] / s_tot * 100 if s_tot else 0.0
    g["成交额占比_%"] = g["估算成交额"] / gmv_tot * 100 if gmv_tot else 0.0
    g["估算成交额_万元"] = g["估算成交额"] / 10000.0
    g["件均价_元"] = (g["估算成交额"] / g["总销量"].replace(0, np.nan))
    return g.sort_values("总销量", ascending=False).reset_index(drop=True)


df_all, data_source_note = load_goods()

# 日本官方渠道按汇率折算后并入主样本，作为可与淘宝/天猫齐平的平台
_jp_count = len(load_jp())
if _jp_count:
    df_all = merge_jp_official(df_all)
    data_source_note = f"{data_source_note}｜并入日本官方渠道 {_jp_count} 条（按 1 日元≈0.048 元折算）"

# B 站会员购官方定价同样并入主样本，作为并列平台
_bili_count = len(load_bili())
if _bili_count:
    df_all = merge_bili_official(df_all)
    data_source_note = f"{data_source_note}｜并入 B 站会员购 {_bili_count} 条（官方定价，销量记 0）"

# 千岛谷子图鉴：官方发售价 + 社区热度，作为第五个并列平台
_qiandao_count = len(load_qiandao())
if _qiandao_count:
    df_all = merge_qiandao(df_all)
    data_source_note = f"{data_source_note}｜并入千岛图鉴 {_qiandao_count} 条（官方发售价，销量记 0）"

if df_all.empty:
    st.error("商品数据为空：请检查 data/ 目录下的 clean_goods.csv 或 raw_goods.csv。")
    st.stop()

# 品类口径：只看吧唧 / 纸制品 / 亚克力 / 毛绒 / 手办 五类实物周边（卡牌已在加载时排除）
_removed_by_cat = df_all["品类"].astype(str).isin(CATEGORY_EXCLUDE).sum()
_excluded_bili = 0
if BILI_FILE.exists():
    _raw_b = _read_csv_safe(BILI_FILE)
    if not _raw_b.empty and "品类" in _raw_b.columns:
        _excluded_bili = int(_raw_b["品类"].astype(str).isin(CATEGORY_EXCLUDE).sum())
if _removed_by_cat:
    df_all = df_all.loc[~df_all["品类"].astype(str).isin(CATEGORY_EXCLUDE)].reset_index(drop=True)
_total_cat_removed = int(_removed_by_cat) + int(_excluded_bili)
data_source_note = (
    f"{data_source_note}｜已整体排除卡牌类 {_total_cat_removed} 条"
    f"（淘宝/日本官方 {int(_removed_by_cat)} 条 + B站 {int(_excluded_bili)} 条），卡牌不属研究范围"
)

# ----------------------------------------------------------------------------
# 3. 自助筛选（侧边栏）
# ----------------------------------------------------------------------------
with st.sidebar:
    st.header("筛选条件")
    st.caption("调整任一条件后，全部图表即时重算并刷新。")

    all_cats = sorted(df_all["品类"].unique())
    all_src = sorted(df_all["IP来源"].unique())
    has_platform = "平台" in df_all.columns
    all_plat = sorted(df_all["平台"].unique()) if has_platform else []

    sel_cats = st.multiselect("品类", all_cats, default=all_cats)
    sel_src = st.multiselect("IP 来源", all_src, default=all_src)
    sel_plat = st.multiselect("平台 / 渠道", all_plat, default=all_plat) if all_plat else []

    has_shop = "店铺类型" in df_all.columns
    if has_shop:
        _shop_order = [s for s in ["旗舰店", "官方店", "专卖店", "专营店", "其他店铺", "未知"]
                       if s in set(df_all["店铺类型"].astype(str))]
        sel_shop = st.multiselect("店铺类型", _shop_order, default=_shop_order)
        _tb_all = df_all[df_all["平台"].isin(["淘宝", "天猫"])]
        _brand_n = int(_tb_all["店铺类型"].isin(BRAND_SHOP_TYPES).sum())
        _named = _tb_all["店铺类型"].astype(str).ne("未知")
        _tm_all = df_all[df_all["平台"] == "天猫"]
        _tb_only = df_all[df_all["平台"] == "淘宝"]
        st.caption(
            f"淘宝/天猫内品牌店铺（旗舰/官方/专卖/专营）{_brand_n:,} 条，"
            f"占该两平台样本 {_brand_n / max(len(_tb_all), 1):.1%}；"
            f"其中天猫 {int(_tm_all['店铺类型'].astype(str).ne('未知').sum()):,}/{len(_tm_all):,} 条可识别店铺名，"
            f"淘宝仅 {int(_tb_only['店铺类型'].astype(str).ne('未知').sum()):,}/{len(_tb_only):,} 条"
            "（淘宝列表页多数不显示店铺名），故该比例实际主要由天猫贡献。"
        )
    else:
        sel_shop = []

    kw = st.text_input(
        "商品关键词（角色 / IP / 款式）",
        placeholder="例如：蝴蝶忍、鬼灭之刃、吧唧",
        help="按商品标题包含的词筛选，用于现场查某个角色或某款商品。",
    )

    p_lo, p_hi = float(np.floor(df_all["价格"].min())), float(np.ceil(df_all["价格"].max()))
    if p_hi <= p_lo:  # 全部商品同价时滑块上下界不能相等
        p_hi = p_lo + 1.0
    price_lo, price_hi = st.slider(
        "价格区间（元）",
        min_value=p_lo,
        max_value=p_hi,
        value=(p_lo, p_hi),
        step=1.0,
    )

    st.divider()
    st.caption("数据来源")
    st.write(data_source_note)
    with st.expander("口径说明"):
        st.markdown(
            "- **页面顶部 KPI 与市场大盘页**采用公开报告口径（艾媒咨询、前瞻产业研究院、闲鱼），"
            "为宏观年度数据，不随商品筛选条件变化，图表内已标注口径来源。\n"
            "- **品类结构、价格分布、格局对比三页**默认采用当前筛选后的商品样本口径，页面同步显示样本量。\n"
            "- 价格单位为元/件，销量单位为件，统计对象为样本内商品，不外推总体。"
        )

    st.markdown(
        _inline('<img class="side-chara" src="/app/static/chara_sit.png" alt="">'),
        unsafe_allow_html=True,
    )

mask = (
    df_all["品类"].isin(sel_cats)
    & df_all["IP来源"].isin(sel_src)
    & df_all["价格"].between(price_lo, price_hi)
)
if has_platform and sel_plat:
    mask &= df_all["平台"].isin(sel_plat)
if has_shop and sel_shop:
    mask &= df_all["店铺类型"].isin(sel_shop)
_kw = kw.strip()
if _kw and "商品名称" in df_all.columns:
    mask &= df_all["商品名称"].astype(str).str.contains(_kw, case=False, na=False)
f = df_all.loc[mask].copy()

# ----------------------------------------------------------------------------
# 4. 页面标题与 KPI
# ----------------------------------------------------------------------------
st.markdown(
    _inline(
        f"""
    <div class="hero">
      <div class="hero-kicker">Data Visualization · 个人项目</div>
      <h1>动漫谷子经济：市场大盘与品类结构</h1>
      <p>基于公开行业报告与多平台真实电商数据的交互式分析</p>
      <div class="hero-tags">
        <span>金尚美 · 42513102</span>
        <span>样本 {len(df_all):,} 条</span>
        <span>平台 {int(df_all['平台'].nunique()) if '平台' in df_all.columns else 0} 个</span>
        <span>2024—2029E 市场规模</span>
      </div>
      <img class="hero-chara" src="/app/static/chara_stand.png" alt="">
    </div>
    <p style="margin:-6px 0 14px; font-size:12.5px; color:#77809A;">
      题目：动漫谷子经济行业调研——基于公开报告与电商数据的市场大盘与品类结构分析
    </p>
    """
    ),
    unsafe_allow_html=True,
)

if f.empty:
    st.warning("当前筛选条件下没有商品记录，请放宽品类、IP 来源、平台或价格区间。")
    st.stop()

f["成交额"] = f["价格"] * f["销量"]
# 成交额只在淘宝/天猫成立：B站会员购、千岛、日本官方均无公开成交量，合并时销量记 0。
# 若把三者一并求和，等价于把「没有成交数据」当成「零成交」，会系统性压低成交额，故单独口径。
_has_plat = "平台" in f.columns
_third_mask = (
    f["平台"].isin(["淘宝", "天猫"]) if _has_plat else pd.Series(True, index=f.index)
)
turnover = f.loc[_third_mask, "成交额"].sum()
domestic_turnover = f.loc[_third_mask & (f["IP来源"] == "国谷"), "成交额"].sum()
_third_n = int(_third_mask.sum())

# 顶部 KPI 采用公开报告口径（宏观年度数据），不随商品筛选变化
_cagr_2629 = (
    (GUZI_MARKET.loc[GUZI_MARKET["年份"] == "2029E", "规模_亿元"].iloc[0]
     / GUZI_MARKET.loc[GUZI_MARKET["年份"] == "2026E", "规模_亿元"].iloc[0]) ** (1 / 3) - 1
)
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric(
    "2024 谷子经济规模",
    f"{GUZI_MARKET.loc[0, '规模_亿元']:,} 亿元",
    f"同比 +{GUZI_MARKET.loc[0, '增速_%']:.1f}%",
)
k2.metric(
    "2025 市场规模",
    f"{GUZI_MARKET.loc[1, '规模_亿元']:,} 亿元",
    f"同比 +{GUZI_MARKET.loc[1, '增速_%']:.1f}%",
)
k3.metric(
    "2029E 规模（预测）",
    f"{GUZI_MARKET.loc[3, '规模_亿元']:,} 亿元",
    f"2026—2029E CAGR {_cagr_2629:.1%}",
    delta_color="off",
)
k4.metric(
    "二次元周边 2016→2023",
    f"{DERIVED_MARKET['规模_亿元'].iloc[0]} → {DERIVED_MARKET['规模_亿元'].iloc[1]:,} 亿元",
    f"CAGR {DERIVED_CAGR:.1%}",
    delta_color="off",
)
k5.metric(
    "2025Q1 国谷 / 日谷交易额",
    "1.2 倍",
    "国风题材销量 +167%",
)
st.caption(
    "以上为公开报告口径的行业宏观数据，不随下方筛选条件变化。"
    "来源：艾媒咨询（2024、2026）、前瞻产业研究院（转引自戴俊骋，2025）、闲鱼（2025）。"
)
st.caption(
    f"当前筛选样本：{len(f):,} 条（全样本 {len(df_all):,} 条）· 均价 {f['价格'].mean():,.1f} 元 · "
    f"中位价 {f['价格'].median():,.1f} 元 · "
    f"淘宝/天猫样本成交额 {turnover / 10000:,.1f} 万元（{_third_n:,} 条，占筛选样本 "
    f"{_third_n / max(len(f), 1):.0%}）· 其中内国谷成交额占比 {domestic_turnover / turnover:.1%}"
    if turnover
    else f"当前筛选样本：{len(f):,} 条（全样本 {len(df_all):,} 条）"
)
st.caption(
    "成交额仅统计淘宝/天猫（以付款人数为销量代理）：B站会员购、千岛、日本官方无公开成交量，"
    "销量恒为 0，不参与成交额计算——它们只以价格与热度口径参与分析。"
)

st.markdown(
    _inline('<div class="tab-deco"><img src="/app/static/tab_deco.png" alt=""></div>'),
    unsafe_allow_html=True,
)

tab1, tab2, tab3, tab4, tab_shop, tab_bili, tab_chat, tab5, tab_sales = st.tabs(
    [
        "市场大盘",
        "品类结构",
        "价格分布",
        "格局对比",
        "商家",
        "渠道明细",
        "问价助手",
        "数据与口径",
        "销量分析",
    ]
)

# ----------------------------------------------------------------------------
# 市场大盘
# ----------------------------------------------------------------------------
with tab1:
    left, right = st.columns([3, 2])

    with left:
        fig = go.Figure()
        for label, color in [("实际", COLOR_ACTUAL), ("预测", COLOR_FORECAST)]:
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
                line=dict(color="#7C5CB0", width=2),
                text=[f"{v:.1f}%" for v in GUZI_MARKET["增速_%"]],
                textposition="top center",
            )
        )
        fig.update_layout(
            title="中国谷子经济市场规模与增速",
            xaxis=dict(type="category"),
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
        fig2.update_traces(line=dict(color="#9B6BE8", width=3), marker=dict(size=10))
        fig2.update_layout(
            yaxis_title="规模（亿元）",
            xaxis=dict(dtick=1, type="category"),
            margin=dict(t=60, b=10),
            height=260,
        )
        st.plotly_chart(fig2, width="stretch")
        st.caption("来源：前瞻产业研究院（转引自戴俊骋，2025）；报告仅披露端点值，5 年以上时序以艾媒报告为主。")

    st.divider()
    st.markdown("##### 另外三家机构：各有各的统计范围，分开列、不混算")
    st.caption(
        "艾媒的规模序列已在上面作为主图呈现，此处不重复。"
        "同一年份的「市场规模」，QuestMobile 给出 2400 亿元，艾瑞的 IP 潮玩口径只有 796 亿元，"
        "差异来自统计范围而非数据冲突。下表按机构分列，每张图只代表该机构自己的口径。"
    )

    _qa_data = pd.DataFrame(
        [
            ("谷子经济市场规模（2025，预计）", "2400 亿元"),
            ("谷子经济市场规模（2027，预计）", "突破 3000 亿元"),
            ("泛二次元活跃用户（2025.8）", "3.51 亿"),
            ("核心二次元活跃用户（2025.8）", "0.92 亿"),
            ("谷子兴趣用户（2025.8）", "3017.4 万"),
            ("谷子线上消费用户（2025.8）", "1235.8 万"),
            ("谷子兴趣用户 · 女性占比", "54.1%"),
            ("谷子兴趣用户 · 30 岁以下占比", "49%"),
            ("核心二次元用户 · 男性占比", "63%"),
            ("核心二次元用户 · 24 岁以下占比", "57.5%"),
            ("关注度 Top5 谷子 IP（2025.8）", "浪浪山小妖怪 / 王者荣耀 / LABUBU / 黑神话：悟空 / 哪吒 2"),
        ],
        columns=["指标", "数值"],
    )

    _ires_data = pd.DataFrame(
        [
            ("2025 年中国 IP 潮玩消费市场规模", "约 796 亿元"),
            ("2020—2024 年复合增速", "13.8%"),
            ("2027 年市场规模（预测）", "突破 1000 亿元"),
            ("2029 年市场规模（预测）", "接近 1300 亿元"),
            ("2024—2029 年复合增速（预测）", "11.3%"),
        ],
        columns=["指标", "数值"],
    )

    _cn_data = pd.DataFrame(
        [
            ("2020", "580", "实际"),
            ("2024", "1689", "实际"),
            ("2029E", "3089", "预测"),
        ],
        columns=["年份", "规模（亿元）", "类型"],
    )

    _t_qm, _t_ires, _t_cn = st.tabs(
        ["QuestMobile", "艾瑞咨询", "中研普华 + 企查查"]
    )

    with _t_qm:
        st.markdown("**统计范围**：谷子经济（含卡牌、潮玩等泛 IP 周边），并披露用户规模漏斗")
        _qm_users = pd.DataFrame(
            {
                "层级": ["泛二次元活跃用户", "核心二次元活跃用户", "谷子兴趣用户", "谷子线上消费用户"],
                "万人": [35100.0, 9200.0, 3017.4, 1235.8],
            }
        )
        _qm_size = pd.DataFrame({"年份": ["2025E", "2027E"], "规模": [2400, 3000]})
        _c1, _c2 = st.columns([3, 2])
        with _c1:
            _f = go.Figure(
                go.Funnel(
                    y=_qm_users["层级"],
                    x=_qm_users["万人"],
                    texttemplate="%{value:,.0f} 万人",
                    textinfo="text+percent initial",
                    marker=dict(color=["#C6DBEF", "#9ECAE1", "#6BAED6", "#2171B5"]),
                    connector=dict(line=dict(color="#F3CADC", width=1)),
                )
            )
            _f.update_layout(
                title="用户规模漏斗（2025 年 8 月）",
                height=340,
                margin=dict(t=55, b=10, l=10, r=10),
            )
            st.plotly_chart(_f, width="stretch")
        with _c2:
            _f = go.Figure(
                go.Bar(
                    x=_qm_size["年份"],
                    y=_qm_size["规模"],
                    text=[f"{v:,} 亿" for v in _qm_size["规模"]],
                    textposition="outside",
                    marker_color="#F58518",
                )
            )
            _f.update_layout(
                title="谷子经济规模（亿元）",
                height=340,
                xaxis=dict(type="category"),
                yaxis=dict(title="亿元", range=[0, 3600]),
                margin=dict(t=55, b=10),
                showlegend=False,
            )
            st.plotly_chart(_f, width="stretch")
        st.caption(
            "漏斗百分比为相对「泛二次元活跃用户」的转化比例。"
        )
        with st.expander("查看原始数据与用户画像"):
            st.dataframe(_qa_data, hide_index=True, width="stretch")
        st.caption("来源：QuestMobile《2025 年谷子经济行业报告》（2025.10），用户数据为 2025 年 8 月监测值。")
        st.markdown("[报告摘要原文](https://www.itopmarketing.com/info21158)")

    with _t_ires:
        st.markdown("**统计范围**：IP 潮玩消费市场（比谷子更宽的 IP 衍生消费，含盲盒、手办、毛绒等）")
        _ires_chart = pd.DataFrame(
            {
                "年份": ["2025", "2027E", "2029E"],
                "规模": [796, 1000, 1300],
                "类型": ["实际", "预测", "预测"],
            }
        )
        _f = go.Figure()
        for _t, _color in (("实际", "#54A24B"), ("预测", "#B5CFA8")):
            _part = _ires_chart[_ires_chart["类型"] == _t]
            _f.add_trace(
                go.Bar(
                    x=_part["年份"],
                    y=_part["规模"],
                    name=_t,
                    marker_color=_color,
                    text=[f"{v:,} 亿" for v in _part["规模"]],
                    textposition="outside",
                )
            )
        _f.update_layout(
            title="中国 IP 潮玩消费市场规模（亿元）",
            height=340,
            xaxis=dict(type="category"),
            yaxis=dict(title="亿元", range=[0, 1550]),
            legend=dict(orientation="h", y=1.14),
            margin=dict(t=60, b=10),
            bargap=0.5,
        )
        st.plotly_chart(_f, width="stretch")
        _mc1, _mc2 = st.columns(2)
        _mc1.metric("2020—2024 复合增速", "13.8%")
        _mc2.metric("2024—2029 复合增速（预测）", "11.3%")
        with st.expander("查看原始数据表"):
            st.dataframe(_ires_data, hide_index=True, width="stretch")
        st.caption("来源：艾瑞咨询《2025 年 IP 潮玩经济研究报告》（2025.12）。")
        st.markdown("[数据报道](http://www.jwview.com/jingwei/html/m/12-11/648397.shtml)")

    with _t_cn:
        st.markdown(
            "**统计范围**：谷子经济整体规模 + 供给侧企业存量。"
            "该研报写明「根据中研普华产业研究院及艾媒咨询数据」，规模序列与艾媒同源，"
            "因此本页重点看右侧的**企业存量**（艾媒没有的供给侧指标）。"
        )
        _c1, _c2 = st.columns([3, 2])
        with _c1:
            _cn_chart = pd.DataFrame(
                {"年份": ["2020", "2024", "2029E"], "规模": [580, 1689, 3089], "类型": ["实际", "实际", "预测"]}
            )
            _f = go.Figure()
            for _t, _color in (("实际", "#4C78A8"), ("预测", "#A8C4DC")):
                _part = _cn_chart[_cn_chart["类型"] == _t]
                _f.add_trace(
                    go.Bar(
                        x=_part["年份"],
                        y=_part["规模"],
                        name=_t,
                        marker_color=_color,
                        text=[f"{v:,}" for v in _part["规模"]],
                        textposition="outside",
                    )
                )
            _f.update_layout(
                title="谷子经济规模（亿元）",
                height=340,
                xaxis=dict(type="category"),
                yaxis=dict(title="亿元", range=[0, 3700]),
                legend=dict(orientation="h", y=1.14),
                margin=dict(t=60, b=10),
                bargap=0.5,
            )
            st.plotly_chart(_f, width="stretch")
        with _c2:
            _ent = pd.DataFrame({"年份": ["2015", "2025.6"], "企业数": [7.89, 700.0]})
            _f = go.Figure(
                go.Bar(
                    x=_ent["年份"],
                    y=_ent["企业数"],
                    text=["7.89 万家", "近 700 万家"],
                    textposition="outside",
                    marker_color="#F2C14E",
                )
            )
            _f.update_layout(
                title="谷子相关企业存量（万家）",
                height=340,
                xaxis=dict(type="category"),
                yaxis=dict(title="万家", type="log"),
                margin=dict(t=60, b=10),
                showlegend=False,
            )
            st.plotly_chart(_f, width="stretch")
        st.caption("企业存量纵轴为对数刻度：十年增长约 88 倍。")
        with st.expander("查看原始数据表"):
            st.dataframe(_cn_data, hide_index=True, width="stretch")
            st.dataframe(
                pd.DataFrame(
                    [
                        ("2015 年谷子相关企业存量", "7.89 万家"),
                        ("2025 年 6 月底相关企业存量", "接近 700 万家"),
                    ],
                    columns=["指标", "数值"],
                ),
                hide_index=True,
                width="stretch",
            )
        st.caption("来源：中研普华产业研究院、企查查数据（转引自 2025 年 9 月券商研报）。")
        st.markdown(
            "[研报原文](https://pdf.dfcfw.com/pdf/H3_AP202509041738805031_1.pdf)"
        )

    st.markdown("#### 结论")
    st.markdown(
        """
**① 生意还在变大，只是长得慢了。**
2024 年 1,689 亿元，2025 年 2,021 亿元，2026 年预计 2,265 亿元，2029 年预计 3,089 亿元。
增速从 2024 年的 40% 降到 2025 年的 20% 左右，往后几年预计每年 10% 上下。
这不是行业在缩水，而是从「猛涨」变成「慢慢涨」，每年新增的钱仍有上千亿元。

**② 三家机构给出的数字差很多，但说的是同一件事。**
艾媒只算谷子，说 2025 年是 2,021 亿元；QuestMobile 把卡牌、潮玩也算进去，说 2,400 亿元；
艾瑞只算 IP 潮玩这一块，说 796 亿元。统计范围不一样，数字没法直接比大小，
但三家都说「还在涨，只是涨得比以前慢」。

**③ 缺的不是喜欢的人，是肯付钱的人。**
泛二次元用户 3.5 亿，其中核心二次元 0.92 亿，对谷子感兴趣的 3,017 万，
真正在网上买过的只有 1,236 万——大约每 100 个泛二次元里只有 3 个人掏过钱。
也就是说，喜欢的人已经攒够了，接下来的增长主要看能不能让「感兴趣」变成「下单」，
而不是再扩大人群。

**④ 店越开越多，单店却越来越难。**
卖谷子的企业从 2015 年的 7.89 万家涨到 2025 年 6 月的近 700 万家；
但 2025 年上半年至少有 155 家门店关门或计划关门，连锁品牌也在缩店
（潮玩星球从 148 家减到 99 家、暴蒙从 59 家减到 22 家），
新开的 1,292 家店里，约 14% 一年内又关掉了。
一句话：整个盘子在做大，但里面的店在激烈地开开关关。
"""
    )
    st.caption("数据口径：①艾媒咨询 ②QuestMobile 2025.10、艾瑞咨询 2025.12 ③QuestMobile 2025.10 ④企查查、国际商报 2026")

    # ---- 结论下方的 AI 问答：基于同一份采集数据 ----
    st.markdown("##### 还有想问的？直接问 AI")
    st.caption(
        "基于本看板采集的商品库回答具体谷子的价格与品类问题；样本内没有的，允许联网补充，"
        "并会标明是哪一类来源。"
    )

    _m1_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if "m1_msgs" not in st.session_state:
        st.session_state["m1_msgs"] = []
    if "price_pool" not in st.session_state:
        st.session_state["price_pool"] = build_price_pool(df_all)
    _m1_pool = st.session_state["price_pool"]

    _m1_pending = st.session_state.pop("m1_pending", None)
    if _m1_pending:
        st.session_state["m1_q"] = _m1_pending

    _qc1, _qc2 = st.columns([4, 1])
    _m1_q = _qc1.text_input(
        "提问",
        placeholder="例如：初音未来雪未来吧唧大概多少钱？／吧唧为什么最便宜？",
        label_visibility="collapsed",
        key="m1_q",
    )
    _m1_ask = _qc2.button("提问", type="primary", width="stretch", key="m1_ask")

    _m1_hint = st.columns(3)
    for _i, _ex in enumerate(
        [
            "国谷为什么能在国内反超日谷",
            "哪个品类最赚钱，成交额占比最高",
            "门店大批关门，市场规模为什么还在涨",
        ]
    ):
        if _m1_hint[_i].button(_ex, key=f"m1_ex_{_i}", width="stretch"):
            st.session_state["m1_pending"] = _ex
            st.rerun()

    _question = _m1_pending if _m1_pending else (str(_m1_q or "").strip() if _m1_ask else "")

    if _question:
        st.session_state["m1_msgs"].append({"role": "user", "content": _question})
        if _m1_key:
            try:
                with st.spinner("正在检索商品库并组织回答…"):
                    _answer = llm_answer(_m1_pool, st.session_state["m1_msgs"][:-1], _question, _m1_key)
            except Exception as _exc:
                st.warning(f"模型调用失败：{_exc}")
                _answer = retrieval_answer(_m1_pool, _question)
        else:
            _answer = retrieval_answer(_m1_pool, _question)
        st.session_state["m1_msgs"].append({"role": "assistant", "content": _answer})

    for _m in st.session_state["m1_msgs"]:
        with st.chat_message(_m["role"]):
            st.markdown(_m["content"])

    if st.session_state["m1_msgs"]:
        if st.button("清空对话", key="m1_clear"):
            st.session_state["m1_msgs"] = []
            st.rerun()

# ----------------------------------------------------------------------------
# 品类结构
# ----------------------------------------------------------------------------
with tab2:
    st.markdown("#### 品类结构：各品类的销量与成交额分布")
    mode = st.radio(
        "统计口径",
        [
            "商品样本口径（当前筛选，含各官方渠道）",
            "报告口径（闲鱼 2025Q1 成交占比）",
        ],
        horizontal=True,
    )

    if mode.startswith("商品样本"):
        struct = structure_by(f, "品类")
        order = struct["品类"].tolist()[::-1]  # 横向柱由下往上，反转使占比最高者置顶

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
            share = struct.melt(
                id_vars="品类",
                value_vars=["销量占比_%", "成交额占比_%"],
                var_name="口径",
                value_name="占比_%",
            )
            fig = px.bar(
                share,
                x="占比_%",
                y="品类",
                color="口径",
                barmode="group",
                orientation="h",
                text="占比_%",
                title="销量占比与成交额占比对比",
                category_orders={"品类": order},
                color_discrete_sequence=[COLOR_ACTUAL, "#F58518"],
            )
            fig.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig.update_layout(
                legend=dict(orientation="h", y=-0.15, title=""),
                xaxis_title="占比（%）",
                yaxis_title="",
            )
            st.plotly_chart(fig, width="stretch")

        st.markdown("**结构表（当前筛选样本）**")
        st.dataframe(
            struct[["品类", "商品数", "销量", "成交额", "销量占比_%", "成交额占比_%", "均价_元"]].round(2),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            f"样本量 {len(f)} 条；占比为该筛选样本内的相对结构，不外推总体。"
            "销量与成交额实际只由淘宝/天猫贡献（以付款人数为销量代理）："
            "B站会员购、千岛、日本官方均无公开成交数据，销量按 0 计——"
            "其条数计入商品数，但不计入销量与成交额占比。"
        )

        if not struct.empty:
            top = struct.iloc[0]
            top_rev = struct.sort_values("成交额占比_%", ascending=False).iloc[0]
            same_lead = str(top["品类"]) == str(top_rev["品类"])
            if same_lead:
                _gap = float(top_rev["成交额占比_%"]) - float(top["销量占比_%"])
                if _gap > 3:
                    _rel = f"成交额占比比销量占比高 {_gap:.1f} 个百分点，说明该品类单价高于样本整体水平"
                elif _gap < -3:
                    _rel = f"成交额占比比销量占比低 {abs(_gap):.1f} 个百分点，说明该品类单价低于样本整体水平"
                else:
                    _rel = "两个占比接近，说明该品类单价与样本整体水平相近"
                lead_txt = (
                    f"销量占比与成交额占比最高的品类相同（均为「{top['品类']}」，"
                    f"销量 {top['销量占比_%']:.1f}%、成交额 {top['成交额占比_%']:.1f}%），{_rel}。"
                )
            else:
                lead_txt = (
                    f"销量占比最高的是「{top['品类']}」（{top['销量占比_%']:.1f}%），"
                    f"成交额占比最高的是「{top_rev['品类']}」（{top_rev['成交额占比_%']:.1f}%），"
                    "两者不一致，说明单价差异对成交额结构的贡献较大。"
                )
            _n_cats = struct["品类"].nunique()
            st.info(
                f"**结论**：当前筛选样本共 {len(f):,} 条、{_n_cats} 个品类，分布如下表。"
                f"{lead_txt}"
                "以上均为样本内相对结构，不外推总体。",
                icon="📌",
            )

    else:
        c1, c2 = st.columns([1, 1])
        with c1:
            fig = px.pie(
                CATEGORY_YUYU,
                names="品类",
                values="占比_%",
                hole=0.45,
                title="闲鱼口径品类成交占比（2025Q1）",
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
            fig.update_layout(showlegend=False, yaxis_title="占比（%）", xaxis_title="")
            st.plotly_chart(fig, width="stretch")

        st.markdown("**两套报告口径的品类占比差异**")
        cmp_df = pd.DataFrame(
            {
                "口径": ["闲鱼 2025Q1（成交额）", "戴俊骋 2025（人民论坛）"],
                "吧唧占比": ["64%", "约 40%"],
                "纸制品/卡牌占比": ["纸制品 19%", "卡牌类 30%—40%"],
                "亚克力占比": ["12%", "—"],
                "其他": ["5%", "约 20%"],
            }
        )
        st.dataframe(cmp_df, hide_index=True, width="stretch")
        st.caption(
            "差异主要源于统计平台与品类划分方式不同：二手平台成交口径、媒体评论口径与"
            "本看板电商成交口径不可直接比较。"
        )

        st.markdown("**纸制品内部结构（闲鱼 2025Q1 成交占比）**")
        d1, d2 = st.columns([3, 2])
        with d1:
            fig = px.bar(
                PAPER_DETAIL,
                x="占比_%",
                y="细分",
                orientation="h",
                text="占比_%",
                title="纸制品细分品类占比",
                color_discrete_sequence=["#F2C14E"],
            )
            fig.update_traces(texttemplate="%{text:.0f}%", textposition="outside")
            fig.update_layout(
                xaxis_title="占比（%）",
                yaxis_title="",
                yaxis=dict(categoryorder="total ascending"),
                showlegend=False,
                margin=dict(t=50, b=10),
            )
            st.plotly_chart(fig, width="stretch")
        with d2:
            st.dataframe(PAPER_DETAIL, hide_index=True, width="stretch")
            st.caption("「变化」为 2025Q1 相对 2024 年全年成交占比的方向。")

        st.markdown("**消费人群与频次**")
        st.dataframe(YUYU_AUDIENCE, hide_index=True, width="stretch")

        st.info(
            "**结论**：报告口径下吧唧（徽章）以 64% 的成交占比占据主导，纸制品 19%、"
            "亚克力 12%；纸制品内部向轻量化、易携带的拍立得、色纸、明信片集中。"
            "不同平台与划分方式下占比差异较大，需结合统一口径解读。",
            icon="📌",
        )

# ----------------------------------------------------------------------------
# 价格分布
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
            title="价格分布直方图（按 IP 来源）",
        )
        fig.update_layout(
            yaxis_title="商品数（条）", xaxis_title="价格（元/件）", legend_title="IP 来源"
        )
        st.plotly_chart(fig, width="stretch")

    st.markdown("**价格分位数表（当前筛选样本）**")
    q = price_stats(f)
    st.dataframe(q.round(1), hide_index=True, width="stretch")

    st.markdown("**国谷与日谷的价格差异（同品类对照）**")
    cross = price_cross(f)
    if not ("国谷中位价" in cross.columns and "日谷中位价" in cross.columns):
        st.caption("当前筛选仅包含单一 IP 来源，无法做同品类价差对照，请在上面同时选中「国谷」与「日谷」。")
    st.dataframe(cross.round(1), hide_index=True, width="stretch")

    p25, p_med, p75 = f["价格"].quantile([0.25, 0.5, 0.75])
    dom_med = f.loc[f["IP来源"] == "国谷", "价格"].median()
    imp_med = f.loc[f["IP来源"] == "日谷", "价格"].median()
    if pd.notna(dom_med) and pd.notna(imp_med):
        if imp_med > dom_med:
            cmp_txt = f"日谷中位价（{imp_med:.1f} 元）高于国谷（{dom_med:.1f} 元）"
        else:
            cmp_txt = f"国谷中位价（{dom_med:.1f} 元）高于日谷（{imp_med:.1f} 元）"
    else:
        cmp_txt = "当前样本仅含单一 IP 来源，无法比较国谷与日谷中位价"
    st.info(
        f"**结论**：样本价格 P25 {p25:.1f} 元、中位 {p_med:.1f} 元、P75 {p75:.1f} 元，"
        "呈低价高频 + 少量高价长尾形态，毛绒与手办抬高了长尾；"
        f"{cmp_txt}。价差受品类结构与样本量影响，仅供样本内参照。",
        icon="📌",
    )

    _jp_n = len(load_jp())
    _qd_n = len(load_qiandao())
    if _jp_n or _qd_n:
        st.caption(
            f"本页价格轴已包含官方渠道：日本官方通贩站点 {_jp_n} 条（日元按 1 日元 ≈ 0.048 元折算）、"
            f"千岛图鉴 {_qd_n} 条（品牌官方发售价，含税）。"
            "两者均无公开成交数据，不参与销量与成交额统计，仅以价格参与同轴比较。"
        )

# ----------------------------------------------------------------------------
# 格局对比
# ----------------------------------------------------------------------------
with tab4:
    st.markdown("#### 格局对比：同一平台内的国谷 vs 日谷价格")
    st.caption(
        "口径：只用**价格**比较，且只在**同一个平台内部**比较。B站会员购、千岛与日本官方只有官方定价、没有成交量字段，"
        "用价格可以让五个渠道落在同一维度上；分平台比较则排除了渠道定价体系的差异，剩下的价差才反映 IP 本身。"
    )

    IP_COLORS = {"国谷": COLOR_ACTUAL, "日谷": "#F58518"}
    _order: list[str] = []
    gg = f[f["IP来源"].isin(["国谷", "日谷"])].copy()
    if gg.empty:
        st.caption("当前筛选后没有国谷 / 日谷样本，无法进行格局对比。")
        plat = pd.DataFrame()
    else:
        plat = (
            gg.groupby(["平台", "IP来源"], as_index=False)["价格"]
            .agg(
                商品数="size",
                均价_元="mean",
                中位价_元="median",
                P25=lambda s: s.quantile(0.25),
                P75=lambda s: s.quantile(0.75),
            )
        )
        _order = [p for p in PLATFORM_ORDER if p in set(plat["平台"])]
        _order += [p for p in plat["平台"].unique() if p not in _order]
        plat["平台"] = pd.Categorical(plat["平台"], categories=_order, ordered=True)
        plat = plat.sort_values(["平台", "IP来源"]).reset_index(drop=True)

        c1, c2 = st.columns(2)
        with c1:
            fig = px.bar(
                plat, x="平台", y="中位价_元", color="IP来源", barmode="group",
                text="中位价_元", color_discrete_map=IP_COLORS,
                title="各平台内 国谷 vs 日谷 价格中位数（元）",
            )
            fig.update_traces(texttemplate="%{text:,.1f}", textposition="outside")
            fig.update_layout(
                xaxis=dict(type="category", title=""),
                yaxis_title="中位价（元）", legend_title="", margin=dict(t=60),
            )
            st.plotly_chart(fig, width="stretch")

        with c2:
            comp = (
                f["IP来源"].astype(str).value_counts().rename_axis("IP来源").reset_index(name="商品数")
            )
            fig = px.pie(
                comp, names="IP来源", values="商品数", hole=0.45,
                title="IP 来源构成（商品数口径）",
                color="IP来源",
                color_discrete_map={**IP_COLORS, "其他IP": "#9AA5B1", "未知": "#C9D2DC"},
            )
            fig.update_traces(textinfo="label+percent")
            fig.update_layout(margin=dict(t=60))
            st.plotly_chart(fig, width="stretch")
            st.caption("圆环按**商品数**统计（不按成交额）：成交额受品类结构与单条爆款影响大，商品数更能反映供给端构成。")

        fig = px.box(
            gg, x="平台", y="价格", color="IP来源",
            color_discrete_map=IP_COLORS, points=False,
            title="各平台内 价格分布（箱线图，对数轴，元）",
        )
        fig.update_layout(
            xaxis=dict(type="category", title="", categoryorder="array", categoryarray=_order),
            yaxis=dict(type="log", title="价格（元，对数轴）"), legend_title="",
            boxmode="group", margin=dict(t=60),
        )
        st.plotly_chart(fig, width="stretch")

        st.dataframe(
            plat[["平台", "IP来源", "商品数", "均价_元", "中位价_元", "P25", "P75"]].round(1),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "注：谷子价格长尾明显（手办可达千元级），均值易被高价商品拉高，故以**中位数**为主比较口径，箱线图展示四分位区间。"
        )

    # 关联性检验：品类 × IP 来源（可选依赖 scipy）
    st.markdown("**品类与 IP 来源的关联性检验**")
    try:
        from scipy.stats import chi2_contingency

        ct_src = f[f["IP来源"].isin(["国谷", "日谷"])]
        ct = pd.crosstab(ct_src["品类"], ct_src["IP来源"], values=ct_src["销量"], aggfunc="sum").fillna(0)
        if ct.shape[0] > 1 and ct.shape[1] > 1:
            chi2, p, dof, _ = chi2_contingency(ct)
            verdict = (
                "拒绝独立假设：品类与 IP 来源的销量结构存在显著关联"
                if p < 0.05
                else "不能拒绝独立假设：样本内未见显著关联"
            )
            st.write(f"卡方统计量 χ² = {chi2:.3f}，自由度 = {dof}，p 值 = {p:.4f} → {verdict}")
            st.caption("检验基于当前筛选样本的品类 × IP 来源销量列联表；样本量变化时结论可能随之变化。")
        else:
            st.caption("当前筛选后列联表维度不足，无法进行卡方检验。")
    except ImportError:
        st.caption("未安装 scipy，卡方检验跳过；安装后（pip install scipy）可自动启用。")
    except ValueError:
        st.caption("列联表存在全零行或列，卡方检验不适用。")

    st.markdown("**供给侧信号：总量扩张、经营分化**")
    st.dataframe(SUPPLY_SIDE, hide_index=True, width="stretch")

    # 平台内价格对比：中位数倍数（B站/日本官方也参与，因都有价格）
    _lines: list[str] = []
    if not plat.empty:
        for _p in _order:
            _sub = plat[plat["平台"] == _p]
            _d = _sub[_sub["IP来源"] == "国谷"]
            _i = _sub[_sub["IP来源"] == "日谷"]
            if _d.empty and _i.empty:
                continue
            if _d.empty or _i.empty:
                _only = _i if _d.empty else _d
                _name = "日谷" if _d.empty else "国谷"
                _lines.append(
                    f"样本内{_p}：只有{_name} {int(_only['商品数'].iloc[0])} 件，"
                    f"中位价 {float(_only['中位价_元'].iloc[0]):.1f} 元，无同平台对照"
                )
                continue
            _dm = float(_d["中位价_元"].iloc[0])
            _im = float(_i["中位价_元"].iloc[0])
            if _im > 0 and _dm > 0:
                _r = _dm / _im
                _rel = f"国谷中位价高 {_r:.1f} 倍" if _r >= 1 else f"日谷中位价高 {1 / _r:.1f} 倍"
                _lines.append(
                    f"样本内{_p}：国谷中位价 {_dm:.1f} 元（{int(_d['商品数'].iloc[0])} 件）、"
                    f"日谷 {_im:.1f} 元（{int(_i['商品数'].iloc[0])} 件），{_rel}"
                )

    _cmp_txt = "；".join(_lines) if _lines else "当前筛选下可比平台样本不足，暂不比较平台内价差"
    st.info(
        f"**结论（平台内价格对比）**：{_cmp_txt}。"
        "同一平台内的价差排除了渠道定价体系与成交量口径的影响；"
        "报告口径 2025Q1 闲鱼国谷交易额为日谷 1.2 倍，交易额差异更多来自销量而非单价。",
        icon="📌",
    )

# ----------------------------------------------------------------------------
# 商家：只看淘宝、天猫上的真实店铺
# ----------------------------------------------------------------------------
with tab_shop:
    st.markdown("#### 商家：谁在卖谷子")
    st.caption(
        "本页只看淘宝、天猫上的第三方店铺——只有这里才有真正的「商家」：有店铺名、有付款人数。"
        "B站会员购、千岛、日本官方是各平台的官方账号，不算商家，不纳入本页统计。"
    )

    _sh = f[f["平台"].isin(["淘宝", "天猫"])].copy()
    if _sh.empty:
        st.warning("当前筛选条件下没有淘宝/天猫样本，请放宽侧边栏条件。")
    else:
        if "店铺" not in _sh.columns:
            _sh["店铺"] = "未知"
        _sh["店铺"] = (
            _sh["店铺"].fillna("未知").astype(str).str.strip().replace("", "未知")
        )

        def _clean_shop_name(name: str) -> str:
            """去掉淘宝列表页带进店铺名的角标前缀（回头客X万 / 关注 / N年老店）。"""
            raw = str(name)
            t = re.sub(r"^(回头客[\d\.]*万?|关注|[\d]+年老店)\s*", "", raw).strip()
            t = re.sub(r"^的店\s*", "", t)
            return t or raw

        _sh["店铺"] = _sh["店铺"].map(_clean_shop_name)
        if "店铺类型" not in _sh.columns:
            _sh["店铺类型"] = "未知"
        _sh["店铺类型"] = (
            _sh["店铺类型"].fillna("未知").astype(str).str.strip().replace("", "未知")
        )
        _sh["销量"] = (
            pd.to_numeric(_sh["销量"], errors="coerce").fillna(0)
            if "销量" in _sh.columns
            else 0
        )

        _named = _sh[_sh["店铺"] != "未知"]
        _brand_n = int(_sh["店铺类型"].isin(BRAND_SHOP_TYPES).sum())
        _brand_rate = _brand_n / max(len(_sh), 1)
        _max_one = int(_named["店铺"].value_counts().iloc[0]) if len(_named) else 0

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("样本商品数", f"{len(_sh):,} 条")
        c2.metric("可识别店铺", f"{_named['店铺'].nunique():,} 家")
        c3.metric("品牌店铺占比", f"{_brand_rate:.1%}")
        c4.metric("单店最多在售", f"{_max_one:,} 件")

        st.caption(
            f"淘宝/天猫 {len(_sh):,} 条样本里，{len(_named):,} 条能识别出店铺名；"
            f"品牌店铺（旗舰/官方/专卖/专营）{_brand_n:,} 条，占 {_brand_rate:.1%}。"
            "淘宝列表页多数不显示店铺名，这部分主要是天猫贡献的。"
        )

        # ---- 店铺类型：数量与价格 ----
        st.markdown("**店铺类型：谁在卖、卖什么价**")
        _tp = (
            _sh.groupby("店铺类型", as_index=False)
            .agg(商品数=("价格", "size"), 中位价=("价格", "median"))
        )
        _order = [t for t in [*BRAND_SHOP_TYPES, "其他店铺", "未知"] if t in set(_tp["店铺类型"])]
        _tp["_o"] = _tp["店铺类型"].map({t: i for i, t in enumerate(_order)})
        _tp = _tp.sort_values("_o").drop(columns="_o")

        ct1, ct2 = st.columns([1.2, 1])
        with ct1:
            fig = px.bar(
                _tp,
                x="店铺类型",
                y="商品数",
                text="商品数",
                title="各店铺类型的在售商品数（条）",
                color="商品数",
                color_continuous_scale=["#F7D3E1", "#EC6A9C", "#8E2457"],
            )
            fig.update_traces(textposition="outside")
            fig.update_layout(
                xaxis_title="",
                yaxis=dict(title="商品数（条）", range=[0, float(_tp["商品数"].max()) * 1.25]),
                coloraxis_showscale=False,
                margin=dict(t=60, b=10),
            )
            st.plotly_chart(fig, width="stretch")
        with ct2:
            fig = px.bar(
                _tp,
                x="店铺类型",
                y="中位价",
                text="中位价",
                title="各店铺类型的价格中位数（元/件）",
                color="中位价",
                color_continuous_scale=["#E7DAFF", "#A66BEA", "#5B2C86"],
            )
            fig.update_traces(texttemplate="%{text:.1f}", textposition="outside")
            fig.update_layout(
                xaxis_title="",
                yaxis=dict(title="中位价（元/件）", range=[0, float(_tp["中位价"].max()) * 1.25]),
                coloraxis_showscale=False,
                margin=dict(t=60, b=10),
            )
            st.plotly_chart(fig, width="stretch")

        # ---- 在售最多的店铺 ----
        st.markdown("**在售最多的店铺（按商品数）**")
        _top = (
            _named.groupby(["店铺", "店铺类型"], as_index=False)
            .agg(
                商品数=("价格", "size"),
                中位价=("价格", "median"),
                累计付款人数=("销量", "sum"),
            )
            .sort_values("商品数", ascending=False)
            .head(15)
        )
        _top["店铺短名"] = [
            (s if len(s) <= 16 else s[:15] + "…") for s in _top["店铺"].astype(str)
        ]
        st.dataframe(
            _top.assign(
                中位价=_top["中位价"].round(1),
                累计付款人数=_top["累计付款人数"].round(0).astype(int),
            )[["店铺", "店铺类型", "商品数", "中位价", "累计付款人数"]],
            hide_index=True,
            width="stretch",
        )
        fig = px.bar(
            _top.iloc[::-1],
            x="商品数",
            y="店铺短名",
            orientation="h",
            text="商品数",
            title="在售商品数最多的 15 家店铺",
            color="中位价",
            color_continuous_scale=["#F7D3E1", "#EC6A9C", "#8E2457"],
        )
        fig.update_traces(textposition="outside")
        fig.update_layout(
            xaxis=dict(title="在售商品数（条）", range=[0, float(_top["商品数"].max()) * 1.2]),
            yaxis_title="",
            coloraxis_colorbar=dict(title="中位价<br>（元）"),
            margin=dict(t=60, b=10),
        )
        st.plotly_chart(fig, width="stretch")
        st.caption(
            "颜色代表该店的中位价：同样在售商品数下，颜色越深说明这家店卖得越贵。"
            "挂牌多不等于卖得好，真正的成交热度看「累计付款人数」一列。"
        )

        # ---- 店铺 × 品类 价格 ----
        st.markdown("**在售最多的 12 家店铺 × 品类 价格中位数（元/件）**")
        _shops12 = _named["店铺"].value_counts().head(12).index.tolist()
        _hm = (
            _named[_named["店铺"].isin(_shops12)]
            .pivot_table(index="店铺", columns="品类", values="价格", aggfunc="median")
            .reindex(_shops12)
        )
        _cats = [c for c in ["吧唧（徽章）", "纸制品", "亚克力制品", "毛绒", "手办", "其他"] if c in _hm.columns]
        _hm = _hm[_cats]
        _hm_show = _hm.round(0)
        _hm_show.index = [
            (s if len(s) <= 14 else s[:13] + "…") for s in _hm_show.index.astype(str)
        ]
        fig = px.imshow(
            _hm_show,
            text_auto=".0f",
            aspect="auto",
            color_continuous_scale=["#FFF3F8", "#F6A6C2", "#B93F73"],
        )
        fig.update_layout(
            xaxis_title="",
            yaxis_title="",
            coloraxis_colorbar=dict(title="元/件"),
            margin=dict(t=20, b=10),
        )
        st.plotly_chart(fig, width="stretch")
        st.caption(
            "空格表示这家店在当前筛选下没有该品类的样本。同一家店内横向比较，"
            "能看出它主打哪个价位带；跨店竖向比较，能看同一品类的店铺间价差。"
        )

        # ---- 商家结论 ----
        _brand_price = _sh.loc[_sh["店铺类型"].isin(BRAND_SHOP_TYPES), "价格"]
        _other_price = _sh.loc[~_sh["店铺类型"].isin(BRAND_SHOP_TYPES), "价格"]
        _line = f"品牌店铺 {len(_brand_price):,} 条，中位价 {_brand_price.median():.1f} 元"
        if len(_other_price):
            _line += (
                f"；其他店铺 {len(_other_price):,} 条，中位价 {_other_price.median():.1f} 元"
            )
        _line += f"。可识别店铺 {_named['店铺'].nunique():,} 家，其中在售最多的 1 家挂 {_max_one} 件。"
        st.info(
            f"**结论（商家）**：{_line}"
            "品牌店铺由品牌或授权方直营，价格贴近官方定价；其他店铺含个人卖家与非授权经销，"
            "价格更分散。这也解释了为什么单看「市场有多大」看不出差别——"
            "同一款谷子在不同店铺能差出好几倍，选对店铺比选对时点更影响到手价。",
            icon="📌",
        )

# ----------------------------------------------------------------------------
# ----------------------------------------------------------------------------
# 渠道明细（全平台：价格 + 热度；数据已并入主样本，此处按平台并列拆开看）
# ----------------------------------------------------------------------------
with tab_bili:
    st.markdown("#### 渠道明细：各平台的价格与热度")
    st.caption(
        "五个渠道并列：淘宝、天猫为第三方店铺（价格是成交口径，热度只有「付款人数」）；"
        "B站会员购、千岛为官方发售价（都公开「想要人数」）；日本官方为官方定价（不公开任何热度）。"
        "五种口径不可相加、不可互换，页面按各自口径分别标注；这些数据同时已并入主样本参与价格分析。"
    )

    if f.empty:
        st.warning("当前筛选条件下没有商品记录，请放宽侧边栏条件。")
    else:
        # 统一热度列：淘宝/天猫=付款人数（销量），B站=想要人数，日本官方=不公开
        ch = f.copy()
        ch["热度"] = np.nan
        ch["热度口径"] = "不公开"
        _m_tb = ch["平台"].isin(["淘宝", "天猫"])
        if "销量" in ch.columns:
            ch.loc[_m_tb, "热度"] = pd.to_numeric(ch.loc[_m_tb, "销量"], errors="coerce")
        ch.loc[_m_tb, "热度口径"] = "付款人数"
        _m_bi = ch["平台"] == "B站会员购"
        if "想要人数" in ch.columns:
            ch.loc[_m_bi, "热度"] = pd.to_numeric(ch.loc[_m_bi, "想要人数"], errors="coerce")
        ch.loc[_m_bi, "热度口径"] = "想要人数"
        _m_qd = ch["平台"] == "千岛"
        if "想要人数" in ch.columns:
            ch.loc[_m_qd, "热度"] = pd.to_numeric(ch.loc[_m_qd, "想要人数"], errors="coerce")
        ch.loc[_m_qd, "热度口径"] = "想要人数"
        ch.loc[ch["平台"] == "日本官方", "热度口径"] = "不公开"

        _present = list(ch["平台"].dropna().unique())
        _ordered = [p for p in PLATFORM_ORDER if p in _present]
        _ordered += [p for p in sorted(_present) if p not in _ordered]

        scope = st.radio(
            "平台范围",
            ["全部平台"] + _ordered,
            horizontal=True,
            key="ch_scope",
        )
        sub = ch if scope == "全部平台" else ch[ch["平台"] == scope]

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("样本数", f"{len(sub):,} 条")
        c2.metric("价格中位数", f"{sub['价格'].median():,.1f} 元")
        c3.metric("价格 P75", f"{sub['价格'].quantile(0.75):,.1f} 元")
        _heat_vals = sub["热度"].dropna()
        _heat_unit = str(sub["热度口径"].iloc[0]) if len(sub) else "不公开"
        if scope == "全部平台":
            c4.metric("覆盖平台", f"{sub['平台'].nunique()} 个")
        elif _heat_unit == "不公开" or _heat_vals.empty:
            c4.metric("热度", "不公开")
        elif _heat_unit == "想要人数":
            c4.metric("累计想要人数", f"{_heat_vals.sum() / 10000:,.1f} 万人")
        else:
            c4.metric("累计付款人数", f"{_heat_vals.sum():,.0f} 人")

        # ---- 价格：各平台分布 + 中位价 ----
        left, right = st.columns([1.3, 1])
        with left:
            fig = px.box(
                ch,
                x="平台",
                y="价格",
                color="品类",
                points="outliers",
                title="各平台价格分布（按品类着色，含全部渠道）",
            )
            fig.update_yaxes(type="log", title_text="价格（元/件，对数轴）", dtick=1, tickformat=",.0f")
            fig.update_xaxes(title_text="", categoryorder="array", categoryarray=_ordered)
            fig.update_layout(
                legend=dict(orientation="h", y=-0.18, title=""),
                margin=dict(t=60, b=70),
            )
            st.plotly_chart(fig, width="stretch")

        with right:
            med = (
                ch.groupby("平台", as_index=False)
                .agg(样本数=("价格", "size"), 中位价=("价格", "median"))
                .sort_values("中位价", ascending=True)
            )
            fig = px.bar(
                med,
                x="中位价",
                y="平台",
                orientation="h",
                text="中位价",
                title="各平台价格中位数（元/件）",
                color="中位价",
                color_continuous_scale=["#F7D3E1", "#EC6A9C", "#8E2457"],
            )
            fig.update_traces(texttemplate="%{text:.1f}", textposition="outside")
            fig.update_layout(
                xaxis=dict(
                    title="中位价（元/件）",
                    range=[0, float(med["中位价"].max()) * 1.30],
                ),
                yaxis_title="",
                coloraxis_showscale=False,
                margin=dict(t=60, b=10),
            )
            st.plotly_chart(fig, width="stretch")

        # ---- 平台 × 品类 中位价对照 ----
        st.markdown("**平台 × 品类 价格中位数对照（元/件）**")
        piv = ch.pivot_table(index="品类", columns="平台", values="价格", aggfunc="median")
        piv = piv[[p for p in _ordered if p in piv.columns]]
        piv = piv.reset_index()
        _third = ch[ch["平台"].isin(["淘宝", "天猫"])].groupby("品类")["价格"].median()
        _official = ch[ch["平台"].isin(["B站会员购", "日本官方", "千岛"])].groupby("品类")["价格"].median()
        piv["第三方中位价"] = piv["品类"].map(_third)
        piv["官方中位价"] = piv["品类"].map(_official)
        piv["官方/第三方"] = (
            piv["官方中位价"] / piv["第三方中位价"].replace(0, np.nan)
        ).round(2)
        _piv_show = (
            piv.round(1)
            .sort_values("第三方中位价", ascending=False)
            .astype(object)
            .where(lambda d: d.notna(), "—")
            .astype(str)
        )
        st.dataframe(_piv_show, hide_index=True, width="stretch")
        st.caption(
            "「官方/第三方」为 B站、日本官方与千岛合并后的中位价，除以淘宝+天猫合并中位价；"
            ">1 表示官方渠道更贵。两者定价机制不同（官方定价 vs 店铺成交价），差值不代表溢价或折价。"
        )

        # ---- 店铺来源结构：品牌店铺 vs 其他店铺 ----
        if "店铺类型" in ch.columns and ch["店铺类型"].notna().any():
            st.markdown("**店铺来源结构：品牌店铺 vs 其他店铺**")
            _st = ch.copy()
            _st["店铺类型"] = _st["店铺类型"].fillna("未知").astype(str)
            _cnt = (
                _st.groupby(["平台", "店铺类型"]).size().unstack(fill_value=0).astype(int)
            )
            _cnt = _cnt.reindex(index=[p for p in _ordered if p in _cnt.index])
            _cnt["合计"] = _cnt.sum(axis=1)
            _med = (
                _st.groupby(["平台", "店铺类型"])["价格"].median().unstack()
            ).round(1)
            _med = _med.reindex(index=[p for p in _ordered if p in _med.index])
            cs1, cs2 = st.columns([1, 1])
            with cs1:
                st.caption("各平台店铺类型商品数（条）")
                st.dataframe(_cnt, width="stretch")
            with cs2:
                st.caption("各平台店铺类型价格中位数（元/件）")
                st.dataframe(
                    _med.astype(object).where(_med.notna(), "—").astype(str),
                    width="stretch",
                )
            _tb = ch[ch["平台"].isin(["淘宝", "天猫"])]
            _brand = _tb[_tb["店铺类型"].isin(BRAND_SHOP_TYPES)]["价格"]
            _other = _tb[~_tb["店铺类型"].isin(BRAND_SHOP_TYPES)]["价格"]
            _brand_n = int(_tb["店铺类型"].isin(BRAND_SHOP_TYPES).sum())
            _brand_share = _brand_n / max(len(_tb), 1)
            _msg = (
                f"淘宝/天猫内品牌店铺（旗舰/官方/专卖/专营）{_brand_n:,} 条，"
                f"占两平台样本 {_brand_share:.1%}"
            )
            if len(_brand) and len(_other):
                _msg += (
                    f"；品牌店铺中位价 {_brand.median():.1f} 元，"
                    f"其他店铺 {_other.median():.1f} 元（{len(_other)} 条）"
                )
            st.caption(
                _msg + "。品牌店铺由品牌或授权方直营，价格更接近官方定价；"
                "「其他店铺」含个人卖家与非授权经销，价格离散度更高，看板可只勾选品牌店铺做稳健性对照。"
                "需注意淘宝列表页多数不显示店铺名，该比例主要由天猫贡献。"
            )

        # ---- 跨平台热度对照 ----
        st.markdown("**跨平台热度对照：各平台能观测到的热度字段**")
        _heat = []
        for _p in _ordered:
            _s = ch[ch["平台"] == _p]
            if _s.empty:
                continue
            _unit = str(_s["热度口径"].iloc[0])
            _hv = _s["热度"].dropna()
            if _hv.empty:
                continue
            _by_cat = _s.dropna(subset=["热度"]).groupby("品类")["热度"].sum()
            _heat.append((_p, f"累计{_unit}", _unit, _by_cat, len(_s), float(_hv.sum())))

        if not _heat:
            st.caption("当前筛选下没有可用的热度字段（日本官方渠道不公开热度）。")
        else:
            _tbl = pd.DataFrame(
                [
                    {
                        "平台": _p,
                        "热度字段": _lab,
                        "单位/口径": ("人（未成交）" if _u == "想要人数" else "人（已成交）"),
                        "样本商品数": _n,
                        "累计热度": int(_tot),
                        "覆盖品类数": int((_s > 0).sum()),
                    }
                    for _p, _lab, _u, _s, _n, _tot in _heat
                ]
            )
            c_h1, c_h2 = st.columns([1.1, 1])
            with c_h1:
                st.dataframe(_tbl, hide_index=True, width="stretch")
                st.caption(
                    "日本官方渠道不公开销量与想要数，故不进入本表；"
                    "付款人数是已成交口径、想要人数仅反映收藏意向，两者量级不可直接比较。"
                )
            with c_h2:
                _idx = []
                for _p, _lab, _u, _s, _n, _tot in _heat:
                    _mx = float(_s.max()) or 1.0
                    for _cat, _v in _s.items():
                        _idx.append({"品类": _cat, "平台": _p, "热度指数": round(float(_v) / _mx * 100, 1)})
                _idx_df = pd.DataFrame(_idx)
                fig_h = px.bar(
                    _idx_df,
                    x="品类",
                    y="热度指数",
                    color="平台",
                    barmode="group",
                    text="热度指数",
                    title="分品类热度结构对照（平台内归一化，最高=100）",
                )
                fig_h.update_traces(texttemplate="%{text:.0f}", textposition="outside")
                fig_h.update_layout(
                    yaxis_title="平台内热度指数",
                    xaxis_title="",
                    legend=dict(orientation="h", y=1.14, title=""),
                    margin=dict(t=80, b=10),
                )
                st.plotly_chart(fig_h, width="stretch")

        # ---- 明细表 ----
        st.markdown(f"**商品明细（{scope}，按热度排序，前 50 条）**")
        _cols = [c for c in ["商品名称", "品类", "价格", "平台", "热度", "热度口径", "IP来源", "IP授权"] if c in sub.columns]
        _sorted = sub.sort_values("热度", ascending=False, na_position="last")
        st.dataframe(_sorted[_cols].head(50), hide_index=True, width="stretch")

        # ---- 渠道结论 ----
        _lines = []
        _med_all = ch.groupby("平台")["价格"].median().sort_values(ascending=False)
        if len(_med_all) >= 2:
            _hi, _lo = _med_all.index[0], _med_all.index[-1]
            _lines.append(
                f"价格中位数最高的是{_hi}（{_med_all.iloc[0]:.1f} 元），"
                f"最低的是{_lo}（{_med_all.iloc[-1]:.1f} 元），相差 {_med_all.iloc[0] / max(_med_all.iloc[-1], 0.01):.1f} 倍"
            )
        _tb_n = int((ch["平台"].isin(["淘宝", "天猫"])).sum())
        _bi_n = int((ch["平台"] == "B站会员购").sum())
        _qd_n = int((ch["平台"] == "千岛").sum())
        _jp_n = int((ch["平台"] == "日本官方").sum())
        _lines.append(
            f"样本构成为淘宝/天猫 {_tb_n:,} 条、B站会员购 {_bi_n:,} 条、"
            f"千岛 {_qd_n:,} 条、日本官方 {_jp_n:,} 条"
        )
        if not _heat_vals.empty and scope != "全部平台":
            _lines.append(f"该渠道累计{_heat_unit} {_heat_vals.sum():,.0f}")
        st.info("**渠道结论**：" + "；".join(_lines) + "。", icon="📌")

# 问价助手（LLM 工具调用；无 API Key 时降级为纯检索）
# ----------------------------------------------------------------------------
with tab_chat:
    st.markdown("#### 问价助手：具体谷子的跨平台价格对照")
    st.caption(
        "在已采集的商品库里检索单品并汇总各平台价格。数据为采集快照、非实时报价；"
        "淘宝/天猫为第三方成交口径，B站会员购为官方定价口径，闲鱼无单品级数据。"
    )

    if "chat_msgs" not in st.session_state:
        st.session_state["chat_msgs"] = []
    if "price_pool" not in st.session_state:
        st.session_state["price_pool"] = build_price_pool(df_all)
    chat_pool = st.session_state["price_pool"]

    with st.expander("模型状态", expanded=False):
        api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        if api_key:
            st.success("已连接 DeepSeek（deepseek-chat），并启用 DeepSeek 联网搜索（共用同一 Key）。")
        else:
            st.info(
                "未检测到环境变量 DEEPSEEK_API_KEY，当前为纯检索模式（关键词搜索 + 平台汇总表）。"
                "设置该环境变量后重启看板即可启用模型回答与联网补充。"
            )
        st.caption(
            f"检索池 {len(chat_pool):,} 条：淘宝/天猫主样本 + B站会员购、千岛、日本官方渠道；"
            "含店铺与商品链接，可逐条落到具体渠道。"
        )

    ex_cols = st.columns(3)
    for _i, _ex in enumerate(["Sega 蝴蝶忍 持刀 手办", "初音未来 雪未来 吧唧", "文豪野犬 吧唧"]):
        if ex_cols[_i].button(_ex, key=f"ex_q_{_i}", width="stretch"):
            st.session_state["pending_q"] = _ex

    if st.session_state["chat_msgs"]:
        if st.button("清空对话", type="secondary"):
            st.session_state["chat_msgs"] = []
            st.rerun()

    for _m in st.session_state["chat_msgs"]:
        with st.chat_message(_m["role"]):
            st.markdown(_safe_md(_m["content"]))

    typed = st.chat_input("问一个具体谷子，例如：初音雪未来吧唧多少钱")
    question = typed or st.session_state.pop("pending_q", None)

    if question:
        st.session_state["chat_msgs"].append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            _hit_rows, _hit_meta = search_goods_ex(chat_pool, question, top_n=6)
            render_hit_block(_hit_rows, _hit_meta, question)
            if api_key:
                try:
                    with st.spinner("正在检索商品库并组织回答…"):
                        answer = llm_answer(
                            chat_pool, st.session_state["chat_msgs"][:-1], question, api_key
                        )
                except Exception as exc:
                    st.warning(f"模型调用失败：{exc}")
                    st.caption("已自动改用纯检索结果，数据口径不受影响。")
                    answer = retrieval_answer(chat_pool, question)
            else:
                answer = retrieval_answer(chat_pool, question)
            st.markdown(_safe_md(answer))

        st.session_state["chat_msgs"].append({"role": "assistant", "content": answer})

# ----------------------------------------------------------------------------
# 数据与口径（筛选联动结果、导出、字段字典、评估指标）
# ----------------------------------------------------------------------------
with tab5:
    st.markdown("#### 数据来源与口径")
    st.write(f"当前商品数据：**{data_source_note}**")
    st.caption(
        "报告数据：艾媒咨询（2024、2026）、闲鱼（2025）、戴俊骋（2025，人民论坛）、"
        "前瞻产业研究院（2025）、国际商报（2026）、国泰君安（2026）、"
        "QuestMobile（2025.10）、艾瑞咨询（2025.12）、中研普华 / 企查查（2025）"
    )

    st.markdown("**商品数据字段字典**")
    st.dataframe(FIELD_DICT, hide_index=True, width="stretch")

    bili_for_note = load_bili()
    st.markdown("**渠道数据分区**")
    ch_df = pd.DataFrame(
        [
            ("淘宝 / 天猫（主样本）",
             f"{len(df_all) - len(load_jp()) - len(bili_for_note)} 条",
             "第三方店铺成交口径：价格 + 人付款",
             "参与品类结构、价格分布、格局对比三页的全部结构、价格、成交额统计"),
            ("B站会员购（官方渠道）",
             f"{len(bili_for_note)} 条" if not bili_for_note.empty else "未采集",
             "官方自营与授权代理：官方定价 + 人想要",
             "已并入主样本，与淘宝/天猫同轴参与价格分析；无成交数据，销量记 0，热度记「人想要」"),
            ("日本官方渠道（Animate 等）",
             f"{len(load_jp())} 条" if not load_jp().empty else "未采集",
             "日本通贩站点含税定价，按 1 日元≈0.048 元折算",
             "已并入主样本，与淘宝/天猫同轴参与价格分析；无成交数据，销量记 0"),
        ],
        columns=["渠道", "样本量", "口径", "在看板中的用途"],
    )
    st.dataframe(ch_df, hide_index=True, width="stretch")

    st.markdown("**清洗规则**")
    st.markdown(
        "1. 剔除品类、价格、销量、IP 来源任一关键字段为空的记录；\n"
        f"2. 价格统一为元/件，区间价取首个报价；低于 {PRICE_FLOOR:.1f} 元的电子文件、单件引流或异常报价予以剔除；销量文本支持「万 / 千 / k」单位换算为件；\n"
        "3. 标题含「定制 / 定做 / 来图 / 自印 / 自制 / DIY / 打印 / 素材包 / 模板 / 电子版」的**定制印刷类商品**整体剔除——"
        "这类是无授权自制、来图打印的非正版流通品，价格仅为印刷成本，会显著拉低正版价格分布；\n"
        "4. 品类按标题关键词归并为吧唧（徽章）、纸制品、亚克力制品、毛绒、手办五类，未命中记「其他」；"
        "**卡牌类（トレカ / 收藏卡 / 卡包）属集换式卡牌，不属于动漫周边研究对象，加载时整体排除**；\n"
        "5. IP 来源按 IP 出品方归并为「国谷 / 日谷 / 其他IP」：B 站会员购样本优先采用详情页登记的 IP 授权名（ipRightName）判定，淘宝样本按标题判定；均未命中记「未知」；\n"
        "6. 采集后剔除定制印刷类，以及痛包、收纳盒、展示架、服饰、宠物用品等非谷子杂货，保证样本只含 IP 授权商品；\n"
        "7. 原始文件 raw_goods.csv 与清洗文件 clean_goods.csv 分别保存，清洗不覆盖原始记录；raw 更新后看板自动重新清洗。\n"
        "8. B 站会员购数据单独存放于 bili_goods.csv，仅有官方定价与「想要人数」，不产出销量；"
        "看板启动时并入主样本，与淘宝/天猫/日本官方在同一价格轴上平等参与分析，"
        "其热度口径单独标注为「人想要」，不计入销量与成交额。"
    )

    _raw_clean = _read_csv_safe(CLEAN_FILE)
    _n_custom = 0
    if not _raw_clean.empty and "商品名称" in _raw_clean.columns:
        _n_custom = int(
            _raw_clean["商品名称"].astype(str).str.contains(CUSTOM_PATTERN, na=False, regex=True).sum()
        )
    if _n_custom:
        st.caption(
            f"本次已从主样本剔除定制印刷类商品 {_n_custom} 条，实际参与统计 {len(df_all)} 条。"
        )

    st.markdown("**问价助手口径**")
    st.markdown(
        "- 检索池由淘宝/天猫主样本与 B 站会员购、千岛、日本官方渠道合并而成，单品检索不做跨口径加权："
        "同一条商品只按所属平台统计，回答时分别标注。\n"
        "- 检索先把问句拆成「品牌 / 角色 / 造型 / 品类」词组，按命中词组的覆盖面排序："
        "问句里每个词都对得上的算**同款**，只对上品牌与角色的算**最接近的款**；"
        "问句里出现但库里一条都没有的词（如「持刀」）会明确告诉用户「库里没有标注该描述的款」，不会用同角色其他款顶替。\n"
        "- 库里查不到时，助手会联网检索公开网页（Surugaya、樂天、Amazon 等），按渠道给出挂牌价与链接，标注为「网页来源」。\n"
        "- 价格为**采集快照价**，页面与回答均带采集日期，不是实时报价；采集日之后的价格变动不在覆盖范围内。\n"
        "- 回答中的「模型经验值」为模型补充内容，非本项目采集、非实时，不得当作本项目采集结果引用。\n"
        "- 闲鱼无单品级采集数据，只能引用《2025闲鱼谷子趋势报告》的品类口径，不参与单品比价。"
    )

    st.markdown("**当前筛选结果与导出**")
    st.write(f"筛选后样本量：{len(f)} 条 / 全样本 {len(df_all)} 条")
    show_cols = [c for c in SHOW_COLS if c in f.columns]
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
        price_stats(f).round(2).to_csv(index=False).encode("utf-8-sig"),
        file_name="price_stats.csv",
        mime="text/csv",
        width="stretch",
    )

# ----------------------------------------------------------------------------
# 销量分析（仅淘宝/天猫真实成交口径：集中度、量价结构、多维动销、爆款榜）
# ----------------------------------------------------------------------------
with tab_sales:
    st.markdown("#### 销量分析：爆款集中度、量价结构与动销对比")
    st.caption(
        "口径：本页主统计仅取**淘宝、天猫**样本（以页面付款人数作为销量代理，估算成交额 = 价格 × 销量）。"
        "B站会员购、千岛、日本官方无公开成交量（主表销量记 0），不混入本页均值、中位数与分档统计，"
        "以免把「无数据」误算成「零销量」；页尾单独提供官方/社区渠道的热度对照。"
    )

    _s = (
        f[f["平台"].isin(["淘宝", "天猫"])].copy()
        if "平台" in f.columns
        else f.copy()
    )

    if _s.empty:
        st.warning(
            "当前筛选条件下没有淘宝/天猫样本（B站会员购、千岛与日本官方无公开销量），"
            "请在左侧放宽平台或其他筛选条件。"
        )
    else:
        _s["销量"] = pd.to_numeric(_s["销量"], errors="coerce").fillna(0).round().astype(int)
        _s["成交额"] = _s["价格"] * _s["销量"]
        _s["店铺清洗"] = (
            _s["店铺"].map(_clean_shop_label) if "店铺" in _s.columns else "未知"
        )
        if "店铺类型" not in _s.columns:
            _s["店铺类型"] = "未知"
        _s["店铺类型"] = _s["店铺类型"].fillna("未知").astype(str).replace("", "未知")

        _tot_sales = int(_s["销量"].sum())
        _tot_gmv = float(_s["成交额"].sum())
        _pos_n = int((_s["销量"] > 0).sum())
        _med_sales = float(_s["销量"].median())
        _mean_sales = float(_s["销量"].mean())
        _max_sales = int(_s["销量"].max())
        _avg_unit = _tot_gmv / _tot_sales if _tot_sales > 0 else np.nan

        _s_desc = _s["销量"].sort_values(ascending=False).to_numpy(dtype=float)
        _n10 = max(1, int(np.ceil(len(_s_desc) * 0.1)))
        _n20 = max(1, int(np.ceil(len(_s_desc) * 0.2)))
        _top10_share = float(_s_desc[:_n10].sum() / _tot_sales) if _tot_sales > 0 else 0.0
        _top20_share = float(_s_desc[:_n20].sum() / _tot_sales) if _tot_sales > 0 else 0.0

        # ---- 1. 顶部 KPI ----
        sc1, sc2, sc3, sc4 = st.columns(4)
        sc1.metric(
            "样本总销量",
            f"{_tot_sales:,} 件",
            f"有销量 {_pos_n:,} / {len(_s):,} 条",
            delta_color="off",
        )
        sc2.metric(
            "单品中位 / 均销量",
            f"{_med_sales:,.0f} / {_mean_sales:,.0f} 件",
            f"单品最高 {_max_sales:,} 件",
            delta_color="off",
        )
        sc3.metric(
            "估算总成交额",
            f"{_tot_gmv / 10000:,.1f} 万元",
            f"件均价 {_avg_unit:,.1f} 元" if pd.notna(_avg_unit) else "—",
            delta_color="off",
        )
        sc4.metric(
            "Top 10% 爆款销量占比",
            f"{_top10_share:.1%}" if _tot_sales > 0 else "—",
            f"Top 20% 占 {_top20_share:.1%}" if _tot_sales > 0 else "—",
            delta_color="off",
        )

        # ---- 2. 销量分布与头部集中度 ----
        st.markdown("**销量分布与头部集中度（爆款驱动效应）**")
        _tier_df = sales_tier_stats(_s)
        _pareto_df = sales_pareto(_s)

        d_l, d_r = st.columns([1.05, 1])
        with d_l:
            _tier_melt = _tier_df.melt(
                id_vars="销量档",
                value_vars=["商品数占比_%", "销量占比_%"],
                var_name="口径",
                value_name="占比_%",
            )
            _tier_melt["口径"] = _tier_melt["口径"].replace(
                {"商品数占比_%": "商品数占比（%）", "销量占比_%": "贡献销量占比（%）"}
            )
            fig_tier = px.bar(
                _tier_melt,
                x="销量档",
                y="占比_%",
                color="口径",
                barmode="group",
                text="占比_%",
                title="各销量档位：商品数占比 vs 贡献销量占比",
                category_orders={"销量档": SALES_TIER_LABELS},
                color_discrete_sequence=["#9B6BE8", COLOR_ACTUAL],
            )
            fig_tier.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig_tier.update_layout(
                xaxis_title="",
                yaxis=dict(
                    title="占比（%）",
                    range=[0, max(float(_tier_melt["占比_%"].max()) * 1.25, 10.0)],
                ),
                legend=dict(orientation="h", y=1.12, title=""),
                margin=dict(t=75, b=10),
            )
            st.plotly_chart(fig_tier, width="stretch")

        with d_r:
            fig_par = go.Figure()
            fig_par.add_trace(
                go.Scatter(
                    x=[0, 100],
                    y=[0, 100],
                    mode="lines",
                    name="完全均匀线",
                    line=dict(color="#C9D2DC", dash="dash", width=1.5),
                )
            )
            fig_par.add_trace(
                go.Scatter(
                    x=_pareto_df["商品累计占比_%"],
                    y=_pareto_df["销量累计占比_%"],
                    mode="lines",
                    name="实际累计销量占比",
                    line=dict(color=COLOR_ACTUAL, width=3),
                    fill="tozeroy",
                    fillcolor="rgba(236,106,156,0.14)",
                )
            )
            if _tot_sales > 0:
                fig_par.add_trace(
                    go.Scatter(
                        x=[10.0, 20.0],
                        y=[_top10_share * 100, _top20_share * 100],
                        mode="markers+text",
                        name="关键分位点",
                        marker=dict(color="#7C5CB0", size=9),
                        text=[f"Top 10%: {_top10_share:.1%}", f"Top 20%: {_top20_share:.1%}"],
                        textposition="bottom right",
                    )
                )
            fig_par.update_layout(
                title="销量帕累托累计曲线（按单品销量由高到低）",
                xaxis=dict(title="商品累计占比（%）", range=[0, 102]),
                yaxis=dict(title="销量累计占比（%）", range=[0, 106]),
                legend=dict(orientation="h", y=1.12, title=""),
                margin=dict(t=75, b=10),
            )
            st.plotly_chart(fig_par, width="stretch")

        st.caption(
            f"当前筛选样本共 {len(_s):,} 条淘宝/天猫商品：前 10%（{_n10} 条）贡献 {_top10_share:.1%} 的销量，"
            f"前 20%（{_n20} 条）贡献 {_top20_share:.1%} 的销量；"
            "曲线越远离灰色虚线，说明销量越向少数头部爆款集中。"
        )

        # ---- 3. 量价关系：价格带 × 销量与成交额 ----
        st.markdown("**量价关系：哪个价格带最走量、哪个价格带最扛成交额**")
        _pb_df = sales_price_band_stats(_s)
        _s_pos = _s[_s["销量"] > 0].copy()

        p_l, p_r = st.columns([1.05, 1])
        with p_l:
            _pb_melt = _pb_df.melt(
                id_vars="价格带",
                value_vars=["销量占比_%", "成交额占比_%"],
                var_name="口径",
                value_name="占比_%",
            )
            _pb_melt["口径"] = _pb_melt["口径"].replace(
                {"销量占比_%": "销量占比（%）", "成交额占比_%": "成交额占比（%）"}
            )
            fig_pb = px.bar(
                _pb_melt,
                x="价格带",
                y="占比_%",
                color="口径",
                barmode="group",
                text="占比_%",
                title="各价格带：销量占比 vs 成交额占比",
                category_orders={"价格带": PRICE_BAND_LABELS},
                color_discrete_sequence=[COLOR_ACTUAL, "#F58518"],
            )
            fig_pb.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig_pb.update_layout(
                xaxis_title="",
                yaxis=dict(
                    title="占比（%）",
                    range=[0, max(float(_pb_melt["占比_%"].max()) * 1.25, 10.0)],
                ),
                legend=dict(orientation="h", y=1.12, title=""),
                margin=dict(t=75, b=10),
            )
            st.plotly_chart(fig_pb, width="stretch")

        with p_r:
            if _s_pos.empty:
                st.caption("当前筛选样本销量均为 0，无法绘制价格–销量双对数散点图。")
            else:
                fig_sc = px.scatter(
                    _s_pos,
                    x="价格",
                    y="销量",
                    color="品类",
                    log_x=True,
                    log_y=True,
                    opacity=0.72,
                    hover_data={
                        "商品名称": True,
                        "平台": True,
                        "IP来源": True,
                        "店铺清洗": True,
                        "价格": ":.1f",
                        "销量": ":,",
                    },
                    title="单品价格 vs 销量散点图（双对数轴，仅含销量>0）",
                )
                fig_sc.update_layout(
                    xaxis_title="价格（元/件，对数轴）",
                    yaxis_title="销量（件，对数轴）",
                    legend=dict(orientation="h", y=-0.20, title=""),
                    margin=dict(t=60, b=70),
                )
                st.plotly_chart(fig_sc, width="stretch")

        # Spearman 量价秩相关检验（可选依赖 scipy）
        if len(_s_pos) >= 5 and _s_pos["价格"].nunique() > 1 and _s_pos["销量"].nunique() > 1:
            try:
                from scipy.stats import spearmanr

                _rho, _sp_p = spearmanr(_s_pos["价格"], _s_pos["销量"])
                if pd.notna(_rho) and pd.notna(_sp_p):
                    if _sp_p < 0.05:
                        _dir = "负相关（单价越低、销量越高）" if _rho < 0 else "正相关（高价款反而销量更高）"
                        _sig = f"显著{_dir}"
                    else:
                        _sig = "样本内未见显著单调相关（销量更多受 IP 热度与品类驱动，而非单价本身）"
                    st.caption(
                        f"量价 Spearman 秩相关检验（仅含销量>0，n={len(_s_pos)}）："
                        f"ρ = {_rho:.3f}，p = {_sp_p:.4f} → {_sig}。"
                    )
            except ImportError:
                pass

        st.dataframe(
            _pb_df[
                ["价格带", "商品数", "总销量", "销量占比_%", "单品中位销量", "估算成交额_万元", "成交额占比_%"]
            ].round(1),
            hide_index=True,
            width="stretch",
        )

        # ---- 4. 多维动销对比 ----
        st.markdown("**多维动销对比：不同维度的单品销量分布与总量占比**")
        _dim_opts = [c for c in ["IP来源", "品类", "平台", "店铺类型"] if c in _s.columns]
        _dim = st.radio("选择对比维度", _dim_opts, horizontal=True, key="sales_dim")
        _grp_df = sales_group_stats(_s, _dim)
        _dim_order = _grp_df[_dim].astype(str).tolist()

        g_l, g_r = st.columns([1.15, 1])
        with g_l:
            if _s_pos.empty:
                st.caption("当前筛选样本销量均为 0，无法绘制单品销量箱线图。")
            else:
                fig_box = px.box(
                    _s_pos,
                    x=_dim,
                    y="销量",
                    color=_dim,
                    points="outliers",
                    category_orders={_dim: _dim_order},
                    title=f"各{_dim}单品销量分布（对数轴，仅含销量>0）",
                )
                fig_box.update_yaxes(type="log", title_text="单品销量（件，对数轴）")
                fig_box.update_xaxes(title_text="")
                fig_box.update_layout(showlegend=False, margin=dict(t=60, b=10))
                st.plotly_chart(fig_box, width="stretch")

        with g_r:
            _grp_rev = _grp_df.iloc[::-1].copy()
            fig_g = px.bar(
                _grp_rev,
                x="总销量",
                y=_dim,
                orientation="h",
                text="销量占比_%",
                color="单品中位销量",
                color_continuous_scale=["#F7D3E1", "#EC6A9C", "#8E2457"],
                title=f"各{_dim}总销量（颜色 = 单品中位销量）",
            )
            fig_g.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig_g.update_layout(
                xaxis=dict(
                    title="总销量（件）",
                    range=[0, max(float(_grp_df["总销量"].max()) * 1.25, 10.0)],
                ),
                yaxis_title="",
                coloraxis_colorbar=dict(title="中位销量<br>（件）"),
                margin=dict(t=60, b=10),
            )
            st.plotly_chart(fig_g, width="stretch")

        st.dataframe(
            _grp_df[
                [
                    _dim, "商品数", "有销量条数", "总销量", "销量占比_%",
                    "单品中位销量", "单品均销量", "估算成交额_万元", "件均价_元",
                ]
            ].round(1),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "左图箱线图因采用对数轴仅绘制销量 > 0 的商品；右图与上表包含全部淘宝/天猫筛选样本（含销量为 0 的条目）。"
        )

        # ---- 5. 爆款 Top 榜 + 导出 ----
        st.markdown("**爆款商品排行（Top 15）**")
        _rank_mode = st.radio(
            "排序口径",
            ["按销量（付款人数）", "按估算成交额（元）"],
            horizontal=True,
            key="sales_rank_by",
        )
        _rank_col = "销量" if _rank_mode.startswith("按销量") else "成交额"
        _top15 = _s.sort_values(_rank_col, ascending=False).head(15).copy()
        _top15["短名"] = [
            f"{i + 1}. " + (t if len(t) <= 22 else t[:21] + "…")
            for i, t in enumerate(_top15["商品名称"].astype(str))
        ]

        fig_top = px.bar(
            _top15.iloc[::-1],
            x=_rank_col,
            y="短名",
            orientation="h",
            color="品类",
            text=_rank_col,
            title=f"样本内 {_rank_mode} Top 15 商品",
            hover_data={
                "商品名称": True,
                "平台": True,
                "IP来源": True,
                "店铺清洗": True,
                "价格": ":.1f",
                "销量": ":,",
                "成交额": ":,.0f",
            },
        )
        fig_top.update_traces(
            texttemplate="%{text:,.0f}" if _rank_col == "销量" else "¥%{text:,.0f}",
            textposition="outside",
        )
        _xmax = float(_top15[_rank_col].max()) if not _top15.empty else 10.0
        fig_top.update_layout(
            xaxis=dict(
                title="销量（件）" if _rank_col == "销量" else "估算成交额（元）",
                range=[0, max(_xmax * 1.24, 10.0)],
            ),
            yaxis_title="",
            legend=dict(orientation="h", y=1.10, title=""),
            height=480,
            margin=dict(t=75, b=10),
        )
        st.plotly_chart(fig_top, width="stretch")

        _top_tbl = _top15.copy()
        _top_tbl["商品名称"] = _top_tbl["商品名称"].astype(str).str.slice(0, 44)
        _top_tbl["店铺"] = _top_tbl["店铺清洗"]
        _top_tbl["估算成交额（元）"] = _top_tbl["成交额"].round(0).astype(int)
        if "链接" not in _top_tbl.columns:
            _top_tbl["链接"] = ""
        st.dataframe(
            _top_tbl[
                ["商品名称", "品类", "IP来源", "平台", "店铺", "价格", "销量", "估算成交额（元）", "链接"]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "价格": st.column_config.NumberColumn("价格（元）", format="%.1f"),
                "销量": st.column_config.NumberColumn("销量（件）", format="%d"),
                "估算成交额（元）": st.column_config.NumberColumn("估算成交额（元）", format="%d"),
                "链接": st.column_config.LinkColumn("商品链接", display_text="打开"),
            },
        )

        _export_cols = [
            c for c in ["商品名称", "品类", "IP来源", "平台", "店铺清洗", "店铺类型", "价格", "销量", "成交额", "采集日期"]
            if c in _s.columns
        ]
        st.download_button(
            "⬇ 下载淘宝/天猫销量明细（按当前排序，CSV）",
            _s.sort_values(_rank_col, ascending=False)[_export_cols]
            .rename(columns={"店铺清洗": "店铺", "成交额": "估算成交额"})
            .to_csv(index=False)
            .encode("utf-8-sig"),
            file_name="sales_analysis.csv",
            mime="text/csv",
        )

        # ---- 非成交渠道热度对照（不混算） ----
        _non_sales = f[~f["平台"].isin(["淘宝", "天猫"])].copy() if "平台" in f.columns else pd.DataFrame()
        if not _non_sales.empty and "想要人数" in _non_sales.columns and _non_sales["想要人数"].notna().any():
            with st.expander("对照：B站会员购 / 千岛的社区热度 Top 10（非成交口径，不计入上方销量）"):
                st.caption(
                    "「想要人数」仅反映收藏/种草意愿，与淘宝/天猫的「付款人数」口径不同，不可直接相加或换算。"
                )
                _hot = (
                    _non_sales.dropna(subset=["想要人数"])
                    .sort_values("想要人数", ascending=False)
                    .head(10)
                    .copy()
                )
                _hot["想要人数"] = _hot["想要人数"].round(0).astype(int)
                _hcols = [c for c in ["商品名称", "平台", "品类", "IP来源", "价格", "想要人数"] if c in _hot.columns]
                st.dataframe(_hot[_hcols], hide_index=True, width="stretch")

        # ---- 动态结论 ----
        _pb_top_s = _pb_df.sort_values("总销量", ascending=False).iloc[0]
        _pb_top_g = _pb_df.sort_values("估算成交额", ascending=False).iloc[0]
        _ip_df = sales_group_stats(_s, "IP来源")
        _cat_df = sales_group_stats(_s, "品类")
        _concl_parts = [
            f"当前筛选样本内淘宝/天猫共 {len(_s):,} 条，总销量 {_tot_sales:,} 件、"
            f"估算成交额 {_tot_gmv / 10000:,.1f} 万元；单品中位销量仅 {_med_sales:,.0f} 件，"
            f"而均值达 {_mean_sales:,.0f} 件，Top 10% 商品吃掉了 {_top10_share:.1%} 的销量，呈典型「少数爆款驱动」格局",
            f"量价方面，「{_pb_top_s['价格带']}」最走量（占销量 {_pb_top_s['销量占比_%']:.1f}%），"
            f"而「{_pb_top_g['价格带']}」贡献了最高成交额（占成交额 {_pb_top_g['成交额占比_%']:.1f}%）",
        ]
        _dom_row = _ip_df[_ip_df["IP来源"] == "国谷"]
        _imp_row = _ip_df[_ip_df["IP来源"] == "日谷"]
        if not _dom_row.empty and not _imp_row.empty:
            _dm_s = float(_dom_row["单品中位销量"].iloc[0])
            _im_s = float(_imp_row["单品中位销量"].iloc[0])
            _concl_parts.append(
                f"IP 动销方面，国谷单品中位销量 {_dm_s:,.0f} 件（总销量占比 {float(_dom_row['销量占比_%'].iloc[0]):.1f}%），"
                f"日谷单品中位销量 {_im_s:,.0f} 件（总销量占比 {float(_imp_row['销量占比_%'].iloc[0]):.1f}%）"
            )
        if not _cat_df.empty:
            _best_cat = _cat_df.sort_values("单品中位销量", ascending=False).iloc[0]
            _concl_parts.append(
                f"品类单品动销以「{_best_cat['品类']}」中位销量最高（{_best_cat['单品中位销量']:,.0f} 件）"
            )
        st.info("**结论（销量分析）**：" + "；".join(_concl_parts) + "。以上均为样本内统计，不外推总体。", icon="📌")

st.divider()
st.caption(
    "本看板为课程个人项目成果，仅做样本内描述性统计与结构对比，不构成对任何平台、品牌或行业的投资与经营建议。"
)
