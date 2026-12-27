"""Главное окно: документы, профиль, проверка и экспорт."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QDialog,
    QScrollArea,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from gost_checker import __version__
from gost_checker.review import CHECKLIST, NOTICE, STATES
from gost_checker.engine import CheckResult, check_file
from gost_checker.gui.document_view import DocumentView
from gost_checker.gui.results_view import ResultsView
from gost_checker.gui.settings_panel import SettingsPanel
from gost_checker.model.document import ParsedDocument
from gost_checker.model.issue import ERROR, FAILURE, WARNING, Issue
from gost_checker.model.profile import BUILTIN_NAME, Profile, builtin_profile, user_profiles_dir
from gost_checker.parser.docx_parser import parse_docx
from gost_checker.parser.postprocess import prepare
from gost_checker.report.export_docx import export_docx
from gost_checker.report.export_html import export_html
from gost_checker.report.export_pdf import export_pdf
from gost_checker.gui.theme import (
    APP_STYLESHEET,
    OutlinedField,
    StatChip,
    app_icon,
    file_icon,
    install_theme,
    logo_pixmap,
    section_label,
    title_font,
)


class CheckWorker(QThread):
    progress = Signal(str)
    done = Signal(object)

    def __init__(self, paths: list[str], profile: Profile, parent=None):
        super().__init__(parent)
        self.paths = list(paths)
        self.profile = profile.copy()

    def run(self) -> None:
        results: list[CheckResult] = []
        for path in self.paths:
            if self.isInterruptionRequested():
                break
            self.progress.emit(Path(path).name)
            results.append(check_file(path, self.profile))
        self.done.emit(results)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        install_theme(QApplication.instance())
        self.setWindowTitle(f"Проверка ГОСТ 7.32-2017 · v{__version__}")
        self.setWindowIcon(app_icon())
        self.resize(1440, 900)
        self.setMinimumSize(1100, 700)
        self.setStyleSheet(APP_STYLESHEET)
        self.profile = builtin_profile()
        self.paths: list[str] = []
        self.results: list[CheckResult] = []
        self.checked = False
        self.worker: CheckWorker | None = None
        self._parsed: dict[str, ParsedDocument] = {}
        self._shown: str | None = None
        self._quiet = False

        central = QWidget()
        central.setObjectName("appRoot")
        central.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame()
        header.setObjectName("appHeader")
        header.setFixedHeight(64)
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(24, 0, 24, 0)
        header_row.setSpacing(16)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(28))
        logo.setFixedSize(28, 28)
        app_title = QLabel("Проверка ГОСТ 7.32-2017")
        app_title.setObjectName("appTitle")
        app_title.setFont(title_font(20))
        self.btn_add = _button("Добавить файлы", "tonalButton")
        self.btn_check = _button("Проверить", "primaryButton")
        self.btn_review = _button("Нормоконтроль", "outlineButton")
        self.btn_review.setToolTip("Ручная проверка каждого документа и отметки для экспорта")
        self.btn_review.clicked.connect(self.review_documents)
        self.btn_review.setEnabled(False)
        self.btn_export = _button("Экспортировать отчёт", "outlineButton")
        self.btn_export.setEnabled(False)
        header_row.addWidget(logo)
        header_row.addWidget(app_title)
        header_row.addStretch(1)
        header_row.addWidget(self.btn_add)
        header_row.addWidget(self.btn_check)
        header_row.addWidget(self.btn_review)
        header_row.addWidget(self.btn_export)
        root.addWidget(header)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(16, 16, 16, 16)
        body_layout.setSpacing(0)

        left = QWidget()
        left.setMinimumWidth(360)
        left.setMaximumWidth(480)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(12)

        profile_card = _card()
        profile_layout = QVBoxLayout(profile_card)
        profile_layout.setContentsMargins(16, 16, 16, 8)
        profile_layout.setSpacing(4)
        self.profile_combo = QComboBox()
        self.profile_combo.setObjectName("profileCombo")
        self.profile_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.profile_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.profile_combo.setMinimumContentsLength(18)
        profile_layout.addWidget(OutlinedField("Профиль", self.profile_combo))
        profile_buttons = QHBoxLayout()
        profile_buttons.setSpacing(0)
        profile_buttons.addStretch(1)
        self.btn_save = _button("Сохранить", "textButton", 36)
        self.btn_save_as = _button("Сохранить как…", "textButton", 36)
        self.btn_load = _button("Загрузить…", "textButton", 36)
        self.btn_reset = _button("Сбросить", "dangerButton", 36)
        self.btn_reset.setToolTip("Сбросить профиль к ГОСТ 7.32-2017")
        for button in (self.btn_save, self.btn_save_as, self.btn_load, self.btn_reset):
            profile_buttons.addWidget(button)
        profile_layout.addLayout(profile_buttons)
        left_layout.addWidget(profile_card)

        docs_card = _card()
        docs_layout = QVBoxLayout(docs_card)
        docs_layout.setContentsMargins(16, 16, 16, 16)
        docs_layout.setSpacing(8)
        docs_layout.addWidget(section_label("ДОКУМЕНТЫ"))
        self.files = QListWidget()
        self.files.setObjectName("fileList")
        self.files.setIconSize(QSize(20, 20))
        self.files.setSpacing(2)
        self.files.setMinimumHeight(56)
        self.files.setMaximumHeight(196)
        docs_layout.addWidget(self.files)
        file_buttons = QHBoxLayout()
        file_buttons.setSpacing(8)
        self.btn_remove = _button("Убрать", "surfaceButton", 36)
        self.btn_clear = _button("Очистить", "surfaceButton", 36)
        self.btn_remove.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_clear.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        file_buttons.addWidget(self.btn_remove)
        file_buttons.addWidget(self.btn_clear)
        docs_layout.addLayout(file_buttons)
        left_layout.addWidget(docs_card)

        settings_card = _card()
        settings_layout = QVBoxLayout(settings_card)
        settings_layout.setContentsMargins(16, 16, 16, 16)
        settings_layout.setSpacing(8)
        settings_layout.addWidget(section_label("НАСТРОЙКИ ПРОВЕРКИ"))
        self.settings = SettingsPanel(self.profile)
        settings_layout.addWidget(self.settings, 1)
        left_layout.addWidget(settings_card, 1)

        self.preview = DocumentView()
        self.preview.caption.hide()
        self.view = ResultsView()
        self.doc_title = QLabel("Документ не выбран")
        self.doc_title.setObjectName("docTitle")
        self.doc_title.setFont(title_font(20))
        self.chip_error = StatChip()
        self.chip_warning = StatChip()
        self.chip_failure = StatChip()
        title_row = QHBoxLayout()
        title_row.setSpacing(12)
        title_row.addWidget(self.doc_title, 1)
        title_row.addWidget(self.chip_error)
        title_row.addWidget(self.chip_warning)
        title_row.addWidget(self.chip_failure)

        right_split = QSplitter(Qt.Orientation.Vertical)
        right_split.setObjectName("rightSplit")
        right_split.setChildrenCollapsible(False)
        right_split.setHandleWidth(12)
        right_split.addWidget(self.preview)
        right_split.addWidget(self.view)
        right_split.setStretchFactor(0, 0)
        right_split.setStretchFactor(1, 1)
        right_split.setSizes([250, 560])

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(12)
        right_layout.addLayout(title_row)
        right_layout.addWidget(right_split, 1)

        splitter = QSplitter()
        splitter.setObjectName("mainSplit")
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(16)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([400, 1000])
        body_layout.addWidget(splitter)
        root.addWidget(body, 1)

        self.btn_add.clicked.connect(self.add_files)
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear.clicked.connect(self.clear_files)
        self.btn_check.clicked.connect(self.start_check)
        self.btn_export.clicked.connect(self.export_report)
        self.btn_save.clicked.connect(self.save_profile)
        self.btn_save_as.clicked.connect(self.save_profile_as)
        self.btn_load.clicked.connect(self.load_profile)
        self.btn_reset.clicked.connect(self.reset_profile)
        self.profile_combo.currentIndexChanged.connect(self._switch_profile)
        self.files.currentItemChanged.connect(self._on_file_changed)
        self.view.issue_selected.connect(self._on_issue)
        self._reload_profiles("builtin")
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().showMessage("Профиль «ГОСТ 7.32-2017». Добавьте один или несколько DOCX.")

    def add_files(self) -> None:
        paths, _filter = QFileDialog.getOpenFileNames(
            self,
            "Документы DOCX",
            "",
            "Документы Word (*.docx)",
        )
        self.add_paths(paths)

    def add_paths(self, paths: list[str]) -> None:
        keep = self.files.currentRow()
        first_row = None
        for raw in paths:
            path = str(Path(raw))
            if path in self.paths:
                continue
            if not path.lower().endswith(".docx"):
                continue
            self.paths.append(path)
            item = QListWidgetItem(file_icon(), Path(path).name)
            item.setToolTip(path)
            item.setData(Qt.ItemDataRole.UserRole, path)
            self.files.addItem(item)
            if first_row is None:
                first_row = self.files.count() - 1
        if keep < 0 and first_row is not None:
            self.files.setCurrentRow(first_row)

    def remove_selected(self) -> None:
        for item in list(self.files.selectedItems()):
            path = item.data(Qt.ItemDataRole.UserRole)
            if path in self.paths:
                self.paths.remove(path)
            self._parsed.pop(path, None)
            self.files.takeItem(self.files.row(item))

    def clear_files(self) -> None:
        self.paths.clear()
        self.files.clear()
        self._parsed.clear()
        self._shown = None
        self.preview.clear()
        self.doc_title.setText("Документ не выбран")
        self._update_chips()

    def start_check(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        if not self.paths:
            QMessageBox.information(self, "Проверка", "Сначала добавьте хотя бы один файл DOCX.")
            return
        self._set_busy(True)
        self.statusBar().showMessage("Проверка…")
        self.checked_profile_name = self.profile.name
        self.worker = CheckWorker(self.paths, self.profile, self)
        self.worker.progress.connect(self._on_progress)
        self.worker.done.connect(self._on_checked)
        self.worker.start()

    def _on_progress(self, name: str) -> None:
        self.statusBar().showMessage(f"Проверка: {name}")

    def _on_checked(self, results: list[CheckResult]) -> None:
        self.results = list(results)
        self.checked = True
        for result in self.results:
            self._parsed.pop(result.path, None)
        issues = [issue for result in self.results for issue in result.issues]
        self.view.blockSignals(True)
        try:
            self.view.set_issues(issues)
        finally:
            self.view.blockSignals(False)
        errors = sum(1 for issue in issues if issue.severity == ERROR)
        warnings = sum(1 for issue in issues if issue.severity == WARNING)
        failures = sum(1 for issue in issues if issue.severity == FAILURE)
        skipped = sum(result.title_skipped for result in self.results)
        self._set_busy(False)
        self._update_chips()
        self.statusBar().showMessage(
            f"Готово. Ошибок: {errors}, предупреждений: {warnings}, сбоев: {failures}. "
            f"Абзацев титула: {skipped}. Завершите ручную проверку в разделе «Нормоконтроль»."
        )
        try:
            self._refresh_preview()
        except Exception as exc:
            self.statusBar().showMessage(f"Проверка готова, текст не показан: {exc}")

    def review_documents(self):
        results = [r for r in self.results if r.document is not None]
        if not results:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Нормоконтроль · ГОСТ 7.32-2017")
        dialog.resize(780, 650)
        layout = QVBoxLayout(dialog)
        note = QLabel(NOTICE + " Отметки войдут в экспорт. Повторный запуск проверки сбросит их.")
        note.setWordWrap(True)
        layout.addWidget(note)
        files = QComboBox()
        files.addItems([r.filename for r in results])
        files.setCurrentIndex(next((i for i, r in enumerate(results) if r.path == self._shown), 0))
        layout.addWidget(files)
        scope = QLabel()
        scope.setWordWrap(True)
        layout.addWidget(scope)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        panel = QWidget()
        form = QFormLayout(panel)
        form.setVerticalSpacing(16)
        fields = []
        for i, text in enumerate(CHECKLIST):
            label = QLabel(text)
            label.setWordWrap(True)
            selector = QComboBox()
            selector.addItems(STATES)
            selector.activated.connect(lambda value, n=i: results[files.currentIndex()].review.__setitem__(n, value))
            fields.append(selector)
            form.addRow(selector, label)

        def show_file(index):
            scope.setText(results[index].scope)
            for box, state in zip(fields, results[index].review):
                box.setCurrentIndex(state)
            scroll.verticalScrollBar().setValue(0)

        files.currentIndexChanged.connect(show_file)
        scroll.setWidget(panel)
        layout.addWidget(scroll)
        show_file(files.currentIndex())
        close = _button("Готово", "primaryButton")
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()
        dialog.deleteLater()

    def export_report(self) -> None:
        if not self.checked:
            QMessageBox.information(self, "Экспорт", "Сначала выполните проверку.")
            return
        path, selected = QFileDialog.getSaveFileName(
            self,
            "Экспорт отчёта",
            "otchet-gost.html",
            "HTML (*.html);;PDF (*.pdf);;Word (*.docx)",
        )
        if not path:
            return
        suffix = Path(path).suffix.lower()
        if suffix not in (".html", ".pdf", ".docx"):
            if "PDF" in selected:
                suffix = ".pdf"
            elif "Word" in selected:
                suffix = ".docx"
            else:
                suffix = ".html"
            path = str(Path(path).with_suffix(suffix))
        try:
            if suffix == ".pdf":
                export_pdf(path, self.checked_profile_name, self.results)
            elif suffix == ".docx":
                export_docx(path, self.checked_profile_name, self.results)
            else:
                export_html(path, self.checked_profile_name, self.results)
        except Exception as exc:
            QMessageBox.warning(self, "Экспорт", str(exc))
            return
        self.statusBar().showMessage(f"Отчёт сохранён: {path}")

    def save_profile(self) -> None:
        data = self.profile_combo.currentData()
        if self.profile.builtin or data in (None, "builtin"):
            self.save_profile_as()
            return
        try:
            self.profile.save(Path(str(data)))
        except Exception as exc:
            QMessageBox.warning(self, "Профиль", str(exc))
            return
        self.statusBar().showMessage(f"Профиль «{self.profile.name}» сохранён.")

    def save_profile_as(self) -> None:
        name, ok = QInputDialog.getText(self, "Новый профиль", "Название профиля:", text="Мой вуз")
        if not ok or not name.strip():
            return
        safe = re.sub(r"[^\w\u0400-\u04FF\- ]+", "", name, flags=re.UNICODE).strip() or "profile"
        folder = user_profiles_dir()
        path = folder / f"{safe}.json"
        self.profile.name = name.strip()
        self.profile.builtin = False
        try:
            self.profile.save(path)
        except Exception as exc:
            QMessageBox.warning(self, "Профиль", str(exc))
            return
        self._reload_profiles(str(path))
        self.statusBar().showMessage(f"Профиль «{self.profile.name}» записан в {path}.")

    def load_profile(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(self, "Загрузить профиль", "", "JSON (*.json)")
        if not path:
            return
        try:
            loaded = Profile.load(Path(path))
        except Exception as exc:
            QMessageBox.warning(self, "Профиль", f"Файл профиля не прочитан: {exc}")
            return
        loaded.builtin = False
        dest = user_profiles_dir() / Path(path).name
        try:
            loaded.save(dest)
        except Exception as exc:
            QMessageBox.warning(self, "Профиль", str(exc))
            return
        self.profile = loaded
        self.settings.set_profile(self.profile)
        self._parsed.clear()
        self._reload_profiles(str(dest))
        self.statusBar().showMessage(f"Загружен профиль «{loaded.name}».")

    def reset_profile(self) -> None:
        self.profile = builtin_profile()
        self.settings.set_profile(self.profile)
        self._parsed.clear()
        self._reload_profiles("builtin")
        self.statusBar().showMessage("Загружен встроенный профиль «ГОСТ 7.32-2017».")

    def _reload_profiles(self, select) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItem(f"{BUILTIN_NAME} (встроенный)", "builtin")
        folder = user_profiles_dir()
        if folder.exists():
            for path in sorted(folder.glob("*.json")):
                try:
                    loaded = Profile.load(path)
                except (OSError, ValueError):
                    continue
                self.profile_combo.addItem(loaded.name, str(path))
        chosen = 0
        for index in range(self.profile_combo.count()):
            if self.profile_combo.itemData(index) == select:
                chosen = index
                break
        self.profile_combo.setCurrentIndex(chosen)
        self.profile_combo.blockSignals(False)

    def _switch_profile(self) -> None:
        data = self.profile_combo.currentData()
        if data in (None, "builtin"):
            self.profile = builtin_profile()
        else:
            try:
                self.profile = Profile.load(Path(str(data)))
            except Exception as exc:
                QMessageBox.warning(self, "Профиль", str(exc))
                return
        self.settings.set_profile(self.profile)
        self._parsed.clear()
        self.statusBar().showMessage(f"Профиль «{self.profile.name}».")

    def _on_file_changed(self, current, _previous) -> None:
        if self._quiet:
            return
        if current is None:
            self._shown = None
            self.preview.clear()
            self.doc_title.setText("Документ не выбран")
            self._update_chips()
            return
        path = current.data(Qt.ItemDataRole.UserRole)
        issue = self.view.current_issue()
        if issue is not None and issue.file != Path(path).name:
            issue = None
        self._show_path(path, issue)

    def _on_issue(self, issue) -> None:
        if not isinstance(issue, Issue):
            if self._shown:
                self.preview.highlight(None)
            return
        path = self._path_for_issue(issue)
        if path is None:
            self.preview.show_message(issue.file, f"{issue.severity_label}. {issue.message}", issue.severity)
            self._shown = None
            return
        if path != self._shown:
            self._select_path(path)
        self._show_path(path, issue)

    def _refresh_preview(self) -> None:
        issue = self.view.current_issue()
        if issue is not None:
            self._on_issue(issue)
            return
        item = self.files.currentItem()
        if item is None:
            self.preview.clear()
            return
        self._show_path(item.data(Qt.ItemDataRole.UserRole), None)

    def _select_path(self, path: str) -> None:
        self._quiet = True
        try:
            for row in range(self.files.count()):
                item = self.files.item(row)
                if item is not None and item.data(Qt.ItemDataRole.UserRole) == path:
                    self.files.setCurrentRow(row)
                    return
        finally:
            self._quiet = False

    def _path_for_issue(self, issue: Issue) -> str | None:
        if self._shown and Path(self._shown).name == issue.file and self._shown in self.paths:
            return self._shown
        for path in self.paths:
            if Path(path).name == issue.file:
                return path
        return None

    def _show_path(self, path: str, issue: Issue | None) -> None:
        self.doc_title.setText(Path(path).name)
        self._update_chips()
        result = next((item for item in self.results if item.path == path), None)
        if result is not None and result.document is None:
            message = result.issues[0].message if result.issues else "Файл не открыт."
            self.preview.show_message(Path(path).name, message)
            self._shown = path
            return
        document = result.document if result is not None and result.document is not None else None
        if document is None:
            document = self._parsed.get(path)
        if document is None:
            try:
                document = parse_docx(path)
                prepare(document, self.profile)
            except Exception as exc:
                self.preview.show_message(Path(path).name, f"Файл не открыт: {exc}")
                self._shown = path
                return
            self._parsed[path] = document
        if issue is not None and issue.file != document.filename:
            issue = None
        try:
            self.preview.show_document(document, issue)
        except Exception as exc:
            self.preview.show_message(Path(path).name, f"Текст не показан: {exc}")
        self._shown = path

    def _update_chips(self) -> None:
        if not self.checked:
            self.chip_error.hide()
            self.chip_warning.hide()
            self.chip_failure.hide()
            return
        issues = self._current_issues()
        errors = sum(1 for issue in issues if issue.severity == ERROR)
        warnings = sum(1 for issue in issues if issue.severity == WARNING)
        failures = sum(1 for issue in issues if issue.severity == FAILURE)
        self.chip_error.set_stat("Ошибок", errors, "error")
        self.chip_warning.set_stat("Предупреждений", warnings, "warning")
        self.chip_failure.set_stat("Сбоев", failures, "failure")

    def _current_issues(self) -> list[Issue]:
        item = self.files.currentItem()
        path = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if path:
            for result in self.results:
                if result.path == path:
                    return list(result.issues)
        return [issue for result in self.results for issue in result.issues]

    def _set_busy(self, busy: bool) -> None:
        for button in (self.btn_add, self.btn_check, self.btn_remove, self.btn_clear):
            button.setEnabled(not busy)
        self.btn_review.setEnabled(not busy and any(r.document is not None for r in self.results))
        self.btn_export.setEnabled(not busy and self.checked)

    def closeEvent(self, event) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.requestInterruption()
            self.worker.wait(3000)
        event.accept()


def _card() -> QFrame:
    card = QFrame()
    card.setObjectName("card")
    return card


def _button(text: str, name: str, height: int = 40) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(name)
    button.setFixedHeight(height)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    font = button.font()
    font.setPixelSize(14 if height >= 40 else 13)
    font.setWeight(title_font(14).weight())
    button.setFont(font)
    return button


def main() -> None:
    import sys

    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setApplicationName("Проверка ГОСТ 7.32-2017")
    app.setApplicationVersion(__version__)
    install_theme(app)
    window = MainWindow()
    window.show()
    if sys.argv[1:] == ["--self-test"]:
        from tempfile import TemporaryDirectory
        from docx import Document

        # Автономная проверка в поставляемой сборке, без пользовательских файлов.
        with TemporaryDirectory() as folder:
            path = Path(folder) / "пример.docx"
            sample = Document()
            sample.add_paragraph("РЕФЕРАТ")
            sample.add_paragraph("Тест  проверки.")
            sample.save(path)
            window.add_paths([str(path)])
            result = check_file(path, window.profile)
            window._on_checked([result])
            app.processEvents()
            if (not window.btn_review.isEnabled() or not window.view.table.rowCount()
                    or any(i.severity == FAILURE for i in result.issues)
                    or not any(i.rule_id == "structure.summary" for i in result.issues)):
                sys.exit(1)
            for ext, export in (("html", export_html), ("docx", export_docx), ("pdf", export_pdf)):
                target = Path(folder) / ("report." + ext)
                export(target, window.profile.name, [result])
                if target.stat().st_size < 1000:
                    sys.exit(2)
        window.close()
        return
    sys.exit(app.exec())
