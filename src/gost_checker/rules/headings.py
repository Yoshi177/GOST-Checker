"""Номера, регистр, полужирный, интервалы, переносы и точка в заголовке."""

import re

from gost_checker.model.issue import ERROR, WARNING
from gost_checker.rules.base import Rule, register
from gost_checker.textutil import ALIGN_LABEL, letters_only, near, split_heading, with_number


def _headings(doc):
    for paragraph in doc.paragraphs:
        if paragraph.on_title or paragraph.role != "heading":
            continue
        if paragraph.text.strip():
            yield paragraph


def _source(paragraph, profile) -> str:
    if profile.get("headings.accept_style_numbering"):
        return with_number(paragraph)
    return paragraph.text or ""


def _title_part(paragraph, profile) -> str:
    _number, _dot, title = split_heading(_source(paragraph, profile))
    return title


def _shown_letters(paragraph, title: str) -> str:
    letters = letters_only(title)
    if paragraph.caps and letters:
        return letters.upper()
    return letters


@register
class HeadingNumbering(Rule):
    id = "headings.numbering"
    group = "headings"
    title = "Нумерация заголовков"
    description = "Разделы нумеруются как 1, 1.1, 1.1.1, без точки после номера."

    def check(self, doc, profile):
        issues = []
        warned_list = False
        allow_dot = str(profile.get("headings.number_dot")) == "allow"
        for paragraph in _headings(doc):
            number, dotted, _title = split_heading(_source(paragraph, profile))
            if paragraph.structural_kind:
                if number:
                    issues.append(
                        self.issue(
                            doc,
                            ERROR,
                            "Структурный элемент не нумеруют.",
                            "Уберите номер. Заголовок остаётся без цифры, например «ВВЕДЕНИЕ».",
                            paragraph=paragraph,
                        )
                    )
                continue
            if number is None:
                hidden = paragraph.has_numbering or bool(paragraph.numbering_label)
                if hidden and not warned_list:
                    warned_list = True
                    if profile.get("headings.accept_style_numbering"):
                        message = "Номер заголовка задан стилем Word, но не читается как «1» или «1.1»."
                        advice = "Проверьте нумерацию стиля «Заголовок» или впишите номер в текст: «1 Название»."
                    else:
                        message = "Номер заголовка задан стилем Word и в этом профиле не учитывается."
                        advice = "Включите «Учитывать номер из стиля Word» или впишите номер в текст заголовка."
                    issues.append(
                        self.issue(
                            doc,
                            WARNING,
                            message,
                            advice,
                            paragraph=paragraph,
                        )
                    )
                elif not hidden:
                    issues.append(
                        self.issue(
                            doc,
                            ERROR,
                            "У заголовка раздела нет номера вида 1, 1.1 или 1.1.1.",
                            "Добавьте арабский номер без точки в конце: «1 Название». Номер можно задать и стилем Word.",
                            paragraph=paragraph,
                        )
                    )
                continue
            if dotted and not allow_dot:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"После номера «{number}» стоит точка.",
                        "Уберите точку после номера. Нужно «1 Название», а не «1. Название».",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class SectionFormat(Rule):
    id = "headings.section_format"
    group = "headings"
    title = "Заголовки разделов"
    description = "П. 6.2. Структурные элементы по центру прописными. Разделы с прописной буквы."

    def check(self, doc, profile):
        want_bold = bool(profile.get("headings.section_bold"))
        issues = []
        for paragraph in _headings(doc):
            level = paragraph.heading_level or 1
            if level != 1 and not paragraph.structural_kind:
                continue
            case = "upper" if paragraph.structural_kind else str(profile.get("headings.section_case"))
            alignment = "center" if paragraph.structural_kind else str(profile.get("headings.section_alignment"))
            title = _title_part(paragraph, profile)
            letters = _shown_letters(paragraph, title)
            problems = []
            if case == "upper" and letters and letters != letters.upper():
                problems.append("нужны прописные буквы")
            if case == "capital" and letters and letters[0] != letters[0].upper():
                problems.append("первая буква должна быть прописной")
            if want_bold and paragraph.bold is False:
                problems.append("нужен полужирный")
            if want_bold and paragraph.bold is None:
                problems.append("полужирный не удалось определить")
            if alignment not in ("any", "skip"):
                actual_align = paragraph.alignment or "left"
                if actual_align != alignment:
                    problems.append(
                        f"выравнивание {ALIGN_LABEL.get(actual_align, actual_align)} "
                        f"вместо {ALIGN_LABEL.get(alignment, alignment)}"
                    )
            if problems:
                severity = WARNING if problems == ["полужирный не удалось определить"] else ERROR
                issues.append(
                    self.issue(
                        doc,
                        severity,
                        "Заголовок раздела: " + "; ".join(problems) + ".",
                        "Оформите заголовок раздела по профилю: регистр, полужирный и выравнивание.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class SubsectionFormat(Rule):
    id = "headings.subsection_format"
    group = "headings"
    title = "Заголовки подразделов"
    description = "Подраздел с прописной буквы, полужирный, не целиком из прописных."

    def check(self, doc, profile):
        want_bold = bool(profile.get("headings.subsection_bold"))
        alignment = str(profile.get("headings.subsection_alignment"))
        case = str(profile.get("headings.subsection_case"))
        issues = []
        for paragraph in _headings(doc):
            if paragraph.structural_kind:
                continue
            if (paragraph.heading_level or 1) < 2:
                continue
            title = _title_part(paragraph, profile)
            letters = _shown_letters(paragraph, title)
            problems = []
            if case == "upper" and letters and letters != letters.upper():
                problems.append("нужны прописные буквы")
            elif case == "capital" and letters and letters[0] != letters[0].upper():
                problems.append("нужна прописная первая буква")
            elif case == "capital_not_upper":
                if letters and letters == letters.upper() and len(letters) > 3:
                    problems.append("подраздел не набирают целиком прописными")
                if letters and letters[0] != letters[0].upper():
                    problems.append("нужна прописная первая буква")
            if want_bold and paragraph.bold is not True:
                problems.append("нужен полужирный")
            if alignment not in ("skip", "any"):
                actual = paragraph.alignment or "left"
                if actual != alignment:
                    problems.append(f"выравнивание {ALIGN_LABEL.get(actual, actual)}")
            if problems:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Заголовок подраздела: " + "; ".join(problems) + ".",
                        "Начните подраздел с прописной буквы и выделите его полужирным.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class HeadingSpacing(Rule):
    id = "headings.spacing"
    group = "headings"
    title = "Интервалы заголовков"
    description = "Интервал перед заголовком и после него."

    def check(self, doc, profile):
        before = float(profile.get("headings.space_before_pt"))
        after = float(profile.get("headings.space_after_pt"))
        tolerance = float(profile.get("headings.spacing_tolerance_pt"))
        indent_mode = str(profile.get("headings.indent_mode"))
        indent_expected = 0.0 if indent_mode == "zero" else float(profile.get("headings.indent_cm"))
        indent_tolerance = float(profile.get("font.indent_tolerance_cm"))
        issues = []
        for paragraph in _headings(doc):
            actual_before = float(paragraph.space_before_pt or 0)
            actual_after = float(paragraph.space_after_pt or 0)
            if not (near(actual_before, before, tolerance) and near(actual_after, after, tolerance)):
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Интервал заголовка {actual_before:.0f}/{actual_after:.0f} пт "
                        f"вместо {before:.0f}/{after:.0f} пт.",
                        f"Поставьте интервал перед заголовком {before:.0f} пт и после {after:.0f} пт.",
                        paragraph=paragraph,
                    )
                )
            if indent_mode != "skip":
                actual_indent = 0.0 if paragraph.first_indent_cm is None else paragraph.first_indent_cm
                if not near(actual_indent, indent_expected, indent_tolerance):
                    issues.append(
                        self.issue(
                            doc,
                            ERROR,
                            f"Отступ первой строки заголовка {actual_indent:.2f} см вместо {indent_expected:.2f} см.",
                            "У заголовка уберите красную строку или поставьте значение из профиля.",
                            paragraph=paragraph,
                        )
                    )
        return self.limit(doc, issues)


