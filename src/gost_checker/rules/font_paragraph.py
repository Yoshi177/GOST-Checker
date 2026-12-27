"""Гарнитура, кегль, интервал, отступ, выравнивание и висячие строки."""

from gost_checker.model.issue import ERROR, WARNING
from gost_checker.rules.base import Rule, paragraphs, register
from gost_checker.textutil import ALIGN_LABEL, near

_NAME_ROLES = {
    "body",
    "list_item",
    "bibliography",
    "toc",
    "heading",
    "caption_table",
    "caption_figure",
    "keywords", "directory", "appendix_title", "appendix_item",
}
_INDENT_ROLES = {"body"}
_ALIGN_ROLES = {"body", "list_item", "bibliography"}
_SPACING_ROLES = {"body", "list_item", "bibliography", "formula"}
_WIDOW_ROLES = {"body", "list_item", "bibliography", "heading", "formula"}


def _pt(value: float | None) -> str:
    if value is None:
        return "не задан"
    return f"{value:.1f}".rstrip("0").rstrip(".")


@register
class FontName(Rule):
    id = "font.name"
    group = "font"
    title = "Гарнитура"
    description = "Основной текст, заголовки и подписи набраны заданной гарнитурой."

    def check(self, doc, profile):
        expected = str(profile.get("font.name")).strip()
        issues = []
        if doc.missing_styles:
            issues.append(
                self.issue(
                    doc,
                    WARNING,
                    f"У {doc.missing_styles} абзацев нет стиля. Проверяю прямое форматирование.",
                    "Назначьте абзацам стиль, чтобы оформление не зависело от ручной разметки.",
                )
            )
        unknown = 0
        for paragraph in paragraphs(doc, _NAME_ROLES):
            if not paragraph.font_name:
                unknown += 1
                continue
            if paragraph.font_name.lower() != expected.lower():
                issues.append(
                    self.issue(
                        doc,
                        ERROR if profile.get("font.enforce_name") else WARNING,
                        f"Гарнитура «{paragraph.font_name}» вместо «{expected}».",
                        f"Используйте {expected}." if profile.get("font.enforce_name") else f"Для основного текста рекомендуется {expected}. Проверьте выбор шрифта.",
                        paragraph=paragraph,
                    )
                )
        if unknown:
            issues.append(
                self.issue(
                    doc,
                    WARNING,
                    f"У {unknown} абзацев не удалось определить гарнитуру.",
                    f"Явно назначьте {expected}.",
                )
            )
        return self.limit(doc, issues)


@register
class FontSize(Rule):
    id = "font.size"
    group = "font"
    title = "Размер шрифта"
    description = "Кегль основного текста входит в заданный диапазон."

    def check(self, doc, profile):
        body_low = float(profile.get("font.size_min_pt"))
        body_high = float(profile.get("font.size_max_pt"))
        heading_mode = str(profile.get("headings.size_mode") or "same")
        issues = []
        for paragraph in paragraphs(doc, _NAME_ROLES):
            if paragraph.font_size_pt is None:
                continue
            if paragraph.role == "heading" and heading_mode == "skip":
                continue
            if paragraph.role == "heading" and heading_mode == "custom":
                low = float(profile.get("headings.size_min_pt"))
                high = float(profile.get("headings.size_max_pt"))
            else:
                low = body_low
                high = body_high
            sizes = paragraph.font_sizes or [paragraph.font_size_pt]
            bad = [v for v in sizes if v < low or (high and v > high)]
            if bad:
                bound = f"от {_pt(low)} до {_pt(high)}" if high else f"не менее {_pt(low)}"
                shown = ", ".join(_pt(size) for size in bad)
                issues.append(self.issue(doc, ERROR, f"Найден кегль {shown} пт. Требуется {bound} пт.",
                                         f"Установите кегль {bound} пт во всех фрагментах.", paragraph=paragraph))
        return self.limit(doc, issues)


