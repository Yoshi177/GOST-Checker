"""Текст выбранного DOCX и цветная подсветка замечания.

Номера абзацев совпадают с разбором: клик по строке отчёта красит
тот же абзац или ту же таблицу. Ошибка без абзаца (поля, нет раздела)
показывается цветной плашкой над текстом.
"""

from __future__ import annotations

import re

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
    QTextLength,
    QTextTableFormat,
)
from PySide6.QtWidgets import QLabel, QTextEdit, QVBoxLayout, QWidget

from gost_checker.model.document import ParagraphInfo, ParsedDocument, TableInfo
from gost_checker.model.issue import Issue
from gost_checker.textutil import with_number

_FILL = {
    "error": "#F9DEDC",
    "warning": "#FFE08B",
    "failure": "#F6D0CC",
}
_STRONG = {
    "error": "#F2B8B5",
    "warning": "#F5C96A",
    "failure": "#E8A9A4",
}
_FRAME = {
    "error": "#B3261E",
    "warning": "#8A6A00",
    "failure": "#B3261E",
}
_BANNER = {
    "error": ("#F9DEDC", "#410E0B"),
    "warning": ("#FFE08B", "#5C4300"),
    "failure": ("#F9DEDC", "#410E0B"),
}
_EDITOR = (
    "QTextEdit#docEditor { background: #FFFFFF; color: #1F1F1F; "
    "border: none; padding: 8px 16px 12px 16px; }"
)
_ALIGN = {
    "left": Qt.AlignmentFlag.AlignLeft,
    "center": Qt.AlignmentFlag.AlignHCenter,
    "right": Qt.AlignmentFlag.AlignRight,
    "justify": Qt.AlignmentFlag.AlignJustify,
}


def _problem_ranges(text: str, issue: Issue) -> list[tuple[int, int]]:
    """Куски строки, которые красим ярче целого абзаца."""

    ranges: list[tuple[int, int]] = []
    if issue.rule_id == "extras.spaces" and text:
        index = 0
        while index < len(text):
            if text[index] == " " and index + 1 < len(text) and text[index + 1] == " ":
                end = index
                while end < len(text) and text[end] == " ":
                    end += 1
                ranges.append((index, end))
                index = end
                continue
            index += 1
        for match in re.finditer(r"[ \t]+[,.;:!?]", text):
            ranges.append((match.start(), match.end()))
        if (text.endswith(" ") or text.endswith("\t")) and not text.endswith("  "):
            ranges.append((len(text) - 1, len(text)))
    snippet = (issue.snippet or "").strip()
    if snippet and snippet != text and snippet in text:
        found = text.find(snippet)
        ranges.append((found, found + len(snippet)))
    return ranges


def _paragraph_text(paragraph: ParagraphInfo) -> str:
    text = with_number(paragraph).replace("\x00", "")
    if text.strip():
        return text
    if paragraph.has_drawing:
        return "[рисунок]"
    if paragraph.has_math:
        return "[формула]"
    return ""


