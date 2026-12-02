#!/usr/bin/env python3
"""Map arbitrary workbook headers to the existing Amazon/1688 workflow."""
import argparse
import json
import re
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.drawing.image import Image
from openpyxl.utils import get_column_letter

FIELDS = {"asin", "product_id", "keywords", "link", "status", "thumbnail"}
NEEDED = {"asin", "keywords", "link", "status"}
LABELLED_ASIN = re.compile(r"\bASIN\s*[:：]\s*([A-Z0-9]{10})\b", re.I)
PLAIN_ASIN = re.compile(r"[A-Z0-9]{10}", re.I)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")


def as_text(value):
    return "" if value is None else str(value).strip()


def mapping(path):
    cfg = read_json(path)
    if not isinstance(cfg, dict):
        raise ValueError("映射必须是 JSON 对象")
    columns = cfg.get("columns")
    row = cfg.get("header_row", 1)
    if type(row) is not int or row < 1 or not as_text(cfg.get("sheet")):
        raise ValueError("请指定工作表 sheet 和正整数表头行 header_row")
    if (not isinstance(columns, dict) or not NEEDED <= columns.keys()
            or columns.keys() - FIELDS
            or any(not isinstance(v, str) or not v.strip() for v in columns.values())
            or len(set(v.strip() for v in columns.values())) != len(columns)):
        raise ValueError("columns 须含 asin/keywords/link/status，且各字段对应不同的非空表头")
    return cfg["sheet"], row, {k: v.strip() for k, v in columns.items()}


def point_workbook(wb, spec):
    name, header_row, names = spec
    if name not in wb.sheetnames:
        raise ValueError(f"找不到工作表：{name}")
    ws = wb[name]
    cols = {}
    for field, name in names.items():
        matches = [c.column for c in ws[header_row] if as_text(c.value) == name]
        if len(matches) != 1:
            raise ValueError(f"表头「{name}」出现 {len(matches)} 次；应恰好出现一次")
        cols[field] = matches[0]
    return ws, cols, header_row


def items(ws, cols, header_row):
    found = {}
    for row in range(header_row + 1, ws.max_row + 1):
        inputs = {f: as_text(ws.cell(row, cols[f]).value) for f in
                  ("asin", "product_id", "keywords") if f in cols}
        if not any(inputs.values()):
            continue
        if not inputs["keywords"]:
            raise ValueError(f"第 {row} 行：中文搜索词为空")
        raw = inputs["asin"]
        matches = {m.upper() for m in LABELLED_ASIN.findall(raw)}
        if PLAIN_ASIN.fullmatch(raw):
            matches.add(raw.upper())
        if len(matches) != 1:
            raise ValueError(f"第 {row} 行：缺少有效 ASIN 或有多个 ASIN")
        asin = matches.pop()
        product_id = inputs.get("product_id", asin)
        if not product_id or product_id in found:
            raise ValueError(f"第 {row} 行：商品编号为空或重复，不能安全匹配")
        found[product_id] = {"row": row, "asin": asin, "keywords": inputs.get("keywords", "")}
    return found


def prepare(args):
    spec = mapping(args.mapping)
    wb = load_workbook(args.src, data_only=True)
    try:
        products = items(*point_workbook(wb, spec))
    finally:
        wb.close()
    if not products:
        raise ValueError("表格没有可搜索的商品")
    run = Path(args.run_dir)
    if run.exists():
        raise ValueError("准备新工作使用不存在的目录；续跑直接使用原工作目录")
    run.mkdir(parents=True)
    out = Workbook()
    ws = out.active
    ws.title = "SourcingInput"
    ws.append(["ASIN"])
    manifest, keywords = {}, {}
    for row, (product_id, item) in enumerate(products.items(), 2):
        key = str(row)
        ws.append([f"ASIN: {item['asin']}"])
        manifest[product_id] = {"search_row": key, "asin": item["asin"],
                                "keywords": item["keywords"]}
        keywords[key] = item["keywords"]
    out.save(run / "search_input.xlsx")
    save_json(run / "keywords.json", keywords)
    save_json(run / "manifest.json", manifest)
    save_json(run / "review.example.json", {
        next(iter(manifest)): {"decision": "accept", "offer_id": "填写复核通过的数字offerId"}
    })
    print(f"已准备 {len(products)} 件商品；搜索行范围 2-{len(products) + 1}。")


