"""Структура отчёта и специальные требования разделов 4–6 ГОСТ 7.32."""

import re
from collections import Counter

from gost_checker.rules.base import ERROR, WARNING, Rule, register
from gost_checker.textutil import near, with_number, normalize


NAMES = {
    "performers": "СПИСОК ИСПОЛНИТЕЛЕЙ", "abstract": "РЕФЕРАТ", "toc": "СОДЕРЖАНИЕ",
    "definitions": "ТЕРМИНЫ И ОПРЕДЕЛЕНИЯ", "abbreviations": "ПЕРЕЧЕНЬ СОКРАЩЕНИЙ И ОБОЗНАЧЕНИЙ",
    "combined": "ОПРЕДЕЛЕНИЯ, ОБОЗНАЧЕНИЯ И СОКРАЩЕНИЯ", "introduction": "ВВЕДЕНИЕ",
    "main": "Основная часть", "conclusion": "ЗАКЛЮЧЕНИЕ",
    "bibliography": "СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ", "appendix": "ПРИЛОЖЕНИЕ",
}


def _lines(doc, kind):
    return [p for p in doc.paragraphs if p.region == kind and p.role != "heading" and p.text.strip()]


def _heading(doc, kind):
    return next((p for p in doc.paragraphs if p.structural_kind == kind), None)


@register
class TitleDetails(Rule):
    id = "title.details"
    group = "title"
    title = "Реквизиты титула"
    description = "Пп. 5.1 и 6.10. Поиск реквизитов отдельно от общих проверок оформления."

    def check(self, doc, profile):
        if not doc.title_cut:
            return [self.issue(doc, WARNING, "Не удалось выделить титульный лист.",
                               "Проверьте реквизиты вручную и способ определения титула в профиле.")]
        text = " ".join([p.text for p in doc.paragraphs if p.on_title] +
                        [t for table in doc.tables if table.on_title for t in table.cell_texts])
        text = " ".join(text.lower().replace("ё", "е").split())
        fields = {
            "индекс УДК": r"удк\s*[\d(]", "регистрационные номера": r"рег(?:истр|\.)|егису|икрбс",
            "гриф утверждения": "утверждаю", "вид документа": r"отчет\s+о\s+(?:нир|научно)",
            "вид отчёта": "заключительн|промежуточн", "руководитель": "руководител",
            "год": r"\b(?:19|20)\d\d\b",
        }
        missing = [key for key, pattern in fields.items() if not re.search(pattern, text)]
        if not missing:
            return []
        return [self.issue(doc, WARNING, "На титуле не распознаны " + ", ".join(missing) + ".",
                           "Сверьте реквизиты и их размещение по пп. 5.1 и 6.10. Текст в изображениях не читается.")]


@register
class Performers(Rule):
    id = "structure.performers"
    group = "structure"
    title = "Список исполнителей"
    description = "Пп. 5.2 и 6.11. При одном исполнителе сведения размещают на титуле."

    def check(self, doc, profile):
        count = profile.get("structure.authors")
        heading = _heading(doc, "performers")
        if count == 1 and heading:
            return [self.issue(doc, ERROR, "Для одного исполнителя оформлен отдельный список.",
                               "Укажите сведения об исполнителе на титуле.", paragraph=heading)]
        if count != 1 and not heading:
            return [self.issue(doc, ERROR if count > 1 else WARNING, "Список исполнителей не найден.",
                               "При нескольких исполнителях добавьте список. Укажите число исполнителей в настройках структуры.")]
        if heading:
            rows = _lines(doc, "performers")
            if not any(re.search(r"\([^)]*\d", p.text) for p in rows) and not any(
                t.position > heading.index and doc.paragraph(t.position-1).region == "performers" for t in doc.tables
            ):
                return [self.issue(doc, WARNING, "Не распознаны номера разделов возле фамилий исполнителей.",
                                   "Укажите в скобках разделы, в подготовке которых участвовал каждый исполнитель.", paragraph=heading)]
        return []


