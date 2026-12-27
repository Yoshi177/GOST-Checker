"""Обязательные структурные элементы отчёта."""

import re

from gost_checker.model.issue import ERROR, WARNING
from gost_checker.rules.base import Rule, register
from gost_checker.textutil import split_heading, with_number


def _has(doc, kind: str) -> bool:
    return any(p.structural_kind == kind and not p.on_title for p in doc.paragraphs)


class _Presence(Rule):
    kind = ""
    label = ""

    def check(self, doc, profile):
        if _has(doc, self.kind):
            return []
        return [
            self.issue(
                doc,
                ERROR,
                f"Нет структурного элемента «{self.label}».",
                f"Добавьте заголовок «{self.label}».",
            )
        ]


@register
class Abstract(_Presence):
    id = "structure.abstract"
    group = "structure"
    title = "Реферат"
    kind = "abstract"
    label = "Реферат"
    description = "В документе есть заголовок «Реферат»."


@register
class Toc(_Presence):
    id = "structure.toc"
    group = "structure"
    title = "Содержание"
    kind = "toc"
    label = "Содержание"
    description = "П. 5.4.3. До 10 страниц включительно содержание необязательно."

    def check(self, doc, profile):
        pages = profile.get("structure.pages")
        if _has(doc, self.kind) or 0 < pages <= 10:
            return []
        if not pages:
            return [self.issue(doc, WARNING, "Содержание не найдено. Точное число страниц неизвестно.",
                               "Если в отчёте больше 10 страниц, добавьте содержание. Укажите объём в настройках структуры.")]
        return super().check(doc, profile)


@register
class Introduction(_Presence):
    id = "structure.introduction"
    group = "structure"
    title = "Введение"
    kind = "introduction"
    label = "Введение"
    description = "В документе есть введение."


@register
class Conclusion(_Presence):
    id = "structure.conclusion"
    group = "structure"
    title = "Заключение"
    kind = "conclusion"
    label = "Заключение"
    description = "В документе есть заключение."


@register
class ReferencesSection(_Presence):
    id = "structure.references"
    group = "structure"
    title = "Список источников"
    kind = "bibliography"
    label = "Список использованных источников"
    description = "П. 5.10. Список требуется при использовании источников."

    def check(self, doc, profile):
        if profile.get("structure.require_references"):
            return super().check(doc, profile)
        from gost_checker.rules.references import _citations
        if not _has(doc, self.kind) and any(kind == "bracket" for _, kind, _ in _citations(doc)):
            return super().check(doc, profile)
        return []


@register
class MainPart(Rule):
    id = "structure.main"
    group = "structure"
    title = "Основная часть"
    description = "Есть хотя бы один нумерованный раздел основной части."

    def check(self, doc, profile):
        for paragraph in doc.paragraphs:
            if paragraph.on_title or paragraph.role != "heading" or paragraph.structural_kind:
                continue
            source = with_number(paragraph) if profile.get("headings.accept_style_numbering") else paragraph.text
            number, _dot, _title = split_heading(source)
            if number and "." not in number and not paragraph.appendix:
                return []
        return [
            self.issue(
                doc,
                ERROR,
                "Нет нумерованного раздела основной части.",
                "Добавьте раздел с номером, например «1 Общие положения».",
            )
        ]


@register
class AppendicesPresence(Rule):
    id = "structure.appendices"
    group = "structure"
    title = "Приложения"
    description = "Приложения обязательны только если это включено в профиле. Иначе проверяется отсылка без заголовка."

    def check(self, doc, profile):
        present = _has(doc, "appendix")
        if profile.get("structure.require_appendices") and not present:
            return [
                self.issue(
                    doc,
                    ERROR,
                    "В профиле приложения обязательны, но заголовка «Приложение» нет.",
                    "Добавьте приложение с новой страницы: «ПРИЛОЖЕНИЕ А».",
                )
            ]
        if present:
            return []
        mentioned = False
        for paragraph in doc.paragraphs:
            if paragraph.on_title or paragraph.role == "heading":
                continue
            if re.search(r"(?i:приложени[еяюи])\s+[А-ЯЁA-Z]\b", paragraph.text or ""):
                mentioned = True
                break
        if mentioned:
            return [
                self.issue(
                    doc,
                    WARNING,
                    "Текст ссылается на приложение, но заголовка «Приложение» нет.",
                    "Добавьте приложение или уберите отсылку.",
                )
            ]
        return []
