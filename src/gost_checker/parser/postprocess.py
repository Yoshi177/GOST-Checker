"""После разбора: оценка страницы, пропуск титула, роли абзацев.

Номер страницы в DOCX не хранится. Оценка нужна только как подсказка
в отчёте и помечена знаком «~».
"""

from __future__ import annotations

import re

from gost_checker.model.document import ParsedDocument
from gost_checker.model.profile import Profile
from gost_checker.textutil import (
    APPENDIX_LABEL,
    split_heading,
    with_number,
    FIGURE_CAPTION,
    HEADING_STYLE,
    LIST_PREFIX,
    TABLE_CAPTION,
    is_toc_entry,
    letters_only,
    structural_kind,
)

_STOP_KINDS = {"performers", "abstract", "toc", "introduction", "definitions", "abbreviations", "combined", "conclusion", "bibliography", "appendix"}


def prepare(doc: ParsedDocument, profile: Profile) -> None:
    mark_title(doc, profile)
    assign_roles(doc, profile)
    estimate_pages(doc)


def mark_title(doc: ParsedDocument, profile: Profile) -> None:
    mode = str(profile.get("title.mode") or "off")
    keywords = _keywords(profile)
    cut = 0
    if mode != "off":
        found = _cut_by_break(doc) if mode in ("page_break", "page_break_and_keywords") else None
        if found is None and mode in ("keywords", "page_break_and_keywords"):
            found = _cut_by_keywords(doc, keywords)
        cut = found or 0
        if mode == "page_break_and_keywords":
            # Один лишь разрыв перед заключением или списком не доказывает наличие титула.
            if not any(_has_keyword(p.text, keywords) or
                       re.search(r"\b(?:удк|титул\w*|отч[её]т\s+о\s+(?:нир|научно))\b", p.text, re.I)
                       for p in doc.paragraphs[:cut]):
                cut = 0
            for p in doc.paragraphs[:cut]:
                if structural_kind(p.text) in _STOP_KINDS or split_heading(with_number(p))[0]:
                    cut = p.index
                    break
    doc.title_cut = cut
    doc.title_skipped = cut
    for paragraph in doc.paragraphs:
        paragraph.on_title = paragraph.index < cut
    for table in doc.tables:
        table.on_title = table.position < cut
    for figure in doc.figures:
        anchor = doc.paragraph(figure.anchor_index)
        figure.on_title = bool(anchor and anchor.on_title)
    for formula in doc.formulas:
        anchor = doc.paragraph(formula.paragraph_index)
        formula.on_title = bool(anchor and anchor.on_title)


def _keywords(profile: Profile) -> list[str]:
    raw = str(profile.get("title.keywords") or "")
    return [part.strip().lower().replace("ё", "е") for part in raw.split(",") if part.strip()]


def _cut_by_break(doc: ParsedDocument) -> int | None:
    for paragraph in doc.paragraphs:
        if paragraph.index and paragraph.section_index != doc.paragraphs[paragraph.index-1].section_index and doc.sections[paragraph.section_index].new_page:
            return paragraph.index
        if paragraph.page_break_before and paragraph.index > 0:
            return paragraph.index
        if paragraph.has_internal_page_break:
            return paragraph.index + 1
    return None


def _cut_by_keywords(doc: ParsedDocument, keywords: list[str]) -> int | None:
    seen_keyword = False
    for paragraph in doc.paragraphs:
        kind = structural_kind(paragraph.text)
        if kind in _STOP_KINDS:
            return paragraph.index
        if _title_line(paragraph.text, keywords):
            if _has_keyword(paragraph.text, keywords):
                seen_keyword = True
            continue
        if seen_keyword and _meta_line(paragraph.text) and paragraph.index < 40:
            continue
        return paragraph.index if seen_keyword else 0
    return 0


def _has_keyword(text: str, keywords: list[str]) -> bool:
    low = (text or "").lower().replace("ё", "е")
    return any(word in low for word in keywords)


def _title_line(text: str, keywords: list[str]) -> bool:
    raw = (text or "").strip()
    if not raw:
        return True
    if _has_keyword(raw, keywords):
        return True
    if re.fullmatch(r"(?:19|20)\d{2}(?:\s*г\.?)?", raw):
        return True
    letters = letters_only(raw)
    if 3 <= len(letters) <= 80 and letters == letters.upper() and len(raw) <= 120:
        return True
    return False


