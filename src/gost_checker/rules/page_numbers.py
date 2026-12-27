"""Колонтитул: арабский номер, положение, шрифт, титул и сквозная нумерация."""

from gost_checker.model.issue import ERROR, WARNING
from gost_checker.rules.base import Rule, register

_ALIGN = {
    "bottom_center": ("footer", "center", "внизу по центру"),
    "bottom_left": ("footer", "left", "внизу слева"),
    "bottom_right": ("footer", "right", "внизу справа"),
    "top_center": ("header", "center", "вверху по центру"),
}


def _title_only(doc, section):
    return (section.index == 0 and doc.title_cut > 0 and len(doc.sections) > 1
            and all(p.on_title for p in doc.paragraphs if p.section_index == 0)
            and all(t.on_title for t in doc.tables if t.section_index == 0))


def _flow(section, kind: str):
    return section.footer if kind == "footer" else section.header


def _other(section, kind: str):
    return section.header if kind == "footer" else section.footer


@register
class PageNumberPresent(Rule):
    id = "page_numbers.footer"
    group = "page_numbers"
    title = "Наличие номера"
    description = "В нужном колонтитуле есть поле PAGE."

    def check(self, doc, profile):
        place, _align, label = _ALIGN[str(profile.get("page_numbers.position"))]
        issues = []
        for section in doc.sections:
            flow = _flow(section, place)
            other = _other(section, place)
            if _title_only(doc, section):
                continue
            if not flow.has_page_field:
                where = "нижнем колонтитуле" if place == "footer" else "верхнем колонтитуле"
                extra = ""
                if other.has_page_field:
                    extra = " Номер найден в другом колонтитуле."
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Нет номера страницы в {where}.{extra}",
                        f"Вставьте поле номера страницы {label}.",
                        section=section,
                    )
                )
        return issues


@register
class PageNumberPosition(Rule):
    id = "page_numbers.position"
    group = "page_numbers"
    title = "Положение номера"
    description = "Номер стоит в выбранном месте. По умолчанию внизу по центру."

    def check(self, doc, profile):
        place, align, label = _ALIGN[str(profile.get("page_numbers.position"))]
        issues = []
        for section in doc.sections:
            flow = _flow(section, place)
            if not flow.has_page_field or flow.alignment is None:
                continue
            if flow.alignment != align:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Номер страницы выровнен иначе, чем «{label}».",
                        f"Выровняйте номер {label}.",
                        section=section,
                    )
                )
        return issues


@register
class PageNumberFont(Rule):
    id = "page_numbers.font"
    group = "page_numbers"
    title = "Шрифт номера"
    description = "Шрифт номера как у основного текста или заданный отдельно."

    def check(self, doc, profile):
        if str(profile.get("page_numbers.font_mode")) == "custom":
            expected_name = str(profile.get("page_numbers.font_name"))
            expected_size = float(profile.get("page_numbers.font_size_pt"))
        else:
            expected_name = str(profile.get("font.name"))
            expected_size = float(profile.get("font.size_pt"))
        place, _align, _label = _ALIGN[str(profile.get("page_numbers.position"))]
        issues = []
        for section in doc.sections:
            flow = _flow(section, place)
            if not flow.has_page_field:
                continue
            if not flow.font_name and not flow.font_size_pt:
                issues.append(
                    self.issue(
                        doc,
                        WARNING,
                        "Не удалось прочитать шрифт номера страницы.",
                        f"Назначьте номеру {expected_name}, {expected_size:.0f} пт.",
                        section=section,
                    )
                )
                continue
            problems = []
            if flow.font_name and flow.font_name.lower() != expected_name.lower():
                problems.append(f"гарнитура «{flow.font_name}» вместо «{expected_name}»")
            if flow.font_size_pt is not None and abs(flow.font_size_pt - expected_size) > 0.6:
                problems.append(f"размер {flow.font_size_pt:.0f} пт вместо {expected_size:.0f} пт")
            if problems:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Шрифт номера: " + "; ".join(problems) + ".",
                        f"Оформите номер шрифтом {expected_name}, {expected_size:.0f} пт.",
                        section=section,
                    )
                )
        return issues


