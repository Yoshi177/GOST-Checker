"""Номер и оформление заголовка, заданные стилем Word, а не текстом абзаца."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PySide6.QtWidgets import QApplication

from builders import apply_gost_page, save
from gost_checker.engine import check_file
from gost_checker.gui.document_view import DocumentView
from gost_checker.model.profile import builtin_profile
from gost_checker.parser.docx_parser import parse_docx
from gost_checker.parser.postprocess import prepare


def _ppr(element):
    ppr = element.find(qn("w:pPr"))
    if ppr is None:
        ppr = OxmlElement("w:pPr")
        element.append(ppr)
    return ppr


def _set_numpr(style, num_id: str, ilvl: int) -> None:
    ppr = _ppr(style.element)
    for old in list(ppr.findall(qn("w:numPr"))):
        ppr.remove(old)
    numpr = OxmlElement("w:numPr")
    ilvl_node = OxmlElement("w:ilvl")
    ilvl_node.set(qn("w:val"), str(ilvl))
    num_id_node = OxmlElement("w:numId")
    num_id_node.set(qn("w:val"), num_id)
    numpr.append(ilvl_node)
    numpr.append(num_id_node)
    ppr.append(numpr)


def _set_jc(style, value: str) -> None:
    ppr = _ppr(style.element)
    for old in list(ppr.findall(qn("w:jc"))):
        ppr.remove(old)
    jc = OxmlElement("w:jc")
    jc.set(qn("w:val"), value)
    ppr.append(jc)


def _set_caps(style) -> None:
    rpr = style.element.find(qn("w:rPr"))
    if rpr is None:
        rpr = OxmlElement("w:rPr")
        style.element.append(rpr)
    if rpr.find(qn("w:caps")) is None:
        rpr.append(OxmlElement("w:caps"))


def _add_heading_numbering(document, num_id: str = "40", level_text: str = "%1") -> None:
    root = document.part.numbering_part.element
    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), num_id)
    for ilvl, text in ((0, level_text), (1, "%1.%2")):
        level = OxmlElement("w:lvl")
        level.set(qn("w:ilvl"), str(ilvl))
        start = OxmlElement("w:start")
        start.set(qn("w:val"), "1")
        fmt = OxmlElement("w:numFmt")
        fmt.set(qn("w:val"), "decimal")
        label = OxmlElement("w:lvlText")
        label.set(qn("w:val"), text)
        level.append(start)
        level.append(fmt)
        level.append(label)
        abstract.append(level)
    number = OxmlElement("w:num")
    number.set(qn("w:numId"), num_id)
    abstract_id = OxmlElement("w:abstractNumId")
    abstract_id.set(qn("w:val"), num_id)
    number.append(abstract_id)
    root.append(abstract)
    root.append(number)


class HeadingStyleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_style_number_caps_and_center_are_read(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            _add_heading_numbering(document)
            heading = document.styles["Heading 1"]
            subheading = document.styles["Heading 2"]
            _set_numpr(heading, "40", 0)
            _set_numpr(subheading, "40", 1)
            _set_jc(heading, "center")
            _set_caps(heading)
            document.add_paragraph("Задание", style="Heading 1")
            document.add_paragraph("Подпункт", style="Heading 2")
            path = save(document, folder, "style-heading.docx")

            parsed = parse_docx(path)
            prepare(parsed, builtin_profile())
            first = parsed.paragraphs[0]
            second = parsed.paragraphs[1]
            self.assertEqual(first.numbering_label, "1")
            self.assertFalse(first.numbering_dotted)
            self.assertEqual(first.alignment, "center")
            self.assertTrue(first.caps)
            self.assertEqual(second.numbering_label, "1.1")

            view = DocumentView()
            view.show_document(parsed, None)
            shown = view.plain_text()
            self.assertIn("1 Задание", shown)
            self.assertIn("1.1 Подпункт", shown)

            issues = check_file(path, builtin_profile()).issues
            numbering = [item.message for item in issues if item.rule_id == "headings.numbering"]
            section = [item.message for item in issues if item.rule_id == "headings.section_format"]
            self.assertFalse(any("нет номера" in message for message in numbering))
            self.assertFalse(any("пропис" in message for message in section))
            self.assertFalse(any("выравнивание" in message for message in section))

    def test_dot_in_style_number_is_an_error(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            _add_heading_numbering(document, level_text="%1.")
            _set_numpr(document.styles["Heading 1"], "40", 0)
            document.add_paragraph("Задание", style="Heading 1")
            path = save(document, folder, "dotted.docx")
            parsed = parse_docx(path)
            self.assertEqual(parsed.paragraphs[0].numbering_label, "1")
            self.assertTrue(parsed.paragraphs[0].numbering_dotted)
            issues = check_file(path, builtin_profile()).issues
            self.assertTrue(
                any(item.rule_id == "headings.numbering" and "точка" in item.message for item in issues)
            )
            profile = builtin_profile()
            profile.params["headings.number_dot"] = "allow"
            issues = check_file(path, profile).issues
            self.assertFalse(
                any(item.rule_id == "headings.numbering" and "точка" in item.message for item in issues)
            )

    def test_subsection_case_can_be_turned_off(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            document = Document()
            apply_gost_page(document)
            document.add_heading("1.1 ВСЕПРОПИСНЫЕ", level=2)
            path = save(document, folder, "sub.docx")
            strict = check_file(path, builtin_profile()).issues
            self.assertTrue(
                any(item.rule_id == "headings.subsection_format" and "прописн" in item.message for item in strict)
            )
            profile = builtin_profile()
            profile.params["headings.subsection_case"] = "any"
            relaxed = check_file(path, profile).issues
            self.assertFalse(any(item.rule_id == "headings.subsection_format" for item in relaxed))
