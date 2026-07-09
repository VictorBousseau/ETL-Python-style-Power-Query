"""Étape : ajouter une colonne d'index (1..N ou 0..N-1)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class AddIndexColumnStep(Step):
    """Ajoute une colonne d'index séquentiel en fin de table.

    ``start`` = 0 ou 1 (configurable dans l'UI). L'index reflète l'ordre
    des lignes AU MOMENT de l'étape : un tri placé après ne le
    réordonne pas — c'est le moyen de figer un ordre, comme dans
    Power Query.
    """

    new_column: str = "Index"
    start: int = 1

    kind = "add_index_column"

    def __post_init__(self) -> None:
        if not self.new_column:
            raise ValueError("le nom de la colonne d'index ne peut pas être vide")
        if not isinstance(self.start, int) or isinstance(self.start, bool):
            raise ValueError("'start' doit être un entier")

    def label(self) -> str:
        return f"Colonne d'index ajoutée : {self.new_column} (départ à {self.start})"

    def params(self) -> dict[str, Any]:
        return {"new_column": self.new_column, "start": self.start}
