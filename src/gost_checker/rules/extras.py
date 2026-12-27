"""Пробелы, единообразие шрифта, перечисления, приложения и границы кегля."""

from __future__ import annotations

import re

from gost_checker.model.issue import ERROR, WARNING
from gost_checker.rules.base import Rule, paragraphs, register
from gost_checker.textutil import APPENDIX_LABEL, APPENDIX_LETTERS, letters_only, with_number

_SPACE_ROLES = {"body", "heading", "list_item", "caption_table", "caption_figure", "bibliography"}
_LIST_MARK = re.compile(r"^([-–—]|\d+[.)]|[а-яёa-z][.)])\s+", re.IGNORECASE)
_APPENDIX = re.compile(r"приложени[ея]\s+([A-Za-zА-ЯЁ])", re.IGNORECASE)


def _marker(paragraph) -> str:
    match = _LIST_MARK.match(paragraph.text.strip())
    if not match:
        if not paragraph.has_numbering and not paragraph.numbering_label:
            return "unknown"
        label = paragraph.numbering_label or ""
        if re.fullmatch(r"\d+(?:\.\d+)*", label):
            return "digit"
        if re.fullmatch(r"[A-Za-zА-Яа-яЁё]", label):
            return "letter"
        return "numpr"
    token = match.group(1)
    if token[0].isdigit():
        return "digit"
    if token in "-–—":
        return "dash"
    return "letter"


def _body_without_marker(text: str) -> str:
    return _LIST_MARK.sub("", text.strip())


@register
class FontUniform(Rule):
    id = "extras.font_uniform"
    group = "extras"
    title = "Один шрифт в абзаце"
    description = "В одном абзаце основного текста не смешаны гарнитуры."

    def check(self, doc, profile):
        issues = []
        for paragraph in paragraphs(doc, {"body", "list_item", "bibliography", "heading"}):
            names = {name for name in paragraph.font_names if name}
            if len({name.lower() for name in names}) > 1:
                shown = ", ".join(sorted(names))
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"В абзаце несколько гарнитур: {shown}.",
                        "Оставьте одну гарнитуру на весь абзац.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class ExtraSpaces(Rule):
    id = "extras.spaces"
    group = "extras"
    title = "Лишние пробелы"
    description = "Нет двойных пробелов, пробела перед знаком и пробела в конце абзаца."

    def check(self, doc, profile):
        issues = []
        for paragraph in paragraphs(doc, _SPACE_ROLES):
            text = paragraph.text or ""
            problems = []
            if "  " in text:
                problems.append("двойной пробел")
            # В списке источников пробел перед двоеточием — норма ГОСТ Р 7.0.100.
            if paragraph.role != "bibliography" and re.search(r"\s+[,.;:!?]", text):
                problems.append("пробел перед знаком препинания")
            if text.endswith(" ") or text.endswith("\t"):
                problems.append("пробел в конце абзаца")
            if problems:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Лишние пробелы: " + ", ".join(problems) + ".",
                        "Уберите повторные пробелы и пробел перед запятой, точкой и другими знаками.",
                        paragraph=paragraph,
                    )
                )
        for table in doc.tables:
            if table.on_title:
                continue
            for text in table.cell_texts:
                if "  " in text or re.search(r"\s+[,.;:!?]", text):
                    issues.append(
                        self.issue(
                            doc,
                            ERROR,
                            "В ячейке таблицы есть лишний пробел.",
                            "Уберите двойные пробелы и пробел перед знаком в ячейке.",
                            table=table,
                        )
                    )
                    break
        return self.limit(doc, issues)


@register
class Lists(Rule):
    id = "extras.lists"
    group = "extras"
    title = "Перечисления"
    description = "П. 6.4.6. Простые перечисления разделяются запятыми, сложные — точками с запятой."

    def check(self, doc, profile):
        groups = []
        current = []
        for paragraph in doc.paragraphs:
            if paragraph.on_title:
                if current:
                    groups.append(current)
                    current = []
                continue
            if paragraph.role == "list_item":
                current.append(paragraph)
            elif current:
                groups.append(current)
                current = []
        if current:
            groups.append(current)
        want = str(profile.get("extras.list_marker") or "any")
        check_semicolon = bool(profile.get("extras.list_semicolon"))
        check_period = bool(profile.get("extras.list_final_period"))
        issues = []
        for group in groups:
            if len(group) < 2:
                continue
            kinds = {_marker(item) for item in group}
            kinds.discard("unknown")
            if want == "gost":
                for order, item in enumerate(group):
                    token = with_number(item).strip().split()[0]
                    if item.bullet:
                        token = item.bullet
                    elif item.has_numbering and not item.numbering_label:
                        continue
                    allowed = "абвгджиклмнпрстуфхцшщэюя"
                    if token.endswith(")") and token[:-1] in allowed and order < len(allowed) and token[0] != allowed[order]:
                        issues.append(self.issue(doc, ERROR, "Нарушена последовательность букв перечисления.",
                                                 f"Ожидается «{allowed[order]})».", paragraph=item))
                    if not re.fullmatch(r"[–—-]|\d+\)|[абвгджиклмнпрстуфхцшщэюя]\)", token):
                        issues.append(self.issue(doc, ERROR, "Недопустимый маркер перечисления.",
                                                 "Используйте тире, строчную русскую букву или цифру со скобкой.", paragraph=item))
            if want in {"any", "gost"} and len(kinds) > 1:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "В одном перечислении смешаны разные маркеры.",
                        "Оставьте один вид: только тире, только цифры или только буквы.",
                        paragraph=group[0],
                    )
                )
            elif want not in {"any", "gost"} and any(kind != want for kind in kinds):
                label = {"dash": "тире", "digit": "цифры", "letter": "буквы"}.get(want, want)
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Маркер перечисления не совпадает с профилем: нужны {label}.",
                        f"Оформите все пункты этого списка маркером «{label}».",
                        paragraph=group[0],
                    )
                )
            for index, item in enumerate(group):
                body = _body_without_marker(item.text)
                if item.numbering_label and not _LIST_MARK.match(item.text.strip()):
                    body = item.text.strip()
                last = index == len(group) - 1
                if check_period and last and not body.endswith("."):
                    issues.append(
                        self.issue(
                            doc,
                            ERROR,
                            "Последний пункт перечисления не заканчивается точкой.",
                            "Поставьте точку в конце последнего пункта.",
                            paragraph=item,
                        )
                    )
                if check_semicolon and not last and not body.endswith((",", ";") if want == "gost" else ";"):
                    issues.append(
                        self.issue(
                            doc,
                            ERROR,
                            "Нет разделителя в конце пункта.",
                            "Для простого перечисления используйте запятые, для сложного — точки с запятой." if want == "gost" else "Поставьте точку с запятой.",
                            paragraph=item,
                        )
                    )
        return self.limit(doc, issues)


