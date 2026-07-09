"""Étape : extraire depuis une colonne texte."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class ExtractTextStep(Step):
    """Extrait depuis une colonne texte (convertie en ``string`` nullable).

    Modes (:attr:`MODES`) :
    - ``length`` : longueur du texte (colonne Int64, NA préservés) ;
    - ``first`` / ``last`` : les ``n`` premiers / derniers caractères ;
    - ``before`` / ``after`` : texte avant / après la PREMIÈRE occurrence
      de ``delimiter``. Si le délimiteur est absent : « avant » rend le
      texte entier, « après » rend une chaîne vide (sémantique
      ``str.partition``, identique à Power Query).

    ``new_column`` vide/None = la colonne d'origine est REMPLACÉE.
    """

    column: str
    mode: str
    n: int | None = None
    delimiter: str | None = None
    new_column: str | None = None

    kind = "extract_text"

    MODES: ClassVar[tuple[str, ...]] = ("length", "first", "last", "before", "after")

    def __post_init__(self) -> None:
        if self.mode not in self.MODES:
            raise ValueError(f"mode d'extraction inconnu : {self.mode!r}")
        if self.mode in ("first", "last") and (
            not isinstance(self.n, int) or self.n < 1
        ):
            raise ValueError(f"le mode {self.mode!r} requiert un entier n >= 1")
        if self.mode in ("before", "after") and not self.delimiter:
            raise ValueError(f"le mode {self.mode!r} requiert un délimiteur")
        if self.new_column == "":
            self.new_column = None

    @property
    def target(self) -> str:
        """Colonne de destination (la colonne source si remplacement)."""
        return self.new_column or self.column

    def _description(self) -> str:
        return {
            "length": "longueur",
            "first": f"{self.n} premiers caractères",
            "last": f"{self.n} derniers caractères",
            "before": f"texte avant « {self.delimiter} »",
            "after": f"texte après « {self.delimiter} »",
        }[self.mode]

    def label(self) -> str:
        text = f"Extraction : {self._description()} de {self.column}"
        if self.new_column:
            text += f" → {self.new_column}"
        return text

    def params(self) -> dict[str, Any]:
        return {
            "column": self.column,
            "mode": self.mode,
            "n": self.n,
            "delimiter": self.delimiter,
            "new_column": self.new_column,
        }
