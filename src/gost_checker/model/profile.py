"""Профиль проверки: числа ГОСТ, флажки правил, чтение и запись JSON.

Новое числовое поле добавляется в GROUPS. Движок и форма настроек
подхватывают его сами. Флажок правила берётся из rule_ids группы.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BUILTIN_NAME = "ГОСТ 7.32-2017"


@dataclass
class Field:
    key: str
    label: str
    kind: str  # float, int, bool, str, choice
    default: Any
    min: float | None = None
    max: float | None = None
    step: float = 1
    decimals: int = 2
    choices: list[tuple[Any, str]] | None = None


@dataclass
class Group:
    id: str
    title: str
    rule_ids: list[str]
    fields: list[Field] = field(default_factory=list)


def _f(key, label, default, min=0, max=1000, step=0.5, decimals=2) -> Field:
    return Field(key, label, "float", default, min, max, step, decimals)


def _i(key, label, default, min=0, max=1000) -> Field:
    return Field(key, label, "int", default, min, max, 1, 0)


def _b(key, label, default) -> Field:
    return Field(key, label, "bool", default)


def _s(key, label, default) -> Field:
    return Field(key, label, "str", default)


def _c(key, label, default, choices) -> Field:
    return Field(key, label, "choice", default, choices=choices)


GROUPS: list[Group] = [
    Group(
        "title",
        "Титульный лист",
        ["title.details"],
        [
            _c(
                "title.mode",
                "Как пропускать титул",
                "page_break_and_keywords",
                [
                    ("page_break_and_keywords", "Разрыв страницы и ключевые слова"),
                    ("page_break", "Только первый разрыв страницы"),
                    ("keywords", "Только ключевые слова"),
                    ("off", "Не пропускать"),
                ],
            ),
            _s(
                "title.keywords",
                "Ключевые слова через запятую",
                "министерство, университет, институт, академия, кафедра, "
                "утверждаю, выполнил, проверил, нормоконтроль, рецензент, "
                "выпускная, дипломный, курсовая, направление подготовки",
            ),
        ],
    ),
    Group(
        "page",
        "Страница и поля",
        ["page.size", "page.margins", "page.orientation"],
        [
            _f("page.width_mm", "Ширина, мм", 210, 50, 600, 1, 1),
            _f("page.height_mm", "Высота, мм", 297, 50, 600, 1, 1),
            _f("page.margin_left_mm", "Левое поле, мм", 30, 0, 80, 1, 1),
            _f("page.margin_right_mm", "Правое поле, мм", 15, 0, 80, 1, 1),
            _f("page.margin_top_mm", "Верхнее поле, мм", 20, 0, 80, 1, 1),
            _f("page.margin_bottom_mm", "Нижнее поле, мм", 20, 0, 80, 1, 1),
            _f("page.tolerance_mm", "Допуск полей и формата, мм", 1, 0, 10, 0.5, 1),
            _c(
                "page.orientation",
                "Ориентация",
                "portrait",
                [("portrait", "Книжная"), ("landscape", "Альбомная")],
            ),
        ],
    ),
    Group(
        "font",
        "Шрифт и абзац",
        [
            "font.name",
            "font.size",
            "font.line_spacing",
            "font.first_indent",
            "font.alignment",
            "font.spacing",
            "font.widow",
            "font.emphasis",
        ],
        [
            _b("font.enforce_name", "Считать иную гарнитуру ошибкой", False),
            _s("font.name", "Гарнитура", "Times New Roman"),
            _f("font.size_pt", "Основной размер, пт", 14, 6, 72, 1, 1),
            _f("font.size_min_pt", "Минимальный размер, пт", 12, 6, 72, 1, 1),
            _f("font.size_max_pt", "Максимум, пт (0 — без ограничения)", 0, 0, 1000, 1, 1),
            _f("font.line_spacing", "Межстрочный интервал", 1.5, 0.5, 3, 0.1, 2),
            _f("font.line_spacing_tolerance", "Допуск интервала", 0.05, 0, 1, 0.01, 2),
            _f("font.first_indent_cm", "Абзацный отступ, см", 1.25, 0, 5, 0.05, 2),
            _f("font.indent_tolerance_cm", "Допуск отступа, см", 0.05, 0, 1, 0.01, 2),
            _c(
                "font.alignment",
                "Выравнивание",
                "justify",
                [
                    ("justify", "По ширине"),
                    ("left", "По левому краю"),
                    ("center", "По центру"),
                    ("right", "По правому краю"),
                ],
            ),
            _f("font.space_before_pt", "Интервал перед абзацем, пт", 0, 0, 72, 1, 1),
            _f("font.space_after_pt", "Интервал после абзаца, пт", 0, 0, 72, 1, 1),
            _f("font.spacing_tolerance_pt", "Допуск интервалов абзаца, пт", 1, 0, 36, 1, 1),
            _b("font.widow_control", "Запрет висячих строк", True),
        ],
    ),
    Group(
        "page_numbers",
        "Нумерация страниц",
        [
            "page_numbers.alternate",
            "page_numbers.footer",
            "page_numbers.position",
            "page_numbers.font",
            "page_numbers.format",
            "page_numbers.title",
            "page_numbers.continuous",
        ],
        [
            _c(
                "page_numbers.position",
                "Расположение",
                "bottom_center",
                [
                    ("bottom_center", "Внизу по центру"),
                    ("bottom_left", "Внизу слева"),
                    ("bottom_right", "Внизу справа"),
                    ("top_center", "Вверху по центру"),
                ],
            ),
            _c(
                "page_numbers.font_mode",
                "Шрифт номера",
                "same",
                [("same", "Как основной текст"), ("custom", "Отдельный")],
            ),
            _s("page_numbers.font_name", "Гарнитура номера", "Times New Roman"),
            _f("page_numbers.font_size_pt", "Размер номера, пт", 14, 6, 72, 1, 1),
            _b("page_numbers.hide_on_title", "На титуле номер не ставится", True),
            _b("page_numbers.arabic", "Только арабские цифры", True),
            _b("page_numbers.continuous", "Сквозная нумерация", True),
        ],
    ),
    Group(
        "headings",
        "Заголовки",
        [
            "headings.numbering",
            "headings.section_format",
            "headings.subsection_format",
            "headings.spacing",
            "headings.hyphenation",
            "headings.period",
            "headings.layout",
            "headings.sequence",
        ],
        [
            _b("headings.accept_style_numbering", "Учитывать номер из стиля Word", True),
            _c(
                "headings.number_dot",
                "Точка после номера",
                "forbid",
                [("forbid", "Запрещена"), ("allow", "Разрешена")],
            ),
            _c(
                "headings.section_alignment",
                "Выравнивание раздела",
                "any",
                [
                    ("center", "По центру"),
                    ("left", "По левому краю"),
                    ("justify", "По ширине"),
                    ("right", "По правому краю"),
                    ("any", "Не проверять"),
                ],
            ),
            _c(
                "headings.section_case",
                "Регистр раздела",
                "capital",
                [
                    ("upper", "Прописные"),
                    ("capital", "С прописной буквы"),
                    ("any", "Не проверять регистр"),
                ],
            ),
            _b("headings.section_bold", "Раздел полужирный", True),
            _c(
                "headings.subsection_case",
                "Регистр подраздела",
                "capital_not_upper",
                [
                    ("capital_not_upper", "С прописной, не все прописные"),
                    ("capital", "С прописной буквы"),
                    ("upper", "Прописные"),
                    ("any", "Не проверять"),
                ],
            ),
            _b("headings.subsection_bold", "Подраздел полужирный", True),
            _c(
                "headings.subsection_alignment",
                "Выравнивание подраздела",
                "skip",
                [
                    ("skip", "Не проверять"),
                    ("left", "По левому краю"),
                    ("center", "По центру"),
                    ("justify", "По ширине"),
                    ("right", "По правому краю"),
                ],
            ),
            _f("headings.space_before_pt", "Интервал перед заголовком, пт", 0, 0, 72, 1, 1),
            _f("headings.space_after_pt", "Интервал после заголовка, пт", 0, 0, 72, 1, 1),
            _f("headings.spacing_tolerance_pt", "Допуск интервала заголовка, пт", 24, 0, 72, 1, 1),
            _c(
                "headings.size_mode",
                "Кегль заголовка",
                "same",
                [
                    ("same", "Как у основного текста"),
                    ("custom", "Свой диапазон"),
                    ("skip", "Не проверять"),
                ],
            ),
            _f("headings.size_min_pt", "Кегль заголовка от, пт", 12, 6, 72, 1, 1),
            _f("headings.size_max_pt", "Кегль заголовка до, пт", 16, 6, 72, 1, 1),
            _c(
                "headings.line_spacing_mode",
                "Интервал строк заголовка",
                "same",
                [
                    ("same", "Как у основного текста"),
                    ("custom", "Свой множитель"),
                    ("skip", "Не проверять"),
                ],
            ),
            _f("headings.line_spacing", "Межстрочный интервал заголовка", 1.5, 0.5, 3, 0.1, 2),
            _c(
                "headings.indent_mode",
                "Отступ первой строки заголовка",
                "skip",
                [
                    ("skip", "Не проверять"),
                    ("zero", "Без отступа"),
                    ("custom", "Своё значение"),
                ],
            ),
            _f("headings.indent_cm", "Отступ заголовка, см", 0, 0, 5, 0.05, 2),
            _b("headings.heuristic", "Искать заголовки без стиля", True),
        ],
    ),
    Group(
        "structure",
        "Структура документа",
        [
            "structure.abstract",
            "structure.toc",
            "structure.introduction",
            "structure.main",
            "structure.conclusion",
            "structure.references",
            "structure.appendices",
            "structure.order",
            "structure.summary",
            "structure.contents",
            "structure.glossary",
            "structure.performers",
        ],
        [
            _i("structure.pages", "Страниц в отчёте (0 — неизвестно)", 0, 0, 99999),
            _b("structure.final", "Заключительный отчёт", False),
            _i("structure.authors", "Исполнителей (0 — неизвестно)", 0, 0, 9999),
            _i("structure.keywords_min", "Ключевых слов от", 5, 1, 100),
            _i("structure.keywords_max", "Ключевых слов до", 15, 1, 100),
            _b("structure.require_references", "Всегда требовать список источников", False),
            _b("structure.require_appendices", "Требовать приложения всегда", False),
        ],
    ),
    Group(
        "tables",
        "Таблицы",
        [
            "tables.caption",
            "tables.numbering",
            "tables.alignment",
            "tables.font",
            "tables.period",
            "tables.details",
            "tables.links",
        ],
        [
            _c(
                "tables.numbering_mode",
                "Нумерация",
                "auto",
                [
                    ("auto", "Определить по первой подписи"),
                    ("continuous", "Сквозная: Таблица 1, Таблица 2"),
                    ("by_section", "По разделу: Таблица 1.1"),
                ],
            ),
            _c(
                "tables.caption_alignment",
                "Выравнивание подписи",
                "left",
                [("left", "По левому краю"), ("center", "По центру")],
            ),
            _i("tables.font_smaller_min", "Меньше основного минимум на, пт", 1, 0, 10),
            _i("tables.font_smaller_max", "Меньше основного максимум на, пт", 2, 0, 12),
            _b("tables.require_title", "Требовать название после номера", False),
        ],
    ),
    Group(
        "figures",
        "Рисунки",
        ["figures.caption", "figures.numbering", "figures.alignment", "figures.links"],
        [
            _c(
                "figures.caption_alignment",
                "Выравнивание подписи",
                "center",
                [("center", "По центру"), ("left", "По левому краю")],
            ),
            _c(
                "figures.numbering_mode",
                "Нумерация",
                "auto",
                [
                    ("auto", "Определить по первой подписи"),
                    ("continuous", "Сквозная: Рисунок 1"),
                    ("by_section", "По разделу: Рисунок 1.1"),
                ],
            ),
            _b("figures.require_dash", "Требовать тире в подписи", True),
        ],
    ),
    Group(
        "formulas",
        "Формулы",
        ["formulas.number", "formulas.where", "formulas.layout"],
        [
            _c("formulas.numbering_mode", "Нумерация", "auto", [
                ("auto", "Определить по первой формуле"), ("continuous", "Сквозная"), ("by_section", "По разделу")]),
            _s("formulas.where_word", "Слово пояснения", "где"),
        ],
    ),
    Group(
        "references",
        "Ссылки и библиография",
        [
            "references.citations",
            "references.format",
            "references.uniform",
            "references.unmatched",
            "references.order",
        ],
        [
            _c(
                "references.mode",
                "Формат списка",
                "simple",
                [
                    ("gost_r_7_0_100", "ГОСТ Р 7.0.100-2018 (эвристика)"),
                    ("simple", "Упрощённый нумерованный список"),
                ],
            ),
            _b("references.flag_missing", "Отсылка на несуществующий номер", True),
            _b("references.flag_unused", "Источник без отсылки в тексте", True),
        ],
    ),
    Group(
        "extras",
        "Дополнительные проверки",
        [
            "extras.font_uniform",
            "extras.spaces",
            "extras.lists",
            "extras.appendices",
            "extras.font_bounds",
            "extras.notes",
            "extras.appendix_links",
        ],
        [
            _f("extras.table_font_min_pt", "Мин. кегль в таблице, пт", 10, 6, 72, 1, 1),
            _f("extras.table_font_max_pt", "Макс. кегль в таблице, пт", 14, 6, 72, 1, 1),
            _f("extras.caption_font_min_pt", "Мин. кегль подписи, пт", 12, 6, 72, 1, 1),
            _f("extras.caption_font_max_pt", "Макс. кегль подписи, пт", 14, 6, 72, 1, 1),
            _c(
                "extras.list_marker",
                "Маркер перечисления",
                "gost",
                [
                    ("gost", "ГОСТ 7.32, п. 6.4.6"),
                    ("any", "Любой, но один на список"),
                    ("dash", "Только тире"),
                    ("digit", "Только цифры"),
                    ("letter", "Только буквы"),
                ],
            ),
            _b("extras.list_semicolon", "Точка с запятой в пунктах", True),
            _b("extras.list_final_period", "Точка в последнем пункте", True),
            _c(
                "extras.appendix_case",
                "Регистр приложения",
                "upper",
                [("upper", "Прописные"), ("any", "Не проверять")],
            ),
            _b("extras.appendix_new_page", "Приложение с новой страницы", True),
        ],
    ),
]


def iter_fields() -> list[Field]:
    found: list[Field] = []
    for group in GROUPS:
        found.extend(group.fields)
    return found


def default_params() -> dict[str, Any]:
    return {item.key: item.default for item in iter_fields()}


def default_rules() -> dict[str, bool]:
    rules: dict[str, bool] = {}
    for group in GROUPS:
        for rule_id in group.rule_ids:
            rules[rule_id] = rule_id not in {
                "page.orientation", "font.alignment", "font.spacing", "font.widow",
                "page_numbers.font", "headings.spacing", "tables.font",
                "extras.font_bounds", "extras.font_uniform",
            }
    return rules


def field_by_key(key: str) -> Field | None:
    for item in iter_fields():
        if item.key == key:
            return item
    return None


@dataclass
class Profile:
    name: str = BUILTIN_NAME
    builtin: bool = True
    rules: dict[str, bool] = field(default_factory=default_rules)
    params: dict[str, Any] = field(default_factory=default_params)

    def get(self, key: str, default: Any = None) -> Any:
        if key in self.params:
            return self.params[key]
        if default is not None:
            return default
        spec = field_by_key(key)
        if spec is not None:
            return spec.default
        return default

    def rule_on(self, rule_id: str) -> bool:
        return bool(self.rules.get(rule_id, True))

    def copy(self) -> "Profile":
        return Profile(
            name=self.name,
            builtin=self.builtin,
            rules=dict(self.rules),
            params=dict(self.params),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": 2,
            "rules": self.rules,
            "params": self.params,
        }

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any], builtin: bool = False) -> "Profile":
        profile = cls(builtin=builtin)
        if isinstance(data.get("name"), str) and data["name"].strip():
            profile.name = data["name"].strip()
        raw_rules = data.get("rules") or {}
        # Старые пользовательские профили сохраняют собственный набор правил.
        if data.get("version") == 1 and raw_rules:
            profile.rules = dict.fromkeys(profile.rules, False)
            profile.params["font.enforce_name"] = True
            profile.params["structure.require_references"] = True
        if isinstance(raw_rules, dict):
            for key, value in raw_rules.items():
                profile.rules[str(key)] = bool(value)
        raw_params = data.get("params") or {}
        if isinstance(raw_params, dict):
            for key, value in raw_params.items():
                profile.params[str(key)] = _coerce(str(key), value)
        return profile

    @classmethod
    def load(cls, path: Path, builtin: bool = False) -> "Profile":
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Файл профиля должен содержать объект JSON.")
        return cls.from_dict(data, builtin=builtin)


def _coerce(key: str, value: Any) -> Any:
    spec = field_by_key(key)
    if spec is None:
        return value
    if spec.kind == "float":
        return float(value)
    if spec.kind == "int":
        return int(value)
    if spec.kind == "bool":
        return bool(value)
    if spec.kind == "choice":
        allowed = {item[0] for item in spec.choices or []}
        if value not in allowed:
            return spec.default
        return value
    return str(value)


def builtin_profile() -> Profile:
    return Profile()


def user_profiles_dir() -> Path:
    appdata = Path.home() / "AppData" / "Roaming"
    # На Windows APPDATA надёжнее, домашний путь — запасной.
    import os

    env = os.environ.get("APPDATA")
    root = Path(env) if env else appdata
    return root / "GostChecker" / "profiles"


def shipped_profile_path() -> Path:
    return Path(__file__).resolve().parents[3] / "profiles" / "gost_7_32_2017.json"
