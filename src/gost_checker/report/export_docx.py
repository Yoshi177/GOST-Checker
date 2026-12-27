"""Отчёт в DOCX через python-docx."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Cm, Pt

from gost_checker.engine import CheckResult
from gost_checker.review import report_lines


def export_docx(path: str | Path, profile_name: str, results: list[CheckResult]) -> None:
    issues = [issue for result in results for issue in result.issues]
    skipped = sum(result.title_skipped for result in results)
    document = Document()
    document.add_heading("Отчёт проверки по ГОСТ 7.32-2017", level=1)
    document.add_paragraph(f"Профиль: {profile_name}")
    document.add_paragraph(datetime.now().strftime("Дата: %d.%m.%Y %H:%M"))
    document.add_paragraph(
        f"Файлов: {len(results)}. Замечаний: {len(issues)}. Абзацев выделено как титул: {skipped}."
    )
    document.add_paragraph("Номер страницы в графе «Место» — оценка. DOCX не хранит готовую вёрстку Word.")
    def finish():
        document.add_page_break()
        document.add_heading("Нормоконтроль", level=1)
        for entry in report_lines(results):
            document.add_paragraph(entry)
        document.save(str(path))

    if not issues:
        document.add_paragraph("Замечаний нет. Включённые правила нарушений не нашли.")
        finish()
        return
    table = document.add_table(rows=1, cols=6)
    table.style = "Table Grid"
    headers = ["Серьёзность", "Файл", "Место", "Правило", "Замечание", "Рекомендация"]
    for index, title in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = ""
        run = cell.paragraphs[0].add_run(title)
        run.bold = True
        run.font.size = Pt(11)
    for issue in issues:
        cells = table.add_row().cells
        values = [
            issue.severity_label,
            issue.file,
            issue.location or "—",
            issue.rule_title,
            issue.message,
            issue.recommendation,
        ]
        for index, value in enumerate(values):
            cells[index].text = value
            for paragraph in cells[index].paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(10)
    for row in table.rows:
        for cell in row.cells:
            cell.width = Cm(3)
    finish()
