import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from openpyxl import Workbook, load_workbook

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sheet_mapping.py"


class SheetMapping(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.a = ("sku-a", "ASIN: B012345678", "电缆", "原链接 A", "原状态 A")
        self.b = ("sku-b", "B087654321", "扳手", "原链接 B", "原状态 B")
        self.make("a", [self.a, self.b])
        self.make("b", [self.b, self.a], other=True)

    def make(self, name, data, other=False):
        headers = ["内部SKU", "亚马逊编号", "中文关键词", "货源", "状态"]
        sheet, offset, order = "模板甲", 1, [0, 1, 2, 3, 4]
        if other:
            headers = ["货号", "Amazon", "词", "供应商链接", "审查"]
            sheet, offset, order = "模板乙", 3, [3, 0, 4, 2, 1]
        wb = Workbook()
        ws = wb.active
        ws.title = sheet
        if other:
            ws.append(["采购表"])
            ws.append(["第二行说明"])
        ws.append([headers[i] for i in order])
        for record in data:
            ws.append([record[i] for i in order])
        wb.save(self.base / f"{name}.xlsx")
        self.put(f"{name}.json", {"sheet": sheet, "header_row": offset, "columns":
                 dict(zip(("product_id", "asin", "keywords", "link", "status"), headers))})

    def put(self, name, value):
        (self.base / name).write_text(json.dumps(value), encoding="utf-8")

    def call(self, action, name, run="run", *extra, ok=True):
        r = subprocess.run([sys.executable, str(SCRIPT), action, "--src",
                            f"{name}.xlsx", "--mapping", f"{name}.json",
                            "--run-dir", run, *extra], cwd=self.base,
                           text=True, capture_output=True)
        self.assertEqual(r.returncode, 0 if ok else 2, r.stderr)
        return r

    def fixture(self):
        self.call("prepare", "a")
        self.put("run/research_result.json", {
            "2": {"status": "ok", "keywords": "电缆", "offerId": "123"},
            "3": {"status": "error", "keywords": "扳手"},
        })

    def test_same_search_inputs_when_headers_columns_and_rows_change(self):
        for name in ("a", "b"):
            self.call("prepare", name, name)
        def normalized(name):
            root = self.base / name
            wb = load_workbook(root / "search_input.xlsx", read_only=True)
            self.addCleanup(wb.close)
            keywords = json.loads((root / "keywords.json").read_text())
            return {values[0]: keywords[str(row)]
                    for row, values in enumerate(wb.active.values, 1) if row > 1}
        self.assertEqual(normalized("a"), normalized("b"))

    def test_reviewed_item_matches_by_product_id_not_row_and_preserves_unreviewed(self):
        self.fixture()
        self.put("review.json", {"sku-a": {"decision": "accept", "offer_id": "123"}})
        original = (self.base / "b.xlsx").read_bytes()
        self.call("apply", "b", "run", "--review", "review.json", "--out", "out.xlsx")
        wb = load_workbook(self.base / "out.xlsx")
        self.addCleanup(wb.close)
        sheet = wb.active
        self.assertEqual(sheet["A5"].hyperlink.target, "https://detail.1688.com/offer/123.html")
        self.assertEqual(sheet["C5"].value, "待定")
        self.assertEqual((sheet["A4"].value, sheet["C4"].value), ("原链接 B", "原状态 B"))
        self.assertEqual((self.base / "b.xlsx").read_bytes(), original)

    def test_fails_closed_when_item_changed_or_search_failed(self):
        self.fixture()
        self.make("changed", [("sku-a", "B099999999", *self.a[2:]), self.b])
        self.put("review.json", {"sku-a": {"decision": "accept", "offer_id": "123"}})
        flags = ("--review", "review.json", "--out", "out.xlsx")
        self.assertIn("已变", self.call("apply", "changed", "run", *flags, ok=False).stderr)
        self.put("review.json", {"sku-b": {"decision": "reject"}})
        self.assertIn("搜索未完成", self.call("apply", "a", "run", *flags, ok=False).stderr)
        self.assertFalse((self.base / "out.xlsx").exists())

    def test_duplicate_identity_and_work_directory_reuse_rejected(self):
        self.make("dup", [self.a, self.a])
        self.assertIn("重复", self.call("prepare", "dup", ok=False).stderr)
        self.call("prepare", "a")
        self.assertIn("续跑", self.call("prepare", "b", ok=False).stderr)