class _Writer:
    """Пишет абзацы и таблицы одним курсором и помнит номера блоков."""

    def __init__(self, editor: QTextEdit):
        self.cursor = editor.textCursor()
        self.cursor.beginEditBlock()
        self.have_content = False
        self.on_fresh = False

    def close(self) -> None:
        self.cursor.endEditBlock()

    def paragraph(self, text: str, block_fmt: QTextBlockFormat, char_fmt: QTextCharFormat) -> list[int]:
        if self.on_fresh:
            self.cursor.setBlockFormat(block_fmt)
            self.cursor.setCharFormat(char_fmt)
            self.on_fresh = False
        elif self.have_content:
            self.cursor.insertBlock(block_fmt, char_fmt)
        else:
            self.cursor.setBlockFormat(block_fmt)
            self.cursor.setCharFormat(char_fmt)
        start = self.cursor.block().blockNumber()
        self.cursor.insertText(text or "", char_fmt)
        end = self.cursor.block().blockNumber()
        self.have_content = True
        return list(range(start, end + 1))

    def table(self, grid: list[list[str]], size_pt: float) -> list[int]:
        rows = grid or [[""]]
        width = max(1, max(len(row) for row in rows))
        if self.have_content and not self.on_fresh:
            self.cursor.insertBlock()
        self.on_fresh = False
        fmt = QTextTableFormat()
        fmt.setBorder(0.6)
        fmt.setCellPadding(4)
        fmt.setCellSpacing(0)
        fmt.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
        table = self.cursor.insertTable(len(rows), width, fmt)
        char_fmt = QTextCharFormat()
        char_fmt.setFontFamilies(["Times New Roman"])
        char_fmt.setFontPointSize(size_pt)
        blocks: list[int] = []
        for row_index, row in enumerate(rows):
            for column in range(width):
                cell = table.cellAt(row_index, column)
                cell_fmt = cell.format()
                cell_fmt.setBackground(QColor("#F8FAFD"))
                cell.setFormat(cell_fmt)
                cell_cursor = cell.firstCursorPosition()
                value = row[column] if column < len(row) else ""
                if value:
                    cell_cursor.insertText(value, char_fmt)
                blocks.append(cell_cursor.block().blockNumber())
        self.cursor.setPosition(table.lastPosition())
        self.cursor.movePosition(QTextCursor.MoveOperation.NextBlock)
        self.have_content = True
        self.on_fresh = True
        return blocks


