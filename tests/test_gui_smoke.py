"""Окно собирается, проверка в фоне кладёт замечания в таблицу, HTML пишется."""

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

from builders import add_body, apply_gost_page, save
from gost_checker.gui.main_window import MainWindow
from gost_checker.report.export_html import export_html


class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_check_and_show_issue(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            document.sections[0].left_margin = Mm(10)
            add_body(document, "Текст для дымовой проверки.")
            path = save(document, folder, "smoke.docx")
            window = MainWindow()
            window.add_paths([str(path)])
            self.assertEqual(window.files.count(), 1)
            self.app.processEvents()
            self.assertIn("Текст для дымовой проверки.", window.preview.plain_text())
            window.start_check()
            deadline = time.time() + 30
            while window.worker is not None and window.worker.isRunning():
                self.app.processEvents()
                time.sleep(0.02)
                if time.time() > deadline:
                    self.fail("проверка не завершилась")
            self.app.processEvents()
            self.assertTrue(window.checked)
            self.assertGreater(window.view.table.rowCount(), 0)
            self.assertIn("Поля", window.view.detail.toPlainText())
            self.assertIn("Текст для дымовой проверки.", window.preview.plain_text())
            self.assertIn("Поля", window.preview.banner_text())
            export_html(folder / "out.html", window.profile.name, window.results)
            self.assertIn("Ошибка", (folder / "out.html").read_text(encoding="utf-8"))
            window.close()


if __name__ == "__main__":
    unittest.main()
