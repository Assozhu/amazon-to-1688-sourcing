#!/usr/bin/env python3
"""按 research_result.json 回填 E(链接)/G(状态)，可选内嵌 F 列缩略图。

规则：
- 有可靠货源 -> E=链接, G=待定
- 不可靠/无货源 -> 清空 E, G=否决
- --keep 指定行 -> 保留原链接, G=待定
- --accept 指定 row:offerId -> 用该候选覆盖
- 原有超链接单元格会被正确清除（仅清 value 不够，必须清 hyperlink）

示例：
  python fill_sheet.py --src in.xlsx --out out.xlsx --research research_result.json \
    --start 94 --end 158 --reject 98,99,102 --accept 112:746594544567 --keep 95,96,97 \
    --images-dir images --thumb-px 110
"""
import argparse
import json
import os
import re

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink


def split_ints(s):
    return {int(x) for x in re.split(r"[,\s]+", s or "") if x.strip()}


def parse_accept(s):
    out = {}
    for part in re.split(r"[,\s]+", s or ""):
        if ":" in part:
            k, v = part.split(":", 1)
            out[int(k)] = v.strip()
    return out


def parse_args():
    p = argparse.ArgumentParser(description="Fill 1688 sourcing results into xlsx")
    p.add_argument("--src", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--research", required=True, help="research_result.json")
    p.add_argument("--sheet", default="SKU进度总览")
    p.add_argument("--start", type=int, required=True)
    p.add_argument("--end", type=int, required=True)
    p.add_argument("--e-col", type=int, default=5)
    p.add_argument("--f-col", type=int, default=6)
    p.add_argument("--g-col", type=int, default=7)
    p.add_argument("--reject", default="", help="逗号分隔的行号，判否决不采纳")
    p.add_argument("--accept", default="", help="row:offerId,row:offerId 覆盖采用")
    p.add_argument("--keep", default="", help="逗号分隔，保留原链接只置待定")
    p.add_argument("--pending", default="待定")
    p.add_argument("--reject-status", default="否决")
    p.add_argument("--images-dir", default="", help="可选：为缺图行内嵌缩略图")
    p.add_argument("--thumb-px", type=int, default=110)
    p.add_argument("--row-height", type=float, default=88)
    p.add_argument("--f-width", type=float, default=20)
    return p.parse_args()


def clear_link(c):
    c.hyperlink = None
    c.value = None


def set_link(c, url):
    c.hyperlink = None
    c.value = url
    c.hyperlink = Hyperlink(ref=c.coordinate, target=url)


def existing_image_rows(ws):
    rows = set()
    for img in ws._images:
        try:
            r = img.anchor._from.row + 1  # 0-based -> 1-based
            rows.add(r)
        except Exception:
            pass
    return rows


def main():
    args = parse_args()
    res = json.load(open(args.research, encoding="utf-8"))
    reject = split_ints(args.reject)
    keep = split_ints(args.keep)
    accept = parse_accept(args.accept)

    wb = load_workbook(args.src)
    ws = wb[args.sheet]

    n_pending = n_reject = n_keep = n_orig = 0
    for r in range(args.start, args.end + 1):
        e = ws.cell(row=r, column=args.e_col)
        g = ws.cell(row=r, column=args.g_col)
        if r in reject:
            clear_link(e)
            g.value = args.reject_status
            n_reject += 1
        elif r in keep:
            g.value = args.pending
            n_keep += 1
        elif r in accept:
            set_link(e, f"https://detail.1688.com/offer/{accept[r]}.html")
            g.value = args.pending
            n_pending += 1
        else:
            v = res.get(str(r))
            if v and v.get("status") == "ok" and v.get("link"):
                set_link(e, v["link"])
                g.value = args.pending
                n_pending += 1
            else:
                if e.value:
                    g.value = args.pending
                    n_orig += 1
                else:
                    g.value = args.reject_status
                    n_reject += 1

    if args.images_dir:
        from openpyxl.drawing.image import Image as XLImage
        have = existing_image_rows(ws)
        for r in range(args.start, args.end + 1):
            if r in have:
                continue
            g = sorted(
                __import__("glob").glob(os.path.join(args.images_dir, f"{r}_*.jpg"))
            )
            if not g:
                continue
            path = g[0]
            try:
                img = XLImage(path)
                ratio = (img.height / img.width) if img.width else 0.75
                img.width = args.thumb_px
                img.height = int(args.thumb_px * ratio)
                img.anchor = f"{get_column_letter(args.f_col)}{r}"
                ws.add_image(img)
            except Exception as ex:
                print(f"row{r} embed image failed: {ex}", flush=True)

    for r in range(args.start, args.end + 1):
        ws.row_dimensions[r].height = args.row_height
    ws.column_dimensions[get_column_letter(args.f_col)].width = args.f_width

    wb.save(args.out)
    print(f"saved {args.out}", flush=True)
    print(f"待定(新确认)={n_pending} 待定(保留原链接)={n_keep} "
          f"待定(原链接)={n_orig} 否决={n_reject}", flush=True)
    print(f"images in workbook: {len(ws._images)}", flush=True)


if __name__ == "__main__":
    main()
