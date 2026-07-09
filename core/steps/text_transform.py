"""Étape : transformations de texte sur une colonne."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class TextTransformStep(Step):
    """Transforme une colonne texte EN PLACE (dtype ``string`` nullable).

    Une seule étape paramétrique plutôt qu'une classe par opération :
    le code généré reste une ligne lisible par mode, et le panneau
    d'étapes affiche l'opération en clair. ``value`` n'est utilisée que
    par ``prefix``/``suffix`` (les NA se propagent : NA + préfixe = NA).
    """

    column: str
    mode: str
    value: str | None = None

    kind = "text_transform"

    MODES: ClassVar[tuple[str, ...]] = (
        "upper", "lower", "capitalize", "trim", "prefix", "suffix",
    )
    MODE_LABELS: ClassVar[dict[str, str]] = {
        "upper": "en MAJUSCULES",
        "lower": "en minuscules",
        "capitalize": "première lettre en majuscule",
        "trim": "espaces de début/fin supprimés",
        "prefix": "préfixe ajouté",
        "suffix": "suffixe ajouté",
    }

    def __post_init__(self) -> None:
        if self.mode not in self.MODES:
            raise ValueError(f"transformation texte inconnue : {self.mode!r}")
        if self.mode in ("prefix", "suffix") and not self.value:
            raise ValueError(f"le mode {self.mode!r} requiert une valeur")

    def label(self) -> str:
        if self.mode in ("prefix", "suffix"):
            kind = "préfixe" if self.mode == "prefix" else "suffixe"
            return f"Texte : {kind} « {self.value} » ajouté à {self.column}"
        return f"Texte : {self.column} {self.MODE_LABELS[self.mode]}"

    def params(self) -> dict[str, Any]:
        return {"column": self.column, "mode": self.mode, "value": self.value}
