"""Внешний вид главного окна по макету «Главное окно».

Цвета, радиусы и отступы повторяют экспорт: фон #F3F6FC, карточки,
синяя основная кнопка #0B57D0 и чипы серьёзности.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QCheckBox, QLabel, QProxyStyle, QStyle, QWidget

APP_STYLESHEET = """
QMainWindow, QWidget#appRoot { background: #F3F6FC; color: #1F1F1F; font-size: 13px; }
QFrame#appHeader {
    background: #FFFFFF;
    border: none;
    border-bottom: 1px solid #E1E3E1;
}
QLabel#appTitle { color: #1F1F1F; background: transparent; }
QLabel#docTitle { color: #1F1F1F; background: transparent; }
QLabel#sectionLabel { color: #444746; background: transparent; font-size: 12px; }
QLabel#fieldCaption {
    background: #FFFFFF;
    color: #444746;
    font-size: 11px;
    padding: 0 4px;
}
QLabel#mutedLabel { color: #444746; background: transparent; font-size: 13px; }
QLabel#docHint { color: #444746; background: transparent; font-size: 12px; padding: 6px 16px 0 16px; }
QFrame#card { background: #FFFFFF; border: none; border-radius: 16px; }
QWidget#documentCard { background: #FFFFFF; border-radius: 16px; }
QFrame#divider { background: #E1E3E1; border: none; max-height: 1px; }
QPushButton#tonalButton {
    background: #D3E3FD;
    color: #041E49;
    border: none;
    border-radius: 20px;
    padding: 0 20px;
    font-size: 14px;
    font-weight: 600;
}
QPushButton#tonalButton:hover { background: #C2D7FB; }
QPushButton#tonalButton:pressed { background: #B3CCF5; }
QPushButton#tonalButton:disabled { background: #E1E3E1; color: #444746; }
QPushButton#primaryButton {
    background: #0B57D0;
    color: #FFFFFF;
    border: none;
    border-radius: 20px;
    padding: 0 20px;
    font-size: 14px;
    font-weight: 600;
}
QPushButton#primaryButton:hover { background: #0842A0; }
QPushButton#primaryButton:pressed { background: #062E6F; }
QPushButton#primaryButton:disabled { background: #E1E3E1; color: #444746; }
QPushButton#outlineButton {
    background: #FFFFFF;
    color: #0B57D0;
    border: 1px solid #747775;
    border-radius: 20px;
    padding: 0 20px;
    font-size: 14px;
    font-weight: 600;
}
QPushButton#outlineButton:hover { background: #F3F6FC; }
QPushButton#outlineButton:disabled { color: #747775; border-color: #E1E3E1; background: #FFFFFF; }
QPushButton#textButton, QPushButton#dangerButton {
    background: transparent;
    border: none;
    border-radius: 18px;
    padding: 0 8px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#textButton { color: #0B57D0; }
