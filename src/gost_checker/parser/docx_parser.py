"""DOCX → ParsedDocument.

Прямое форматирование важнее стиля, стиль важнее умолчаний документа.
Ошибка открытия (битый пакет, не DOCX) пробрасывается вызывающему коду.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.text.run import Run
from gost_checker.textutil import FIGURE_CAPTION, OBJECT_NUMBER

from gost_checker.model.document import (
    FigureInfo,
    FlowInfo,
    FormulaInfo,
    ParagraphInfo,
    ParsedDocument,
    SectionInfo,
    TableInfo,
)

EMU_PER_MM = 36000.0
EMU_PER_CM = 360000.0
EMU_PER_PT = 12700.0

_ALIGN = {
    0: "left",
    1: "center",
    2: "right",
    3: "justify",
    4: "justify",
    5: "justify",
    7: "justify",
    8: "left",
    9: "justify",
}

_FORMULA_TAIL = re.compile(rf"\(\s*({OBJECT_NUMBER})\s*\)\s*$")


def parse_docx(path: str | Path) -> ParsedDocument:
    """Открыть DOCX и собрать секции, абзацы, таблицы, рисунки и формулы."""
    path = Path(path)
    document = Document(str(path))
    default_font, default_size = _doc_defaults(document)
    parsed = ParsedDocument(path=str(path), filename=path.name)
    parsed.sections = [_read_section(section, index) for index, section in enumerate(document.sections)]
    if not parsed.sections:
        parsed.sections.append(
            SectionInfo(
                index=0,
                page_width_mm=210,
                page_height_mm=297,
                margin_left_mm=30,
                margin_right_mm=15,
                margin_top_mm=20,
                margin_bottom_mm=20,
                orientation="portrait",
                different_first_page=False,
                footer=FlowInfo(),
                first_footer=FlowInfo(),
                header=FlowInfo(),
                first_header=FlowInfo(),
            )
        )
    _link_headers(document, parsed, default_font, default_size)
    _read_body(document, parsed, default_font, default_size)
    _link_captions(parsed)
    return parsed


def _doc_defaults(document) -> tuple[str | None, float | None]:
    root = document.styles.element
    rpr = root.find(qn("w:docDefaults") + "/" + qn("w:rPrDefault") + "/" + qn("w:rPr"))
    if rpr is None:
        return None, None
    size = None
    sz = rpr.find(qn("w:sz"))
    if sz is not None and sz.get(qn("w:val")):
        try:
            size = int(sz.get(qn("w:val"))) / 2.0
        except ValueError:
            size = None
    return _rfonts_name(rpr), size


def _rfonts_name(rpr) -> str | None:
    if rpr is None:
        return None
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        return None
    return rfonts.get(qn("w:ascii")) or rfonts.get(qn("w:hAnsi")) or rfonts.get(qn("w:cs"))


def _style_chain(style):
    seen: set[int] = set()
    current = style
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.base_style


def _alignment_name(value) -> str | None:
    if value is None:
        return None
    name = getattr(value, "name", None)
    if isinstance(name, str):
        upper = name.upper()
        if upper in ("LEFT", "START"):
            return "left"
        if upper == "CENTER":
            return "center"
        if upper in ("RIGHT", "END"):
            return "right"
        if "JUST" in upper or upper in ("DISTRIBUTE", "BOTH"):
            return "justify"
    if isinstance(value, int):
        return _ALIGN.get(value, "left")
    try:
        return _ALIGN.get(int(value), "left")
    except (TypeError, ValueError):
        return None


_JC = {
    "left": "left",
    "start": "left",
    "center": "center",
    "right": "right",
    "end": "right",
    "both": "justify",
    "justify": "justify",
    "distribute": "justify",
}


def _jc_name(ppr) -> str | None:
    if ppr is None:
        return None
    jc = ppr.find(qn("w:jc"))
    if jc is None:
        return None
    return _JC.get((jc.get(qn("w:val")) or "").lower())


def _inherited_alignment(paragraph) -> str | None:
    """Прямой jc, затем API абзаца, затем jc стиля. Стиль Word часто держит выравнивание только в XML."""
    direct = _jc_name(paragraph._p.find(qn("w:pPr")))
    if direct:
        return direct
    found = _alignment_name(paragraph.alignment)
    if found:
        return found
    style = getattr(paragraph, "style", None)
    if style is None:
        return None
    for item in _style_chain(style):
        element = getattr(item, "element", None)
        if element is not None:
            found = _jc_name(element.find(qn("w:pPr")))
            if found:
                return found
        found = _alignment_name(item.paragraph_format.alignment)
        if found:
            return found
    return None


def _inherited_attr(paragraph, reader):
    """reader(paragraph_format) → значение или None. Сначала абзац, затем стили."""
    direct = reader(paragraph.paragraph_format)
    if direct is not None:
        return direct
    style = getattr(paragraph, "style", None)
    if style is None:
        return None
    for item in _style_chain(style):
        found = reader(item.paragraph_format)
        if found is not None:
            return found
    return None


def _interpret_spacing(rule, value) -> tuple[float | None, str | None]:
    if rule is None and value is None:
        return None, None
    name = getattr(rule, "name", None)
    if name == "ONE_POINT_FIVE":
        return 1.5, "multiple"
    if name == "SINGLE":
        return 1.0, "multiple"
    if name == "DOUBLE":
        return 2.0, "multiple"
    if name in ("EXACTLY", "AT_LEAST"):
        points = None
        if value is not None and hasattr(value, "pt"):
            points = float(value.pt)
        elif value is not None:
            points = float(value) / EMU_PER_PT
        return points, "exact" if name == "EXACTLY" else "atLeast"
    if value is None:
        return None, "multiple" if name == "MULTIPLE" else None
    if hasattr(value, "pt"):
        return float(value.pt), "exact"
    return float(value), "multiple"


def _inherited_spacing(paragraph) -> tuple[float | None, str | None]:
    rule = paragraph.paragraph_format.line_spacing_rule
    value = paragraph.paragraph_format.line_spacing
    if rule is None and value is None:
        style = getattr(paragraph, "style", None)
        if style is not None:
            for item in _style_chain(style):
                rule = item.paragraph_format.line_spacing_rule
                value = item.paragraph_format.line_spacing
                if rule is not None or value is not None:
                    break
    return _interpret_spacing(rule, value)


def _length_cm(value) -> float | None:
    if value is None:
        return None
    if hasattr(value, "cm"):
        return float(value.cm)
    return float(value) / EMU_PER_CM


def _length_pt(value) -> float | None:
    if value is None:
        return None
    if hasattr(value, "pt"):
        return float(value.pt)
    return float(value) / EMU_PER_PT


def _length_mm(value) -> float:
    if value is None:
        return 0.0
    if hasattr(value, "mm"):
        return float(value.mm)
    return float(value) / EMU_PER_MM


def _page_break_before(paragraph) -> bool:
    return bool(_inherited_attr(paragraph, lambda pf: pf.page_break_before))


def _has_page_break(element) -> bool:
    for br in element.findall(".//" + qn("w:br")):
        if br.get(qn("w:type")) == "page":
            return True
    return False


def _has_drawing(element) -> bool:
    xml = element.xml
    return ("w:drawing" in xml) or ("w:pict" in xml) or ("w:object" in xml)


def _has_math(element) -> bool:
    return "oMath" in element.xml


def _toggle(element, tag: str) -> bool | None:
    """Флаг Word: нет узла — не задан, узел без значения — включён."""
    if element is None:
        return None
    node = element.find(qn(tag))
    if node is None:
        return None
    value = node.get(qn("w:val"))
    if value is None:
        return True
    return value.lower() not in ("0", "false", "off")


def _num_ref(paragraph) -> tuple[str, int] | None:
    """numId и уровень. Сначала абзац, иначе цепочка стилей. numId 0 выключает нумерацию."""

    def read(ppr):
        if ppr is None:
            return None
        num = ppr.find(qn("w:numPr"))
        if num is None:
            return None
        num_id_node = num.find(qn("w:numId"))
        ilvl_node = num.find(qn("w:ilvl"))
        num_id = num_id_node.get(qn("w:val")) if num_id_node is not None else None
        ilvl = 0
        if ilvl_node is not None and ilvl_node.get(qn("w:val")):
            try:
                ilvl = int(ilvl_node.get(qn("w:val")))
            except ValueError:
                ilvl = 0
        return num_id, ilvl

    def from_style():
        style = getattr(paragraph, "style", None)
        if style is None:
            return None
        for item in _style_chain(style):
            element = getattr(item, "element", None)
            if element is None:
                continue
            found = read(element.find(qn("w:pPr")))
            if found is None:
                continue
            num_id, ilvl = found
            if not num_id or num_id == "0":
                return None
            return num_id, ilvl
        return None

    direct = read(paragraph._p.find(qn("w:pPr")))
    if direct is not None:
        num_id, ilvl = direct
        if num_id == "0":
            return None
        if not num_id:
            inherited = from_style()
            if inherited is None:
                return None
            num_id = inherited[0]
        return num_id, ilvl
    return from_style()


def _caps_flag(rpr) -> bool | None:
    if rpr is None:
        return None
    for tag in ("w:caps", "w:smallCaps"):
        found = _toggle(rpr, tag)
        if found is not None:
            return found
    return None


def _inherited_caps(paragraph) -> bool:
    true_weight = 0
    false_weight = 0
    for run in paragraph.runs:
        text = run.text or ""
        if not text:
            continue
        flag = _caps_flag(run._r.find(qn("w:rPr")))
        if flag is True:
            true_weight += len(text)
        elif flag is False:
            false_weight += len(text)
    if true_weight or false_weight:
        return true_weight > 0 and true_weight >= false_weight
    style = getattr(paragraph, "style", None)
    if style is not None:
        for item in _style_chain(style):
            element = getattr(item, "element", None)
            if element is None:
                continue
            flag = _caps_flag(element.find(qn("w:rPr")))
            if flag is not None:
                return flag
    ppr = paragraph._p.find(qn("w:pPr"))
    if ppr is not None:
        flag = _caps_flag(ppr.find(qn("w:rPr")))
        if flag is not None:
            return flag
    return False


def _has_tab_char(element) -> bool:
    for tab in element.findall(".//" + qn("w:tab")):
        parent = tab.getparent()
        if parent is not None and parent.tag == qn("w:r"):
            return True
    return False


def _has_right_tab(element) -> bool:
    for tabs in element.findall(".//" + qn("w:tabs")):
        for tab in tabs.findall(qn("w:tab")):
            if tab.get(qn("w:val")) == "right":
                return True
    return False


def _style_font_name(style) -> str | None:
    if style is None:
        return None
    try:
        if style.font.name:
            return style.font.name
    except (AttributeError, KeyError, ValueError):
        return None
    element = getattr(style, "element", None)
    if element is None:
        return None
    return _rfonts_name(element.find(qn("w:rPr")))


def _outline_level(paragraph) -> int | None:
    element = paragraph._p
    ppr = element.find(qn("w:pPr"))
    level = _outline_from_ppr(ppr)
    if level is not None:
        return level
    style = getattr(paragraph, "style", None)
    if style is None:
        return None
    for item in _style_chain(style):
        element = getattr(item, "element", None)
        if element is None:
            continue
        level = _outline_from_ppr(element.find(qn("w:pPr")))
        if level is not None:
            return level
    return None


def _outline_from_ppr(ppr) -> int | None:
    if ppr is None:
        return None
    lvl = ppr.find(qn("w:outlineLvl"))
    if lvl is None or lvl.get(qn("w:val")) is None:
        return None
    try:
        return int(lvl.get(qn("w:val"))) + 1
    except ValueError:
        return None


def _run_font_name(run, paragraph, default_font: str | None) -> str | None:
    if run.font.name:
        return run.font.name
    rpr = run._r.find(qn("w:rPr"))
    direct = _rfonts_name(rpr)
    if direct:
        return direct
    style = getattr(paragraph, "style", None)
    if style is not None:
        for item in _style_chain(style):
            found = _style_font_name(item)
            if found:
                return found
    return default_font


def _run_font_size(run, paragraph, default_size: float | None) -> float | None:
    if run.font.size is not None:
        return float(run.font.size.pt)
    style = getattr(paragraph, "style", None)
    if style is not None:
        for item in _style_chain(style):
            if item.font.size is not None:
                return float(item.font.size.pt)
    return default_size


def _xml_bold(rpr) -> bool | None:
    found = _toggle(rpr, "w:b")
    if found is not None:
        return found
    return _toggle(rpr, "w:bCs")


def _run_bold(run, paragraph) -> bool | None:
    if run.bold is not None:
        return bool(run.bold)
    direct = _xml_bold(run._r.find(qn("w:rPr")))
    if direct is not None:
        return direct
    style = getattr(paragraph, "style", None)
    if style is not None:
        for item in _style_chain(style):
            if item.font.bold is not None:
                return bool(item.font.bold)
            element = getattr(item, "element", None)
            if element is None:
                continue
            found = _xml_bold(element.find(qn("w:rPr")))
            if found is not None:
                return found
    ppr = paragraph._p.find(qn("w:pPr"))
    if ppr is not None:
        return _xml_bold(ppr.find(qn("w:rPr")))
    return None


def _dominant(counter: Counter):
    if not counter:
        return None
    return counter.most_common(1)[0][0]


def _round_pt(value: float) -> float:
    return round(value * 2) / 2


def _run_decorations(run, paragraph):
    # Прямое форматирование отменяет свойство стиля, в том числе явно заданным False.
    fonts = [run.font]
    if run._r.find(qn("w:rPr") + "/" + qn("w:rStyle")) is not None:
        fonts.extend(style.font for style in _style_chain(run.style))
    fonts.extend(style.font for style in _style_chain(paragraph.style))
    underline = next((f.underline for f in fonts if f.underline is not None), False)
    color = next((f.color for f in fonts if f.color.type is not None), None)
    rgb = str(color.rgb) if color is not None and color.rgb is not None else None
    return bool(underline), rgb


def _read_paragraph(paragraph, index: int, section_index: int, default_font, default_size) -> ParagraphInfo:
    element = paragraph._p
    names: Counter = Counter()
    sizes: Counter = Counter()
    bold_true = 0
    bold_false = 0
    bold_unknown = 0
    superscripts: list[str] = []
    colors = set()
    underlined = False
    # В том числе текст гиперссылок и результатов простых полей Word.
    for node in element.xpath("./w:r | ./w:hyperlink/w:r | ./w:fldSimple/w:r"):
        run = Run(node, paragraph)
        text = run.text or ""
        if not text.strip():
            continue
        underline, color = _run_decorations(run, paragraph)
        underlined |= underline
        if color and color != "000000":
            colors.add(color)
        weight = len(text)
        name = _run_font_name(run, paragraph, default_font)
        size = _run_font_size(run, paragraph, default_size)
        if name:
            names[name] += weight
        if size is not None:
            sizes[_round_pt(size)] += weight
        bold = _run_bold(run, paragraph)
        if bold is True:
            bold_true += weight
        elif bold is False:
            bold_false += weight
        else:
            bold_unknown += weight
        if run.font.superscript and re.fullmatch(r"\d{1,3}", text.strip() or ""):
            superscripts.append(text.strip())
    if bold_true and not bold_false and not bold_unknown:
        bold_value: bool | None = True
    elif bold_false and not bold_true:
        bold_value = False
    elif bold_true and bold_false:
        bold_value = None
    else:
        bold_value = None
    spacing, spacing_rule = _inherited_spacing(paragraph)
    style = getattr(paragraph, "style", None)
    style_name = None
    style_missing = style is None
    if style is not None:
        try:
            style_name = style.name
        except (AttributeError, KeyError, ValueError):
            style_name = None
            style_missing = True
    indent = _inherited_attr(paragraph, lambda pf: pf.first_line_indent)
    before = _inherited_attr(paragraph, lambda pf: pf.space_before)
    after = _inherited_attr(paragraph, lambda pf: pf.space_after)
    widow = _inherited_attr(paragraph, lambda pf: pf.widow_control)
    number = _num_ref(paragraph)
    tabs = {}
    for parent in [element, *(item.element for item in _style_chain(style))]:
        for tab in parent.findall(qn("w:pPr") + "/" + qn("w:tabs") + "/" + qn("w:tab")):
            tabs.setdefault(tab.get(qn("w:pos")), (tab.get(qn("w:val")), tab.get(qn("w:leader"))))
    text = paragraph.text or ""
    if element.xpath(".//m:oMath | ./w:fldSimple | .//w:softHyphen"):
        # python-docx не включает символы OMML и результаты fldSimple в paragraph.text.
        text = "".join({qn("w:tab"): "\t", qn("w:br"): "\n", qn("w:softHyphen"): "\u00ad"}
                       .get(n.tag, n.text or "") for n in element.xpath(
                           ".//w:t | .//m:t | .//w:r/w:tab | .//w:br | .//w:softHyphen"))
    gap = False
    if element.xpath(".//w:footnoteReference"):
        last = ""
        for node in element.xpath(".//w:t | .//w:footnoteReference"):
            if node.tag == qn("w:t"):
                last = (node.text or "")[-1:]
            elif last.isspace():
                gap = True
    return ParagraphInfo(
        index=index,
        text=text,
        colors=colors,
        underlined=underlined,
        any_bold=bool(bold_true),
        footnote_gap=gap,
        center_tab=any(value == "center" for value, _ in tabs.values()),
        dot_tab=("right", "dot") in tabs.values(),
        style_name=style_name,
        alignment=_inherited_alignment(paragraph),
        font_name=_dominant(names),
        font_names=list(names.keys()),
        font_size_pt=_dominant(sizes),
        font_sizes=list(sizes.keys()),
        bold=bold_value,
        first_indent_cm=_length_cm(indent) if indent is not None else None,
        space_before_pt=_length_pt(before) if before is not None else 0.0,
        space_after_pt=_length_pt(after) if after is not None else 0.0,
        line_spacing=spacing,
        line_spacing_rule=spacing_rule,
        widow_control=None if widow is None else bool(widow),
        page_break_before=_page_break_before(paragraph),
        has_internal_page_break=_has_page_break(element),
        has_drawing=_has_drawing(element),
        has_math=_has_math(element),
        has_tab=_has_tab_char(element) or ("\t" in (paragraph.text or "")),
        has_right_tab=any(value == "right" for value, _ in tabs.values()),
        has_numbering=number is not None,
        numbering_id=None if number is None else number[0],
        numbering_ilvl=None if number is None else number[1],
        caps=_inherited_caps(paragraph),
        superscript_numbers=superscripts,
        section_index=section_index,
        style_missing=style_missing,
        outline_level=_outline_level(paragraph),
    )


def _table_grid(table: Table) -> list[list[str]]:
    """Текст ячеек по строкам. Повтор слитой ячейки в строке не дублируется."""

    grid: list[list[str]] = []
    for row in table.rows:
        seen: set[int] = set()
        cells: list[str] = []
        for cell in row.cells:
            marker = id(cell._tc)
            if marker in seen:
                continue
            seen.add(marker)
            cells.append((cell.text or "").replace("\n", " ").strip())
        grid.append(cells)
    return grid


def _cell_stats(table: Table) -> tuple[list[str], list[float], list[str], int]:
    seen: set[int] = set()
    names: list[str] = []
    sizes: list[float] = []
    texts: list[str] = []
    for row in table.rows:
        for cell in row.cells:
            marker = id(cell._tc)
            if marker in seen:
                continue
            seen.add(marker)
            for paragraph in cell.paragraphs:
                if paragraph.text and paragraph.text.strip():
                    texts.append(paragraph.text)
                for run in paragraph.runs:
                    if not run.text:
                        continue
                    if run.font.name and run.font.name not in names:
                        names.append(run.font.name)
                    if run.font.size is not None:
                        rounded = _round_pt(float(run.font.size.pt))
                        if rounded not in sizes:
                            sizes.append(rounded)
    return names, sizes, texts, len(table.rows)


def _body_blocks(element):
    # В частности, автоматически построенное содержание внутри w:sdt.
    for child in element:
        if child.tag in (qn("w:p"), qn("w:tbl")):
            yield child
        elif child.tag in (qn("w:sdt"), qn("w:sdtContent"), qn("w:customXml"), qn("w:ins")):
            yield from _body_blocks(child)


def _read_body(document, parsed: ParsedDocument, default_font, default_size) -> None:
    body = document.element.body
    section_index = 0
    last_nonempty: ParagraphInfo | None = None
    pending_figures: list[tuple[ParagraphInfo, int]] = []

    def flush_figure_caption(current: ParagraphInfo | None) -> None:
        # Подпись относится к ближайшему рисунку. Более ранние без подписи
        # остаются пустыми, чтобы правило сообщило о каждом.
        if current is None or not current.text.strip() or not pending_figures:
            return
        anchor, fig_index = pending_figures[-1]
        if not FIGURE_CAPTION.match(current.text.strip()):
            if current.index - anchor.index > 5 or current.outline_level or current.page_break_before:
                pending_figures.clear()
            return
        figure = parsed.figures[fig_index]
        if figure.caption_index is None:
            figure.caption_index = current.index
            figure.caption_text = current.text.strip()
            figure.caption_alignment = current.alignment
            figure.caption_font_size = current.font_size_pt
            figure.caption_below = True
        pending_figures.clear()

    for child in _body_blocks(body):
        if child.tag == qn("w:p"):
            source = Paragraph(child, document)
            clamped = min(section_index, max(0, len(parsed.sections) - 1))
            info = _read_paragraph(source, len(parsed.paragraphs), clamped, default_font, default_size)
            parsed.paragraphs.append(info)
            parsed.flow.append(("p", info.index))
            if info.style_missing:
                parsed.missing_styles += 1
            if info.text.strip() and pending_figures:
                flush_figure_caption(info)
            if info.has_drawing:
                figure = FigureInfo(
                    index=len(parsed.figures),
                    anchor_index=info.index,
                    caption_index=None,
                    caption_text="",
                    caption_alignment=info.alignment,
                    caption_font_size=info.font_size_pt,
                    caption_below=False,
                    estimated_page=1,
                )
                parsed.figures.append(figure)
                own = info.text.strip()
                if FIGURE_CAPTION.match(own):
                    figure.caption_index = info.index
                    figure.caption_text = own
                    figure.caption_alignment = info.alignment
                    figure.caption_font_size = info.font_size_pt
                else:
                    pending_figures.append((info, figure.index))
            if info.has_math or ("=" in info.text and (
                _FORMULA_TAIL.search(info.text) or re.match(r"^\s*[a-zA-Zα-ωΑ-Ω]\w*(?:\([^)]{1,20}\))?\s*=", info.text)
            )):
                parsed.formulas.append(
                    FormulaInfo(
                        index=len(parsed.formulas),
                        paragraph_index=info.index,
                        text=info.text.strip(),
                        has_omml=info.has_math,
                        has_right_tab=info.has_right_tab,
                        has_tab=info.has_tab,
                        next_text="",
                        estimated_page=1,
                    )
                )
            if info.text.strip():
                last_nonempty = info
            ppr = child.find(qn("w:pPr"))
            if ppr is not None and ppr.find(qn("w:sectPr")) is not None:
                section_index += 1
        elif child.tag == qn("w:tbl"):
            source = Table(child, document)
            pending_figures.clear()
            names, sizes, texts, rows = _cell_stats(source)
            anchor = last_nonempty.index if last_nonempty is not None else -1
            table = TableInfo(
                index=len(parsed.tables),
                anchor_index=anchor,
                caption_index=last_nonempty.index if last_nonempty is not None else None,
                caption_text=last_nonempty.text.strip() if last_nonempty is not None else "",
                caption_is_above=last_nonempty is not None and bool(last_nonempty.text.strip()),
                following_index=None,
                following_caption_text="",
                alignment=last_nonempty.alignment if last_nonempty is not None else None,
                font_names=names,
                font_sizes=sizes,
                cell_texts=texts,
                grid=_table_grid(source),
                position=len(parsed.paragraphs),
                header_alignments=[_inherited_alignment(c.paragraphs[0]) or "left"
                                   for c in source.rows[0].cells if c.paragraphs] if rows and len(source.rows) else [],
                diagonal=any(n.get(qn("w:val")) not in ("nil", "none", None)
                             for n in child.xpath(".//w:tl2br | .//w:tr2bl")),
                row_count=rows,
                section_index=min(section_index, len(parsed.sections) - 1),
            )
            last_nonempty = None
            parsed.tables.append(table)
            parsed.flow.append(("t", table.index))
    _apply_numbering(document, parsed.paragraphs)


def _apply_numbering(document, paragraphs: list[ParagraphInfo]) -> None:
    """Считает видимые номера 1, 1.1, 1.1.1 по numbering.xml и стилю."""
    definitions = _numbering_definitions(document)
    counters: dict[str, list[int | None]] = {}
    for paragraph in paragraphs:
        if not 0 <= (paragraph.numbering_ilvl or 0) <= 8 or not paragraph.numbering_id or paragraph.numbering_id not in definitions:
            continue
        level = _level_for(definitions, paragraph.numbering_id, paragraph.numbering_ilvl or 0)
        if level.fmt in ("bullet", "none"):
            paragraph.bullet = level.text if level.fmt == "bullet" else ""
            continue
        label, dotted = _next_label(counters, definitions, paragraph.numbering_id, paragraph.numbering_ilvl or 0)
        paragraph.numbering_label = label or None
        paragraph.numbering_dotted = dotted
        if paragraph.alignment is None and level.alignment:
            paragraph.alignment = level.alignment


class _Level:
    def __init__(self, start: int, fmt: str, text: str, alignment: str | None):
        self.start = start
        self.fmt = fmt
        self.text = text
        self.alignment = alignment


def _numbering_definitions(document) -> dict[str, dict[int, _Level]]:
    try:
        root = document.part.numbering_part.element
    except (AttributeError, KeyError, ValueError, OSError):
        return {}
    abstracts: dict[str, dict[int, _Level]] = {}
    for abstract in root.findall(qn("w:abstractNum")):
        key = abstract.get(qn("w:abstractNumId"))
        if key is None:
            continue
        levels: dict[int, _Level] = {}
        for node in abstract.findall(qn("w:lvl")):
            ilvl = _int_attr(node, "w:ilvl", 0)
            levels[ilvl] = _read_level(node, ilvl)
        abstracts[key] = levels
    numbers: dict[str, dict[int, _Level]] = {}
    for num in root.findall(qn("w:num")):
        num_id = num.get(qn("w:numId"))
        abstract_id_node = num.find(qn("w:abstractNumId"))
        if num_id is None or abstract_id_node is None:
            continue
        abstract_id = abstract_id_node.get(qn("w:val"))
        levels = {ilvl: _Level(item.start, item.fmt, item.text, item.alignment) for ilvl, item in abstracts.get(abstract_id, {}).items()}
        for override in num.findall(qn("w:lvlOverride")):
            ilvl = _int_attr(override, "w:ilvl", 0)
            current = levels.get(ilvl) or _default_level(ilvl)
            start_override = override.find(qn("w:startOverride"))
            if start_override is not None and start_override.get(qn("w:val")):
                current.start = _int_attr(start_override, "w:val", current.start)
            nested = override.find(qn("w:lvl"))
            if nested is not None:
                current = _read_level(nested, ilvl)
            levels[ilvl] = current
        numbers[num_id] = levels
    return numbers


def _read_level(node, ilvl: int) -> _Level:
    fmt = "decimal"
    fmt_node = node.find(qn("w:numFmt"))
    if fmt_node is not None and fmt_node.get(qn("w:val")):
        fmt = fmt_node.get(qn("w:val")) or "decimal"
    text = ".".join(f"%{index + 1}" for index in range(ilvl + 1))
    text_node = node.find(qn("w:lvlText"))
    if text_node is not None and text_node.get(qn("w:val")) is not None:
        text = text_node.get(qn("w:val")) or text
    start_node = node.find(qn("w:start"))
    start = _int_attr(start_node, "w:val", 1) if start_node is not None else 1
    return _Level(start, fmt, text, _jc_name(node.find(qn("w:pPr"))))


def _default_level(ilvl: int) -> _Level:
    text = ".".join(f"%{index + 1}" for index in range(ilvl + 1))
    return _Level(1, "decimal", text, None)


def _level_for(definitions: dict[str, dict[int, _Level]], num_id: str, ilvl: int) -> _Level:
    levels = definitions.get(num_id) or {}
    return levels.get(ilvl) or _default_level(ilvl)


def _next_label(counters, definitions, num_id: str, ilvl: int) -> tuple[str, bool]:
    state = counters.setdefault(num_id, [None] * 9)
    for index in range(ilvl):
        if state[index] is None:
            state[index] = _level_for(definitions, num_id, index).start
    level = _level_for(definitions, num_id, ilvl)
    if state[ilvl] is None:
        state[ilvl] = level.start
    else:
        state[ilvl] += 1
    for index in range(ilvl + 1, 9):
        state[index] = None
    values = []
    for index in range(ilvl + 1):
        current = state[index] if state[index] is not None else _level_for(definitions, num_id, index).start
        values.append(_format_number(current, _level_for(definitions, num_id, index).fmt))
    formatted = _apply_level_text(level.text, values).strip()
    if re.fullmatch(r"\d+(?:\.\d+)*\.", formatted):
        return formatted[:-1], True
    return formatted, False


def _apply_level_text(template: str, values: list[str]) -> str:
    def replace(match: re.Match) -> str:
        index = int(match.group(1)) - 1
        if 0 <= index < len(values):
            return values[index]
        return ""

    return re.sub(r"%(\d)", replace, template or "").replace("%%", "%")


def _format_number(number: int, fmt: str) -> str:
    kind = (fmt or "decimal").lower()
    if kind in ("bullet", "none"):
        return ""
    if kind == "decimalzero":
        return f"{number:02d}"
    if kind in ("upperroman", "lowerroman"):
        roman = _roman(number)
        return roman if kind == "upperroman" else roman.lower()
    if kind in ("upperletter", "lowerletter"):
        letters = _alpha(number)
        return letters if kind == "upperletter" else letters.lower()
    return str(number)


def _roman(number: int) -> str:
    pairs = (
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    )
    value = max(1, number)
    glyphs: list[str] = []
    for weight, glyph in pairs:
        while value >= weight:
            glyphs.append(glyph)
            value -= weight
    return "".join(glyphs)


def _alpha(number: int) -> str:
    value = max(1, number)
    glyphs: list[str] = []
    while value > 0:
        value -= 1
        glyphs.append(chr(ord("A") + value % 26))
        value //= 26
    return "".join(reversed(glyphs))


def _int_attr(node, name: str, default: int) -> int:
    if node is None:
        return default
    raw = node.get(qn(name))
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _link_captions(parsed: ParsedDocument) -> None:
    """Следующий непустой абзац после таблицы — возможная подпись снизу."""
    for table in parsed.tables:
        for paragraph in parsed.paragraphs:
            if paragraph.index < table.position:
                continue
            if not paragraph.text.strip():
                continue
            table.following_index = paragraph.index
            table.following_caption_text = paragraph.text.strip()
            break
    for formula in parsed.formulas:
        for paragraph in parsed.paragraphs:
            if paragraph.index <= formula.paragraph_index:
                continue
            if not paragraph.text.strip():
                continue
            formula.next_text = paragraph.text.strip()
            break


def _read_flow(container, default_font, default_size) -> FlowInfo:
    info = FlowInfo()
    instrs: list[str] = []
    texts: list[str] = []
    try:
        paragraphs = list(container.paragraphs)
    except (AttributeError, KeyError, ValueError):
        return info
    for paragraph in paragraphs:
        texts.append(paragraph.text or "")
        fields = [n.get(qn("w:instr"), "") for n in paragraph._p.xpath(".//w:fldSimple")]
        fields.append("".join(n.text or "" for n in paragraph._p.xpath(".//w:instrText")))
        page_fields = [value for value in fields if re.search(r"\bPAGE\b", value, re.I)]
        if not page_fields:
            continue
        instrs.extend(page_fields)
        info.has_page_field = True
        info.alignment = _inherited_alignment(paragraph)
        info.text = (paragraph.text or "").strip()
        explicit_name = None
        explicit_size = None
        inherited_name = None
        inherited_size = None
        for run in paragraph.runs:
            if explicit_name is None and run.font.name:
                explicit_name = run.font.name
            if explicit_size is None and run.font.size is not None:
                explicit_size = float(run.font.size.pt)
            if inherited_name is None:
                inherited_name = _run_font_name(run, paragraph, default_font)
            if inherited_size is None:
                inherited_size = _run_font_size(run, paragraph, default_size)
        chosen_name = explicit_name or inherited_name
        chosen_size = explicit_size if explicit_size is not None else inherited_size
        if chosen_name:
            info.font_name = chosen_name
        if chosen_size is not None:
            info.font_size_pt = chosen_size
    info.page_instr = " ".join(instrs)
    if not info.has_page_field:
        info.text = "\n".join(texts).strip()
    if info.has_page_field and info.alignment is None:
        info.alignment = "left"
    return info


def _safe_linked(part) -> bool:
    try:
        return bool(part.is_linked_to_previous)
    except (AttributeError, KeyError, ValueError):
        return False


def _read_section(section, index: int) -> SectionInfo:
    width = _length_mm(section.page_width)
    height = _length_mm(section.page_height)
    orientation = "portrait"
    try:
        if section.orientation == WD_ORIENT.LANDSCAPE or width > height:
            orientation = "landscape"
    except (AttributeError, ValueError):
        orientation = "landscape" if width > height else "portrait"
    fmt = None
    start = None
    pg = section._sectPr.find(qn("w:pgNumType"))
    if pg is not None:
        fmt = pg.get(qn("w:fmt"))
        raw = pg.get(qn("w:start"))
        if raw is not None:
            try:
                start = int(raw)
            except ValueError:
                start = None
    try:
        different = bool(section.different_first_page_header_footer)
    except (AttributeError, ValueError):
        different = section._sectPr.find(qn("w:titlePg")) is not None
    return SectionInfo(
        index=index,
        page_width_mm=width,
        page_height_mm=height,
        margin_left_mm=_length_mm(section.left_margin),
        margin_right_mm=_length_mm(section.right_margin),
        margin_top_mm=_length_mm(section.top_margin),
        margin_bottom_mm=_length_mm(section.bottom_margin),
        orientation=orientation,
        different_first_page=different,
        footer=FlowInfo(),
        first_footer=FlowInfo(),
        header=FlowInfo(),
        first_header=FlowInfo(),
        pg_num_fmt=fmt,
        pg_num_start=start,
        new_page=section.start_type.name not in ("CONTINUOUS", "NEW_COLUMN"),
        start_paragraph=0,
    )


def _link_headers(document, parsed: ParsedDocument, default_font, default_size) -> None:
    previous = dict.fromkeys(("footer", "first_footer", "header", "first_header", "even_footer", "even_header"))
    even_pages = document.settings.odd_and_even_pages_header_footer
    for index, section in enumerate(document.sections):
        target = parsed.sections[index]
        pairs = (
            ("footer", section.footer, "footer"),
            ("first_footer", section.first_page_footer, "first_footer"),
            ("header", section.header, "header"),
            ("first_header", section.first_page_header, "first_header"),
        )
        if even_pages:
            pairs += (("even_footer", section.even_page_footer, "even_footer"),
                      ("even_header", section.even_page_header, "even_header"))
        for attr, part, key in pairs:
            if _safe_linked(part) and previous[key] is not None:
                info = previous[key]
            else:
                info = _read_flow(part, default_font, default_size)
                previous[key] = info
            setattr(target, attr, info)
        if index == 0:
            for key in previous:
                if previous[key] is None:
                    previous[key] = getattr(target, key)
