"""Замечание проверки: место в документе, серьёзность и совет."""

from dataclasses import dataclass

ERROR = "error"
WARNING = "warning"
FAILURE = "failure"

SEVERITY_LABELS = {
    ERROR: "Ошибка",
    WARNING: "Предупреждение",
    FAILURE: "Сбой",
}


@dataclass
class Issue:
    """Одно замечание по файлу.

    paragraph_index — точное место (с нуля). estimated_page — оценка,
    потому что DOCX не хранит номер страницы без вёрстки Word.
    """

    file: str
    rule_id: str
    rule_title: str
    group: str
    severity: str
    message: str
    recommendation: str
    location: str = ""
    paragraph_index: int | None = None
    # Таблица и секция нужны просмотру: подсветить сетку или плашку,
    # когда ошибка не про один абзац (поля, подпись, ячейка).
    table_index: int | None = None
    section_index: int | None = None
    snippet: str = ""
    estimated_page: int | None = None

    @property
    def severity_label(self) -> str:
        return SEVERITY_LABELS.get(self.severity, self.severity)
