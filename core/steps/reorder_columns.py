"""Étape : réordonner les colonnes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class ReorderColumnsStep(Step):
    """Réordonne les colonnes selon la liste COMPLÈTE ``order``.

    Le backend exige une correspondance exacte avec les colonnes
    présentes : si l'amont a changé (colonne ajoutée/supprimée), l'étape
    devient invalide et est signalée dans le panneau plutôt que de
    réordonner partiellement en silence. Code généré : ``df = df[[…]]``.
    """

    order: list[str]

    kind = "reorder_columns"

    def __post_init__(self) -> None:
        self.order = list(self.order)
        if not self.order:
            raise ValueError("l'ordre des colonnes ne peut pas être vide")
        if len(set(self.order)) != len(self.order):
            raise ValueError("colonnes en double dans l'ordre demandé")

    def label(self) -> str:
        shown = ", ".join(self.order[:5])
        if len(self.order) > 5:
            shown += ", …"
        return f"Colonnes réordonnées : {shown}"

    def params(self) -> dict[str, Any]:
        return {"order": self.order}