@register
class LineSpacing(Rule):
    id = "font.line_spacing"
    group = "font"
    title = "Межстрочный интервал"
    description = "Интервал задан множителем, по умолчанию 1,5."

    def check(self, doc, profile):
        body_expected = float(profile.get("font.line_spacing"))
        tolerance = float(profile.get("font.line_spacing_tolerance"))
        heading_mode = str(profile.get("headings.line_spacing_mode") or "same")
        issues = []
        for paragraph in paragraphs(doc, _NAME_ROLES):
            expected = body_expected
            single = near(paragraph.line_spacing or 1.0, 1, tolerance) and paragraph.line_spacing_rule not in ("exact", "atLeast")
            if paragraph.role in {"caption_table", "caption_figure"}:
                if single:
                    continue
                if "\n" in paragraph.text:
                    expected = 1.0
            elif single and profile.get("structure.final") and profile.get("structure.pages") >= 500:
                continue
            if paragraph.role == "heading" and heading_mode == "skip":
                continue
            if paragraph.role == "heading" and heading_mode == "custom":
                expected = float(profile.get("headings.line_spacing"))
            if paragraph.line_spacing_rule in ("exact", "atLeast"):
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Межстрочный интервал задан точно в пунктах, а не множителем.",
                        f"Поставьте множитель {expected:.2g}.",
                        paragraph=paragraph,
                    )
                )
                continue
            if not near(paragraph.line_spacing or 1.0, expected, tolerance):
                actual = "одинарный (не задан)" if paragraph.line_spacing is None else f"{paragraph.line_spacing:.2g}"
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Межстрочный интервал {actual} вместо {expected:.2g}.",
                        f"Установите интервал {expected:.2g}.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class FirstIndent(Rule):
    id = "font.first_indent"
    group = "font"
    title = "Абзацный отступ"
    description = "Отступ первой строки основного текста."

    def check(self, doc, profile):
        expected = float(profile.get("font.first_indent_cm"))
        tolerance = float(profile.get("font.indent_tolerance_cm"))
        issues = []
        for paragraph in paragraphs(doc, _INDENT_ROLES):
            actual = 0.0 if paragraph.first_indent_cm is None else paragraph.first_indent_cm
            if not near(actual, expected, tolerance):
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Абзацный отступ {actual:.2f} см вместо {expected:.2f} см.",
                        f"Поставьте отступ первой строки {expected:.2f} см.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class Alignment(Rule):
    id = "font.alignment"
    group = "font"
    title = "Выравнивание"
    description = "Выравнивание основного текста."

    def check(self, doc, profile):
        expected = str(profile.get("font.alignment"))
        issues = []
        for paragraph in paragraphs(doc, _ALIGN_ROLES):
            actual = paragraph.alignment or "left"
            if actual != expected:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Выравнивание {ALIGN_LABEL.get(actual, actual)} вместо {ALIGN_LABEL.get(expected, expected)}.",
                        f"Выровняйте абзац {ALIGN_LABEL.get(expected, expected)}.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class ParagraphSpacing(Rule):
    id = "font.spacing"
    group = "font"
    title = "Интервал до и после абзаца"
    description = "Интервалы перед абзацем и после него."

    def check(self, doc, profile):
        before = float(profile.get("font.space_before_pt"))
        after = float(profile.get("font.space_after_pt"))
        tolerance = float(profile.get("font.spacing_tolerance_pt"))
        issues = []
        for paragraph in paragraphs(doc, _SPACING_ROLES):
            actual_before = float(paragraph.space_before_pt or 0)
            actual_after = float(paragraph.space_after_pt or 0)
            problems = []
            if not near(actual_before, before, tolerance):
                problems.append(f"перед {_pt(actual_before)} пт вместо {_pt(before)} пт")
            if not near(actual_after, after, tolerance):
                problems.append(f"после {_pt(actual_after)} пт вместо {_pt(after)} пт")
            if problems:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Интервал абзаца: " + "; ".join(problems) + ".",
                        f"Поставьте интервал перед {_pt(before)} пт и после {_pt(after)} пт.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class WidowControl(Rule):
    id = "font.widow"
    group = "font"
    title = "Висячие строки"
    description = "Запрет висячих строк включён."

    def check(self, doc, profile):
        if not profile.get("font.widow_control"):
            return []
        issues = []
        for paragraph in paragraphs(doc, _WIDOW_ROLES):
            if paragraph.widow_control is False:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Запрет висячих строк выключен.",
                        "Включите запрет висячих строк в параметрах абзаца.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class Emphasis(Rule):
    id = "font.emphasis"
    group = "font"
    title = "Цвет и полужирное начертание"
    description = "П. 6.1.1. Чёрный текст. Полужирный используется в заголовках."

    def check(self, doc, profile):
        issues = []
        for p in paragraphs(doc, _NAME_ROLES):
            if p.colors:
                issues.append(self.issue(doc, ERROR, "Обнаружен цвет шрифта " + ", ".join(sorted(p.colors)) + ".",
                                         "Задайте чёрный цвет текста.", paragraph=p))
            if p.any_bold and p.role not in {"heading", "appendix_title", "appendix_item"}:
                issues.append(self.issue(doc, ERROR, "В тексте есть полужирный фрагмент.",
                                         "Оставьте полужирное начертание для заголовков.", paragraph=p))
        return issues
