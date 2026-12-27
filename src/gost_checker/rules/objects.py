"""Нумерация объектов, ссылки, таблицы, формулы, приложения и примечания."""

import re
from collections import Counter

from gost_checker.rules.base import ERROR, WARNING, Rule, register
from gost_checker.textutil import APPENDIX_LABEL, FIGURE_CAPTION, OBJECT_NUMBER, TABLE_CAPTION, near, with_number

_CONT = re.compile(rf"продолжение\s+таблицы\s+({OBJECT_NUMBER})$", re.I)
_PATTERNS = {
    "tables": re.compile(rf"\bтаблиц(?:а|ы|е|у|ей|ах|ам|ами)\s+({OBJECT_NUMBER})(?!\w|\.\d)", re.I),
    "figures": re.compile(rf"\bрисун(?:ок|ка|ку|ке|ком|ки|ков|ках|ками)\s+({OBJECT_NUMBER})(?!\w|\.\d)", re.I),
    "appendix": re.compile(r"\bприложени(?:е|я|и|ю|ем|ях|ям)\s+([А-ЯЁA-Z]|\d+)\b", re.I),
}
_LABEL = {"tables": "таблицу", "figures": "рисунок", "appendix": "приложение"}


def _objects(doc, kind):
    """Номер, абзац для контекста и объект для подсветки."""
    if kind == "appendix":
        for p in doc.paragraphs:
            if p.structural_kind == "appendix" and (match := APPENDIX_LABEL.match(p.text.strip())):
                yield match[1].upper(), p, {"paragraph": p}
        return
    for obj in getattr(doc, kind):
        if obj.on_title:
            continue
        if kind == "tables":
            if obj.glossary or _CONT.match(obj.caption_text):
                continue
            match = TABLE_CAPTION.match(obj.caption_text)
            p, target = doc.paragraph(obj.caption_index), {"table": obj}
        elif kind == "figures":
            match = FIGURE_CAPTION.match(obj.caption_text)
            p, target = doc.paragraph(obj.anchor_index), {"figure": obj}
        else:
            match = re.search(rf"\(\s*({OBJECT_NUMBER})\s*\)\s*$", obj.text)
            p = doc.paragraph(obj.paragraph_index)
            target = {"paragraph": p}
        if match and p:
            yield match[1], p, target


def number_issues(rule, doc, profile, kind):
    mode = profile.get(kind + ".numbering_mode")
    issues = []
    counts = Counter()
    for number, p, target in _objects(doc, kind):
        if p.appendix:
            prefix = p.appendix
        else:
            if mode == "auto":
                mode = "by_section" if re.match(r"^\d+\.", number) else "continuous"
            prefix = p.chapter if mode == "by_section" else ""
            if mode == "by_section" and not prefix:
                issues.append(rule.issue(doc, WARNING, "Не определён номер раздела для нумерации объекта.",
                                         "Проверьте заголовок раздела и номер объекта.", **target))
                prefix = number.partition(".")[0] if "." in number else ""
        counts[prefix] += 1
        expected = (prefix + "." if prefix else "") + str(counts[prefix])
        if number != expected:
            issues.append(rule.issue(doc, ERROR, f"Найден номер «{number}», ожидается «{expected}».",
                                     "Сверьте последовательность, номер раздела и обозначение приложения.", **target))
    return issues


class _Links(Rule):
    def check(self, doc, profile):
        kind = self.kind
        refs = {}
        for p in doc.paragraphs:
            if p.on_title or p.role not in {"body", "list_item", "appendix_item"} or p.region == "abstract":
                continue
            if _CONT.match(p.text.strip()):
                continue
            for match in _PATTERNS[kind].finditer(p.text):
                refs.setdefault(match[1].upper(), p)
        objects = list(_objects(doc, kind))
        numbers = {n.upper() for n, _, _ in objects}
        issues = []
        last = -1
        for number, p, target in objects:
            ref = refs.get(number.upper())
            if not ref:
                issues.append(self.issue(doc, WARNING, f"Не найдена ссылка на {_LABEL[kind]} {number}.",
                                         "Дайте в тексте ссылку с полным названием объекта и номером.", **target))
            elif kind == "appendix":
                if ref.index < last:
                    issues.append(self.issue(doc, ERROR, "Порядок приложений расходится с порядком ссылок.",
                                             "Расположите приложения в порядке первого упоминания.", **target))
                last = ref.index
            elif ref.index > p.index or p.estimated_page > ref.estimated_page + 1:
                issues.append(self.issue(doc, WARNING, "Проверьте расположение относительно первой ссылки.",
                                         "Разместите объект после первого упоминания или на следующей странице.", **target))
        for number, p in refs.items():
            if number not in numbers:
                issues.append(self.issue(doc, WARNING, f"Ссылка на {_LABEL[kind]} {number} не сопоставлена с объектом.",
                                         "Сверьте обозначение и подпись объекта.", paragraph=p))
        return issues


