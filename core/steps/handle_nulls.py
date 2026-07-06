"""Étape : gérer les valeurs manquantes (NA)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class HandleNullsStep(Step):
    """Supprime ou remplit les NA.

    Modes (:attr:`MODES`) :
    - ``drop_rows`` : supprime les lignes ayant un NA dans ``columns``
      (ou dans n'importe quelle colonne si ``columns`` est vide) ;
    - ``fill_value`` : remplit avec ``value`` (typée par le dialogue) ;
    - ``fill_mean`` / ``fill_median`` : remplit avec la moyenne/médiane
      de la colonne (colonnes numériques uniquement — sinon StepError) ;
    - ``ffill`` / ``bfill`` : propage la valeur précédente/suivante.

    Les modes de remplissage exigent des colonnes explicites (remplir
    « toutes les colonnes » avec une même valeur est presque toujours
    une erreur de manipulation).
    """

    mode: str
    columns: list[str] = field(default_factory=list)
    value: Any = None

    kind = "handle_nulls"

    MODES: ClassVar[tuple[str, ...]] = (
        "drop_rows", "fill_value", "fill_mean", "fill_median", "ffill", "bfill",
    )
    #: Libellés français (UI et label d'étape).
    MODE_LABELS: ClassVar[dict[str, str]] = {
        "drop_rows": "lignes avec NA supprimées",
        "fill_value": "NA remplis par une valeur",
        "fill_mean": "NA remplis par la moyenne",
        "fill_median": "NA remplis par la médiane",
        "ffill": "NA remplis par la valeur précédente",
        "bfill": "NA remplis par la valeur suivante",
    }

    def __post_init__(self) -> None:
        self.columns = list(self.columns)
        if self.mode not in self.MODES:
            raise ValueError(f"mode de gestion des nulls inconnu : {self.mode!r}")
        if self.mode != "drop_rows" and not self.columns:
            raise ValueError(
                f"le mode {self.mode!r} requiert au moins une colonne explicite"
            )
        if self.mode == "fill_value" and self.value is None:
            raise ValueError("le mode 'fill_value' requiert une valeur")

    def label(self) -> str:
        base = self.MODE_LABELS[self.mode]
        if self.mode == "fill_value":
            base = f"NA remplis par {self.value!r}"
        scope = ", ".join(self.columns) if self.columns else "toutes les colonnes"
        return f"Nulls : {base} ({scope})"

    def params(self) -> dict[str, Any]:
        return {"mode": self.mode, "columns": self.columns, "value": self.value}
