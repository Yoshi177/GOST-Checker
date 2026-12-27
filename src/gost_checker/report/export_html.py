"""Самодостаточный HTML-отчёт, открывается без сети."""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from gost_checker.engine import CheckResult
from gost_checker.review import report_lines


def export_html(path: str | Path, profile_name: str, results: list[CheckResult]) -> None:
    path = Path(path)
    issues = [issue for result in results for issue in result.issues]
    skipped = sum(result.title_skipped for result in results)
    rows = []
    if not issues:
        body = "<p class='ok'>Замечаний нет. Включённые правила нарушений не нашли.</p>"
    else:
        for index, issue in enumerate(issues, 1):
            rows.append(
                "<article class='{sev}'>"
                "<h2>{n}. {sev_label}. {title}</h2>"
                "<p class='meta'>{file} · {loc}</p>"
                "<p>{msg}</p>"
                "<p class='advice'><b>Рекомендация.</b> {advice}</p>"
                "{snippet}"
                "</article>".format(
                    sev=html.escape(issue.severity),
                    n=index,
                    sev_label=html.escape(issue.severity_label),
                    title=html.escape(issue.rule_title),
                    file=html.escape(issue.file),
                    loc=html.escape(issue.location or "место не указано"),
                    msg=html.escape(issue.message),
                    advice=html.escape(issue.recommendation),
                    snippet=(
                        f"<pre>{html.escape(issue.snippet)}</pre>" if issue.snippet else ""
                    ),
                )
            )
        body = "\n".join(rows)
    review = "".join(f"<p>{html.escape(line)}</p>" for line in report_lines(results))
    document = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Отчёт ГОСТ 7.32-2017</title>
<style>
body {{ font: 15px/1.45 Georgia, "Times New Roman", serif; margin: 32px auto; max-width: 900px; color: #1e2430; background: #f7f4ee; }}
h1 {{ font-family: "Segoe UI", sans-serif; font-size: 26px; margin-bottom: 0; }}
.lead {{ color: #5c6570; }}
article {{ background: white; border: 1px solid #e4ddd0; border-left: 6px solid #243044; padding: 12px 16px; margin: 12px 0; }}
article.error {{ border-left-color: #a33b32; }}
article.warning {{ border-left-color: #b8860b; }}
article.failure {{ border-left-color: #6b2d2d; }}
h2 {{ font-family: "Segoe UI", sans-serif; font-size: 16px; margin: 0 0 6px; }}
.meta {{ color: #5c6570; margin: 0 0 8px; }}
.advice {{ margin-bottom: 0; }}
pre {{ white-space: pre-wrap; background: #f3f0e8; padding: 8px; }}
.ok {{ background: #e7f4ea; padding: 12px 16px; }}
</style>
</head>
<body>
<h1>Отчёт проверки по ГОСТ 7.32-2017</h1>
<p class="lead">Профиль: {html.escape(profile_name)}<br>
Дата: {datetime.now():%d.%m.%Y %H:%M}<br>
Файлов: {len(results)}. Замечаний: {len(issues)}. Абзацев выделено как титул: {skipped}.</p>
<p class="lead">Номер страницы в графе «Место» — оценка. Файл DOCX не хранит готовую вёрстку Word.</p>
{body}
<h2>Нормоконтроль</h2>
{review}
</body>
</html>
"""
    path.write_text(document, encoding="utf-8")
