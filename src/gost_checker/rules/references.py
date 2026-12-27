"""Отсылки в тексте и оформление списка источников."""

from __future__ import annotations

import re
from collections import Counter
from gost_checker.textutil import with_number, near

from gost_checker.model.issue import ERROR, WARNING
from gost_checker.rules.base import Rule, register

_BRACKET = re.compile(r"\[([^\[\]]+)\]")
_RANGE = re.compile(r"^(\d+)\s*[-–—]\s*(\d+)$")
_AUTHOR_YEAR = re.compile(
    r"\(([А-ЯЁA-Z][^()]{0,80}?,\s*(?:19|20)\d{2}[a-zа-я]?)\)"
)
_ENTRY = re.compile(r"^(\d+)\s*[.)]?\s+(.*)$")
_SKIP_ROLES = {"title", "bibliography", "toc", "empty"}


def _expand(inner: str) -> list[int] | None:
    numbers = []
    inner = re.sub(r"[,;]\s*[сcСC]\.\s*\d+(?:\s*[-–—]\s*\d+)?$", "", inner)
    if len(inner) > 500:
        return None
    for part in re.split(r"\s*[,;]\s*", inner.strip()):
        if not part:
            continue
        if re.fullmatch(r"\d+", part):
            numbers.append(int(part))
            continue
        match = _RANGE.fullmatch(part)
        if not match:
            return None
        start, end = int(match.group(1)), int(match.group(2))
        if start <= 0 or end < start or end - start > 30:
            return None
        numbers.extend(range(start, end + 1))
    return numbers or None


def _entries(doc):
    found = []
    for paragraph in doc.paragraphs:
        if paragraph.role != "bibliography" or not paragraph.text.strip():
            continue
        match = _ENTRY.match(with_number(paragraph).strip())
        if match:
            found.append((int(match.group(1)), paragraph, match.group(2)))
        else:
            found.append((None, paragraph, paragraph.text.strip()))
    return found


def _citations(doc):
    """Список (абзац, вид, номера). Вид: bracket, author, super."""
    found = []
    for paragraph in doc.paragraphs:
        if paragraph.on_title or paragraph.role in _SKIP_ROLES:
            continue
        for match in _BRACKET.finditer(paragraph.text or ""):
            numbers = _expand(match.group(1))
            if numbers:
                found.append((paragraph, "bracket", numbers))
        for _match in _AUTHOR_YEAR.finditer(paragraph.text or ""):
            found.append((paragraph, "author", []))
        if paragraph.superscript_numbers and paragraph.role != "formula":
            numbers = []
            for raw in paragraph.superscript_numbers:
                if raw.isdigit():
                    numbers.append(int(raw))
            if numbers:
                found.append((paragraph, "super", numbers))
    return found


@register
class Citations(Rule):
    id = "references.citations"
    group = "references"
    title = "Отсылки на источники"
    description = "Если есть список, в тексте есть отсылки. Если есть отсылки, есть список."

    def check(self, doc, profile):
        entries = _entries(doc)
        cites = _citations(doc)
        has_heading = any(p.structural_kind == "bibliography" and not p.on_title for p in doc.paragraphs)
        issues = []
        if has_heading and not cites:
            issues.append(
                self.issue(
                    doc,
                    WARNING,
                    "Список источников есть, а отсылок на него в тексте нет.",
                    "Поставьте отсылки вида [1] там, где используете источник.",
                )
            )
        if (not has_heading and not profile.rule_on("structure.references")
                and any(k == "bracket" for _, k, _ in cites)):
            issues.append(
                self.issue(
                    doc,
                    ERROR,
                    "В тексте есть отсылки к источникам, а списка использованных источников нет.",
                    "Добавьте заголовок «Список использованных источников» и сами записи.",
                )
            )
        if has_heading and not entries:
            issues.append(
                self.issue(
                    doc,
                    WARNING,
                    "Заголовок списка есть, но нумерованных записей под ним нет.",
                    "Добавьте записи, каждая с номером.",
                )
            )
        return issues


