"""Étape : colonne conditionnelle (si… alors… sinon…), façon Power Query.

Crée une nouvelle colonne dont la valeur dépend d'une ou plusieurs
branches « si <condition> alors <issue> », avec une issue « sinon »
obligatoire. Chaque condition est une :class:`~core.condition.Condition`
de la brique partagée ; chaque issue est une CONSTANTE scalaire ou une
autre COLONNE — même dualité fermée qu'``AddColumnStep``, jamais une
expression.

Forme d'une branche (sérialisée telle quelle dans le ``.json``) :

- ``{"condition": {...}, "value": <scalaire>}``  → constante ;
- ``{"condition": {...}, "column": "Nom"}``      → valeur d'une colonne.

Le « sinon » suit la même dualité via ``else_value`` OU ``else_column``
(exactement l'un des deux).

SÉCURITÉ : validation STRICTE et récursive dans ``__post_init__`` —
chaque condition passe par ``Condition.from_dict``, chaque issue est
contrainte (scalaire ou nom de colonne), toute clé inattendue est
refusée. Un ``.json`` hostile échoue au chargement sans rien exécuter.

DTYPE du résultat (choix documenté) : si au moins une issue constante
est du texte, la colonne est forcée en dtype ``string`` nullable
(cohérent avec la discipline concat) — sinon dtype naturel de
``np.where``/``np.select``. Limite assumée : ``np.where`` fait passer
un ``Int64`` nullable en float en présence de NA (documentée dans le
README plutôt que contournée par du code généré alambiqué).

Sémantique NA : une condition qui vaut NA sur une ligne est traitée
comme NON vérifiée (la ligne reçoit l'issue suivante ou le « sinon ») —
cohérent avec le filtre, et requis par ``np.where``/``np.select``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..condition import SCALAR_TYPES, Condition
from ..step import Step, register_step

#: Clés autorisées d'une branche sérialisée.
_BRANCH_KEYS = {"condition", "value", "column"}


@register_step
@dataclass
class ConditionalColumnStep(Step):
    """Nouvelle colonne « si… alors… sinon… » (branches multiples)."""

    new_column: str
    branches: list
    else_value: Any = None
    else_column: str | None = None

    kind = "conditional_column"

    def __post_init__(self) -> None:
        if not isinstance(self.new_column, str) or not self.new_column:
            raise ValueError("colonne conditionnelle : nom de colonne manquant")
        if not isinstance(self.branches, list) or not self.branches:
            raise ValueError(
                "colonne conditionnelle : au moins une branche « si… alors… »"
            )
        self.branches = [
            self._validate_branch(branch, i) for i, branch in enumerate(self.branches)
        ]
        if (self.else_value is None) == (self.else_column is None):
            raise ValueError(
                "« sinon » : indiquer une valeur constante OU une colonne "
                "(exactement l'une des deux)"
            )
        if self.else_value is not None and not isinstance(self.else_value, SCALAR_TYPES):
            raise ValueError("« sinon » : valeur invalide (texte, nombre ou booléen)")
        if self.else_column is not None and (
            not isinstance(self.else_column, str) or not self.else_column
        ):
            raise ValueError("« sinon » : nom de colonne invalide")

    @staticmethod
    def _validate_branch(branch: Any, index: int) -> dict[str, Any]:
        """Validation stricte d'une branche — mêmes règles que la brique."""
        where = f"branche {index + 1}"
        if not isinstance(branch, dict):
            raise ValueError(f"{where} : objet attendu")
        extra = set(branch) - _BRANCH_KEYS
        if extra:
            raise ValueError(
                f"{where} : paramètres inattendus ({', '.join(sorted(extra))})"
            )
        if "condition" not in branch:
            raise ValueError(f"{where} : condition manquante")
        cond = branch["condition"]
        # Récursif et strict : une condition hostile fait échouer ici.
        cond = cond if isinstance(cond, Condition) else Condition.from_dict(cond)
        has_value = "value" in branch
        has_column = "column" in branch
        if has_value == has_column:
            raise ValueError(
                f"{where} : indiquer une valeur constante OU une colonne "
                "(exactement l'une des deux)"
            )
        if has_value:
            if not isinstance(branch["value"], SCALAR_TYPES):
                raise ValueError(
                    f"{where} : valeur invalide (texte, nombre ou booléen)"
                )
            return {"condition": cond, "value": branch["value"]}
        if not isinstance(branch["column"], str) or not branch["column"]:
            raise ValueError(f"{where} : nom de colonne invalide")
        return {"condition": cond, "column": branch["column"]}

    # ------------------------------------------------------------------
    def label(self) -> str:
        first = self.branches[0]["condition"].label()
        if len(self.branches) == 1:
            return f"Colonne conditionnelle : {self.new_column} (si {first})"
        return (
            f"Colonne conditionnelle : {self.new_column} "
            f"({len(self.branches)} branches)"
        )

    def params(self) -> dict[str, Any]:
        branches = []
        for branch in self.branches:
            data: dict[str, Any] = {"condition": branch["condition"].to_dict()}
            if "value" in branch:
                data["value"] = branch["value"]
            else:
                data["column"] = branch["column"]
            branches.append(data)
        return {
            "new_column": self.new_column,
            "branches": branches,
            "else_value": self.else_value,
            "else_column": self.else_column,
        }
