from streamlit.testing.v1 import AppTest

def dump(at, tag):
    print(f"[{tag}] exceptions:", [e.value for e in at.exception] or "none")
    print(f"[{tag}] metrics:", [(m.label, m.value) for m in at.metric])
    print(f"[{tag}] warnings:", [w.value for w in at.warning])
    print(f"[{tag}] infos:", len(at.info), "dataframes:", len(at.dataframe), "charts:", len(at.get('plotly_chart')))

at = AppTest.from_file("my-app.py", default_timeout=240).run()
dump(at, "默认")

# 1) 只选一个品类 + 收窄价格区间
at.multiselect[0].set_value(["吧唧（徽章）"]).run()
dump(at, "单品类")
at.slider[0].set_value((10.0, 30.0)).run()
dump(at, "窄价格区间")

# 2) 极端筛选触发空数据提示
at.multiselect[1].set_value(["不存在"]) if False else None
at.multiselect[1].set_value(["国谷"]).run()
at.slider[0].set_value((200.0, 220.0)).run()
dump(at, "可能为空")

# 3) 恢复默认，切换到报告口径
at2 = AppTest.from_file("my-app.py", default_timeout=240).run()
at2.radio[0].set_value("报告口径（闲鱼 2025Q1 成交占比）").run()
dump(at2, "报告口径")
