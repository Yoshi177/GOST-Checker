"""Разобранный DOCX. Правила читают только эту модель, не XML."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FlowInfo:
    """Колонтитул: есть ли поле PAGE и как оформлен номер."""

    has_page_field: bool = False
    page_instr: str = ""
    alignment: str | None = None
    font_name: str | None = None
    font_size_pt: float | None = None
    text: str = ""


@dataclass
class SectionInfo:
    index: int
    page_width_mm: float
    page_height_mm: float
    margin_left_mm: float
    margin_right_mm: float
    margin_top_mm: float
    margin_bottom_mm: float
    orientation: str
    different_first_page: bool
    footer: FlowInfo
    first_footer: FlowInfo
    header: FlowInfo
    first_header: FlowInfo
    pg_num_fmt: str | None = None
    pg_num_start: int | None = None
    start_paragraph: int = 0
    new_page: bool = True
    even_footer: FlowInfo | None = None
    even_header: FlowInfo | None = None


@dataclass
class ParagraphInfo:
    index: int
    text: str
    style_name: str | None
    alignment: str | None
    font_name: str | None
    font_names: list[str] = field(default_factory=list)
    font_size_pt: float | None = None
    font_sizes: list[float] = field(default_factory=list)
    bold: bool | None = None
    first_indent_cm: float | None = None
    space_before_pt: float | None = None
    space_after_pt: float | None = None
    line_spacing: float | None = None
    line_spacing_rule: str | None = None
    widow_control: bool | None = None
    page_break_before: bool = False
    has_internal_page_break: bool = False
    has_drawing: bool = False
    has_math: bool = False
    has_tab: bool = False
    has_right_tab: bool = False
    has_numbering: bool = False
    # Номер из нумерации Word (стиль или абзац): «1», «1.1». В тексте абзаца его нет.
    numbering_id: str | None = None
    numbering_ilvl: int | None = None
    numbering_label: str | None = None
    numbering_dotted: bool = False
    bullet: str = ""
    # Стиль «все прописные»: на экране ЗАДАНИЕ, в файле буквы обычные.
    caps: bool = False
    superscript_numbers: list[str] = field(default_factory=list)
    section_index: int = 0
    estimated_page: int = 1
    on_title: bool = False
    role: str = "body"
    heading_level: int | None = None
    outline_level: int | None = None
    structural_kind: str | None = None
    heading_source: str | None = None
    parent_heading: str = ""
    style_missing: bool = False
    underlined: bool = False
    any_bold: bool = False
    colors: set[str] = field(default_factory=set)
    dot_tab: bool = False
    center_tab: bool = False
    footnote_gap: bool = False
    appendix: str = ""
    chapter: str = ""
    region: str = ""


@dataclass
class TableInfo:
    index: int
    anchor_index: int
    caption_index: int | None
    caption_text: str
    caption_is_above: bool
    following_index: int | None
    following_caption_text: str
    alignment: str | None
    font_names: list[str] = field(default_factory=list)
    font_sizes: list[float] = field(default_factory=list)
    cell_texts: list[str] = field(default_factory=list)
    # Сетка для показа таблицы в окне: строка — список текстов ячеек.
    grid: list[list[str]] = field(default_factory=list)
    row_count: int = 1
    header_alignments: list[str] = field(default_factory=list)
    diagonal: bool = False
    glossary: bool = False
    position: int = 0
    section_index: int = 0
    estimated_page: int = 1
    on_title: bool = False


@dataclass
class FigureInfo:
    index: int
    anchor_index: int
    caption_index: int | None
    caption_text: str
    caption_alignment: str | None
    caption_font_size: float | None
    caption_below: bool
    estimated_page: int = 1
    on_title: bool = False


@dataclass
class FormulaInfo:
    index: int
    paragraph_index: int
    text: str
    has_omml: bool
    has_right_tab: bool
    has_tab: bool
    next_text: str
    estimated_page: int = 1
    on_title: bool = False


@dataclass
class ParsedDocument:
    path: str
    filename: str
    paragraphs: list[ParagraphInfo] = field(default_factory=list)
    sections: list[SectionInfo] = field(default_factory=list)
    tables: list[TableInfo] = field(default_factory=list)
    figures: list[FigureInfo] = field(default_factory=list)
    formulas: list[FormulaInfo] = field(default_factory=list)
    # Порядок блоков тела: ("p", индекс абзаца) или ("t", индекс таблицы).
    flow: list[tuple[str, int]] = field(default_factory=list)
    title_cut: int = 0
    title_skipped: int = 0
    missing_styles: int = 0

    def paragraph(self, index: int | None) -> ParagraphInfo | None:
        if index is None:
            return None
        if 0 <= index < len(self.paragraphs):
            return self.paragraphs[index]
        return None
