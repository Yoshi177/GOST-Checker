"""Номер формулы справа в скобках и пояснение со слова «где»."""

import re

from gost_checker.textutil import OBJECT_NUMBER
from gost_checker.model.issue import ERROR, WARNING
from gost_checker.rules.base import Rule, register

_NUMBER = re.compile(rf"\(\s*({OBJECT_NUMBER})\s*\)\s*$")


def _visible(doc):
    return [item for item in doc.formulas if not item.on_title]


@register
class FormulaNumber(Rule):
    id = "formulas.number"
    group = "formulas"
    title = "Номер формулы"
    description = "Формула имеет номер справа в круглых скобках."

    def check(self, doc, profile):
        issues = []
        for formula in _visible(doc):
            paragraph = doc.paragraph(formula.paragraph_index)
            if not _NUMBER.search(formula.text or ""):
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        "У формулы нет номера в круглых скобках.",
                        "Поставьте номер справа в скобках, например (1).",
                        paragraph=paragraph,
                    )
                )
            elif not (formula.has_right_tab and formula.has_tab):
                issues.append(
                    self.issue(
                        doc,
                        WARNING,
                        "Номер формулы не прижат к правому полю.",
                        "Поставьте табуляцию с выравниванием по правому краю перед номером.",
                        paragraph=paragraph,
                    )
                )
        from gost_checker.rules.objects import number_issues
        return issues + number_issues(self, doc, profile, "formulas")


@register
class FormulaWhere(Rule):
    id = "formulas.where"
    group = "formulas"
    title = "Пояснение «где»"
    description = "Пояснение символов формулы начинается со слова «где»."

    def check(self, doc, profile):
        word = str(profile.get("formulas.where_word") or "где").strip().lower().replace("ё", "е")
        if not word:
            word = "где"
        issues = []
        for formula in _visible(doc):
            paragraph = doc.paragraph(formula.paragraph_index)
            following = (formula.next_text or "").lstrip().lower().replace("ё", "е")
            if not re.match(re.escape(word) + r"\s+(?!\s*:)\S", following):
                issues.append(
                    self.issue(
                        doc,
                        ERROR,
                        f"После формулы нет пояснения, которое начинается со слова «{word}».",
                        f"Следующим абзацем объясните обозначения. Первое слово — «{word}» без двоеточия.",
                        paragraph=paragraph,
                    )
                )
        return self.limit(doc, issues)