@register
class HeadingHyphen(Rule):
    id = "headings.hyphenation"
    group = "headings"
    title = "Переносы в заголовках"
    description = "В заголовке нет мягкого переноса и переноса по дефису."

    def check(self, doc, profile):
        issues = []
        for paragraph in _headings(doc):
            text = paragraph.text or ""
            broken = "\u00ad" in text or bool(re.search(r"[A-Za-zА-Яа-яЁё]-(?:\s|$)", text))
            if broken:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "В заголовке есть перенос слова.",
                        "Уберите перенос. Составные слова с дефисом внутри, без разрыва строки, допустимы.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class HeadingPeriod(Rule):
    id = "headings.period"
    group = "headings"
    title = "Точка в конце заголовка"
    description = "Заголовок не заканчивается точкой."

    def check(self, doc, profile):
        issues = []
        for paragraph in _headings(doc):
            if paragraph.text.strip().endswith("."):
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Заголовок заканчивается точкой.",
                        "Уберите точку в конце заголовка.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class HeadingLayout(Rule):
    id = "headings.layout"
    group = "headings"
    title = "Начало страницы, отступ и подчёркивание"
    description = "П. 6.2. Учитываются разрывы страниц и секций, включая настройки стилей."

    def check(self, doc, profile):
        issues = []
        expected = profile.get("font.first_indent_cm")
        for p in _headings(doc):
            if p.underlined:
                issues.append(self.issue(doc, ERROR, "Заголовок подчёркнут.",
                                         "Снимите подчёркивание со всего заголовка.", paragraph=p))
            if not p.structural_kind and not near(p.first_indent_cm or 0, expected, profile.get("font.indent_tolerance_cm")):
                issues.append(self.issue(doc, WARNING if p.has_numbering else ERROR,
                                         f"В заголовке не найден отступ первой строки {expected:g} см.",
                                         "Проверьте абзацный отступ и положение номера в стиле списка.", paragraph=p))
            if (p.structural_kind or p.heading_level == 1) and p.structural_kind != "appendix" and p.index:
                previous = doc.paragraph(p.index-1)
                if (p.page_break_before or previous.has_internal_page_break or
                    (p.section_index != previous.section_index and doc.sections[p.section_index].new_page)):
                    continue
                if previous.estimated_page == p.estimated_page:
                    issues.append(self.issue(doc, WARNING, "Не подтверждено начало с новой страницы.",
                                             "Проверьте вёрстку в Word. При необходимости включите «С новой страницы».", paragraph=p))
        return issues


@register
class Sequence(Rule):
    id = "headings.sequence"
    group = "headings"
    title = "Порядок разделов и подразделов"
    description = "П. 6.4. Проверка пропусков, повторов и привязки к родительскому разделу."

    def check(self, doc, profile):
        issues = []
        previous = []
        for p in _headings(doc):
            if p.structural_kind or p.appendix:
                continue
            number = split_heading(_source(p, profile))[0]
            if not number or len(number) > 80:
                continue
            parts = list(map(int, number.split(".")))
            depth = len(parts)
            expected = previous[:depth - 1] + [(previous[depth-1] if len(previous) >= depth else 0) + 1]
            if parts != expected or depth > 4 or p.heading_level != depth or any(v < 1 for v in parts):
                shown = ".".join(map(str, expected))
                issues.append(self.issue(doc, ERROR, f"Номер «{number}» нарушает порядок или уровень заголовка.",
                                         f"Проверьте родительский раздел и уровень стиля. Следующий номер этого уровня при наличии родителя — {shown}.",
                                         paragraph=p))
            previous = parts
        return issues
