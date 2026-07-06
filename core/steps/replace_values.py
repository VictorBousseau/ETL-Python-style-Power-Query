"""Étape : remplacer des valeurs dans une colonne."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class ReplaceValuesStep(Step):
    """Remplace les cellules valant exactement ``old_value`` par ``new_value``.

    Correspondance sur la valeur ENTIÈRE de la cellule (pas de recherche
    de sous-chaîne — pour cela, une variante « remplacer dans le texte »
    pourra être ajoutée plus tard). Les valeurs sont typées par le
    dialogue selon le dtype de la colonne.
    """

    column: str
    old_value: Any
    new_value: Any

    kind = "replace_values"

    def label(self) -> str:
        return f"Valeur remplacée dans {self.column} : {self.old_value!r} → {self.new_value!r}"

    def params(self) -> dict[str, Any]:
        return {
            "column": self.column,
            "old_value": self.old_value,
            "new_value": self.new_value,
        }
