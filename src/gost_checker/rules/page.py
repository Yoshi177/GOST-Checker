"""Формат листа, поля и ориентация."""

from gost_checker.model.issue import ERROR, WARNING
from gost_checker.rules.base import Rule, register
from gost_checker.textutil import near


def _fmt(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")


@register
class PageSize(Rule):
    id = "page.size"
    group = "page"
    title = "Формат бумаги"
    description = "Ширина и высота листа совпадают с профилем. По умолчанию A4."

    def check(self, doc, profile):
        width = float(profile.get("page.width_mm"))
        height = float(profile.get("page.height_mm"))
        tolerance = float(profile.get("page.tolerance_mm"))
        issues = []
        for section in doc.sections:
            problems = []
            short, long = sorted((section.page_width_mm, section.page_height_mm))
            if (width, height) == (210, 297):
                if near(short, 297, tolerance) and near(long, 420, tolerance):
                    if not any(p.appendix and p.section_index == section.index for p in doc.paragraphs):
                        issues.append(self.issue(doc, WARNING, "Обнаружен формат A3.",
                                                 "Проверьте применимость исключения для крупных таблиц и рисунков.", section=section))
                    continue
                if near(short, 210, tolerance) and near(long, 297, tolerance):
                    continue
            if not near(section.page_width_mm, width, tolerance):
                problems.append(f"ширина {_fmt(section.page_width_mm)} мм вместо {_fmt(width)} мм")
            if not near(section.page_height_mm, height, tolerance):
                problems.append(f"высота {_fmt(section.page_height_mm)} мм вместо {_fmt(height)} мм")
            if problems:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Формат страницы не совпадает с профилем: " + "; ".join(problems) + ".",
                        f"Задайте лист {_fmt(width)}×{_fmt(height)} мм.",
                        section=section,
                    )
                )
        return issues


@register
class PageMargins(Rule):
    id = "page.margins"
    group = "page"
    title = "Поля страницы"
    description = "Левое, правое, верхнее и нижнее поля."

    def check(self, doc, profile):
        expected = {
            "левое": (float(profile.get("page.margin_left_mm")), "margin_left_mm"),
            "правое": (float(profile.get("page.margin_right_mm")), "margin_right_mm"),
            "верхнее": (float(profile.get("page.margin_top_mm")), "margin_top_mm"),
            "нижнее": (float(profile.get("page.margin_bottom_mm")), "margin_bottom_mm"),
        }
        tolerance = float(profile.get("page.tolerance_mm"))
        issues = []
        for section in doc.sections:
            problems = []
            for label, (want, attr) in expected.items():
                actual = getattr(section, attr)
                if not near(actual, want, tolerance):
                    problems.append(f"{label} {_fmt(actual)} мм вместо {_fmt(want)} мм")
            if problems:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Поля не совпадают с профилем: " + "; ".join(problems) + ".",
                        "По ГОСТ 7.32-2017 поля: левое 30 мм, правое 15 мм, верхнее и нижнее по 20 мм.",
                        section=section,
                    )
                )
        return issues


@register
class PageOrientation(Rule):
    id = "page.orientation"
    group = "page"
    title = "Ориентация"
    description = "Книжная или альбомная ориентация листа."

    def check(self, doc, profile):
        expected = str(profile.get("page.orientation"))
        label = "книжная" if expected == "portrait" else "альбомная"
        issues = []
        for section in doc.sections:
            if section.orientation != expected:
                actual = "книжная" if section.orientation == "portrait" else "альбомная"
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Ориентация страницы {actual}, в профиле задана {label}.",
                        f"Поставьте {label} ориентацию.",
                        section=section,
                    )
                )
        return issues
