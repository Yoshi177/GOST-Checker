"""Регрессии на настоящих пакетах DOCX и пользовательских профилях."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
from docx.shared import Cm, Pt, RGBColor, Mm
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from builders import apply_gost_page, add_body, set_run_font
from gost_checker.engine import check_file
from gost_checker.model.profile import Profile, builtin_profile, shipped_profile_path
from gost_checker.report.export_docx import export_docx
from gost_checker.report.export_html import export_html
from gost_checker.report.export_pdf import export_pdf
from gost_checker.review import CHECKLIST, NOTICE
from test_heading_styles import _add_heading_numbering, _set_numpr


class StandardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "Отчёт.docx"
        self.doc = Document()
        self.section = apply_gost_page(self.doc)
        self.profile = builtin_profile()

    def check(self):
        self.doc.save(self.path)
        self.result = check_file(self.path, self.profile)
        self.assertFalse([i.message for i in self.result.issues if i.severity == "failure"])
        return {i.rule_id for i in self.result.issues}

    def heading(self, text, structural=True):
        p = add_body(self.doc, text)
        p.runs[0].bold = True
        p.paragraph_format.page_break_before = True
        if structural:
            p.alignment = Align.CENTER
            p.paragraph_format.first_line_indent = Cm(0)
        return p

    def test_short_report_without_toc_single_author(self):
        self.doc.add_paragraph("УДК 001. Рег. № 123. УТВЕРЖДАЮ. Отчёт о НИР. Руководитель. Заключительный. Москва 2025")
        self.heading("РЕФЕРАТ")
        add_body(self.doc, "5 с., 0 рис., 0 табл., 0 источников, 0 приложений")
        add_body(self.doc, "АНАЛИЗ, МЕТОД, ЯЗЫК, ДАННЫЕ, ИССЛЕДОВАНИЕ").paragraph_format.first_line_indent = Cm(0)
        add_body(self.doc, "Исследование данных. Применён метод анализа.")
        self.heading("ВВЕДЕНИЕ")
        add_body(self.doc, "Исходные данные.")
        self.heading("1 Метод исследования", False)
        add_body(self.doc, "Основной текст.")
        self.heading("ЗАКЛЮЧЕНИЕ")
        add_body(self.doc, "Результаты исследования.")
        self.profile.params.update({"structure.pages": 5, "structure.authors": 1})
        self.assertEqual(self.check(), set(), self.result.issues)
        self.profile.params.update({"structure.pages": 11, "structure.authors": 2})
        self.assertEqual(self.check(), {"structure.toc", "structure.performers"})

    def test_mixed_formatting(self):
        p = add_body(self.doc, "Текст большого размера", "Arial", 16)
        self.assertNotIn("font.size", self.check())
        self.assertEqual(next(i.severity for i in self.result.issues if i.rule_id == "font.name"), "warning")
        r = p.add_run("фрагмент")
        set_run_font(r, size=9, bold=True)
        r.font.color.rgb = RGBColor(255, 0, 0)
        self.assertTrue({"font.emphasis", "font.size"} <= self.check())
        self.assertEqual(len([i for i in self.result.issues if i.rule_id == "font.emphasis"]), 2)

    def test_title_boundary_and_abstract(self):
        self.doc.add_paragraph("РЕФЕРАТ")
        add_body(self.doc, "Объём не указан.")
        add_body(self.doc, "слово, другое.")
        self.doc.add_page_break()
        self.heading("ВВЕДЕНИЕ")
        ids = self.check()
        self.assertNotIn("structure.abstract", ids)
        self.assertIn("structure.summary", ids)
        self.assertEqual(self.result.title_skipped, 0)
        self.assertEqual(self.result.document.paragraph(2).role, "keywords")

    def test_toc_content_control(self):
        self.heading("СОДЕРЖАНИЕ")
        toc = self.doc.add_paragraph("Введение .......... 3")
        wrapper, content = OxmlElement("w:sdt"), OxmlElement("w:sdtContent")
        toc._p.addprevious(wrapper)
        wrapper.append(content)
        content.append(toc._p)
        self.heading("ВВЕДЕНИЕ")
        add_body(self.doc, "Обзор.")
        self.assertNotIn("structure.contents", self.check())
        self.assertEqual(self.result.document.paragraph(1).role, "toc")
        self.heading("1 Методы", False)
        self.assertIn("structure.contents", self.check())

    def test_automatic_headings(self):
        _add_heading_numbering(self.doc)
        _set_numpr(self.doc.styles["Heading 1"], "40", 0)
        self.doc.add_heading("Методы", 1)
        self.assertNotIn("structure.main", self.check())
        self.assertNotIn("headings.numbering", self.check())
        self.doc.add_heading("1.2 Методы", 2).runs[0].underline = True
        self.assertTrue({"headings.sequence", "headings.layout"} <= self.check())

    def test_structural_heading_and_order(self):
        self.heading("Заключение")
        self.heading("ВВЕДЕНИЕ")
        self.heading("ВВЕДЕНИЕ")
        self.assertTrue({"structure.order", "headings.section_format"} <= self.check())

    def test_num_pages_not_current_page(self):
        footer = self.section.footer.paragraphs[0]
        instr = footer._p.xpath(".//w:instrText")[0]
        instr.text = " NUMPAGES "
        self.assertIn("page_numbers.footer", self.check())
        instr.text = " PAGE "
        footer.add_run(".")
        self.assertIn("page_numbers.format", self.check())
        self.assertNotIn("page_numbers.footer", self.check())

    def test_appendix_numbering_and_caption(self):
        add_body(self.doc, "Данные приведены в приложении А.")
        self.heading("ПРИЛОЖЕНИЕ А")
        title = self.heading("Измерения")
        title.paragraph_format.page_break_before = False
        add_body(self.doc, "Измерения в таблице А.1.")
        caption = self.doc.add_paragraph("Таблица А.1 — Данные")
        self.doc.add_table(rows=1, cols=1)
        self.assertFalse({"extras.appendix_links", "tables.numbering", "tables.links", "tables.caption"} & self.check())
        caption.text = "Таблица 1 — данные"
        self.assertTrue({"tables.numbering", "tables.details", "tables.links"} <= self.check())

    def test_table_continuation_and_section_numbering(self):
        self.heading("1 Методы", False)
        add_body(self.doc, "Данные таблицы 1.1.")
        self.doc.add_paragraph("Таблица 1.1 — Данные")
        self.doc.add_table(rows=1, cols=1)
        c = self.doc.add_paragraph("Продолжение таблицы 1.1")
        self.doc.add_table(rows=1, cols=1)
        self.assertFalse({"tables.numbering", "tables.links", "tables.details", "tables.caption"} & self.check())
        c.text = "Продолжение таблицы 1.3"
        self.assertIn("tables.details", self.check())

    def test_figure_after_explanation(self):
        add_body(self.doc, "Схема приведена на рисунке 1.")
        self.doc.add_paragraph().add_run()._r.append(OxmlElement("w:drawing"))
        self.doc.add_paragraph("Пояснение к схеме")
        cap = self.doc.add_paragraph("Рисунок 1")
        cap.alignment = Align.CENTER
        self.assertFalse({"figures.caption", "figures.links", "figures.numbering"} & self.check())
        cap.text = "Рисунок 3 — схема."
        self.assertTrue({"figures.caption", "figures.links", "figures.numbering"} <= self.check())

    def test_formula_omml_and_explanation(self):
        p = self.doc.add_paragraph()
        math = OxmlElement("m:oMath")
        run, text = OxmlElement("m:r"), OxmlElement("m:t")
        text.text = "y=x"
        run.append(text)
        math.append(run)
        p._p.append(math)
        p.add_run("\t(2)")
        add_body(self.doc, "где: x — параметр.")
        self.assertTrue({"formulas.where", "formulas.number", "formulas.layout"} <= self.check())
        self.assertIn("y=x", self.result.document.formulas[0].text)

    def test_source_order_and_citation_pages(self):
        add_body(self.doc, "Данные [2, с. 15] и [1].")
        self.heading("СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ")
        add_body(self.doc, "1. Автор.")
        add_body(self.doc, "2) Второй автор.")
        ids = self.check()
        self.assertNotIn("references.unmatched", ids)
        self.assertIn("references.order", ids)
        self.assertEqual(len([i for i in self.result.issues if i.rule_id == "references.order"]), 3)

    def test_glossary_and_notes(self):
        add_body(self.doc, "Примечание: текст")
        self.heading("ТЕРМИНЫ И ОПРЕДЕЛЕНИЯ")
        self.doc.add_paragraph("Неверная запись.")
        self.assertTrue({"extras.notes", "structure.glossary"} <= self.check())

    def test_exceptions(self):
        self.section.page_width, self.section.page_height = Mm(420), Mm(297)
        add_body(self.doc, "Большой отчёт").paragraph_format.line_spacing = 1.0
        self.profile.params.update({"structure.pages": 500, "structure.final": True})
        self.assertNotIn("font.line_spacing", self.check())
        self.assertEqual(next(i.severity for i in self.result.issues if i.rule_id == "page.size"), "warning")
        self.profile.params["structure.pages"] = 499
        self.assertIn("font.line_spacing", self.check())

    def test_legacy_and_shipped_profiles(self):
        self.assertEqual(Profile.load(shipped_profile_path()).to_dict(), self.profile.to_dict())
        old = Profile.from_dict({"version": 1, "rules": {"font.name": True, "font.size": False}})
        self.assertFalse(old.rule_on("font.size"))
        self.assertFalse(old.rule_on("title.details"))
        self.assertTrue(old.get("font.enforce_name"))

    def test_review_in_exports(self):
        self.check()
        self.result.review[0] = 2
        for ext, export in (("html", export_html), ("pdf", export_pdf), ("docx", export_docx)):
            path = self.path.with_name("report." + ext)
            export(path, "ГОСТ", [self.result])
            if ext == "pdf":
                self.assertGreater(path.stat().st_size, 2000)
                continue
            text = path.read_text("utf8") if ext == "html" else "\n".join(p.text for p in Document(path).paragraphs)
            self.assertIn(NOTICE, text)
            self.assertIn("Есть замечания — " + CHECKLIST[0], text)

    def test_review_dialog(self):
        from PySide6.QtWidgets import QApplication, QComboBox
        from PySide6.QtCore import QTimer
        from gost_checker.gui.main_window import MainWindow
        self.check()
        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        window.results = [self.result]
        def choose():
            dialog = app.activeModalWidget()
            try:
                fields = [c for c in dialog.findChildren(QComboBox) if c.count() == 4]
                fields[0].activated.emit(2)
            finally:
                dialog.accept()
        QTimer.singleShot(100, choose)
        window.review_documents()
        self.assertEqual(self.result.review[0], 2)
        window.close()

    def test_even_page_headers(self):
        self.doc.settings.odd_and_even_pages_header_footer = True
        self.assertIn("page_numbers.alternate", self.check())
        from builders import add_page_number
        add_page_number(self.section.even_page_footer.paragraphs[0])
        self.assertNotIn("page_numbers.alternate", self.check())

    def test_notes_are_not_chapters(self):
        add_body(self.doc, "Примечания")
        add_body(self.doc, "1 Первое пояснение")
        add_body(self.doc, "2 Второе пояснение")
        self.assertNotIn("extras.notes", self.check())
        self.assertIn("structure.main", self.check())

    def test_profile_disables_new_rules(self):
        self.profile.rules = dict.fromkeys(self.profile.rules, False)
        self.doc.add_paragraph("РЕФЕРАТ")
        self.assertEqual(self.check(), set())

    def test_lists(self):
        add_body(self.doc, "а) одно,")
        b = add_body(self.doc, "б) другое.")
        self.assertNotIn("extras.lists", self.check())
        b.text = "з) другое."
        self.assertIn("extras.lists", self.check())
