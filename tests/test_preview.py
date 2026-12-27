"""Текст файла в окне и цвет абзаца по клику на замечание."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docx import Document
from docx.shared import Mm
from PySide6.QtWidgets import QApplication

from builders import add_body, apply_gost_page, save, set_run_font
from gost_checker.engine import check_file
from gost_checker.gui.document_view import DocumentView
from gost_checker.gui.main_window import MainWindow
from gost_checker.model.profile import builtin_profile


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_paragraph_and_table_are_painted(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            add_body(document, "Чистая строка без замечания к пробелам.")
            add_body(document, "Двойной  пробел в тексте.")
            add_body(document, "Текст перед таблицей без подписи.")
            table = document.add_table(rows=1, cols=1)
            table.cell(0, 0).text = "ЯчейкаТаблицы"
            caption = document.add_paragraph("Таблица 1 — Данные")
            set_run_font(caption.runs[0])
            path = save(document, folder, "preview.docx")
            result = check_file(path, builtin_profile())
            self.assertIsNotNone(result.document)
            view = DocumentView()
            view.show_document(result.document, None)
            text = view.plain_text()
            self.assertIn("Чистая строка без замечания к пробелам.", text)
            self.assertIn("Двойной  пробел в тексте.", text)
            self.assertIn("ЯчейкаТаблицы", text)
            self.assertIn("Таблица 1 — Данные", text)

            space = next(issue for issue in result.issues if issue.rule_id == "extras.spaces")
            view.highlight(space)
            painted = view.highlighted_text()
            self.assertIn("Двойной  пробел в тексте.", painted)
            self.assertNotIn("Чистая строка без замечания к пробелам.", painted)
            self.assertEqual(view.banner_text(), "")

            caption_issue = next(issue for issue in result.issues if issue.rule_id == "tables.caption")
            view.highlight(caption_issue)
            painted = view.highlighted_text()
            self.assertIn("Таблица 1 — Данные", painted)
            self.assertIn("ЯчейкаТаблицы", painted)
            self.assertNotIn("Чистая строка без замечания к пробелам.", painted)

            missing = next(issue for issue in result.issues if issue.rule_id == "structure.abstract")
            view.highlight(missing)
            self.assertIn("Реферат", view.banner_text())
            self.assertNotIn("Чистая строка", view.highlighted_text())

    def test_click_in_window_paints_the_paragraph(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            document.sections[0].left_margin = Mm(10)
            add_body(document, "Чистая строка без замечания к пробелам.")
            add_body(document, "Двойной  пробел в тексте.")
            path = save(document, folder, "click.docx")
            window = MainWindow()
            window.add_paths([str(path)])
            self.app.processEvents()
            self.assertIn("Двойной  пробел в тексте.", window.preview.plain_text())
            window.start_check()
            deadline = time.time() + 30
            while window.worker is not None and window.worker.isRunning():
                self.app.processEvents()
                time.sleep(0.02)
                if time.time() > deadline:
                    self.fail("проверка не завершилась")
            self.app.processEvents()
            found = False
            for row in range(window.view.table.rowCount()):
                item = window.view.table.item(row, 3)
                if item is not None and item.text() == "Лишние пробелы":
                    window.view.table.selectRow(row)
                    found = True
                    break
            self.assertTrue(found)
            self.app.processEvents()
            painted = window.preview.highlighted_text()
            self.assertIn("Двойной  пробел в тексте.", painted)
            self.assertNotIn("Чистая строка без замечания к пробелам.", painted)
            window.close()


if __name__ == "__main__":
    unittest.main()
