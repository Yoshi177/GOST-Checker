"""Запуск включённых правил. Ошибка одного файла не останавливает остальные."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from gost_checker.review import CHECKLIST
from gost_checker.model.document import ParsedDocument
from gost_checker.model.issue import FAILURE, ERROR, WARNING, Issue
from gost_checker.model.profile import Profile
from gost_checker.parser.docx_parser import parse_docx
from gost_checker.parser.postprocess import prepare
from gost_checker.rules.base import load_rules

_RULES = None
_SEVERITY = {FAILURE: 0, ERROR: 1, WARNING: 2}


@dataclass
class CheckResult:
    path: str
    filename: str
    issues: list[Issue] = field(default_factory=list)
    title_skipped: int = 0
    # Тот же разбор, что видели правила. Окно показывает его и подсвечивает абзацы.
    document: ParsedDocument | None = None
    review: list[int] = field(default_factory=lambda: [0] * len(CHECKLIST))
    scope: str = ""
    profile_name: str = ""


def all_rules():
    global _RULES
    if _RULES is None:
        _RULES = load_rules()
    return _RULES


def check_file(path: str | Path, profile: Profile) -> CheckResult:
    path = Path(path)
    result = CheckResult(path=str(path), filename=path.name)
    try:
        document = parse_docx(path)
        prepare(document, profile)
        result.document = document
    except Exception as exc:
        result.issues.append(
            Issue(
                file=path.name,
                rule_id="file.open",
                rule_title="Открытие файла",
                group="file",
                severity=FAILURE,
                message=f"Файл не открыт: {exc}",
                recommendation="Проверьте, что это непустой DOCX и что он не открыт с ошибкой архива.",
                location=path.name,
            )
        )
        return result
    result.title_skipped = document.title_skipped
    result.profile_name = profile.name
    enabled = sum(profile.rule_on(rule.id) for rule in all_rules())
    defaults = Profile()
    changed = profile.params != defaults.params or profile.rules != defaults.rules
    result.scope = (f"Включено правил {enabled} из {len(all_rules())}. "
                    + ("Настройки изменены." if changed else "Встроенные настройки.")
                    + f" Страниц по профилю — {profile.get('structure.pages') or 'не задано'}, "
                    + f"исполнителей — {profile.get('structure.authors') or 'не задано'}.")
    for rule in all_rules():
        if not profile.rule_on(rule.id):
            continue
        try:
            found = rule.check(document, profile) or []
        except Exception as exc:
            found = [
                Issue(
                    file=document.filename,
                    rule_id=rule.id,
                    rule_title=rule.title,
                    group=rule.group,
                    severity=FAILURE,
                    message=f"Правило «{rule.title}» остановилось: {exc}",
                    recommendation="Остальные правила выполнены. Сообщите об этом случае, если файл обычный.",
                )
            ]
        result.issues.extend(found)
    result.issues.sort(
        key=lambda item: (
            _SEVERITY.get(item.severity, 9),
            item.estimated_page or 10**6,
            item.paragraph_index if item.paragraph_index is not None else 10**6,
            item.rule_id,
        )
    )
    return result


def check_files(paths: list[str | Path], profile: Profile) -> list[CheckResult]:
    return [check_file(path, profile) for path in paths]
