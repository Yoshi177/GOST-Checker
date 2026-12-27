"""Таблица замечаний, фильтры и фрагмент абзаца."""

from __future__ import annotations

from PySide6.QtCore import Qt, QRect, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QStyledItemDelegate,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gost_checker.model.issue import Issue
from gost_checker.model.profile import GROUPS

_CHIPS = {
    "error": ("#F9DEDC", "#8C1D18", "Ошибка"),
    "warning": ("#FFE08B", "#5C4300", "Предупр."),
    "failure": ("#F9DEDC", "#8C1D18", "Сбой"),
}


class SeverityDelegate(QStyledItemDelegate):
    """Цветная плашка серьёзности в первой колонке таблицы."""

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.fillRect(option.rect, QColor("#D3E3FD" if selected else "#FFFFFF"))
        severity = index.data(Qt.ItemDataRole.UserRole) or "error"
        fill, text, label = _CHIPS.get(severity, _CHIPS["error"])
        font = QFont(option.font)
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(label) + 20
        height = 22
        rect = QRect(
            option.rect.left() + 8,
            option.rect.center().y() - height // 2,
            width,
            height,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(rect, 8, 8)
        painter.setPen(QColor(text))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()


class ResultsView(QWidget):
    issue_selected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.issues: list[Issue] = []
        self.visible: list[Issue] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.severity = QComboBox()
        self.severity.setObjectName("filterBox")
        self.severity.addItem("Все уровни", "")
        self.severity.addItem("Ошибки", "error")
        self.severity.addItem("Предупреждения", "warning")
        self.severity.addItem("Сбои", "failure")
        self.group = QComboBox()
        self.group.setObjectName("filterBox")
        self.group.addItem("Все группы", "")
        for item in GROUPS:
            self.group.addItem(item.title, item.id)
        self.group.addItem("Файл", "file")
        self.search = QLineEdit()
        self.search.setObjectName("searchField")
        self.search.setPlaceholderText("Поиск по тексту замечания")
        palette = self.search.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#747775"))
        self.search.setPalette(palette)
        self.count = QLabel("Замечаний пока нет")
        self.count.setObjectName("mutedLabel")
        filters.addWidget(self.severity)
        filters.addWidget(self.group)
        filters.addWidget(self.search, 1)
        filters.addWidget(self.count)
        layout.addLayout(filters)

        table_card = QFrame()
        table_card.setObjectName("card")
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(0, 4, 0, 4)
        self.table = QTableWidget(0, 6)
        self.table.setObjectName("issuesTable")
        self.table.setHorizontalHeaderLabels(
            ["Серьёзность", "Файл", "Место", "Правило", "Замечание", "Рекомендация"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.setShowGrid(False)
        self.table.setFrameShape(QFrame.Shape.NoFrame)
        self.table.setItemDelegateForColumn(0, SeverityDelegate(self.table))
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        header.setHighlightSections(False)
        header.setMinimumSectionSize(72)
        self.table.setColumnWidth(0, 110)
        self.table.setColumnWidth(2, 150)
        table_layout.addWidget(self.table)
        layout.addWidget(table_card, 1)

        detail_card = QFrame()
        detail_card.setObjectName("card")
        detail_layout = QVBoxLayout(detail_card)
        detail_layout.setContentsMargins(20, 8, 20, 8)
        self.detail = QPlainTextEdit()
        self.detail.setObjectName("detailText")
        self.detail.setReadOnly(True)
        self.detail.setFrameShape(QFrame.Shape.NoFrame)
        self.detail.setFixedHeight(96)
        self.detail.setPlaceholderText("Выберите замечание, чтобы увидеть фрагмент абзаца.")
        detail_layout.addWidget(self.detail)
        layout.addWidget(detail_card)

        self.severity.currentIndexChanged.connect(self._refill)
        self.group.currentIndexChanged.connect(self._refill)
        self.search.textChanged.connect(self._refill)
        self.table.itemSelectionChanged.connect(self._show_current)

    def set_issues(self, issues: list[Issue]) -> None:
        self.issues = list(issues)
        self._refill()

    def _refill(self) -> None:
        severity = self.severity.currentData()
        group = self.group.currentData()
        query = self.search.text().strip().lower()
        self.visible = []
        for issue in self.issues:
            if severity and issue.severity != severity:
                continue
            if group and issue.group != group:
                continue
            if query:
                blob = " ".join(
                    [issue.message, issue.recommendation, issue.location, issue.file, issue.snippet, issue.rule_title]
                ).lower()
                if query not in blob:
                    continue
            self.visible.append(issue)
        self.table.setRowCount(len(self.visible))
        for row, issue in enumerate(self.visible):
            values = [
                issue.severity_label,
                issue.file,
                issue.location,
                issue.rule_title,
                issue.message,
                issue.recommendation,
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, issue.severity)
                if column == 5:
                    cell.setForeground(QColor("#444746"))
                self.table.setItem(row, column, cell)
        if not self.issues:
            self.count.setText("Замечаний пока нет")
        else:
            self.count.setText(f"Показано {len(self.visible)} из {len(self.issues)}")
        self.detail.clear()
        if self.visible:
            self.table.selectRow(0)
        else:
            self.issue_selected.emit(None)

    def current_issue(self) -> Issue | None:
        row = self.table.currentRow()
        if 0 <= row < len(self.visible):
            return self.visible[row]
        return None

    def _show_current(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.visible):
            self.detail.clear()
            self.issue_selected.emit(None)
            return
        issue = self.visible[row]
        lines = [
            f"{issue.severity_label}. {issue.rule_title}",
            f"Файл: {issue.file} · Место: {issue.location or '—'}",
            "",
            issue.message,
            "",
            f"Рекомендация. {issue.recommendation}",
        ]
        if issue.snippet:
            lines.extend(["", "Фрагмент абзаца.", issue.snippet])
        lines.extend(
            [
                "",
                "Страница с пометкой «~» — оценка. Точное место — номер абзаца.",
                "Это место подсвечено в тексте документа.",
            ]
        )
        self.detail.setPlainText("\n".join(lines))
        self.issue_selected.emit(issue)
