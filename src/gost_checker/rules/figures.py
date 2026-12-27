"""Подпись под рисунком: «Рисунок N — Название», по центру."""

import re

from gost_checker.model.issue import ERROR, WARNING
from gost_checker.rules.base import Rule, register
from gost_checker.textutil import ALIGN_LABEL, FIGURE_CAPTION


def _visible(doc):
    return [figure for figure in doc.figures if not figure.on_title]


def _parse(text: str):
    raw = (text or "").strip()
    match = FIGURE_CAPTION.match(raw)
    if match:
        return match.group(1), match.group(2), match.group(3).strip()
    loose = re.match(r"(?i)^рисунок\s+(\d+(?:\.\d+)?)\s+(.+)$", raw)
    if loose:
        return loose.group(1), "", loose.group(2).strip()
    return None


@register
class FigureCaption(Rule):
    id = "figures.caption"
    group = "figures"
    title = "Подпись рисунка"
    description = "Под рисунком подпись вида «Рисунок N — Название»."

    def check(self, doc, profile):
        issues = []
        for figure in _visible(doc):
            parsed = _parse(figure.caption_text)
            if not parsed:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Под рисунком нет подписи «Рисунок N — Название».",
                        "Добавьте подпись следующим абзацем под рисунком. Между номером и названием — длинное тире.",
                        figure=figure,
                    )
                )
                continue
            _number, dash, _name = parsed
            if _name.endswith(".") or (_name and _name[0].islower()) or "\u00ad" in _name or (dash and not _name):
                issues.append(self.issue(doc, ERROR, "Неверное оформление названия рисунка.",
                                         "Начните название с прописной буквы, без переносов и точки в конце.", figure=figure))
            if _name and profile.get("figures.require_dash") and not dash:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "В подписи рисунка нет тире между номером и названием.",
                        "Напишите «Рисунок 1 — Название» с длинным тире.",
                        figure=figure,
                    )
                )
            elif profile.get("figures.require_dash") and dash == "-":
                issues.append(
                    self.issue(
                        doc,
                        WARNING,
                        "В подписи рисунка стоит короткое тире или дефис.",
                        "Замените разделитель на длинное тире «—».",
                        figure=figure,
                    )
                )
            if figure.caption_index == figure.anchor_index:
                issues.append(
                    self.issue(
                        doc,
                        WARNING,
                        "Подпись стоит в одном абзаце с рисунком.",
                        "Вынесите подпись в отдельный абзац под рисунком.",
                        figure=figure,
                    )
                )
        return self.limit(doc, issues)


@register
class FigureNumbering(Rule):
    id = "figures.numbering"
    group = "figures"
    title = "Нумерация рисунков"
    description = "Рисунки нумеруются подряд или в пределах раздела."

    def check(self, doc, profile):
        from gost_checker.rules.objects import number_issues
        return number_issues(self, doc, profile, "figures")


@register
class FigureAlignment(Rule):
    id = "figures.alignment"
    group = "figures"
    title = "Выравнивание подписи рисунка"
    description = "Подпись рисунка выровнена как задано в профиле."

    def check(self, doc, profile):
        expected = str(profile.get("figures.caption_alignment"))
        issues = []
        for figure in _visible(doc):
            if not _parse(figure.caption_text):
                continue
            actual = figure.caption_alignment or "left"
            if actual != expected:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Подпись рисунка выровнена {ALIGN_LABEL.get(actual, actual)}.",
                        f"Выровняйте подпись {ALIGN_LABEL.get(expected, expected)}.",
                        figure=figure,
                    )
                )
        return issues
