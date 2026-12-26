import tempfile
import unittest
from pathlib import Path

import sheet_cleaner as sc


class TestSheetCleaner(unittest.TestCase):
    def test_normalize_vn_phone(self):
        self.assertEqual(sc.normalize_vn_phone("+84 912-345-678"), ("0912345678", True))
        self.assertEqual(sc.normalize_vn_phone("84987654321"), ("0987654321", True))
        self.assertEqual(sc.normalize_vn_phone("0912 345 678"), ("0912345678", True))
        self.assertEqual(sc.normalize_vn_phone("0912345678"), ("0912345678", False))

    def test_normalize_email(self):
        self.assertEqual(sc.normalize_email("  Phong.Test@Gmail.COM "), ("phong.test@gmail.com", True, True))
        self.assertEqual(sc.normalize_email("invalid-email"), ("invalid-email", False, False))

    def test_normalize_date(self):
        self.assertEqual(sc.normalize_date("25/12/2026"), ("2026-12-25", True))
        self.assertEqual(sc.normalize_date("2026-12-25"), ("2026-12-25", False))
        self.assertEqual(sc.normalize_date("07-02-2007"), ("2007-02-07", True))

    def test_clean_rows_dedupe_and_empty(self):
        headers = ["Name", "Phone", "Email", "Date"]
        rows = [
            {"Name": "  Nguyen   Van A ", "Phone": "+84 912 345 678", "Email": "A@Example.COM", "Date": "25/12/2026"},
            {"Name": "", "Phone": "", "Email": "", "Date": ""},
            {"Name": "Nguyen Van A", "Phone": "0912345678", "Email": "a@example.com", "Date": "2026-12-25"},
            {"Name": "Tran Thi B", "Phone": "84987654321", "Email": "bad_email", "Date": "01-01-2026"},
        ]
        cleaned, stats = sc.clean_rows(headers, rows, dedupe_by=["Phone"])
        self.assertEqual(len(cleaned), 2)
        self.assertEqual(stats.empty_rows_removed, 1)
        self.assertEqual(stats.duplicates_removed, 1)
        self.assertEqual(stats.phones_normalized, 2)
        self.assertEqual(stats.invalid_emails, 1)
        self.assertEqual(cleaned[0]["Name"], "Nguyen Van A")
        self.assertEqual(cleaned[0]["Phone"], "0912345678")
        self.assertEqual(cleaned[0]["Date"], "2026-12-25")

    def test_cli_clean_and_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            f1 = tmp_dir / "a.csv"
            f2 = tmp_dir / "b.csv"
            out_clean = tmp_dir / "cleaned.csv"
            out_report = tmp_dir / "report.md"
            out_merge = tmp_dir / "merged.csv"

            f1.write_text("Name,Phone,Email\nAn,+84 901 234 567,AN@TEST.VN\nAn,0901234567,an@test.vn\n", encoding="utf-8")
            f2.write_text("Name,Phone,Email\nBinh,0909888777,binh@test.vn\n", encoding="utf-8")

            rc = sc.main(["clean", str(f1), "-o", str(out_clean), "--dedupe-by", "Phone", "--report", str(out_report)])
            self.assertEqual(rc, 0)
            self.assertTrue(out_clean.exists())
            self.assertTrue(out_report.exists())
            _, cleaned_rows = sc.read_table(out_clean)
            self.assertEqual(len(cleaned_rows), 1)
            self.assertEqual(cleaned_rows[0]["Phone"], "0901234567")

            rc_merge = sc.main(["merge", str(f1), str(f2), "-o", str(out_merge), "--clean", "--dedupe-by", "Phone"])
            self.assertEqual(rc_merge, 0)
            _, merged_rows = sc.read_table(out_merge)
            self.assertEqual(len(merged_rows), 2)


if __name__ == "__main__":
    unittest.main()
