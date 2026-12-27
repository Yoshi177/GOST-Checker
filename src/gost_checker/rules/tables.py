"""Подпись над таблицей, нумерация, выравнивание, кегль и точка."""

from gost_checker.model.issue import ERROR, WARNING
from gost_checker.rules.base import Rule, register
from gost_checker.textutil import ALIGN_LABEL, TABLE_CAPTION


def _parse(text: str):
    match = TABLE_CAPTION.match((text or "").strip())
    if not match:
        return None
    return match.group(1), (match.group(2) or "").strip()


def _visible_tables(doc):
    return [table for table in doc.tables if not table.on_title and not table.glossary]


@register
class TableCaption(Rule):
    id = "tables.caption"
    group = "tables"
    title = "Подпись таблицы"
    description = "Над таблицей есть подпись «Таблица N» или «Таблица N — Название»."

    def check(self, doc, profile):
        issues = []
        for table in _visible_tables(doc):
            above = _parse(table.caption_text if table.caption_is_above else "")
            below = _parse(table.following_caption_text)
            if table.caption_text.lower().startswith("продолжение таблицы "):
                continue
            if above:
                if profile.get("tables.require_title") and not above[1]:
                    issues.append(
                        self.issue(
                            doc,
                            ERROR,
                            f"У таблицы {above[0]} нет названия после номера.",
                            "Допишите название: «Таблица 1 — Название».",
                            table=table,
                        )
                    )
                continue
            if below:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Подпись таблицы стоит под ней. Её место — над таблицей.",
                        "Перенесите подпись «Таблица N — Название» на абзац перед таблицей.",
                        table=table,
                    )
                )
            else:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Над таблицей нет подписи «Таблица 1» или «Таблица 1 — Название».",
                        "Добавьте подпись абзацем непосредственно перед таблицей.",
                        table=table,
                    )
                )
        return self.limit(doc, issues)


@register
class TableNumbering(Rule):
    id = "tables.numbering"
    group = "tables"
    title = "Нумерация таблиц"
    description = "Сквозная нумерация или нумерация в пределах раздела, без пропусков."

    def check(self, doc, profile):
        from gost_checker.rules.objects import number_issues
        return number_issues(self, doc, profile, "tables")


@register
class TableAlignment(Rule):
    id = "tables.alignment"
    group = "tables"
    title = "Выравнивание подписи таблицы"
    description = "Подпись таблицы выровнена как задано в профиле."

    def check(self, doc, profile):
        expected = str(profile.get("tables.caption_alignment"))
        issues = []
        for table in _visible_tables(doc):
            if not _parse(table.caption_text if table.caption_is_above else ""):
                continue
            actual = table.alignment or "left"
            if actual != expected:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Подпись таблицы выровнена {ALIGN_LABEL.get(actual, actual)}.",
                        f"Выровняйте подпись {ALIGN_LABEL.get(expected, expected)}.",
                        table=table,
                    )
                )
        return issues


@register
class TableFont(Rule):
    id = "tables.font"
    group = "tables"
    title = "Шрифт в таблице"
    description = "Кегль в ячейках на 1–2 пункта меньше основного."

    def check(self, doc, profile):
        main = float(profile.get("font.size_pt"))
        low_delta = int(profile.get("tables.font_smaller_min"))
        high_delta = int(profile.get("tables.font_smaller_max"))
        smallest = main - max(low_delta, high_delta)
        largest = main - min(low_delta, high_delta)
        issues = []
        for table in _visible_tables(doc):
            if not table.font_sizes:
                issues.append(
                    self.issue(
                        doc,
                        WARNING,
                        "В ячейках таблицы не задан размер шрифта.",
                        f"Поставьте кегль от {smallest:.0f} до {largest:.0f} пт.",
                        table=table,
                    )
                )
                continue
            bad = [
                size
                for size in table.font_sizes
                if size < smallest - 0.2 or size > largest + 0.2
            ]
            if bad:
                shown = ", ".join(f"{size:.0f}" for size in bad)
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"В таблице кегль {shown} пт. Нужен диапазон {smallest:.0f}–{largest:.0f} пт.",
                        f"Сделайте шрифт таблицы на {min(low_delta, high_delta)}–{max(low_delta, high_delta)} пт меньше основного.",
                        table=table,
                    )
                )
        return self.limit(doc, issues)


@register
class TablePeriod(Rule):
    id = "tables.period"
    group = "tables"
    title = "Точка в названии таблицы"
    description = "Название таблицы не заканчивается точкой."

    def check(self, doc, profile):
        issues = []
        for table in _visible_tables(doc):
            text = table.caption_text if _parse(table.caption_text if table.caption_is_above else "") else table.following_caption_text
            if _parse(text) and text.strip().endswith("."):
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Название таблицы заканчивается точкой.",
                        "Уберите точку в конце названия таблицы.",
                        table=table,
                    )
                )
        return issues