@register
class Order(Rule):
    id = "structure.order"
    group = "structure"
    title = "Названия и порядок структурных элементов"
    description = "Раздел 4, п. 6.2. Порядок, дубли, пустые элементы и наименования."

    def check(self, doc, profile):
        issues = []
        last = -1
        counts = Counter()
        content = {p.region for p in doc.paragraphs if p.role not in {"heading", "empty"}}
        content.update(doc.paragraph(t.position - 1).region for t in doc.tables if t.position)
        for p in doc.paragraphs:
            if p.role != "heading":
                continue
            kind = p.structural_kind or "main"
            position = list(NAMES).index(kind)
            counts[kind] += 1
            if position < last or (counts[kind] > 1 and kind not in {"main", "appendix"}):
                issues.append(self.issue(doc, ERROR, "Нарушен порядок элементов или повторяется заголовок.",
                                         "Сверьте последовательность с разделом 4 ГОСТ.", paragraph=p))
            last = position
            if kind not in {"main", "appendix"}:
                if normalize(p.text) != normalize(NAMES[kind]):
                    issues.append(self.issue(doc, ERROR, "Нестандартное название элемента.",
                                             f"Используйте заголовок «{NAMES[kind]}».", paragraph=p))
                if kind not in content:
                    issues.append(self.issue(doc, ERROR, "Под заголовком не найдено содержимое.",
                                             "Добавьте текст элемента и проверьте стили абзацев.", paragraph=p))
        return issues


@register
class Summary(Rule):
    id = "structure.summary"
    group = "structure"
    title = "Состав реферата и ключевые слова"
    description = "Пп. 5.3 и 6.12. Сведения об объёме, ключевые слова и текст реферата."

    def check(self, doc, profile):
        heading = _heading(doc, "abstract")
        if not heading:
            return []
        rows = _lines(doc, "abstract")
        issues = []
        if len(rows) < 3:
            issues.append(self.issue(doc, ERROR, "Не найдены все три части реферата.",
                                     "Разместите сведения об объёме, ключевые слова и текст отдельными абзацами.", paragraph=heading))
        if rows:
            text = rows[0].text.lower()
            if not re.search(r"\d+\s*(?:с\.|стр|страниц)", text) or "," not in text:
                issues.append(self.issue(doc, ERROR, "Не распознана строка сведений об объёме.",
                                         "Укажите число страниц, книг, иллюстраций, таблиц, источников и приложений через запятые.", paragraph=rows[0]))
            for label, pattern, count in [
                ("таблиц", r"табл", sum(not t.on_title and not t.glossary and not t.caption_text.lower().startswith("продолжение") for t in doc.tables)),
                ("рисунков", r"рис|ил", sum(not f.on_title for f in doc.figures)),
                ("приложений", r"прил", sum(p.structural_kind == "appendix" for p in doc.paragraphs)),
                ("источников", r"источ|ист\.", len(_lines(doc, "bibliography"))),
            ]:
                value = re.search(r"(\d{1,8})\s*(?:" + pattern + ")", text)
                if (value and int(value[1]) != count) or (not value and count):
                    issues.append(self.issue(doc, WARNING, f"Сверьте количество {label} в реферате. Распознано {count}.",
                                             "Сравните строку объёма с фактическим составом отчёта.", paragraph=rows[0]))
        if len(rows) > 1:
            p = rows[1]
            raw = p.text.strip()
            keys = [x.strip() for x in raw.split(",")]
            low, high = profile.get("structure.keywords_min"), profile.get("structure.keywords_max")
            if not low <= len(keys) <= high or not all(keys):
                issues.append(self.issue(doc, ERROR, f"Требуется от {low} до {high} ключевых слов или словосочетаний.",
                                         "Разделите ключевые слова запятыми без пустых позиций.", paragraph=p))
            if ((not p.caps and raw != raw.upper()) or raw.endswith(".") or any(c in raw for c in ";\n\u00ad")
                or not near(p.first_indent_cm or 0, 0, profile.get("font.indent_tolerance_cm"))):
                issues.append(self.issue(doc, ERROR, "Нарушено оформление ключевых слов.",
                                         "Наберите прописными через запятые без абзацного отступа, переносов и точки в конце.", paragraph=p))
        if rows and rows[-1].estimated_page != heading.estimated_page:
            issues.append(self.issue(doc, WARNING, "Реферат может занимать более одной страницы.",
                                     "Сверьте объём в Word. Ориентир для текста реферата — 850 знаков.", paragraph=heading))
        return issues


