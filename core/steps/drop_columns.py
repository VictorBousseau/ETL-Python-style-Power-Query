"""Étape : supprimer des colonnes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class DropColumnsStep(Step):
    """Supprime une ou plusieurs colonnes.

    Échoue (StepError) si une colonne est absente — signe que l'étape
    est devenue invalide après un réordonnancement du pipeline.
    """

    columns: list[str]

    kind = "drop_columns"

    def __post_init__(self) -> None:
        self.columns = list(self.columns)
        if not self.columns:
            raise ValueError("au moins une colonne à supprimer est requise")

    def label(self) -> str:
        return f"Colonnes supprimées : {', '.join(self.columns)}"

    def params(self) -> dict[str, Any]:
        return {"columns": self.columns}