def _meta_line(text: str) -> bool:
    raw = (text or "").strip()
    if not raw or len(raw) > 60:
        return False
    if raw.endswith("."):
        return False
    return len(raw.split()) <= 5


def assign_roles(doc: ParsedDocument, profile: Profile) -> None:
    heuristic = bool(profile.get("headings.heuristic"))
    region = "body"
    parent = ""
    appendix = chapter = ""
    abstract_lines = 0
    notes = False
    expect_title = False
    for paragraph in doc.paragraphs:
        if paragraph.on_title:
            paragraph.role = "title"
            continue
        raw = paragraph.text.strip()
        paragraph.parent_heading = parent
        paragraph.region = region
        paragraph.appendix = appendix
        paragraph.chapter = chapter
        if not raw and not paragraph.has_drawing and not paragraph.has_math:
            paragraph.role = "empty"
            continue
        if region == "toc" and (is_toc_entry(raw) or re.match(r"^(toc|оглавление)\s*\d", paragraph.style_name or "", re.I)) and _style_level(paragraph) is None:
            paragraph.role = "toc"
            continue
        if notes and re.match(r"^\d+\.?\s+", with_number(paragraph).strip()) and not _style_level(paragraph):
            paragraph.role = "body"
            continue
        notes = raw == "Примечания"
        kind = structural_kind(raw)
        if expect_title and not kind:
            paragraph.role = "appendix_title"
            expect_title = False
            continue
        if region == "abstract" and not kind and not _style_level(paragraph):
            abstract_lines += 1
            paragraph.role = "keywords" if abstract_lines == 2 else "body"
            continue
        if region in {"bibliography", "definitions", "abbreviations", "combined", "performers"} and not kind and not _style_level(paragraph):
            paragraph.role = "bibliography" if region == "bibliography" else "directory"
            continue
        level, source, kind = _classify_heading(paragraph, heuristic)
        if appendix and not kind and re.match(rf"^{re.escape(appendix)}\.\d", raw):
            paragraph.role = "appendix_item"
            continue
        if level:
            paragraph.role = "heading"
            paragraph.heading_level = level
            paragraph.structural_kind = kind
            paragraph.heading_source = source
            parent = raw
            region = kind or "main"
            if kind:
                chapter = ""
                appendix = ""
                abstract_lines = 0
            if kind == "appendix":
                label = APPENDIX_LABEL.match(raw)
                appendix = label.group(1).upper() if label else "?"
                expect_title = True
            elif not kind and level == 1:
                chapter = split_heading(with_number(paragraph))[0] or ""
            paragraph.region = region
            paragraph.chapter = chapter
            paragraph.appendix = appendix
            continue
        if region == "toc":
            paragraph.role = "toc"
        elif paragraph.has_numbering or LIST_PREFIX.match(raw):
            paragraph.role = "list_item"
        else:
            paragraph.role = "body"
    for table in doc.tables:
        before = doc.paragraph(table.position - 1)
        table.glossary = bool(before and before.region in {"definitions", "combined"} and len(table.grid or []) and len(table.grid[0]) == 2)
    _mark_captions(doc)


def _style_level(paragraph) -> int | None:
    if paragraph.outline_level:
        return paragraph.outline_level
    if paragraph.style_name:
        match = HEADING_STYLE.search(paragraph.style_name)
        if match:
            return int(match.group(1))
    return None


def _classify_heading(paragraph, heuristic: bool) -> tuple[int | None, str | None, str | None]:
    kind = structural_kind(paragraph.text)
    level = _style_level(paragraph)
    if level:
        return level, "style", kind
    if kind:
        return 1, "structural", kind
    if heuristic and not paragraph.has_math and _heuristic(paragraph):
        from gost_checker.textutil import split_heading

        number, _dot, _title = split_heading(paragraph.text)
        depth = number.count(".") + 1 if number else 1
        return depth, "heuristic", kind
    return None, None, kind


def _heuristic(paragraph) -> bool:
    text = paragraph.text.strip()
    if not text or len(text) > 160:
        return False
    if re.match(r"(?i)(?:таблица|рисунок)\s+[А-ЯЁA-Z\d]", text):
        return False
    from gost_checker.textutil import split_heading

    number, _dot, _title = split_heading(text)
    letters = letters_only(text)
    all_caps = len(letters) >= 4 and letters == letters.upper()
    if not number and not all_caps:
        return False
    if number and not _dot and not text.endswith((".", ",", ";")) and len(number) < 10:
        return True
    return paragraph.bold is True or paragraph.alignment == "center" or all_caps


