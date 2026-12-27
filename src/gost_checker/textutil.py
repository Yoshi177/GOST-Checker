"""Общие операции над текстом отчёта. Ими пользуются и разбор, и правила."""

from __future__ import annotations

import re

ALIGN_LABEL = {
    "left": "по левому краю",
    "center": "по центру",
    "right": "по правому краю",
    "justify": "по ширине",
}

# Буквы приложений по ГОСТ: без Ё, З, Й, О, Ч, Ъ, Ы, Ь.
APPENDIX_LETTERS = "АБВГДЕЖИКЛМНПРСТУФХЦШЩЭЮЯ"

OBJECT_NUMBER = r"(?:[А-ЯЁA-Z]|\d+)\.\d+|\d+"
APPENDIX_LABEL = re.compile(r"^приложение\s+([А-ЯЁA-Z]|\d+)(?=\s|$|[.:-])", re.I)
TABLE_CAPTION = re.compile(
    rf"^таблица\s+({OBJECT_NUMBER})(?=\s|[—–.\-]|$)(?:\s*[—–\-]\s*|\s+)?([\s\S]*)$",
    re.IGNORECASE,
)
FIGURE_CAPTION = re.compile(
    rf"^рисунок\s+({OBJECT_NUMBER})(?=\s|[—–.\-]|$)\s*([—–\-]?)\s*([\s\S]*)$",
    re.IGNORECASE,
)
HEADING_NUMBER = re.compile(r"^(\d+(?:\.\d+)*)(\.)?\s+(\S.*)$")
HEADING_STYLE = re.compile(r"(?:heading|заголовок)\s*(\d+)", re.IGNORECASE)
LIST_PREFIX = re.compile(
    r"^(?:[-–—]|\d+[.)]|[а-яёa-z][.)])\s+\S",
    re.IGNORECASE,
)

STRUCTURAL = {
    "список исполнителей": "performers",
    "перечень сокращений и обозначений": "abbreviations",
    "определения, обозначения и сокращения": "combined",
    "реферат": "abstract",
    "содержание": "toc",
    "оглавление": "toc",
    "введение": "introduction",
    "заключение": "conclusion",
    "список использованных источников": "bibliography",
    "список литературы": "bibliography",
    "определения": "definitions",
    "обозначения и сокращения": "abbreviations",
    "термины и определения": "definitions",
}


def normalize(text: str) -> str:
    """Сравнение заголовков: нижний регистр, без номера и лишних знаков."""
    value = (text or "").lower().replace("ё", "е").replace("\u00ad", "")
    value = re.sub(r"\s+", " ", value).strip(" \t.:;—–-")
    value = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", value)
    return value


def structural_kind(text: str) -> str | None:
    name = normalize(text)
    if name in STRUCTURAL:
        return STRUCTURAL[name]
    if re.fullmatch(r"приложени[ея](?:\s+(?:[а-яa-z]|\d+))?", name) or (text.isupper() and APPENDIX_LABEL.match(text.strip())):
        return "appendix"
    return None


def split_heading(text: str) -> tuple[str | None, bool, str]:
    """Номер, есть ли точка сразу после номера, и текст заголовка."""
    match = HEADING_NUMBER.match((text or "").strip())
    if not match:
        return None, False, (text or "").strip()
    return match.group(1), bool(match.group(2)), match.group(3).strip()


def with_number(paragraph) -> str:
    """Текст абзаца с номером из стиля Word, если в самом тексте номера нет."""
    text = paragraph.text or ""
    label = getattr(paragraph, "numbering_label", None)
    if not label:
        return text
    stripped = text.lstrip()
    if split_heading(stripped)[0]:
        return text
    if _label_already_shown(stripped, label):
        return text
    gap = ". " if getattr(paragraph, "numbering_dotted", False) else " "
    lead = text[: len(text) - len(stripped)]
    return f"{lead}{label}{gap}{stripped}"


def _label_already_shown(text: str, label: str) -> bool:
    if not text.startswith(label):
        return False
    rest = text[len(label) :]
    if not rest:
        return True
    if rest[0] in " \t":
        return True
    # «1. Название» уже содержит номер. «1.1» — это другой номер, его не прячем.
    if rest[0] == "." and not (len(rest) > 1 and rest[1].isdigit()):
        return True
    return False


def snippet(text: str, limit: int = 400) -> str:
    clean = re.sub(r"\s+", " ", text or "").strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1] + "…"


def letters_only(text: str) -> str:
    return re.sub(r"[^A-Za-zА-Яа-яЁё]", "", text or "")


def is_toc_entry(text: str) -> bool:
    raw = text or ""
    if "\t" in raw:
        return True
    if re.search(r"\.{3,}\s*\d+\s*$", raw):
        return True
    if re.search(r"\s\d{1,3}\s*$", raw) and len(raw) < 140:
        return True
    return False


def near(value: float | None, expected: float, tolerance: float) -> bool:
    if value is None:
        return False
    return abs(float(value) - float(expected)) <= float(tolerance) + 1e-6
