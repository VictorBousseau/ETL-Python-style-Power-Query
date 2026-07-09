"""Étape : transformations numériques sur une colonne."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class NumericTransformStep(Step):
    """Transforme une colonne numérique EN PLACE.

    Modes : ``round`` (``value`` = nombre de décimales), ``abs``,
    et les opérations arithmétiques avec une constante ``add``/``sub``/
    ``mul``/``div``. Compatible avec les dtypes nullables : les NA sont
    préservés, et la division d'un ``Int64`` produit un ``Float64``
    (comportement pandas standard).
    """

    column: str
    mode: str
    value: Any = None

    kind = "numeric_transform"

    MODES: ClassVar[tuple[str, ...]] = ("round", "abs", "add", "sub", "mul", "div")
    #: Symbole pandas de chaque opération arithmétique.
    OP_SYMBOLS: ClassVar[dict[str, str]] = {
        "add": "+", "sub": "-", "mul": "*", "div": "/",
    }

    def __post_init__(self) -> None:
        if self.mode not in self.MODES:
            raise ValueError(f"transformation numérique inconnue : {self.mode!r}")
        if self.mode == "round":
            if not isinstance(self.value, int) or self.value < 0:
                raise ValueError("'round' requiert un nombre de décimales entier >= 0")
        elif self.mode in self.OP_SYMBOLS:
            if not isinstance(self.value, (int, float)) or isinstance(self.value, bool):
                raise ValueError(f"le mode {self.mode!r} requiert une constante numérique")
            if self.mode == "div" and self.value == 0:
                raise ValueError("division par zéro")

    def label(self) -> str:
        if self.mode == "round":
            return f"Numérique : {self.column} arrondi à {self.value} décimale(s)"
        if self.mode == "abs":
            return f"Numérique : |{self.column}| (valeur absolue)"
        pretty = {"add": "+", "sub": "−", "mul": "×", "div": "÷"}[self.mode]
        return f"Numérique : {self.column} {pretty} {self.value}"

    def params(self) -> dict[str, Any]:
        return {"column": self.column, "mode": self.mode, "value": self.value}
