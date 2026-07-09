"""Étape : fractionner une colonne (le « Diviser la colonne » de Power Query)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class SplitColumnStep(Step):
    """Fractionne une colonne texte en plusieurs colonnes.

    Deux modes :

    - ``delimiter`` : découpe sur un séparateur en EXACTEMENT ``parts``
      colonnes. Le nombre de colonnes est FIXÉ PAR L'UTILISATEUR, jamais
      déduit des données : le code généré est déterministe et
      reproductible sur un autre fichier. Lignes avec moins de parties →
      NA dans les colonnes manquantes ; lignes avec plus de parties → le
      surplus reste NON découpé dans la dernière colonne (``n=parts-1``).
    - ``position`` : coupe en 2 colonnes à la position donnée (les
      ``position`` premiers caractères / le reste).

    Les colonnes produites (``{colonne}_1`` … ``{colonne}_N``, dtype
    ``string`` nullable — les NA se propagent) sont ajoutées EN FIN de
    table et la colonne d'origine est supprimée. Entorse assumée par
    rapport à Power Query qui insère sur place : l'insertion en place
    exigerait de connaître toutes les colonnes au moment de la
    génération de code ; l'étape « Réordonner les colonnes » permet de
    replacer.
    """

    column: str
    mode: str
    delimiter: str | None = None
    parts: int = 2
    position: int | None = None

    kind = "split_column"

    MODES: ClassVar[tuple[str, ...]] = ("delimiter", "position")

    def __post_init__(self) -> None:
        if self.mode not in self.MODES:
            raise ValueError(f"mode de fractionnement inconnu : {self.mode!r}")
        if self.mode == "delimiter":
            if not self.delimiter:
                raise ValueError("le mode 'delimiter' requiert un séparateur")
            if not isinstance(self.parts, int) or self.parts < 2:
                raise ValueError("'parts' doit être un entier >= 2")
        else:
            if not isinstance(self.position, int) or self.position < 1:
                raise ValueError("'position' doit être un entier >= 1")

    def output_names(self) -> list[str]:
        """Noms des colonnes produites : ``{colonne}_1`` … ``{colonne}_N``."""
        count = self.parts if self.mode == "delimiter" else 2
        return [f"{self.column}_{i + 1}" for i in range(count)]

    def label(self) -> str:
        if self.mode == "delimiter":
            return (
                f"Colonne fractionnée : {self.column} par « {self.delimiter} » "
                f"({self.parts} colonnes)"
            )
        return f"Colonne fractionnée : {self.column} à la position {self.position}"

    def params(self) -> dict[str, Any]:
        return {
            "column": self.column,
            "mode": self.mode,
            "delimiter": self.delimiter,
            "parts": self.parts,
            "position": self.position,
        }
