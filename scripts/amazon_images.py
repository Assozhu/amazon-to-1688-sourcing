#!/usr/bin/env python3
"""抓取亚马逊详情页主图，存为 images/{row}_{asin}.jpg。

跨平台，路径全部走命令行参数。默认用 Playwright 自带 chromium；
如需系统浏览器，设置环境变量 PW_CHANNEL=msedge 或 chrome。
"""
import argparse
import os
import re
import time

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def parse_args():
    p = argparse.ArgumentParser(description="Fetch Amazon main images per ASIN row")
    p.add_argument("--xlsx", required=True, help="输入 xlsx 路径")
    p.add_argument("--sheet", default="SKU进度总览", help="工作表名")
    p.add_argument("--start", type=int, required=True, help="起始行号")
    p.add_argument("--end", type=int, required=True, help="结束行号")
    p.add_argument("--asin-col", type=int, default=4, help="ASIN 所在列(从1开始)")
    p.add_argument("--out-dir", default="images", help="图片输出目录")
    p.add_argument("--channel", default=os.environ.get("PW_CHANNEL", ""),
                   help="浏览器 channel，留空用自带 chromium")
    p.add_argument("--headless", action="store_true", help="无头模式")
    p.add_argument("--sleep", type=float, default=1.5, help="每行间隔秒数")
    return p.parse_args()


def main():
    args = parse_args()
    from openpyxl import load_workbook
    from playwright.sync_api import sync_playwright

    wb = load_workbook(args.xlsx, data_only=True)
    ws = wb[args.sheet]
    os.makedirs(args.out_dir, exist_ok=True)

    rows = []
    for r in range(args.start, args.end + 1):
        d = str(ws.cell(row=r, column=args.asin_col).value or "")
        m = re.search(r"ASIN:\s*([A-Z0-9]{10})", d)
        if m:
            rows.append((r, m.group(1)))
    print(f"rows with ASIN: {len(rows)}", flush=True)

    with sync_playwright() as pw:
        kw = {"headless": args.headless, "locale": "zh-CN"}
        if args.channel:
            kw["channel"] = args.channel
        browser = pw.chromium.launch(**kw)
        ctx = browser.new_context(locale="zh-CN", user_agent=USER_AGENT)
        page = ctx.new_page()
        page.set_default_timeout(60000)
        for i, (r, asin) in enumerate(rows, 1):
            out = os.path.join(args.out_dir, f"{r}_{asin}.jpg")
            if os.path.exists(out) and os.path.getsize(out) > 2000:
                print(f"[{i}/{len(rows)}] row{r} exists", flush=True)
                continue
            try:
                page.goto(f"https://www.amazon.com/dp/{asin}",
                          wait_until="domcontentloaded", timeout=60000)
                time.sleep(2)
                src = page.evaluate(
                    """() => {
                      const el = document.querySelector('#landingImage')
                        || document.querySelector('#imgTagWrapperId img')
                        || document.querySelector('img[data-old-hires]');
                      if (!el) return null;
                      return el.getAttribute('data-old-hires') || el.src;
                    }"""
                )
                if not src:
                    print(f"[{i}/{len(rows)}] row{r} NO_IMAGE", flush=True)
                    continue
                resp = ctx.request.get(src, timeout=60000)
                with open(out, "wb") as f:
                    f.write(resp.body())
                print(f"[{i}/{len(rows)}] row{r} OK {os.path.getsize(out)}B", flush=True)
            except Exception as e:
                print(f"[{i}/{len(rows)}] row{r} ERR {str(e)[:120]}", flush=True)
            time.sleep(args.sleep)
        browser.close()


if __name__ == "__main__":
    main()
