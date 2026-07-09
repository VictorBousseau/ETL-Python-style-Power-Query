"""Étape source : import d'un fichier CSV.

Pendant LECTURE des exports CSV du lot 1 — les mêmes profils, pour la
symétrie lecture/écriture :

- « Excel FR » (défaut) : séparateur ``;``, virgule décimale,
  ``utf-8-sig`` (le BOM des exports Excel français) ;
- « standard » : ``,``, point décimal, ``utf-8`` ;
- repli ``latin-1`` pour les fichiers hérités (anciens exports Windows).

Séparateur, décimale et encodage sont des paramètres en WHITELIST
fermée (pas de chaîne libre passée à ``read_csv`` depuis un ``.json``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from ..step import Step, register_step


@register_step
@dataclass
class LoadCsvStep(Step):
    """Lit un fichier CSV — étape source (ignore la table d'entrée)."""

    path: str
    sep: str = ";"
    decimal: str = ","
    encoding: str = "utf-8-sig"

    kind = "load_csv"

    SEPS: ClassVar[tuple[str, ...]] = (";", ",", "\t", "|")
    DECIMALS: ClassVar[tuple[str, ...]] = (",", ".")
    ENCODINGS: ClassVar[tuple[str, ...]] = ("utf-8-sig", "utf-8", "latin-1")
    #: Profils proposés par l'UI (symétrie avec l'export du lot 1).
    PROFILES: ClassVar[dict[str, dict[str, str]]] = {
        "CSV point-virgule — Excel FR": {
            "sep": ";", "decimal": ",", "encoding": "utf-8-sig"},
        "CSV virgule — standard": {
            "sep": ",", "decimal": ".", "encoding": "utf-8"},
        "CSV point-virgule — latin-1 (ancien Excel)": {
            "sep": ";", "decimal": ",", "encoding": "latin-1"},
    }

    def __post_init__(self) -> None:
        if self.sep not in self.SEPS:
            raise ValueError(f"séparateur CSV non supporté : {self.sep!r}")
        if self.decimal not in self.DECIMALS:
            raise ValueError(f"décimale CSV non supportée : {self.decimal!r}")
        if self.encoding not in self.ENCODINGS:
            raise ValueError(f"encodage CSV non supporté : {self.encoding!r}")
        if self.sep == self.decimal:
            raise ValueError("séparateur et décimale CSV identiques")

    def label(self) -> str:
        return f"Source : {Path(self.path).name}"

    def params(self) -> dict[str, Any]:
        return {"path": self.path, "sep": self.sep,
                "decimal": self.decimal, "encoding": self.encoding}
