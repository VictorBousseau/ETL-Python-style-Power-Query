"""Étape : changer le type d'une colonne."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class ChangeTypeStep(Step):
    """Convertit une colonne vers un type logique.

    ``dtype`` est un type *logique* (voir :attr:`DTYPES`), pas un dtype
    pandas : chaque backend le traduit vers son propre système de types
    (ex. « float » → ``float64`` en pandas, ``pl.Float64`` en Polars).

    ``nullable`` (True par défaut) : pour « int » et « bool », utiliser
    les dtypes nullables (``Int64`` / ``boolean``), qui survivent aux NA
    — comportement aligné sur Power Query, indispensable sur des
    colonnes Excel semi-vides. ``nullable=False`` donnera les dtypes
    stricts (``int64`` / ``bool``) ; non exposé dans l'UI pour le MVP.

    Limite connue (MVP) : pour « datetime », la conversion se fait sans
    ``format=`` explicite → inférence lente et ambiguë jour/mois sur du
    texte FR (« 03/04/2026 »). Un paramètre ``format`` sera ajouté
    post-MVP.
    """

    column: str
    dtype: str
    nullable: bool = True

    kind = "change_type"

    #: Types logiques proposés dans l'UI.
    DTYPES: ClassVar[tuple[str, ...]] = (
        "int", "float", "str", "datetime", "bool", "category",
    )

    def __post_init__(self) -> None:
        if self.dtype not in self.DTYPES:
            raise ValueError(
                f"dtype inconnu : {self.dtype!r} (attendu : {', '.join(self.DTYPES)})"
            )

    def label(self) -> str:
        return f"Type modifié : {self.column} → {self.dtype}"

    def params(self) -> dict[str, Any]:
        return {"column": self.column, "dtype": self.dtype, "nullable": self.nullable}