@register
class TableLinks(_Links):
    id = "tables.links"
    group = kind = "tables"
    title = "Ссылки на таблицы"
    description = "Пп. 6.6.1–6.6.2. Сверка подписей с упоминаниями в тексте."


@register
class FigureLinks(_Links):
    id = "figures.links"
    group = kind = "figures"
    title = "Ссылки на рисунки"
    description = "П. 6.5.1. Сверка подписей с упоминаниями в тексте."


@register
class AppendixLinks(_Links):
    id = "extras.appendix_links"
    group = "extras"
    kind = "appendix"
    title = "Ссылки и заголовки приложений"
    description = "П. 6.17. Порядок ссылок, отдельная строка названия и её оформление."

    def check(self, doc, profile):
        issues = super().check(doc, profile)
        for _, p, _ in _objects(doc, self.kind):
            title = next((v for v in doc.paragraphs[p.index+1:] if v.text.strip()), None)
            if not APPENDIX_LABEL.fullmatch(p.text.strip()) or not title or title.role != "appendix_title":
                issues.append(self.issue(doc, ERROR, "Не найдено отдельное название приложения.",
                                         "Под обозначением приложения поместите заголовок отдельной строкой.", paragraph=p))
            elif (title.alignment != "center" or title.bold is not True or title.text.strip().endswith(".")
                  or (title.text.strip()[0].islower() and not title.caps)):
                issues.append(self.issue(doc, ERROR, "Нарушено оформление заголовка приложения.",
                                         "Выровняйте по центру, наберите полужирным с прописной буквы без точки.", paragraph=title))
        return issues


@register
class TableDetails(Rule):
    id = "tables.details"
    group = "tables"
    title = "Название, продолжения и заголовки граф"
    description = "Пп. 6.6.3–6.6.6. Отступ, тире, регистр, заголовки и диагональные линии."

    def check(self, doc, profile):
        issues = []
        previous = None
        for t in doc.tables:
            if t.on_title or t.glossary:
                continue
            p = doc.paragraph(t.caption_index)
            match = TABLE_CAPTION.match(t.caption_text)
            continuation = _CONT.match(t.caption_text)
            if continuation:
                if continuation[1] != previous or t.alignment not in (None, "left"):
                    issues.append(self.issue(doc, ERROR, "Неверно оформлено продолжение таблицы.",
                                             "Повторите номер предыдущей таблицы слева без названия.", table=t))
                continue
            previous = match[1] if match else None
            if match and p:
                title = match[2].strip()
                if not near(p.first_indent_cm or 0, 0, profile.get("font.indent_tolerance_cm")):
                    issues.append(self.issue(doc, ERROR, "У подписи таблицы есть абзацный отступ.",
                                             "Установите отступ первой строки 0 см.", table=t))
                if (title and (title[0].islower() or not re.search(r"\s+[—–-]\s+", t.caption_text))) or t.caption_text.endswith(("—", "–", "-")):
                    issues.append(self.issue(doc, ERROR, "Неверный разделитель или регистр названия таблицы.",
                                             "После номера поставьте тире и начните название с прописной буквы.", table=t))
            if t.diagonal:
                issues.append(self.issue(doc, ERROR, "Обнаружена диагональная граница в таблице.",
                                         "Не разделяйте заголовки диагональными линиями.", table=t))
            if t.grid:
                bad = [str(i+1) for i, text in enumerate(t.grid[0]) if text.strip() and (
                    text.strip()[0].islower() or text.strip().endswith(".") or
                    (i < len(t.header_alignments) and t.header_alignments[i] != "center"))]
                if bad:
                    issues.append(self.issue(doc, WARNING, "Проверьте заголовки граф " + ", ".join(bad) + ".",
                                             "Заголовки граф выравнивают по центру и начинают с прописной буквы без точки в конце.", table=t))
        return issues