@register
class ReferenceFormat(Rule):
    id = "references.format"
    group = "references"
    title = "Формат списка"
    description = "Упрощённый список или эвристика ГОСТ Р 7.0.100-2018."

    def check(self, doc, profile):
        mode = str(profile.get("references.mode"))
        issues = []
        for number, paragraph, text in _entries(doc):
            if mode == "simple":
                if number is None and not profile.rule_on("references.order"):
                    issues.append(
                        self.issue(
                            doc,
                            ERROR,
                            "Запись списка не начинается с номера.",
                            "Начните запись с номера: «1. Автор. Название…».",
                            paragraph=paragraph,
                        )
                    )
                continue
            problems = []
            if number is None:
                problems.append("нет номера")
            if not re.search(r"(?:19|20)\d{2}", text):
                problems.append("нет года")
            if not re.search(r"[—–]|//| / ", text):
                problems.append("нет тире или разделителя « / »")
            if problems:
                issues.append(
                    self.issue(
                        doc,
                        WARNING,
                        "Запись слабо похожа на ГОСТ Р 7.0.100-2018: " + ", ".join(problems) + ".",
                        "Проверьте автора, заглавие, тире, выходные данные и год. Это эвристика, не полная экспертиза записи.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)


@register
class ReferenceUniform(Rule):
    id = "references.uniform"
    group = "references"
    title = "Единообразие отсылок"
    description = "В тексте один преобладающий вид отсылок."

    def check(self, doc, profile):
        cites = _citations(doc)
        if len(cites) < 2:
            return []
        labels = {"bracket": "скобки [1]", "author": "автор и год", "super": "надстрочные цифры"}
        counts = Counter(kind for _p, kind, _n in cites)
        if len(counts) < 2:
            return []
        main, _times = counts.most_common(1)[0]
        issues = []
        for paragraph, kind, _numbers in cites:
            if kind == main:
                continue
            issues.append(
                self.issue(
                    doc,
                    WARNING,
                    f"Отсылка вида «{labels[kind]}» отличается от основного вида «{labels[main]}».",
                    f"Оставьте в тексте один вид отсылок: {labels[main]}.",
                    paragraph=paragraph,
                )
            )
        return self.limit(doc, issues)


@register
class ReferenceUnmatched(Rule):
    id = "references.unmatched"
    group = "references"
    title = "Сверка номеров"
    description = "Каждая отсылка ведёт к записи списка, у каждой записи есть отсылка."

    def check(self, doc, profile):
        cites = _citations(doc)
        if cites and all(kind == "author" for _p, kind, _n in cites):
            return []
        cited = set()
        for _paragraph, kind, numbers in cites:
            if kind == "bracket":
                cited.update(numbers)
        listed = {number for number, _p, _t in _entries(doc) if number is not None}
        issues = []
        if profile.get("references.flag_missing"):
            for number in sorted(cited - listed):
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"В тексте есть отсылка [{number}], а в списке такой записи нет.",
                        f"Добавьте источник {number} или исправьте номер отсылки.",
                    )
                )
        if profile.get("references.flag_unused"):
            for number in sorted(listed - cited):
                issues.append(
                    self.issue(
                        doc,
                        WARNING,
                        f"Источник [{number}] не упомянут в тексте.",
                        "Поставьте отсылку или уберите лишнюю запись.",
                    )
                )
        return self.limit(doc, issues, cap=20)


@register
class SourceOrder(Rule):
    id = "references.order"
    group = "references"
    title = "Порядок ссылок и нумерация источников"
    description = "Пп. 6.9 и 6.16. Номера с точкой в порядке первого упоминания."

    def check(self, doc, profile):
        issues = []
        for index, (num, p, _) in enumerate(_entries(doc), 1):
            if num != index or not re.match(r"^\d+\.\s+\S", with_number(p).strip()):
                issues.append(self.issue(doc, ERROR, f"Нарушена нумерация списка. Ожидается «{index}.».",
                                         "Используйте сквозную нумерацию с точкой.", paragraph=p))
            if not p.has_numbering and not near(p.first_indent_cm or 0, profile.get("font.first_indent_cm"), profile.get("font.indent_tolerance_cm")):
                issues.append(self.issue(doc, ERROR, "У записи неверный абзацный отступ.",
                                         "Примените отступ основного текста.", paragraph=p))
        seen = set()
        for p, kind, nums in _citations(doc):
            if kind == "author":
                issues.append(self.issue(doc, WARNING, "Возможная ссылка по автору и году.",
                                         "Для отсылки к источнику используйте номер в квадратных скобках.", paragraph=p))
            if kind != "bracket":
                continue
            for n in nums:
                if n not in seen:
                    if n != len(seen) + 1:
                        issues.append(self.issue(doc, WARNING, f"Первое упоминание [{n}] идёт вне порядка.",
                                                 "Сверьте порядок отсылок со списком источников и нумерацией по разделам.", paragraph=p))
                    seen.add(n)
        return issues
