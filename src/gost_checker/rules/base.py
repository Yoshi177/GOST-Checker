"""База правил.

Чтобы добавить проверку:

1. Создайте класс в подходящем модуле `rules/` (или в новом файле).
2. Укажите `id`, `group` и `title`. `id` должен совпадать со строкой
   в `GROUPS` файла `model/profile.py`, иначе у правила не будет флажка.
3. Повесьте декоратор `@register`.
4. Если файл новый, импортируйте его в `load_rules` ниже.
5. В `check` верните список `Issue`. Параметры читайте через `profile.get`.
   Абзацы титула пропускайте: у них `on_title` уже True.
"""

from __future__ import annotations

from gost_checker.model.document import FigureInfo, ParagraphInfo, ParsedDocument, SectionInfo, TableInfo
from gost_checker.model.issue import ERROR, Issue, WARNING
from gost_checker.model.profile import Profile
from gost_checker.textutil import TABLE_CAPTION, snippet

REGISTRY: list[type] = []

# Не приписываем ГОСТу дополнительные ограничения пользовательских профилей.
CLAUSES = {
    "title.details": "5.1, 6.10", "page.size": "6.1.1, 6.17.5", "page.margins": "6.1.1",
    **{f"font.{key}": "6.1.1" for key in ("name", "size", "emphasis", "line_spacing", "first_indent")},
    **{f"page_numbers.{key}": "6.3" for key in ("footer", "position", "format", "title", "continuous", "alternate")},
    **{f"headings.{key}": "6.2" for key in ("section_format", "subsection_format", "layout", "hyphenation", "period")},
    "headings.sequence": "6.4", "headings.numbering": "6.4", "structure.abstract": "5.3",
    "structure.toc": "5.4.3", "structure.main": "5.8", "structure.introduction": "5.7",
    "structure.conclusion": "5.9", "structure.order": "4, 6.2", "structure.summary": "5.3, 6.12",
    "structure.references": "5.10", "structure.appendices": "5.11", "structure.contents": "5.4, 6.13",
    "structure.glossary": "5.5–5.6, 6.14–6.15", "structure.performers": "5.2, 6.11",
    "extras.notes": "6.7", "extras.lists": "6.4.6", "extras.appendices": "6.17",
    "extras.appendix_links": "6.17", "references.order": "6.16", "references.unmatched": "6.9",
    "references.citations": "5.10, 6.9", "tables.details": "6.6", "tables.links": "6.6.1–6.6.2",
    "tables.numbering": "6.6.4", "tables.alignment": "6.6.3", "tables.caption": "6.6.3",
    "tables.period": "6.6.3", "figures.caption": "6.5.7–6.5.8", "figures.links": "6.5.1",
    "figures.numbering": "6.5.4–6.5.6", "figures.alignment": "6.5.7", "formulas.number": "6.8.3–6.8.5",
    "formulas.where": "6.8.2", "formulas.layout": "6.8",
}


def register(cls):
    REGISTRY.append(cls)
    return cls


def _table_place(table: TableInfo) -> int | None:
    """Абзац, который стоит подсветить вместе с таблицей.

    Ближний непустой абзац сверху парсер считает подписью всегда.
    Если это не «Таблица N», берём абзац сразу под таблицей.
    """

    above = (table.caption_text or "").strip() if table.caption_is_above else ""
    if above and TABLE_CAPTION.match(above):
        return table.caption_index
    if table.following_index is not None:
        return table.following_index
    if table.caption_index is not None:
        return table.caption_index
    if table.anchor_index >= 0:
        return table.anchor_index
    return None


class Rule:
    id = ""
    group = ""
    title = ""
    description = ""

    def check(self, doc: ParsedDocument, profile: Profile) -> list[Issue]:
        return []

    def issue(
        self,
        doc: ParsedDocument,
        severity: str,
        message: str,
        recommendation: str,
        paragraph: ParagraphInfo | None = None,
        section: SectionInfo | None = None,
        table: TableInfo | None = None,
        figure: FigureInfo | None = None,
    ) -> Issue:
        page = None
        text = ""
        bits: list[str] = []
        index = paragraph.index if paragraph is not None else None
        table_index = table.index if table is not None else None
        section_index = section.index if section is not None else None
        if index is None and table is not None:
            index = _table_place(table)
        if index is None and figure is not None:
            index = figure.caption_index if figure.caption_index is not None else figure.anchor_index
        if paragraph is not None:
            page = paragraph.estimated_page
            text = snippet(paragraph.text)
            if paragraph.parent_heading:
                bits.append(paragraph.parent_heading[:80])
        elif table is not None:
            page = table.estimated_page
            source = table.caption_text or (table.cell_texts[0] if table.cell_texts else "")
            text = snippet(source)
            bits.append(f"таблица {table.index + 1}")
        elif figure is not None:
            page = figure.estimated_page
            text = snippet(figure.caption_text)
            bits.append(f"рисунок {figure.index + 1}")
        if section is not None:
            bits.append(f"секция {section.index + 1}")
            if page is None:
                for item in doc.paragraphs:
                    if item.section_index == section.index:
                        page = item.estimated_page
                        break
        if page:
            bits.insert(0, f"стр. ~{page}")
        if index is not None:
            bits.insert(1 if page else 0, f"абзац {index + 1}")
        return Issue(
            file=doc.filename,
            rule_id=self.id,
            rule_title=f"{self.title} · {CLAUSES[self.id]}" if self.id in CLAUSES else self.title,
            group=self.group,
            severity=severity,
            message=message,
            recommendation=recommendation,
            location=", ".join(bits),
            paragraph_index=index,
            table_index=table_index,
            section_index=section_index,
            snippet=text,
            estimated_page=page,
        )

    def limit(self, doc: ParsedDocument, issues: list[Issue], cap: int = 15) -> list[Issue]:
        if len(issues) <= cap:
            return issues
        extra = len(issues) - cap
        trimmed = issues[:cap]
        trimmed.append(
            self.issue(
                doc,
                WARNING,
                f"И ещё {extra} замечаний правила «{self.title}». После правок проверьте документ снова.",
                "Исправьте однотипные места разом, затем повторите проверку.",
            )
        )
        return trimmed


def paragraphs(doc: ParsedDocument, roles: set[str]):
    for paragraph in doc.paragraphs:
        if paragraph.on_title or paragraph.role not in roles:
            continue
        if not paragraph.text.strip():
            continue
        yield paragraph


def load_rules() -> list[Rule]:
    """Импорт модулей регистрирует классы. Повторный вызов не дублирует их."""
    from gost_checker.rules import (  # noqa: F401
        report_sections,
        objects,
        extras,
        figures,
        font_paragraph,
        formulas,
        headings,
        page,
        page_numbers,
        references,
        structure,
        tables,
    )

    return [cls() for cls in REGISTRY]


__all__ = ["ERROR", "WARNING", "Rule", "load_rules", "paragraphs", "register"]
