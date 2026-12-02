#!/usr/bin/env python3
"""对 images/{row}_{asin}.jpg 做 1688 以图搜图，按关键词打分选优。

用法示例：
  python ali_image_search.py \
    --images-dir images --rows 94-158 \
    --keywords-json keywords.json \
    --out research_result.json --profile ./pw_profile

keywords.json 形如 {"94": "万用表测试线", "98": "圆螺母扳手"}。
首次运行可能需要在弹出的浏览器里人工登录/拖滑块；脚本会自动等待。
"""
import argparse
import glob
import json
import os
import random
import re
import time

EXTRACT_JS = """() => {
  const out = [];
  const seen = new Set();
  document.querySelectorAll('[data-extra]').forEach(el => {
    let d = null;
    try { d = JSON.parse(el.getAttribute('data-extra')); } catch(e) { return; }
    if (!d || !d.offerId) return;
    const id = String(d.offerId);
    if (seen.has(id)) return;
    seen.add(id);
    let card = el, txt = '', fallback = '';
    for (let i = 0; i < 12 && card; i++) {
      card = card.parentElement;
      const t = card ? (card.innerText || '').replace(/\\s+/g,' ').trim() : '';
      if (!fallback && t.length >= 12) fallback = t.slice(0,140);
      if (t.indexOf('¥') >= 0 && t.length >= 15 && t.length <= 400) { txt = t.slice(0,140); break; }
    }
    if (!txt) txt = fallback;
    out.push({id, txt});
  });
  return out;
}"""

DEFAULT_URL = "https://s.1688.com/youyuan/index.htm?tab=imageSearch"


def parse_rows(spec):
    rows = set()
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            rows.update(range(int(a), int(b) + 1))
        else:
            rows.add(int(part))
    return rows


def parse_args():
    p = argparse.ArgumentParser(description="1688 image search + keyword scoring")
    p.add_argument("--images-dir", default="images")
    p.add_argument("--rows", required=True, help="行范围，如 94-158 或 94,98,99")
    p.add_argument("--keywords-json", required=True, help="{row: keyword} 的 JSON 文件")
    p.add_argument("--out", default="research_result.json")
    p.add_argument("--profile", default=os.path.join(os.environ.get("TEMP", "."), "pw_profile"))
    p.add_argument("--channel", default=os.environ.get("PW_CHANNEL", ""))
    p.add_argument("--url", default=DEFAULT_URL)
    p.add_argument("--threshold", type=float, default=4.0)
    p.add_argument("--sleep", type=float, default=3.0)
    return p.parse_args()


def tokens(kw):
    return [t for t in re.split(r"[\s,，/]+", kw or "") if t]


def score(title, toks):
    s = 0
    for t in toks:
        if t in title:
            s += 3 * len(t)
        elif len(t) >= 2:
            grams = {t[i:i + 2] for i in range(len(t) - 1)}
            s += 2 * sum(1 for g in grams if g in title)
    return s


def blocked(page):
    try:
        u = page.url or ""
        t = page.title() or ""
        if "punish" in u or "验证码拦截" in t:
            return True
        try:
            body = page.inner_text("body")[:800]
        except Exception:
            body = ""
        return ("拖动下方滑块" in body or "请按住滑块" in body
                or "拖动滑块" in body or ("完成验证" in body and "滑块" in body))
    except Exception:
        return False


def wait_captcha(page, label, max_wait=600):
    try:
        page.bring_to_front()
    except Exception:
        pass
    print(f"CAPTCHA({label}) -> 请在浏览器窗口手动拖动滑块（最长 {max_wait//60} 分钟）", flush=True)
    t0 = time.time()
    last = 0
    while blocked(page) and time.time() - t0 < max_wait:
        time.sleep(3)
        if time.time() - t0 - last >= 30:
            last = time.time() - t0
            print(f"  waiting {int(last)}s ...", flush=True)
    print("CAPTCHA_CLEARED", flush=True)
    return not blocked(page)


def find_img(images_dir, row):
    g = glob.glob(os.path.join(images_dir, f"{row}_*.jpg"))
    return g[0] if g else None


