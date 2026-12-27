"""PDF-отчёт. Берёт системный шрифт Windows, сеть не нужна."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from fpdf import FPDF

from gost_checker.engine import CheckResult
from gost_checker.review import report_lines


def _font_files() -> tuple[Path | None, Path | None]:
    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    folder = windir / "Fonts"
    pairs = (
        ("times.ttf", "timesbd.ttf"),
        ("Times.ttf", "Timesbd.ttf"),
        ("arial.ttf", "arialbd.ttf"),
        ("segoeui.ttf", "segoeuib.ttf"),
    )
    for regular_name, bold_name in pairs:
        regular = folder / regular_name
        if regular.exists():
            bold = folder / bold_name
            return regular, bold if bold.exists() else None
    return None, None


def export_pdf(path: str | Path, profile_name: str, results: list[CheckResult]) -> None:
    regular, bold = _font_files()
    if regular is None:
        raise RuntimeError(
            "Не найден системный шрифт с кириллицей (times.ttf или arial.ttf). "
            "Экспорт HTML и DOCX доступен."
        )
    issues = [issue for result in results for issue in result.issues]
    skipped = sum(result.title_skipped for result in results)
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_font("Body", "", str(regular))
    if bold is not None:
        pdf.add_font("Body", "B", str(bold))
    pdf.add_page()
    bold_style = "B" if bold is not None else ""
    def line(text: str, size: int = 11, style: str = "", height: float = 6) -> None:
        pdf.set_font("Body", style, size)
        pdf.multi_cell(0, height, text, new_x="LMARGIN", new_y="NEXT")

    line("Отчёт проверки по ГОСТ 7.32-2017", 16, bold_style, 9)
    pdf.ln(1)
    line(f"Профиль: {profile_name}")
    line(datetime.now().strftime("Дата: %d.%m.%Y %H:%M"))
    line(f"Файлов: {len(results)}. Замечаний: {len(issues)}. Абзацев выделено как титул: {skipped}.")
    line("Номер страницы — оценка. DOCX не хранит готовую вёрстку Word.")
    pdf.ln(3)
    if not issues:
        line("Замечаний нет. Включённые правила нарушений не нашли.", 12)
    for index, issue in enumerate(issues, 1):
        line(f"{index}. {issue.severity_label}. {issue.rule_title}", 12, bold_style, 7)
        line(f"Файл: {issue.file}")
        line(f"Место: {issue.location or '—'}")
        line(issue.message)
        line(f"Рекомендация. {issue.recommendation}")
        if issue.snippet:
            line(f"Фрагмент. {issue.snippet}")
        pdf.ln(2)
    pdf.add_page()
    line("Нормоконтроль", 15, bold_style, 8)
    for entry in report_lines(results):
        line(entry, 10, height=5)
        pdf.ln(1)
    pdf.output(str(path))
