"""Проверки правил, профиля, битого файла и экспорта."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docx import Document
from docx.enum.text import WD_BREAK
from docx.shared import Mm

from builders import add_body, apply_gost_page, save, set_run_font
from gost_checker.engine import check_file
from gost_checker.model.issue import FAILURE
from gost_checker.model.profile import Profile, builtin_profile, default_rules
from gost_checker.report.export_docx import export_docx
from gost_checker.report.export_html import export_html
from gost_checker.report.export_pdf import export_pdf
from gost_checker.rules.base import load_rules


class CheckerTests(unittest.TestCase):
    def test_rule_ids_match_profile(self):
        registered = {rule.id for rule in load_rules()}
        self.assertEqual(registered, set(default_rules()))

    def test_correct_margins_pass(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            add_body(document, "Обычный абзац без нарушения полей.")
            path = save(document, folder, "ok.docx")
            issues = check_file(path, builtin_profile()).issues
            self.assertFalse([item for item in issues if item.rule_id == "page.margins"])
            self.assertFalse([item for item in issues if item.rule_id == "page.size"])
            self.assertFalse([item for item in issues if item.rule_id == "page.orientation"])

    def test_bad_margin(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            document.sections[0].left_margin = Mm(10)
            add_body(document, "Абзац при узком левом поле.")
            path = save(document, folder, "margin.docx")
            issues = check_file(path, builtin_profile()).issues
            self.assertTrue(any(item.rule_id == "page.margins" for item in issues))

    def test_double_space_and_switch(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            add_body(document, "Двойной  пробел в тексте.")
            path = save(document, folder, "space.docx")
            profile = builtin_profile()
            issues = check_file(path, profile).issues
            self.assertTrue(any(item.rule_id == "extras.spaces" for item in issues))
            profile.rules["extras.spaces"] = False
            issues = check_file(path, profile).issues
            self.assertFalse(any(item.rule_id == "extras.spaces" for item in issues))

    def test_heading_period(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            document.add_heading("1 РАЗДЕЛ.", level=1)
            path = save(document, folder, "head.docx")
            issues = check_file(path, builtin_profile()).issues
            self.assertTrue(any(item.rule_id == "headings.period" for item in issues))

    def test_table_caption_below(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            add_body(document, "Текст перед таблицей без подписи.")
            table = document.add_table(rows=1, cols=1)
            table.cell(0, 0).text = "Ячейка"
            caption = document.add_paragraph("Таблица 1 — Данные")
            set_run_font(caption.runs[0])
            path = save(document, folder, "table.docx")
            issues = check_file(path, builtin_profile()).issues
            self.assertTrue(any(item.rule_id == "tables.caption" for item in issues))

    def test_title_is_skipped(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            title = document.add_paragraph()
            run = title.add_run("Министерство ТИТУЛЬНЫЙМАРКЕР")
            set_run_font(run, name="Comic Sans MS", size=20, bold=True)
            run.add_break(WD_BREAK.PAGE)
            add_body(document, "Основной текст после титула.")
            path = save(document, folder, "title.docx")
            result = check_file(path, builtin_profile())
            self.assertGreaterEqual(result.title_skipped, 1)
            blob = " ".join(issue.snippet for issue in result.issues)
            self.assertNotIn("ТИТУЛЬНЫЙМАРКЕР", blob)

    def test_corrupt_file(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as raw:
            path = Path(raw) / "broken.docx"
            path.write_bytes(b"this is not a docx")
            issues = check_file(path, builtin_profile()).issues
            self.assertEqual(len(issues), 1)
            self.assertEqual(issues[0].severity, FAILURE)
            self.assertEqual(issues[0].rule_id, "file.open")

    def test_profile_roundtrip(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as raw:
            profile = builtin_profile()
            profile.name = "Кафедра"
            profile.builtin = False
            profile.params["page.margin_left_mm"] = 25
            profile.rules["font.widow"] = False
            path = Path(raw) / "p.json"
            profile.save(path)
            loaded = Profile.load(path)
            self.assertEqual(loaded.name, "Кафедра")
            self.assertEqual(loaded.params["page.margin_left_mm"], 25)
            self.assertFalse(loaded.rules["font.widow"])
            self.assertEqual(loaded.get("page.margin_right_mm"), 15)
            self.assertTrue(loaded.rules["page.margins"])

    def test_exports(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            document.sections[0].left_margin = Mm(10)
            add_body(document, "Текст  с пробелом.")
            path = save(document, folder, "src.docx")
            result = check_file(path, builtin_profile())
            export_html(folder / "r.html", "ГОСТ 7.32-2017", [result])
            export_docx(folder / "r.docx", "ГОСТ 7.32-2017", [result])
            export_pdf(folder / "r.pdf", "ГОСТ 7.32-2017", [result])
            html_text = (folder / "r.html").read_text(encoding="utf-8")
            self.assertIn("Ошибка", html_text)
            self.assertTrue((folder / "r.docx").stat().st_size > 1000)
            self.assertTrue((folder / "r.pdf").stat().st_size > 1000)


if __name__ == "__main__":
    unittest.main()
