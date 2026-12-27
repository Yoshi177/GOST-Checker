"""Дерево групп и форма параметров профиля."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gost_checker.engine import all_rules
from gost_checker.model.profile import GROUPS, Field, Profile

_GROUP = Qt.ItemDataRole.UserRole
_RULE = Qt.ItemDataRole.UserRole + 1
_LONG_TEXT = 48


class FieldCombo(QComboBox):
    """Ширина поля берётся у карточки, а не у самой длинной строки списка."""

    def sizeHint(self):
        hint = super().sizeHint()
        return QSize(160, hint.height())

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        return QSize(0, hint.height())

    def showPopup(self):
        width = max(self.width(), self.view().sizeHintForColumn(0) + 36)
        self.view().setMinimumWidth(width)
        super().showPopup()


class FieldText(QPlainTextEdit):
    """Длинная строка переносится, а не уезжает за край карточки."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("fieldText")
        self.setFixedHeight(120)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setTabChangesFocus(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(2)

    def sizeHint(self):
        return QSize(160, 120)

    def minimumSizeHint(self):
        return QSize(0, 120)


class FormStack(QStackedWidget):
    """Высота стека — у открытой страницы, а не у самой длинной."""

    def sizeHint(self):
        current = self.currentWidget()
        if current is None:
            return super().sizeHint()
        return current.sizeHint()

    def minimumSizeHint(self):
        current = self.currentWidget()
        if current is None:
            return super().minimumSizeHint()
        hint = current.minimumSizeHint()
        return QSize(0, hint.height())


class SettingsScroll(QScrollArea):
    """Ширина формы всегда равна видимой области, без горизонтальной прокрутки."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def fit(self) -> None:
        if getattr(self, "_fitting", False):
            return
        stack = self.widget()
        if not isinstance(stack, QStackedWidget):
            return
        width = self.viewport().width()
        page = stack.currentWidget()
        if width <= 0 or page is None:
            return
        self._fitting = True
        try:
            layout = page.layout()
            if layout is not None and layout.hasHeightForWidth():
                height = layout.totalHeightForWidth(width)
            else:
                height = page.sizeHint().height()
            stack.setFixedSize(width, max(height, page.minimumSizeHint().height()))
        finally:
            self._fitting = False


class SettingsPanel(QWidget):
    """Флажки правил и числовые поля. Пишет сразу в переданный профиль."""

    def __init__(self, profile: Profile, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.rule_info = {rule.id: rule for rule in all_rules()}
        self._block = False
        self._editors: dict[str, QWidget] = {}
        self._page_index: dict[str, int] = {}
        self._rule_items: dict[str, QTreeWidgetItem] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.tree = QTreeWidget()
        self.tree.setObjectName("rulesTree")
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumHeight(120)
        self.tree.setMaximumHeight(200)
        self.tree.setIndentation(18)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.header().setStretchLastSection(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        self.hint = QLabel("Выберите группу, чтобы изменить её числа.")
        self.hint.setObjectName("ruleHint")
        self.hint.setWordWrap(True)
        self.stack = FormStack()
        self.stack.setObjectName("settingsStack")
        self.stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.scroll = SettingsScroll()
        self.scroll.setObjectName("settingsScroll")
        self.scroll.setWidgetResizable(False)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(self.stack)
        self.stack.currentChanged.connect(lambda _index: self.scroll.fit())
        layout.addWidget(self.tree)
        layout.addWidget(divider)
        layout.addWidget(self.hint)
        layout.addWidget(self.scroll, 1)

        self._build_pages()
        self._build_tree()
        self.tree.currentItemChanged.connect(self._on_select)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.set_profile(profile)

    def showEvent(self, event):
        super().showEvent(event)
        self.scroll.fit()

    def set_profile(self, profile: Profile) -> None:
        self.profile = profile
        self._block = True
        try:
            for key, widget in self._editors.items():
                _set_widget(widget, profile.get(key))
            for rule_id, item in self._rule_items.items():
                state = Qt.CheckState.Checked if profile.rule_on(rule_id) else Qt.CheckState.Unchecked
                item.setCheckState(0, state)
            for index in range(self.tree.topLevelItemCount()):
                group_item = self.tree.topLevelItem(index)
                if group_item.childCount():
                    _refresh_parent(group_item)
        finally:
            self._block = False

    def _build_pages(self) -> None:
        for group in GROUPS:
            page = QWidget()
            page.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            column = QVBoxLayout(page)
            column.setContentsMargins(0, 4, 8, 8)
            column.setSpacing(12)
            title = QLabel(group.title)
            title.setObjectName("fieldTitle")
            title.setWordWrap(True)
            column.addWidget(title)
            if not group.fields:
                note = QLabel("У группы нет числовых параметров. Её правила включаются в списке выше.")
                note.setObjectName("ruleHint")
                note.setWordWrap(True)
                column.addWidget(note)
            for spec in group.fields:
                widget = _make_editor(spec)
                self._editors[spec.key] = widget
                _connect(widget, spec.key, self._write_param)
                column.addWidget(_field_block(spec, widget))
            column.addStretch(1)
            self._page_index[group.id] = self.stack.addWidget(page)

    def _build_tree(self) -> None:
        for group in GROUPS:
            parent = QTreeWidgetItem([group.title])
            parent.setData(0, _GROUP, group.id)
            if group.rule_ids:
                parent.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsUserCheckable
                )
            else:
                parent.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.tree.addTopLevelItem(parent)
            for rule_id in group.rule_ids:
                rule = self.rule_info.get(rule_id)
                title = rule.title if rule else rule_id
                child = QTreeWidgetItem([title])
                child.setData(0, _GROUP, group.id)
                child.setData(0, _RULE, rule_id)
                child.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsUserCheckable
                )
                if rule and rule.description:
                    child.setToolTip(0, rule.description)
                parent.addChild(child)
                self._rule_items[rule_id] = child
            parent.setExpanded(False)
        if self.tree.topLevelItemCount():
            first = self.tree.topLevelItem(0)
            first.setExpanded(True)
            self.tree.setCurrentItem(first)

    def _on_select(self, current, _previous) -> None:
        if current is None:
            return
        group_id = current.data(0, _GROUP)
        if current.childCount():
            current.setExpanded(True)
        if group_id in self._page_index:
            self.stack.setCurrentIndex(self._page_index[group_id])
        rule_id = current.data(0, _RULE)
        rule = self.rule_info.get(rule_id) if rule_id else None
        self.hint.setText(rule.description if rule and rule.description else "Параметры выбранной группы.")

    def _on_item_changed(self, item, _column) -> None:
        if self._block:
            return
        self._block = True
        try:
            if item.childCount():
                state = item.checkState(0)
                if state != Qt.CheckState.PartiallyChecked:
                    for index in range(item.childCount()):
                        item.child(index).setCheckState(0, state)
            parent = item.parent()
            if parent is not None:
                _refresh_parent(parent)
            self._write_rules()
        finally:
            self._block = False

    def _write_rules(self) -> None:
        for rule_id, item in self._rule_items.items():
            self.profile.rules[rule_id] = item.checkState(0) == Qt.CheckState.Checked

    def _write_param(self, key: str) -> None:
        if self._block:
            return
        self.profile.params[key] = _read_widget(self._editors[key])


def _refresh_parent(parent: QTreeWidgetItem) -> None:
    states = [parent.child(i).checkState(0) == Qt.CheckState.Checked for i in range(parent.childCount())]
    if all(states):
        parent.setCheckState(0, Qt.CheckState.Checked)
    elif any(states):
        parent.setCheckState(0, Qt.CheckState.PartiallyChecked)
    else:
        parent.setCheckState(0, Qt.CheckState.Unchecked)


def _field_block(spec: Field, widget: QWidget) -> QWidget:
    block = QWidget()
    layout = QVBoxLayout(block)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    label = QLabel(spec.label)
    label.setObjectName("fieldLabel")
    label.setWordWrap(True)
    if spec.kind == "bool":
        row = QHBoxLayout()
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(12)
        row.addWidget(label, 1)
        row.addWidget(widget, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(row)
        return block
    layout.addWidget(label)
    layout.addWidget(widget)
    return block


def _make_editor(spec: Field) -> QWidget:
    if spec.kind == "bool":
        box = QCheckBox()
        box.setCursor(Qt.CursorShape.PointingHandCursor)
        box.setFixedSize(44, 28)
        return box
    if spec.kind == "choice":
        box = FieldCombo()
        box.setObjectName("fieldInput")
        box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        box.setMinimumWidth(0)
        for value, label in spec.choices or []:
            box.addItem(label, value)
        return box
    if spec.kind == "int":
        box = QSpinBox()
        box.setRange(int(spec.min or 0), int(spec.max or 1000))
        box.setSingleStep(int(spec.step or 1))
        return _number_box(box)
    if spec.kind == "float":
        box = QDoubleSpinBox()
        box.setRange(float(spec.min or 0), float(spec.max or 1000))
        box.setDecimals(spec.decimals)
        box.setSingleStep(float(spec.step or 1))
        return _number_box(box)
    text = "" if spec.default is None else str(spec.default)
    if len(text) > _LONG_TEXT:
        return FieldText()
    field = QLineEdit()
    field.setObjectName("fieldInput")
    field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    field.setMinimumWidth(0)
    return field


def _number_box(box: QSpinBox | QDoubleSpinBox) -> QWidget:
    box.setMinimumWidth(0)
    box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    box.setMinimumHeight(36)
    box.setAlignment(Qt.AlignmentFlag.AlignLeft)
    return box


def _connect(widget: QWidget, key: str, callback) -> None:
    if isinstance(widget, QCheckBox):
        widget.toggled.connect(lambda _v: callback(key))
    elif isinstance(widget, QComboBox):
        widget.currentIndexChanged.connect(lambda _v: callback(key))
    elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
        widget.valueChanged.connect(lambda _v: callback(key))
    elif isinstance(widget, QPlainTextEdit):
        widget.textChanged.connect(lambda: callback(key))
    elif isinstance(widget, QLineEdit):
        widget.textChanged.connect(lambda _v: callback(key))


def _set_widget(widget: QWidget, value) -> None:
    widget.blockSignals(True)
    try:
        if isinstance(widget, QCheckBox):
            widget.setChecked(bool(value))
        elif isinstance(widget, QComboBox):
            index = widget.findData(value)
            widget.setCurrentIndex(index if index >= 0 else 0)
        elif isinstance(widget, QDoubleSpinBox):
            widget.setValue(float(value))
        elif isinstance(widget, QSpinBox):
            widget.setValue(int(value))
        elif isinstance(widget, QPlainTextEdit):
            widget.setPlainText("" if value is None else str(value))
        elif isinstance(widget, QLineEdit):
            widget.setText("" if value is None else str(value))
            widget.setCursorPosition(0)
    finally:
        widget.blockSignals(False)


def _read_widget(widget: QWidget):
    if isinstance(widget, QCheckBox):
        return widget.isChecked()
    if isinstance(widget, QComboBox):
        return widget.currentData()
    if isinstance(widget, (QSpinBox, QDoubleSpinBox)):
        return widget.value()
    if isinstance(widget, QPlainTextEdit):
        return widget.toPlainText()
    if isinstance(widget, QLineEdit):
        return widget.text()
    return None