class DocumentView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._doc: ParsedDocument | None = None
        self._para_blocks: dict[int, list[int]] = {}
        self._table_blocks: dict[int, list[int]] = {}
        self._banner_on = False

        self.setObjectName("documentCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            "#documentCard { background: #FFFFFF; border-radius: 16px; }"
            "#docHint { color: #444746; background: transparent; font-size: 12px; padding: 6px 16px 0 16px; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.caption = QLabel("Документ не выбран")
        self.caption.setObjectName("docCaption")
        self.hint = QLabel("Выберите файл слева — его текст откроется здесь.")
        self.hint.setObjectName("docHint")
        self.hint.setWordWrap(True)
        self.banner = QLabel()
        self.banner.setObjectName("docBanner")
        self.banner.setWordWrap(True)
        self.banner.setMaximumHeight(120)
        self.banner.hide()
        self.editor = QTextEdit()
        self.editor.setObjectName("docEditor")
        self.editor.setReadOnly(True)
        self.editor.setUndoRedoEnabled(False)
        self.editor.setFont(QFont("Times New Roman", 12))
        self.editor.setPlaceholderText("Текст документа появится здесь.")
        self.editor.setStyleSheet(_EDITOR)
        self.editor.document().setDocumentMargin(16)
        layout.addWidget(self.banner)
        layout.addWidget(self.hint)
        layout.addWidget(self.editor, 1)
        layout.addWidget(self.caption)
        self.caption.hide()

    def sizeHint(self):
        return QSize(720, 250)

    def minimumSizeHint(self):
        return QSize(280, 160)

    def plain_text(self) -> str:
        return self.editor.toPlainText()

    def banner_text(self) -> str:
        return self.banner.text() if self._banner_on else ""

    def highlighted_text(self) -> str:
        parts = []
        for selection in self.editor.extraSelections():
            parts.append(selection.cursor.selectedText().replace("\u2029", "\n"))
        return "\n".join(parts)

    def clear(self) -> None:
        self._doc = None
        self._para_blocks = {}
        self._table_blocks = {}
        self.caption.setText("Документ не выбран")
        self.hint.setText("Выберите файл слева — его текст откроется здесь.")
        self._set_banner(None)
        self.editor.clear()
        self.editor.setExtraSelections([])
        self.editor.setStyleSheet(_EDITOR)

    def show_message(self, title: str, message: str, severity: str = "failure") -> None:
        self._doc = None
        self._para_blocks = {}
        self._table_blocks = {}
        self.caption.setText(title)
        self.hint.setText("Файл не удалось разобрать, подсветить абзац негде.")
        self.editor.clear()
        self.editor.setExtraSelections([])
        self._set_banner(message, severity)
        self._paint_frame(severity)

    def show_document(self, doc: ParsedDocument, issue: Issue | None) -> None:
        if doc is not self._doc:
            self._render(doc)
            self._doc = doc
        self.caption.setText(doc.filename)
        self.highlight(issue)

    def highlight(self, issue: Issue | None) -> None:
        if self._doc is None:
            return
        if issue is None:
            self.hint.setText("Клик по замечанию подсветит это место в тексте.")
            self._set_banner(None)
            self.editor.setExtraSelections([])
            self.editor.setStyleSheet(_EDITOR)
            return
        blocks = self._blocks_for(issue)
        if not blocks:
            self.hint.setText("Замечание не привязано к абзацу — оно выделено над текстом.")
            self.editor.setExtraSelections([])
            self._set_banner(self._banner_message(issue), issue.severity)
            self._paint_frame(issue.severity)
            self.editor.moveCursor(QTextCursor.MoveOperation.Start)
            return
        self._set_banner(None)
        self.editor.setStyleSheet(_EDITOR)
        place = issue.location or issue.message
        self.hint.setText(f"Подсвечено: {issue.rule_title}. {place}")
        self._paint_blocks(issue, blocks)

    def _blocks_for(self, issue: Issue) -> list[int]:
        blocks: list[int] = []
        if issue.paragraph_index is not None:
            blocks.extend(self._para_blocks.get(issue.paragraph_index, []))
        if issue.table_index is not None:
            blocks.extend(self._table_blocks.get(issue.table_index, []))
        return blocks

    def _paint_blocks(self, issue: Issue, blocks: list[int]) -> None:
        document = self.editor.document()
        color = QColor(_FILL.get(issue.severity, _FILL["error"]))
        strong = QColor(_STRONG.get(issue.severity, _STRONG["error"]))
        selections = []
        first = None
        seen: set[int] = set()
        for number in blocks:
            if number in seen:
                continue
            seen.add(number)
            block = document.findBlockByNumber(number)
            if not block.isValid():
                continue
            if first is None:
                first = block
            cursor = QTextCursor(block)
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
            row = QTextEdit.ExtraSelection()
            row.cursor = cursor
            row.format.setBackground(color)
            row.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            selections.append(row)
            origin = block.position()
            for start, end in _problem_ranges(block.text(), issue):
                mark = QTextCursor(block)
                mark.setPosition(origin + start)
                mark.setPosition(origin + end, QTextCursor.MoveMode.KeepAnchor)
                spot = QTextEdit.ExtraSelection()
                spot.cursor = mark
                spot.format.setBackground(strong)
                selections.append(spot)
        self.editor.setExtraSelections(selections)
        if first is not None:
            cursor = QTextCursor(first)
            cursor.setPosition(first.position())
            self.editor.setTextCursor(cursor)
            self.editor.ensureCursorVisible()

    def _render(self, doc: ParsedDocument) -> None:
        self.editor.clear()
        self._para_blocks = {}
        self._table_blocks = {}
        writer = _Writer(self.editor)
        last_page = 0
        try:
            if doc.title_skipped:
                writer.paragraph("Титульный лист — не проверяется", _block("center"), _char(12, italic=True, color="#444746"))
            if not doc.flow:
                writer.paragraph("В файле нет текста.", _block("left"), _char(12, color="#444746"))
            for kind, index in doc.flow:
                if kind == "p":
                    paragraph = doc.paragraphs[index]
                    last_page = _page_rule(writer, last_page, paragraph.estimated_page)
                    self._para_blocks[paragraph.index] = writer.paragraph(
                        _paragraph_text(paragraph),
                        _paragraph_block(paragraph),
                        _paragraph_char(paragraph),
                    )
                else:
                    table = doc.tables[index]
                    last_page = _page_rule(writer, last_page, table.estimated_page)
                    self._table_blocks[table.index] = writer.table(_grid(table), _table_size(table))
        finally:
            writer.close()

    def _set_banner(self, text: str | None, severity: str = "error") -> None:
        if not text:
            self._banner_on = False
            self.banner.clear()
            self.banner.hide()
            self.hint.show()
            return
        self._banner_on = True
        self.banner.setText(text)
        fill, foreground = _BANNER.get(severity, _BANNER["error"])
        self.banner.setStyleSheet(
            "QLabel {"
            f"background: {fill}; color: {foreground}; border: none;"
            "border-top-left-radius: 16px; border-top-right-radius: 16px;"
            "padding: 12px 20px; font-size: 13px; font-weight: 600;"
            "}"
        )
        self.banner.show()
        self.hint.hide()

    def _paint_frame(self, severity: str) -> None:
        border = _FRAME.get(severity, _FRAME["error"])
        self.editor.setStyleSheet(
            "QTextEdit#docEditor { background: #FFFFFF; color: #1F1F1F; border: none; "
            f"border-left: 4px solid {border}; padding: 8px 16px 12px 16px; }}"
        )

    @staticmethod
    def _banner_message(issue: Issue) -> str:
        where = ""
        if issue.section_index is not None:
            where = f"Секция {issue.section_index + 1}. "
        return f"{where}{issue.severity_label}. {issue.rule_title}. {issue.message}"


def _page_rule(writer: _Writer, last_page: int, page: int) -> int:
    if last_page and page > last_page:
        writer.paragraph(f"— стр. ~{page} —", _block("center"), _char(11, italic=True, color="#444746"))
    return max(last_page, page)


def _grid(table: TableInfo) -> list[list[str]]:
    if table.grid:
        return table.grid
    if table.cell_texts:
        return [[text] for text in table.cell_texts]
    return [["[пустая таблица]"]]


def _table_size(table: TableInfo) -> float:
    if table.font_sizes:
        return min(table.font_sizes)
    return 12.0


def _block(alignment: str | None, indent_cm: float | None = None) -> QTextBlockFormat:
    fmt = QTextBlockFormat()
    fmt.setAlignment(_ALIGN.get(alignment or "", Qt.AlignmentFlag.AlignLeft))
    if indent_cm:
        fmt.setTextIndent(indent_cm * 37.8)
    return fmt


def _char(size: float, bold: bool = False, italic: bool = False, color: str = "#1F1F1F") -> QTextCharFormat:
    fmt = QTextCharFormat()
    fmt.setFontFamilies(["Times New Roman"])
    fmt.setFontPointSize(size)
    fmt.setFontWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    fmt.setFontItalic(italic)
    fmt.setForeground(QColor(color))
    return fmt


def _paragraph_block(paragraph: ParagraphInfo) -> QTextBlockFormat:
    indent = paragraph.first_indent_cm if paragraph.role == "body" and paragraph.first_indent_cm else None
    fmt = _block(paragraph.alignment, indent)
    spacing = paragraph.line_spacing
    # 1 — ProportionalHeight: высота строки в процентах от одинарного интервала.
    if spacing and spacing > 0 and paragraph.line_spacing_rule != "exact":
        fmt.setLineHeight(float(spacing) * 100.0, 1)
    if paragraph.space_before_pt:
        fmt.setTopMargin(float(paragraph.space_before_pt) * 1.3)
    if paragraph.space_after_pt:
        fmt.setBottomMargin(float(paragraph.space_after_pt) * 1.3)
    return fmt


def _paragraph_char(paragraph: ParagraphInfo) -> QTextCharFormat:
    size = paragraph.font_size_pt or 14.0
    bold = bool(paragraph.bold) or paragraph.role == "heading"
    color = "#444746" if paragraph.on_title else "#1F1F1F"
    return _char(size, bold=bold, color=color)
