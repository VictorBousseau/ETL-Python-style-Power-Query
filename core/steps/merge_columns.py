"""Étape : fusionner plusieurs colonnes en une seule."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class MergeColumnsStep(Step):
    """Fusionne des colonnes (dans l'ordre donné) avec un séparateur.

    Même discipline que le ``concat`` d'AddColumnStep : conversion
    explicite via le dtype ``string`` nullable, donc les NA se
    PROPAGENT (une ligne dont une des colonnes est NA donne NA, jamais
    la chaîne « nan »). Power Query traite le null comme chaîne vide —
    choix différent, assumé et cohérent avec le reste de PyQuery.

    ``new_column`` doit être un nom NOUVEAU (pas une des colonnes
    fusionnées) ; la colonne produite est ajoutée en fin de table.
    """

    columns: list[str]
    new_column: str
    separator: str = " "
    keep_originals: bool = False

    kind = "merge_columns"

    def __post_init__(self) -> None:
        self.columns = list(self.columns)
        if len(self.columns) < 2:
            raise ValueError("au moins deux colonnes à fusionner sont requises")
        if len(set(self.columns)) != len(self.columns):
            raise ValueError("colonnes à fusionner en double")
        if not self.new_column:
            raise ValueError("le nom de la colonne fusionnée ne peut pas être vide")
        if self.new_column in self.columns:
            raise ValueError(
                "le nom de la colonne fusionnée doit être nouveau "
                f"(« {self.new_column} » fait partie des colonnes fusionnées)"
            )

    def label(self) -> str:
        return f"Colonnes fusionnées : {' + '.join(self.columns)} → {self.new_column}"

    def params(self) -> dict[str, Any]:
        return {
            "columns": self.columns,
            "new_column": self.new_column,
            "separator": self.separator,
            "keep_originals": self.keep_originals,
        }