@register
class AppendicesFormat(Rule):
    id = "extras.appendices"
    group = "extras"
    title = "Оформление приложений"
    description = "Приложение с новой страницы, обозначение «ПРИЛОЖЕНИЕ А» и далее по алфавиту."

    def check(self, doc, profile):
        found = []
        for paragraph in doc.paragraphs:
            if paragraph.on_title or paragraph.structural_kind != "appendix":
                continue
            found.append(paragraph)
        issues = []
        letters = []
        require_upper = str(profile.get("extras.appendix_case") or "upper") == "upper"
        require_page = bool(profile.get("extras.appendix_new_page"))
        for paragraph in found:
            raw = paragraph.text.strip()
            sample = letters_only(raw.upper() if paragraph.caps else raw)
            if require_upper and sample and sample != sample.upper():
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Обозначение приложения должно быть прописными буквами.",
                        "Напишите «ПРИЛОЖЕНИЕ А».",
                        paragraph=paragraph,
                    )
                )
            match = APPENDIX_LABEL.match(raw)
            letter = None
            if match:
                letter = match.group(1).upper()
                letters.append(letter)
            else:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "У приложения нет буквенного обозначения.",
                        "Добавьте букву: «ПРИЛОЖЕНИЕ А».",
                        paragraph=paragraph,
                    )
                )
            previous = doc.paragraph(paragraph.index - 1) if paragraph.index else None
            fresh = paragraph.page_break_before or bool(previous and (previous.has_internal_page_break or
                    (previous.section_index != paragraph.section_index and doc.sections[paragraph.section_index].new_page)))
            if require_page and paragraph.index > 0 and not fresh:
                issues.append(
                    self.issue(
                        doc,
                        WARNING,
                        "Не подтверждено начало приложения с новой страницы.",
                        "Поставьте разрыв страницы перед заголовком приложения.",
                        paragraph=paragraph,
                    )
                )
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ" if letters and letters[0].isascii() else APPENDIX_LETTERS
        for index, letter in enumerate(letters):
            expected = alphabet[index] if index < len(alphabet) else str(index + 1 - len(alphabet))
            if letter != expected:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Буква приложения «{letter}» нарушает порядок. Ожидалась «{expected}».",
                        "Соблюдайте порядок выбранного алфавита и исключения п. 6.17.4.",
                        paragraph=found[index],
                    )
                )
        return issues


@register
class FontBounds(Rule):
    id = "extras.font_bounds"
    group = "extras"
    title = "Границы кегля подписей и таблиц"
    description = "Размер шрифта в таблицах и подписях не выходит за минимум и максимум."

    def check(self, doc, profile):
        table_min = float(profile.get("extras.table_font_min_pt"))
        table_max = float(profile.get("extras.table_font_max_pt"))
        caption_min = float(profile.get("extras.caption_font_min_pt"))
        caption_max = float(profile.get("extras.caption_font_max_pt"))
        issues = []
        for table in doc.tables:
            if table.on_title:
                continue
            bad = [size for size in table.font_sizes if size < table_min - 0.2 or size > table_max + 0.2]
            if bad:
                shown = ", ".join(f"{size:.0f}" for size in bad)
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Кегль в таблице {shown} пт вне диапазона {table_min:.0f}–{table_max:.0f} пт.",
                        f"Оставьте в таблице кегль от {table_min:.0f} до {table_max:.0f} пт.",
                        table=table,
                    )
                )
        for paragraph in paragraphs(doc, {"caption_table", "caption_figure"}):
            size = paragraph.font_size_pt
            if size is None:
                continue
            if size < caption_min - 0.2 or size > caption_max + 0.2:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Кегль подписи {size:.0f} пт вне диапазона {caption_min:.0f}–{caption_max:.0f} пт.",
                        f"Поставьте подписи кегль от {caption_min:.0f} до {caption_max:.0f} пт.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)
