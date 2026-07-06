"""Étape : filtrer les lignes sur une condition de colonne."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class FilterRowsStep(Step):
    """Ne garde que les lignes vérifiant ``colonne <op> valeur``.

    Sémantique des NA (choix assumés, documentés pour l'UI) :
    - opérateurs texte (« contient », « commence par »…) : les NA sont
      EXCLUS du résultat (``na=False``) — un NA ne « contient » rien ;
    - « ne contient pas » : les NA sont CONSERVÉS (un NA ne contient
      effectivement pas la valeur) ;
    - comparaisons (==, >, …) : les NA sont exclus (comportement pandas).

    ``value`` est typée par le dialogue selon le dtype de la colonne
    (int/float/bool) ; les opérateurs texte gardent la saisie brute.
    L'index est réinitialisé après filtrage (positions de lignes,
    comme Power Query).
    """

    column: str
    op: str
    value: Any = None

    kind = "filter_rows"

    OPS: ClassVar[tuple[str, ...]] = (
        "==", "!=", ">", ">=", "<", "<=",
        "contains", "not_contains", "startswith", "endswith",
        "isna", "notna",
    )
    #: Opérateurs sans valeur associée.
    NO_VALUE_OPS: ClassVar[tuple[str, ...]] = ("isna", "notna")
    #: Libellés français (UI et label d'étape).
    OP_LABELS: ClassVar[dict[str, str]] = {
        "==": "égal à", "!=": "différent de",
        ">": "supérieur à", ">=": "supérieur ou égal à",
        "<": "inférieur à", "<=": "inférieur ou égal à",
        "contains": "contient", "not_contains": "ne contient pas",
        "startswith": "commence par", "endswith": "finit par",
        "isna": "est null (NA)", "notna": "n'est pas null (NA)",
    }

    def __post_init__(self) -> None:
        if self.op not in self.OPS:
            raise ValueError(f"opérateur de filtre inconnu : {self.op!r}")
        if self.op not in self.NO_VALUE_OPS and self.value is None:
            raise ValueError(f"l'opérateur {self.op!r} requiert une valeur")

    def label(self) -> str:
        if self.op in self.NO_VALUE_OPS:
            return f"Filtré : {self.column} {self.OP_LABELS[self.op]}"
        return f"Filtré : {self.column} {self.OP_LABELS[self.op]} {self.value!r}"

    def params(self) -> dict[str, Any]:
        return {"column": self.column, "op": self.op, "value": self.value}
