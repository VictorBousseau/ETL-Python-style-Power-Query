"""Étape : dupliquer une colonne."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class DuplicateColumnStep(Step):
    """Copie une colonne sous un nouveau nom (ajoutée en fin de table).

    Le backend refuse un ``new_column`` déjà existant (pas d'écrasement
    silencieux — même règle que le renommage).
    """

    column: str
    new_column: str

    kind = "duplicate_column"

    def __post_init__(self) -> None:
        if not self.new_column:
            raise ValueError("le nom de la copie ne peut pas être vide")
        if self.new_column == self.column:
            raise ValueError("la copie doit porter un nom différent de l'original")

    def label(self) -> str:
        return f"Colonne dupliquée : {self.column} → {self.new_column}"

    def params(self) -> dict[str, Any]:
        return {"column": self.column, "new_column": self.new_column}