def apply_review(args):
    spec = mapping(args.mapping)
    src, out = Path(args.src), Path(args.out)
    if src.resolve() == out.resolve() or out.exists():
        raise ValueError("输出必须是不存在的新 .xlsx 文件，不覆盖原表或其他文件")
    run = Path(args.run_dir)
    manifest = read_json(run / "manifest.json")
    reviews = read_json(args.review)
    if not isinstance(reviews, dict) or not reviews:
        raise ValueError("审核文件须是以商品编号为键的非空 JSON 对象")
    results = read_json(run / "research_result.json")
    source_values = load_workbook(src, data_only=True)
    try:
        products = items(*point_workbook(source_values, spec))
    finally:
        source_values.close()
    wb = load_workbook(src)
    try:
        ws, cols, _ = point_workbook(wb, spec)
        occupied = set()
        if "thumbnail" in cols:
            for img in ws._images:
                anchor = getattr(img.anchor, "_from", None)
                if anchor is not None and anchor.col + 1 == cols["thumbnail"]:
                    occupied.add(anchor.row + 1)
        planned = []
        for pid, review in reviews.items():
            original, current = manifest.get(pid), products.get(pid)
            if not original or not current:
                raise ValueError(f"商品 {pid} 不在本次搜索清单或目标表")
            if any(original[k] != current[k] for k in ("asin", "keywords")):
                raise ValueError(f"商品 {pid} 的 ASIN 或关键词已变，请重新准备并搜索")
            decision = review.get("decision") if isinstance(review, dict) else None
            result = results.get(original["search_row"], {})
            if decision == "accept":
                offer = as_text(review.get("offer_id"))
                candidates = {as_text(c.get("id")) for c in result.get("top3", [])}
                candidates.add(as_text(result.get("offerId")))
                if (result.get("status") not in {"ok", "no_match"} or
                        result.get("keywords") != original["keywords"] or
                        not re.fullmatch(r"[0-9]+", offer) or offer not in candidates):
                    raise ValueError(f"商品 {pid}：采纳的 offerId 不属于本次可复核候选")
            elif decision == "reject":
                if (result.get("status") not in {"ok", "no_match"} or
                        result.get("keywords") != original["keywords"]):
                    raise ValueError(f"商品 {pid}：搜索未完成，不能回填否决")
                offer = None
            else:
                raise ValueError(f"商品 {pid}：审核结果仅支持 accept 或 reject")
            planned.append((current["row"], original, offer))

        for row, original, offer in planned:
            link = ws.cell(row, cols["link"])
            link.hyperlink = None
            link.value = None
            if offer:
                url = f"https://detail.1688.com/offer/{offer}.html"
                link.value = url
                link.hyperlink = url
            ws.cell(row, cols["status"]).value = args.pending if offer else args.reject_status
            if offer and "thumbnail" in cols and row not in occupied:
                image = run / "images" / f"{original['search_row']}_{original['asin']}.jpg"
                if image.is_file():
                    img = Image(image)
                    img.height = max(1, round(110 * img.height / img.width))
                    img.width = 110
                    ws.add_image(img, f"{get_column_letter(cols['thumbnail'])}{row}")
        wb.save(out)
    finally:
        wb.close()
    print(f"已回填 {len(planned)} 条审核记录：{out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    a = commands.add_parser("apply")
    for sub in (p, a):
        sub.add_argument("--src", required=True)
        sub.add_argument("--mapping", required=True)
        sub.add_argument("--run-dir", required=True)
    a.add_argument("--review", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--pending", default="待定")
    a.add_argument("--reject-status", default="否决")
    args = parser.parse_args()
    try:
        (prepare if args.command == "prepare" else apply_review)(args)
    except (ValueError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
