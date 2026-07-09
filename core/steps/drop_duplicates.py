"""Étape : supprimer les lignes en double."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class DropDuplicatesStep(Step):
    """Supprime les doublons, sur toutes les colonnes ou un sous-ensemble.

    ``columns`` vide = doublons sur la ligne ENTIÈRE. ``keep`` choisit
    l'occurrence conservée (première/dernière). Index réinitialisé,
    comme les autres étapes de lignes.
    """

    columns: list[str] = field(default_factory=list)
    keep: str = "first"

    kind = "drop_duplicates"

    KEEP_CHOICES: ClassVar[tuple[str, ...]] = ("first", "last")

    def __post_init__(self) -> None:
        self.columns = list(self.columns)
        if self.keep not in self.KEEP_CHOICES:
            raise ValueError(f"'keep' doit être first ou last, pas {self.keep!r}")

    def label(self) -> str:
        scope = ", ".join(self.columns) if self.columns else "toutes les colonnes"
        which = "première" if self.keep == "first" else "dernière"
        return f"Doublons supprimés ({scope} — garde la {which} occurrence)"

    def params(self) -> dict[str, Any]:
        return {"columns": self.columns, "keep": self.keep}
