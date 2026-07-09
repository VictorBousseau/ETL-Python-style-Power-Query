"""Étape : conserver / supprimer les N premières ou dernières lignes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class KeepRowsStep(Step):
    """Conserve ou supprime les ``n`` premières/dernières lignes.

    Si ``n`` dépasse le nombre de lignes : « conserver » garde tout,
    « supprimer » vide la table (comportement head/tail/slicing
    standard). Index réinitialisé.
    """

    mode: str
    n: int = 1

    kind = "keep_rows"

    MODES: ClassVar[tuple[str, ...]] = (
        "keep_first", "keep_last", "drop_first", "drop_last",
    )
    MODE_LABELS: ClassVar[dict[str, str]] = {
        "keep_first": "premières conservées",
        "keep_last": "dernières conservées",
        "drop_first": "premières supprimées",
        "drop_last": "dernières supprimées",
    }

    def __post_init__(self) -> None:
        if self.mode not in self.MODES:
            raise ValueError(f"mode inconnu : {self.mode!r}")
        if not isinstance(self.n, int) or isinstance(self.n, bool) or self.n < 1:
            raise ValueError("'n' doit être un entier >= 1")

    def label(self) -> str:
        return f"Lignes : {self.n} {self.MODE_LABELS[self.mode]}"

    def params(self) -> dict[str, Any]:
        return {"mode": self.mode, "n": self.n}