@register
class PageNumberFormat(Rule):
    id = "page_numbers.format"
    group = "page_numbers"
    title = "Арабские цифры"
    description = "Номер арабский, без римских цифр и букв."

    def check(self, doc, profile):
        if not profile.get("page_numbers.arabic"):
            return []
        place, _align, _label = _ALIGN[str(profile.get("page_numbers.position"))]
        issues = []
        for section in doc.sections:
            instr = (_flow(section, place).page_instr or "").upper()
            fmt = (section.pg_num_fmt or "").lower()
            bad_instr = any(token in instr for token in ("ROMAN", "ALPHABETIC", "LETTER"))
            bad_fmt = bool(fmt) and fmt not in ("decimal", "decimalzero")
            if _flow(section, place).text.endswith("."):
                issues.append(self.issue(doc, ERROR, "После номера страницы стоит точка.",
                                         "Уберите точку после поля PAGE.", section=section))
            if bad_instr or bad_fmt:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "Номер страницы задан не арабскими цифрами.",
                        "Выберите формат номера «1, 2, 3».",
                        section=section,
                    )
                )
        return issues


@register
class PageNumberTitle(Rule):
    id = "page_numbers.title"
    group = "page_numbers"
    title = "Номер на титуле"
    description = "По умолчанию титул входит в счёт, но номер на нём не печатается."

    def check(self, doc, profile):
        if not doc.sections:
            return []
        section = doc.sections[0]
        hide = bool(profile.get("page_numbers.hide_on_title"))
        first_has = section.first_footer.has_page_field or section.first_header.has_page_field
        if hide:
            if not section.different_first_page and not (section.footer.has_page_field or section.header.has_page_field):
                return []
            if not section.different_first_page:
                return [
                    self.issue(
                        doc,
                        ERROR,
                        "Для титула не включён особый колонтитул первой страницы, поэтому номер на нём будет виден.",
                        "Включите особый колонтитул первой страницы и не ставьте на нём номер.",
                        section=section,
                    )
                ]
            if first_has:
                return [
                    self.issue(
                        doc,
                        ERROR,
                        "На колонтитуле первой страницы стоит номер.",
                        "Уберите номер с титульного листа. В нумерации страниц он всё равно учитывается.",
                        section=section,
                    )
                ]
            return []
        if section.different_first_page and not first_has:
            return [
                self.issue(
                    doc,
                    WARNING,
                    "На титуле номер скрыт, а в профиле он должен печататься.",
                    "Добавьте номер в колонтитул первой страницы или включите скрытие номера на титуле.",
                    section=section,
                )
            ]
        return []


@register
class PageNumberContinuous(Rule):
    id = "page_numbers.continuous"
    group = "page_numbers"
    title = "Сквозная нумерация"
    description = "Нумерация не начинается заново в следующем разделе."

    def check(self, doc, profile):
        if not profile.get("page_numbers.continuous"):
            return []
        issues = []
        for section in doc.sections:
            if section.index == 0 and section.pg_num_start not in (1, None):
                issues.append(self.issue(doc, ERROR, "Первая страница не учтена под номером 1.",
                                         "Начните отсчёт с 1 и скройте номер на титуле.", section=section))
            if section.index == 0 or section.pg_num_start is None:
                continue
            if section.pg_num_start <= 1:
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"Нумерация страниц в этом разделе начинается заново с {section.pg_num_start}.",
                        "Уберите принудительный старт номера, чтобы нумерация осталась сквозной.",
                        section=section,
                    )
                )
            else:
                issues.append(
                    self.issue(
                        doc,
                        WARNING,
                        f"В разделе задан старт номера со значения {section.pg_num_start}.",
                        "Для сквозной нумерации не задавайте номер первой страницы раздела вручную.",
                        section=section,
                    )
                )
        return issues


@register
class AlternatePages(Rule):
    id = "page_numbers.alternate"
    group = "page_numbers"
    title = "Чётные страницы и начало секций"
    description = "П. 6.3. Проверка отдельных колонтитулов, если они включены в Word."

    def check(self, doc, profile):
        place, align, label = _ALIGN[profile.get("page_numbers.position")]
        issues = []
        for section in doc.sections:
            if _title_only(doc, section):
                continue
            variants = []
            if section.even_footer is not None:
                variants.append(("чётных страниц", getattr(section, "even_" + place)))
            if section.index and section.different_first_page:
                variants.append(("первой страницы секции", getattr(section, "first_" + place)))
            for name, flow in variants:
                if not flow.has_page_field or flow.alignment != align or flow.text.endswith("."):
                    issues.append(self.issue(doc, WARNING, f"Проверьте номер в колонтитуле {name}.",
                                             f"Если страница используется, поместите поле PAGE {label} без точки.", section=section))
        return issues
