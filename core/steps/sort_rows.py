"""Étape : trier les lignes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class SortRowsStep(Step):
    """Trie par une ou plusieurs colonnes, chacune avec son sens.

    ``by`` et ``ascending`` sont parallèles (même longueur). L'index est
    réinitialisé après le tri (``ignore_index``) : comme Power Query,
    l'utilisateur raisonne en positions de lignes, pas en index pandas.
    """

    by: list[str]
    ascending: list[bool]

    kind = "sort_rows"

    def __post_init__(self) -> None:
        self.by = list(self.by)
        self.ascending = [bool(a) for a in self.ascending]
        if not self.by:
            raise ValueError("au moins une colonne de tri est requise")
        if len(self.by) != len(self.ascending):
            raise ValueError(
                f"by ({len(self.by)}) et ascending ({len(self.ascending)}) "
                "doivent avoir la même longueur"
            )

    def label(self) -> str:
        parts = [
            f"{col} {'↑' if asc else '↓'}"
            for col, asc in zip(self.by, self.ascending)
        ]
        return f"Trié : {', '.join(parts)}"

    def params(self) -> dict[str, Any]:
        return {"by": self.by, "ascending": self.ascending}
