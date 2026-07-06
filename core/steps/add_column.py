"""Étape : créer une colonne (builder guidé, sans évaluation d'expression)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class AddColumnStep(Step):
    """Crée ``new_column = left <op> droite``, où « droite » est une
    colonne (``right_column``) OU une constante (``right_value``) —
    exactement l'une des deux.

    Approche volontairement déclarative, SANS ``eval`` ni ``df.eval`` :
    un pipeline sérialisé puis rechargé ne peut donc jamais exécuter de
    code arbitraire, et la traduction vers un autre backend (Polars)
    reste triviale. Pas d'expressions imbriquées : ``(A+B)*C`` se fait
    en deux étapes, comme dans Power Query.

    Extension future documentée (non implémentée) : un mode « expression
    avancée » devra passer par une whitelist AST (``ast.parse`` limité à
    BinOp/Name/Constant, compilé vers ces primitives) — jamais un eval brut.

    ``concat`` convertit explicitement les deux opérandes en texte
    (dtype pandas ``string``) : les NA restent NA au lieu de devenir la
    chaîne ``"nan"``.
    """

    new_column: str
    left: str
    op: str
    right_column: str | None = None
    right_value: Any = None

    kind = "add_column"

    OPS: ClassVar[tuple[str, ...]] = ("+", "-", "*", "/", "//", "%", "**", "concat")

    def __post_init__(self) -> None:
        if not self.new_column:
            raise ValueError("le nom de la nouvelle colonne ne peut pas être vide")
        if self.op not in self.OPS:
            raise ValueError(f"opérateur inconnu : {self.op!r}")
        if (self.right_column is None) == (self.right_value is None):
            raise ValueError(
                "exactement un opérande droit est requis : right_column OU right_value"
            )

    def right_repr(self) -> str:
        """Représentation lisible de l'opérande droit (pour le label)."""
        if self.right_column is not None:
            return self.right_column
        return repr(self.right_value)

    def label(self) -> str:
        if self.op == "concat":
            return f"Colonne ajoutée : {self.new_column} = concat({self.left}, {self.right_repr()})"
        return f"Colonne ajoutée : {self.new_column} = {self.left} {self.op} {self.right_repr()}"

    def params(self) -> dict[str, Any]:
        return {
            "new_column": self.new_column,
            "left": self.left,
            "op": self.op,
            "right_column": self.right_column,
            "right_value": self.right_value,
        }
