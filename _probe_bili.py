# -*- coding: utf-8 -*-
"""验证 biligo 关键词列表页可用性 + goods-item 提取效果。"""
import json
from playwright.sync_api import sync_playwright
from urllib.parse import quote

EXTRACT = """
() => {
  const out = [];
  document.querySelectorAll('.goods-item').forEach(el => {
    const name = (el.querySelector('.name')?.innerText || '').trim();
    const priceTxt = (el.querySelector('.price')?.innerText || '').trim();
    const like = (el.querySelector('.like')?.innerText || '').trim();
    const img = el.querySelector('img')?.src || '';
    if (name) out.push({name, priceTxt, like, img});
  });
  return out;
}
"""

urls = [
    "https://www.biligo.com/list.html?noTitleBar=1&keyword=" + quote("吧唧"),
    "https://www.biligo.com/list.html?noTitleBar=1&from=search&keyword=" + quote("吧唧"),
    "https://www.biligo.com/search.html?keyword=" + quote("吧唧"),
]

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    ctx = b.new_context(locale="zh-CN", viewport={"width": 1440, "height": 1200},
                        user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"))
    page = ctx.new_page()
    for url in urls:
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=40000)
            page.wait_for_timeout(5500)
            page.mouse.wheel(0, 1600)
            page.wait_for_timeout(2500)
            rows = page.evaluate(EXTRACT)
            print(f"\n[{url[:70]}] title={page.title()} 卡片={len(rows)}")
            for r in rows[:4]:
                print(f"   {r['name'][:36]} | {r['priceTxt']} | {r['like']}")
        except Exception as e:
            print(f"\n[{url[:70]}] 失败 {type(e).__name__}: {str(e)[:100]}")
    b.close()