QPushButton#textButton:hover { background: #D3E3FD; }
QPushButton#dangerButton { color: #B3261E; }
QPushButton#dangerButton:hover { background: #F9DEDC; }
QPushButton#surfaceButton {
    background: #F3F6FC;
    color: #1F1F1F;
    border: none;
    border-radius: 18px;
    padding: 0 12px;
    font-size: 14px;
    font-weight: 600;
}
QPushButton#surfaceButton:hover { background: #E6EAF2; }
QPushButton#surfaceButton:disabled { color: #747775; background: #F3F6FC; }
QComboBox#profileCombo, QComboBox#fieldInput, QLineEdit#fieldInput {
    background: #FFFFFF;
    color: #1F1F1F;
    border: 1px solid #747775;
    border-radius: 8px;
    padding: 0 12px;
    min-height: 36px;
    font-size: 13px;
}
QComboBox#profileCombo { min-height: 40px; padding: 0 32px 0 12px; }
QComboBox#fieldInput { padding: 0 32px 0 12px; }
QPlainTextEdit#fieldText {
    background: #FFFFFF;
    color: #1F1F1F;
    border: 1px solid #747775;
    border-radius: 8px;
    padding: 6px 8px;
    font-size: 13px;
}
QLabel#fieldLabel { color: #1F1F1F; font-size: 13px; background: transparent; }
QComboBox#filterBox {
    background: #FFFFFF;
    color: #1F1F1F;
    border: 1px solid #747775;
    border-radius: 8px;
    padding: 4px 28px 4px 14px;
    min-height: 28px;
    font-size: 13px;
}
QComboBox#profileCombo::drop-down, QComboBox#fieldInput::drop-down, QComboBox#filterBox::drop-down {
    border: none;
    width: 28px;
}
QComboBox QAbstractItemView {
    background: #FFFFFF;
    color: #1F1F1F;
    border: 1px solid #E1E3E1;
    selection-background-color: #D3E3FD;
    selection-color: #041E49;
    outline: none;
    padding: 4px;
}
QLineEdit#searchField {
    background: #FFFFFF;
    color: #1F1F1F;
    border: none;
    border-radius: 17px;
    padding: 0 16px;
    min-height: 34px;
    font-size: 13px;
}
QListWidget#fileList {
    background: transparent;
    border: none;
    outline: none;
    font-size: 14px;
    color: #1F1F1F;
}
QListWidget#fileList::item {
    border-radius: 12px;
    padding: 6px 8px;
    margin: 2px 0;
    min-height: 36px;
    color: #1F1F1F;
}
QListWidget#fileList::item:selected { background: #D3E3FD; color: #041E49; }
QListWidget#fileList::item:hover:!selected { background: #E8EEF8; }
QTreeWidget#rulesTree {
    background: transparent;
    border: none;
    outline: none;
    font-size: 13px;
    color: #1F1F1F;
    show-decoration-selected: 1;
}
QTreeWidget#rulesTree::item {
    min-height: 30px;
    border-radius: 15px;
    padding: 2px 4px;
    color: #1F1F1F;
}
QTreeWidget#rulesTree::item:selected { background: #D3E3FD; color: #1F1F1F; }
QTreeWidget#rulesTree::item:hover:!selected { background: #E8EEF8; }
QTreeWidget#rulesTree::indicator { width: 18px; height: 18px; }
QCheckBox::indicator { width: 40px; height: 24px; }
QScrollArea#settingsScroll { background: transparent; border: none; }
QWidget#settingsStack { background: transparent; }
QLabel#fieldTitle { color: #1F1F1F; font-size: 13px; font-weight: 600; background: transparent; }
QLabel#ruleHint { color: #444746; font-size: 12px; background: transparent; }
QTableWidget#issuesTable {
    background: #FFFFFF;
    color: #1F1F1F;
    border: none;
    gridline-color: transparent;
    outline: none;
    font-size: 13px;
    selection-background-color: #D3E3FD;
    selection-color: #1F1F1F;
}
QTableWidget#issuesTable::item {
    padding: 6px 8px;
    border-bottom: 1px solid #E1E3E1;
}
QTableWidget#issuesTable::item:selected { background: #D3E3FD; color: #1F1F1F; }
QTableWidget#issuesTable QHeaderView::section {
    background: #FFFFFF;
    color: #444746;
    font-size: 12px;
    font-weight: 600;
    border: none;
    border-bottom: 1px solid #E1E3E1;
    padding: 10px 8px;
}
QPlainTextEdit#detailText {
    background: transparent;
    border: none;
    color: #1F1F1F;
    font-size: 13px;
}
QTextEdit#docEditor {
    background: #FFFFFF;
    color: #1F1F1F;
    border: none;
    padding: 8px 12px 12px 12px;
}
QSplitter#mainSplit::handle { background: transparent; }
QSplitter#rightSplit::handle { background: transparent; }
QStatusBar {
    background: #FFFFFF;
    color: #444746;
    font-size: 12px;
    border-top: 1px solid #E1E3E1;
    min-height: 28px;
    padding-left: 12px;
}
QStatusBar::item { border: none; }
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #C4C7C5;
    min-height: 28px;
    border-radius: 5px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; background: transparent; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: #C4C7C5;
    min-width: 28px;
    border-radius: 5px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; background: transparent; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
