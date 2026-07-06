"""Étape : renommer une colonne."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..step import Step, register_step


@register_step
@dataclass
class RenameColumnStep(Step):
    """Renomme une colonne (``old`` → ``new``).

    Le backend valide que ``old`` existe et que ``new`` n'entre pas en
    collision avec une colonne existante (pandas ignorerait silencieusement
    un ``old`` absent, ce qui masquerait une étape devenue invalide).
    """

    old: str
    new: str

    kind = "rename_column"

    def __post_init__(self) -> None:
        if not self.new:
            raise ValueError("le nouveau nom de colonne ne peut pas être vide")

    def label(self) -> str:
        return f"Colonne renommée : {self.old} → {self.new}"

    def params(self) -> dict[str, Any]:
        return {"old": self.old, "new": self.new}