def _mark_captions(doc: ParsedDocument) -> None:
    for table in doc.tables:
        if table.on_title or table.glossary:
            continue
        above = doc.paragraph(table.caption_index)
        if above and not above.on_title and TABLE_CAPTION.match(above.text.strip()):
            above.role = "caption_table"
        below = doc.paragraph(table.following_index)
        above_ok = above is not None and TABLE_CAPTION.match(above.text.strip())
        if below and not below.on_title and TABLE_CAPTION.match(below.text.strip()) and not above_ok:
            if below.role != "heading":
                below.role = "caption_table"
    formula_ids = {item.paragraph_index for item in doc.formulas}
    for paragraph in doc.paragraphs:
        # Формулу не проверяют как обычный абзац: у неё нет красной строки
        # и выравнивания по ширине, номер стоит справа.
        if paragraph.index in formula_ids and paragraph.role in {"body", "list_item"}:
            paragraph.role = "formula"
    for figure in doc.figures:
        if figure.on_title:
            continue
        caption = doc.paragraph(figure.caption_index)
        if caption and not caption.on_title and FIGURE_CAPTION.match(caption.text.strip()):
            caption.role = "caption_figure"


def estimate_pages(doc: ParsedDocument) -> None:
    if not doc.sections:
        return
    width, height = _dims(doc.sections[0])
    page = 1
    used = 0.0
    current = 0
    for kind, index in doc.flow:
        if kind == "p":
            paragraph = doc.paragraphs[index]
            if paragraph.section_index != current:
                current = paragraph.section_index
                if doc.sections[current].new_page:
                    page += 1
                    used = 0.0
                width, height = _dims(doc.sections[min(current, len(doc.sections) - 1)])
            if paragraph.page_break_before and used > 0:
                page += 1
                used = 0.0
            block = _paragraph_height(paragraph, width)
            if used > 1 and used + block > height:
                page += 1
                used = 0.0
            paragraph.estimated_page = page
            used += block
            if paragraph.has_internal_page_break:
                page += 1
                used = 0.0
        else:
            table = doc.tables[index]
            block = 8.0 * max(1, table.row_count)
            if used > 1 and used + block > height:
                page += 1
                used = 0.0
            table.estimated_page = page
            used += block
    for section in doc.sections:
        for paragraph in doc.paragraphs:
            if paragraph.section_index == section.index:
                section.start_paragraph = paragraph.index
                break
    for figure in doc.figures:
        anchor = doc.paragraph(figure.anchor_index)
        if anchor:
            figure.estimated_page = anchor.estimated_page
    for formula in doc.formulas:
        anchor = doc.paragraph(formula.paragraph_index)
        if anchor:
            formula.estimated_page = anchor.estimated_page


def _dims(section) -> tuple[float, float]:
    width = max(30.0, section.page_width_mm - section.margin_left_mm - section.margin_right_mm)
    height = max(30.0, section.page_height_mm - section.margin_top_mm - section.margin_bottom_mm)
    return width, height


def _paragraph_height(paragraph, width_mm: float) -> float:
    size = paragraph.font_size_pt or 14.0
    if paragraph.line_spacing_rule == "exact" and paragraph.line_spacing:
        line_mm = float(paragraph.line_spacing) * 0.3528
    else:
        line_mm = size * float(paragraph.line_spacing or 1.0) * 0.3528
    char_mm = max(1.2, size * 0.45 * 0.3528)
    indent_mm = max(0.0, float(paragraph.first_indent_cm or 0.0)) * 10.0
    per_line = max(8, int((width_mm - indent_mm) / char_mm))
    text = paragraph.text or ""
    if not text.strip() and not paragraph.has_drawing and not paragraph.has_math:
        lines = 0
    else:
        lines = max(1, (len(text) + per_line - 1) // per_line)
    if paragraph.has_drawing:
        lines += 4
    before = float(paragraph.space_before_pt or 0) * 0.3528
    after = float(paragraph.space_after_pt or 0) * 0.3528
    return before + after + lines * line_mm