"""

_STAT = {
    "error": ("#F9DEDC", "#8C1D18"),
    "warning": ("#FFE08B", "#5C4300"),
    "failure": ("#C4EED0", "#0A3818"),
}
_FILE_ICON: QIcon | None = None


class MaterialStyle(QProxyStyle):
    """Квадратные флажки в дереве и переключатели у логических полей."""

    def __init__(self):
        super().__init__("Fusion")

    def pixelMetric(self, metric, option=None, widget=None):
        if metric in (
            QStyle.PixelMetric.PM_IndicatorWidth,
            QStyle.PixelMetric.PM_IndicatorHeight,
        ):
            if isinstance(widget, QCheckBox):
                return 24 if metric == QStyle.PixelMetric.PM_IndicatorHeight else 40
            return 18
        return super().pixelMetric(metric, option, widget)

    def drawPrimitive(self, element, option, painter, widget=None):
        check = element == QStyle.PrimitiveElement.PE_IndicatorCheckBox
        item = element == QStyle.PrimitiveElement.PE_IndicatorItemViewItemCheck
        if check or item:
            _draw_check(painter, option, switch=check and isinstance(widget, QCheckBox))
            return
        super().drawPrimitive(element, option, painter, widget)


def install_theme(app) -> None:
    if app is None:
        return
    if not isinstance(app.style(), MaterialStyle):
        app.setStyle(MaterialStyle())
    font = QFont("Segoe UI", 10)
    if not font.exactMatch():
        font = QFont("Arial", 10)
    app.setFont(font)


def logo_image(size: int) -> QImage:
    """Значок приложения: синий знак с белой галочкой. Читается и в 16, и в 256 px."""

    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    margin = max(1.0, size * 0.04)
    rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    radius = rect.width() * 0.28
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor("#5B9BFF"))
    gradient.setColorAt(0.45, QColor("#0B57D0"))
    gradient.setColorAt(1.0, QColor("#062E6F"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(rect, radius, radius)
    sheen = QLinearGradient(rect.topLeft(), QRectF(rect).center())
    sheen.setColorAt(0.0, QColor(255, 255, 255, 78))
    sheen.setColorAt(0.55, QColor(255, 255, 255, 0))
    painter.setBrush(sheen)
    painter.drawRoundedRect(rect, radius, radius)
    if size >= 48:
        page = QRectF(size * 0.30, size * 0.22, size * 0.40, size * 0.50)
        painter.setBrush(QColor(255, 255, 255, 235))
        painter.drawRoundedRect(page, size * 0.04, size * 0.04)
        fold = QPainterPath()
        fold.moveTo(page.right() - size * 0.12, page.top())
        fold.lineTo(page.right(), page.top() + size * 0.12)
        fold.lineTo(page.right() - size * 0.12, page.top() + size * 0.12)
        fold.closeSubpath()
        painter.setBrush(QColor("#D3E3FD"))
        painter.drawPath(fold)
        painter.setBrush(QColor("#0B57D0"))
        badge = QRectF(size * 0.46, size * 0.48, size * 0.40, size * 0.40)
        painter.drawEllipse(badge)
        pen = QPen(QColor("#FFFFFF"), max(2.0, size * 0.045))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        mark = QPainterPath()
        mark.moveTo(badge.left() + badge.width() * 0.28, badge.center().y())
        mark.lineTo(badge.left() + badge.width() * 0.44, badge.bottom() - badge.height() * 0.30)
        mark.lineTo(badge.right() - badge.width() * 0.24, badge.top() + badge.height() * 0.32)
        painter.drawPath(mark)
    else:
        pen = QPen(QColor("#FFFFFF"), max(2.0, size * 0.1))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        mark = QPainterPath()
        mark.moveTo(size * 0.28, size * 0.52)
        mark.lineTo(size * 0.44, size * 0.68)
        mark.lineTo(size * 0.74, size * 0.34)
        painter.drawPath(mark)
    painter.end()
    return image


def logo_pixmap(size: int = 28) -> QPixmap:
    return QPixmap.fromImage(logo_image(size))


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 256):
        icon.addPixmap(logo_pixmap(size))
    return icon


def file_icon() -> QIcon:
    global _FILE_ICON
    if _FILE_ICON is None:
        icon = QIcon()
        icon.addPixmap(_doc_pixmap("#1F1F1F"), QIcon.Mode.Normal)
        icon.addPixmap(_doc_pixmap("#041E49"), QIcon.Mode.Selected)
        _FILE_ICON = icon
    return _FILE_ICON


def section_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("sectionLabel")
    font = label.font()
    font.setPixelSize(12)
    font.setWeight(QFont.Weight.DemiBold)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
    label.setFont(font)
    return label


def title_font(pixel_size: int) -> QFont:
    font = QFont("Segoe UI")
    if not font.exactMatch():
        font = QFont("Arial")
    font.setPixelSize(pixel_size)
    font.setWeight(QFont.Weight.DemiBold)
    return font


class StatChip(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setContentsMargins(14, 6, 14, 6)
        self.hide()

    def set_stat(self, title: str, count: int, kind: str) -> None:
        background, foreground = _STAT[kind]
        if kind == "failure" and count > 0:
            background, foreground = "#F9DEDC", "#8C1D18"
        self.setText(f"{title}: {count}")
        self.setStyleSheet(
            "QLabel {"
            f"background: {background}; color: {foreground};"
            "border-radius: 8px; font-size: 13px; font-weight: 600;"
            "}"
        )
        self.show()


class OutlinedField(QWidget):
    """Поле с подписью на верхней границе, как в макете профиля."""

    def __init__(self, caption: str, field: QWidget, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QVBoxLayout

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(field)
        self.caption = QLabel(caption, self)
        self.caption.setObjectName("fieldCaption")
        self.caption.adjustSize()
        self.caption.move(10, 0)
        self.caption.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.caption.adjustSize()
        self.caption.move(10, 0)
        self.caption.raise_()


def _draw_check(painter: QPainter, option, switch: bool) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    state = option.state
    enabled = bool(state & QStyle.StateFlag.State_Enabled)
    if not enabled:
        painter.setOpacity(0.45)
    on = bool(state & QStyle.StateFlag.State_On)
    partial = bool(state & QStyle.StateFlag.State_NoChange)
    hover = bool(state & QStyle.StateFlag.State_MouseOver)
    rect = QRectF(option.rect)
    if switch:
        box = _centered(rect, min(40.0, rect.width()), min(24.0, rect.height()))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#0B57D0" if (on or partial) else "#E1E3E1"))
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        knob = box.height() - 8
        knob_x = box.right() - knob - 4 if on else box.left() + 4
        if partial:
            knob_x = box.center().x() - knob / 2
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QRectF(knob_x, box.top() + 4, knob, knob))
    else:
        side = min(18.0, rect.width(), rect.height())
        box = _centered(rect, side, side)
        if on or partial:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#0B57D0"))
            painter.drawRoundedRect(box, 3, 3)
            pen = QPen(QColor("#FFFFFF"), 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            if partial:
                painter.drawLine(
                    int(box.left() + 4),
                    int(box.center().y()),
                    int(box.right() - 4),
                    int(box.center().y()),
                )
            else:
                path = QPainterPath()
                path.moveTo(box.left() + side * 0.22, box.top() + side * 0.52)
                path.lineTo(box.left() + side * 0.42, box.top() + side * 0.72)
                path.lineTo(box.left() + side * 0.78, box.top() + side * 0.32)
                painter.drawPath(path)
        else:
            painter.setBrush(QColor("#FFFFFF"))
            painter.setPen(QPen(QColor("#0B57D0" if hover else "#747775"), 1.6))
            painter.drawRoundedRect(box.adjusted(0.8, 0.8, -0.8, -0.8), 3, 3)
    painter.restore()


def _centered(rect: QRectF, width: float, height: float) -> QRectF:
    return QRectF(
        rect.x() + (rect.width() - width) / 2,
        rect.y() + (rect.height() - height) / 2,
        width,
        height,
    )


def _doc_pixmap(color: str) -> QPixmap:
    pixmap = QPixmap(20, 20)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.6)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(5, 2)
    path.lineTo(12, 2)
    path.lineTo(16, 6)
    path.lineTo(16, 18)
    path.lineTo(5, 18)
    path.closeSubpath()
    painter.drawPath(path)
    painter.drawLine(12, 2, 12, 6)
    painter.drawLine(12, 6, 16, 6)
    painter.end()
    return pixmap