def main():
    args = parse_args()
    from playwright.sync_api import sync_playwright

    rows = sorted(parse_rows(args.rows))
    kw_map = {int(k): v for k, v in json.load(open(args.keywords_json, encoding="utf-8")).items()}
    done = {}
    if os.path.exists(args.out):
        try:
            done = {int(k): v for k, v in json.load(open(args.out, encoding="utf-8")).items()}
        except Exception:
            done = {}

    with sync_playwright() as pw:
        kw = dict(headless=False, no_viewport=True, locale="zh-CN",
                  args=["--disable-blink-features=AutomationControlled", "--no-first-run",
                        "--no-default-browser-check", "--disable-session-crashed-bubble",
                        "--start-maximized"])
        if args.channel:
            kw["channel"] = args.channel
        ctx = pw.chromium.launch_persistent_context(args.profile, **kw)
        page = [x for x in ctx.pages if not x.is_closed()][0]
        page.set_default_timeout(30000)

        for n, r in enumerate(rows, 1):
            if r in done and done[r].get("status") in ("ok", "no_match"):
                continue
            try:
                if page.is_closed():
                    print("BROWSER CLOSED -> stop", flush=True)
                    break
            except Exception:
                print("BROWSER CLOSED -> stop", flush=True)
                break

            img = find_img(args.images_dir, r)
            kwd = kw_map.get(r, "")
            toks = tokens(kwd)
            rec = {"row": r, "keywords": kwd}
            if not img:
                rec["status"] = "no_image"
                done[r] = rec
                print(f"[{n}] row{r} NO_IMAGE", flush=True)
                continue
            try:
                page.goto(args.url, wait_until="domcontentloaded", timeout=60000)
                time.sleep(2.5)
                if blocked(page):
                    if not wait_captcha(page, "upload"):
                        rec["status"] = "captcha_fail"
                        done[r] = rec
                        continue
                    page.goto(args.url, wait_until="domcontentloaded", timeout=60000)
                    time.sleep(3)
                page.locator("input[type=file]").first.set_input_files(img)
                time.sleep(4)
                try:
                    page.get_by_text("搜索图片", exact=True).first.click(timeout=5000)
                except Exception:
                    pass

                got = []
                t0 = time.time()
                while time.time() - t0 < 30:
                    time.sleep(1.5)
                    if blocked(page):
                        if not wait_captcha(page, "result"):
                            break
                        page.locator("input[type=file]").first.set_input_files(img)
                        time.sleep(3)
                        try:
                            page.get_by_text("搜索图片", exact=True).first.click(timeout=5000)
                        except Exception:
                            pass
                        t0 = time.time()
                        continue
                    txt = page.inner_text("body")
                    if "找到以下货源" in txt and "空空如也" not in txt:
                        got = page.evaluate(EXTRACT_JS)
                        if got:
                            break
                    if "空空如也" in txt and time.time() - t0 > 10:
                        break

                if got:
                    for _ in range(3):
                        page.mouse.wheel(0, 900)
                        time.sleep(1.2)
                    more = page.evaluate(EXTRACT_JS)
                    if len(more) > len(got):
                        got = more
                    seen = set()
                    uniq = []
                    for g in got:
                        if g["id"] in seen:
                            continue
                        seen.add(g["id"])
                        uniq.append(g)
                    scored = sorted(uniq, key=lambda g: -score(g.get("txt", ""), toks))
                    rec["candidates"] = len(uniq)
                    rec["top3"] = [{"id": g["id"], "s": score(g.get("txt", ""), toks),
                                    "t": g.get("txt", "")[:80]} for g in scored[:3]]
                    if scored and score(scored[0].get("txt", ""), toks) >= args.threshold:
                        b = scored[0]
                        rec.update({"status": "ok", "offerId": b["id"],
                                    "score": score(b.get("txt", ""), toks),
                                    "title": b.get("txt", "")[:110],
                                    "link": f"https://detail.1688.com/offer/{b['id']}.html"})
                        print(f"[{n}] row{r} OK id={b['id']} s={rec['score']}", flush=True)
                    else:
                        rec["status"] = "no_match"
                        print(f"[{n}] row{r} NO_MATCH cards={len(uniq)}", flush=True)
                else:
                    rec["status"] = "no_match"
                    rec["top3"] = []
                    print(f"[{n}] row{r} EMPTY", flush=True)
            except Exception as e:
                rec.update({"status": "error", "error": str(e)[:150]})
                print(f"[{n}] row{r} ERR {str(e)[:120]}", flush=True)

            done[r] = rec
            json.dump({str(k): v for k, v in done.items()},
                      open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            time.sleep(random.uniform(args.sleep, args.sleep + 1.5))
        try:
            ctx.close()
        except Exception:
            pass

    ok = sum(1 for v in done.values() if v.get("status") == "ok")
    nm = sum(1 for v in done.values() if v.get("status") == "no_match")
    er = sum(1 for v in done.values() if v.get("status") in ("error", "no_image", "captcha_fail"))
    print(f"DONE ok={ok} no_match={nm} err={er} total={len(done)}", flush=True)


if __name__ == "__main__":
    main()