@register
class Contents(Rule):
    id = "structure.contents"
    group = "structure"
    title = "Записи содержания и сверка заголовков"
    description = "Пп. 5.4 и 6.13. Номера страниц, отточия, заголовки и приложения."

    def check(self, doc, profile):
        heading = _heading(doc, "toc")
        if not heading:
            return []
        rows = _lines(doc, "toc")
        issues = []
        titles = set()
        for p in rows:
            raw = p.text.strip()
            parts = re.search(r"(?:\.{2,}|…+|\t+|\s+)\s*(\d+)$", raw)
            if not parts or not re.search(r"[1-9]", parts[1]):
                issues.append(self.issue(doc, ERROR, "Нет номера страницы в конце записи.",
                                         "Обновите содержание и номера страниц в Word.", paragraph=p))
            elif not (re.search(r"(?:\.{2,}|…+)\s*\d+$", raw) or (p.dot_tab and "\t" in raw)):
                issues.append(self.issue(doc, WARNING, "Не подтверждено отточие до номера страницы.",
                                         "Настройте правую табуляцию с точечным заполнителем.", paragraph=p))
            if p.alignment not in (None, "left") or "\n" in raw:
                issues.append(self.issue(doc, ERROR, "Неверное оформление записи содержания.",
                                         "Каждую запись поместите в отдельный абзац с выравниванием слева.", paragraph=p))
            titles.add(" ".join((raw[:parts.start()] if parts else raw).rstrip(".… ").lower().split()))
        for p in doc.paragraphs[heading.index+1:]:
            if p.role != "heading" or p.region not in {"introduction", "main", "conclusion", "bibliography", "appendix"}:
                continue
            title = " ".join(with_number(p).lower().split())
            found = title in titles
            if p.structural_kind == "appendix":
                found = any(t.startswith(title + " ") or t == title for t in titles)
            if not found:
                issues.append(self.issue(doc, WARNING, "Заголовок не найден в содержании в таком виде.",
                                         "Обновите содержание и сверьте название, номер и страницу.", paragraph=p))
        return issues


@register
class Glossary(Rule):
    id = "structure.glossary"
    group = "structure"
    title = "Термины и сокращения"
    description = "Пп. 5.5, 5.6, 6.14, 6.15. Вводная фраза, порядок и оформление расшифровок."

    def check(self, doc, profile):
        issues = []
        for kind, phrase in (("definitions", "термины с соответствующими определениями"),
                             ("abbreviations", "сокращения и обозначения"), ("combined", "")):
            rows = _lines(doc, kind)
            if not rows:
                continue
            if phrase:
                if not normalize(rows[0].text).startswith("в настоящем отчете о нир применяют следующие " + phrase):
                    issues.append(self.issue(doc, ERROR, "Не распознана вводная фраза перечня.",
                                             f"Начните со слов «В настоящем отчёте о НИР применяют следующие {phrase}».", paragraph=rows[0]))
                else:
                    rows = rows[1:]
            previous = ""
            for p in rows:
                raw = p.text.strip()
                pair = re.split(r"\s+[—–-]\s+", raw, maxsplit=1)
                name = normalize(pair[0])
                if len(pair) != 2 or raw[-1] in ".,;:" or abs(p.first_indent_cm or 0) > profile.get("font.indent_tolerance_cm"):
                    issues.append(self.issue(doc, ERROR, "Нарушен формат записи перечня.",
                                             "Уберите отступ и конечный знак, отделите расшифровку тире.", paragraph=p))
                if previous > name:
                    issues.append(self.issue(doc, WARNING, "Возможное нарушение алфавитного порядка.",
                                             "Сверьте порядок терминов или обозначений.", paragraph=p))
                previous = name
        return issues