@register
class FormulaLayout(Rule):
    id = "formulas.layout"
    group = "formulas"
    title = "Размещение формул и отсылки"
    description = "П. 6.8. Центрирование, свободные строки, круглые скобки в отсылках."

    def check(self, doc, profile):
        issues = []
        numbers = {n for n, _, _ in _objects(doc, "formulas")}
        for f in doc.formulas:
            if f.on_title:
                continue
            p = doc.paragraph(f.paragraph_index)
            if p.alignment != "center" and not (p.has_tab and p.center_tab):
                issues.append(self.issue(doc, WARNING, "Не подтверждено центрирование формулы.",
                                         "Сверьте выравнивание самой формулы и положение номера справа.", paragraph=p))
            before, after = doc.paragraph(p.index-1), doc.paragraph(p.index+1)
            line = p.font_size_pt or profile.get("font.size_pt")
            if ((before and before.role != "empty" and max(before.space_after_pt or 0, p.space_before_pt or 0) < line) or
                (after and after.role != "empty" and max(after.space_before_pt or 0, p.space_after_pt or 0) < line)):
                issues.append(self.issue(doc, WARNING, "Не подтверждены свободные строки вокруг формулы.",
                                         "Оставьте не менее одной свободной строки сверху и снизу.", paragraph=p))
        for p in doc.paragraphs:
            if p.role not in {"body", "list_item"}:
                continue
            for m in re.finditer(rf"\bформул[аеуы]\s+(\(?)({OBJECT_NUMBER})(\)?)", p.text, re.I):
                if not m[1] or not m[3] or m[2] not in numbers:
                    issues.append(self.issue(doc, WARNING, "Не удалось подтвердить ссылку на формулу.",
                                             "Проверьте номер формулы и круглые скобки.", paragraph=p))
        return issues


@register
class Notes(Rule):
    id = "extras.notes"
    group = "extras"
    title = "Примечания и знаки сносок"
    description = "П. 6.7. Отступ, разделитель, регистр и пробел перед сноской."

    def check(self, doc, profile):
        issues = []
        for p in doc.paragraphs:
            if p.on_title:
                continue
            if p.footnote_gap:
                issues.append(self.issue(doc, ERROR, "Пробел перед знаком сноски.",
                                         "Поставьте знак сразу после поясняемого текста.", paragraph=p))
            raw = p.text.strip()
            if p.role not in {"body", "heading"} or not re.match(r"^примечани[ея](?:$|\s*[:.\d–—-])", raw, re.I):
                continue
            if p.underlined or not near(p.first_indent_cm or 0, profile.get("font.first_indent_cm"), profile.get("font.indent_tolerance_cm")):
                issues.append(self.issue(doc, ERROR, "Неверное оформление примечания.",
                                         "Начните с абзацного отступа и снимите подчёркивание.", paragraph=p))
            if raw == "Примечания":
                count = 0
                for item in doc.paragraphs[p.index+1:]:
                    match = re.match(r"^(\d+)(\.?)\s+", with_number(item).strip())
                    if not match:
                        break
                    count += 1
                    if match[1] != str(count) or match[2]:
                        issues.append(self.issue(doc, ERROR, "Нарушена нумерация примечаний.",
                                                 "Используйте последовательные номера без точки.", paragraph=item))
                if count < 2:
                    issues.append(self.issue(doc, WARNING, "Не распознано несколько примечаний.",
                                             "Одиночное примечание оформите через тире без номера.", paragraph=p))
            elif not re.match(r"^Примечание\s+[–—-]\s+[А-ЯЁA-Z0-9]", raw):
                issues.append(self.issue(doc, ERROR, "Неверная запись примечания.",
                                         "Используйте форму «Примечание — Текст» без номера.", paragraph=p))
        return issues
